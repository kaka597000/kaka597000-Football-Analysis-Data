"""Reconcile the five-league historical xG join against the retained source bytes."""

import argparse
import ast
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import tarfile
from zoneinfo import ZoneInfo


STUDY = Path('workspace-updates/20261123-kpi-optimization')
SOURCE_SHA = '7c106ee66a816da84dbbfbf254633b55b7c25e610e7d0f31bf168d68f61d9659'
FIT_PARTITION = 'train_1920_through_2324'
DIVISIONS = {'E0': 'eng.1', 'SP1': 'esp.1', 'F1': 'fra.1', 'I1': 'ita.1', 'D1': 'ger.1'}
LONDON = ZoneInfo('Europe/London')
BEIJING = ZoneInfo('Asia/Shanghai')
SIDES = ('h', 'a')


def digest(data):
    return sha256(data).hexdigest()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read_members(path, include):
    result = {}
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            if not member.isfile() or not include(member.name):
                continue
            require(member.name not in result, member.name)
            with archive.extractfile(member) as stream:
                result[member.name] = stream.read()
    return result


def lines(raw):
    return [json.loads(line) for line in raw.splitlines()]


def span(values):
    return [min(values), max(values)] if values else None


def normalized(members, manifest, name):
    packed = members[f'normalized/{name}.gz']
    raw = gzip.decompress(packed)
    info = manifest['normalized'][name]
    require(digest(packed) == info['gzip_sha256'] and digest(raw) == info['sha256'], name)
    require(len(raw.splitlines()) == info['line_count'], name)
    return raw


def read_football_data(members, manifest):
    sources = {}
    for name, info in manifest['closing_book_raw_csv'].items():
        _, _, division = name.removesuffix('.csv').partition('_')
        if division not in DIVISIONS:
            continue
        raw = members[f'raw/close/{name}']
        require(digest(raw) == info['sha256'], name)
        reader = csv.DictReader(raw.decode('utf-8-sig').splitlines())
        sources[name] = (dict(enumerate(reader, 2)), reader.fieldnames, info)
    return sources


def read_understat(members, manifest, leagues):
    pairs, profiles = {}, {}
    ids = set()
    payload_fields = set()
    result_fields = set()
    history_fields = set()
    for cohort, slug in leagues.items():
        prefix = f'raw/understat/{slug}/'
        for path in sorted(p for p in members if p.startswith(prefix) and p.endswith('/league-data.json')):
            year = int(Path(path).parent.name)
            season = f'{year % 100:02d}{(year + 1) % 100:02d}'
            rows_path = path.replace('/league-data.json', '/rows.jsonl')
            source_sha = digest(members[path])
            rows_sha = digest(members[rows_path])
            require((source_sha, rows_sha) == (manifest['files'][path], manifest['files'][rows_path]), path)
            payload = json.loads(members[path])
            payload_fields.update(payload)
            finished = [item for item in payload['dates'] if item['isResult'] is True]
            match_index = {item['id']: item for item in finished}
            normalized_rows = lines(members[rows_path])
            dates = []
            histories = defaultdict(list)
            require(len({club['title'] for club in payload['teams'].values()}) == len(payload['teams']),
                    f'Duplicate club display name {path}')
            for team_id, club in payload['teams'].items():
                for entry in club['history']:
                    histories[team_id, entry['date'], entry['h_a']].append(entry)
            require(len(match_index) == len(finished) == len(normalized_rows), path)
            for row in normalized_rows:
                provider_id = row['provider_match_id']
                require(provider_id not in ids, f'Duplicate Understat match ID {provider_id}')
                ids.add(provider_id)
                original = match_index[provider_id]
                clock = original['datetime']
                titles = tuple(original[side]['title'] for side in SIDES)
                goals = tuple(int(original['goals'][side]) for side in SIDES)
                xg = tuple(float(original['xG'][side]) for side in SIDES)
                require((titles, goals, xg, clock, source_sha) == (
                    (row['home_name'], row['away_name']), (row['home_goals'], row['away_goals']),
                    (row['home_xg'], row['away_xg']), row['date'], row['source_payload_sha256']), provider_id)
                require((row['home_xga'], row['away_xga']) == xg[::-1], provider_id)
                require(row['source_published_at'] is None and row['first_known_at'] is None, provider_id)
                team_rows = [histories[original[side]['id'], clock, side] for side in SIDES]
                require(all(len(candidates) == 1 for candidates in team_rows), provider_id)
                home, away = (candidates[0] for candidates in team_rows)
                require((home['scored'], away['scored']) == goals, provider_id)
                require((home['xG'], away['xG']) == xg, provider_id)
                require((away['xGA'], home['xGA']) == xg, provider_id)
                npxg = (home['npxG'], away['npxG'])
                require((away['npxGA'], home['npxGA']) == npxg, provider_id)
                require(all(isfinite(value) and value >= 0 for value in (*xg, *npxg)), provider_id)
                key = (cohort, season, *titles)
                require(key not in pairs, f'Duplicate league-season-ordered-club key {key}')
                pairs[key] = (row, original, npxg)
                result_fields.update(original)
                history_fields.update(home)
                history_fields.update(away)
                dates.append(clock)
            profiles[cohort, season] = {
                'understat_match_count': len(finished), 'understat_datetime_range': span(dates),
                'understat_raw_member': path, 'understat_raw_sha256': source_sha,
                'understat_rows_member': rows_path, 'understat_rows_sha256': rows_sha,
            }
    fields = {'payload': sorted(payload_fields), 'dates_result': sorted(result_fields),
              'teams_team_id_history': sorted(history_fields)}
    return pairs, profiles, fields


def certify_csv(row, sources):
    raw_rows, _, info = sources[row['source_file']]
    raw = raw_rows.pop(row['source_line'])
    day = datetime.strptime(raw['Date'], '%d/%m/%Y').date().isoformat()
    home, away = raw['HomeTeam'].strip(), raw['AwayTeam'].strip()
    score = [int(raw['FTHG']), int(raw['FTAG'])]
    cohort = DIVISIONS[raw['Div']]
    fixture_id = 'football-data:' + digest('|'.join((cohort, day, home, away)).encode())[:24]
    require([cohort, day, home, away, *score, raw['Time'], fixture_id, info['url'], info['sha256']] ==
            [row[k] for k in ('cohort', 'game_date', 'home', 'away', 'home_goals', 'away_goals',
                              'game_time_source', 'match_id', 'source_url', 'source_sha256')], fixture_id)
    require(raw['FTR'] == ('H' if score[0] > score[1] else 'A' if score[0] < score[1] else 'D'), fixture_id)
    return datetime.fromisoformat(f"{day} {raw['Time']}").replace(tzinfo=LONDON).astimezone(timezone.utc)


def fixture(row):
    identity = [row[k] for k in ('cohort', 'season', 'game_date', 'home', 'away')]
    return {'key': identity, 'match_id': row['match_id'], 'score': [row['home_goals'], row['away_goals']],
            'source_line': row['source_line'], 'source_file': row['source_file'],
            'football_data_time_uk': row['game_time_source']}


def certify_join(row, pairs, profiles, aliases):
    clubs = [aliases[row['cohort']].get(row[role], row[role]) for role in ('home', 'away')]
    scope = row['cohort'], row['season']
    source = pairs.get((*scope, *clubs))
    if source is None:
        return None, ('source_pair_missing' if scope in profiles else 'source_season_not_archived'), clubs
    us, _, _ = source
    if row['game_date'] != us['date'][:10]:
        return source, 'date_disagreement', clubs
    if (row['home_goals'], row['away_goals']) != (us['home_goals'], us['away_goals']):
        return source, 'final_score_disagreement', clubs
    return source, 'accepted', clubs


def archived_xg(us):
    return {'provider': 'Understat', 'provider_match_id': us['provider_match_id'],
            'home': us['home_xg'], 'away': us['away_xg'],
            'source_fetched_at': us['source_fetched_at_beijing'], 'source_payload_sha256': us['source_payload_sha256'],
            'available_as_of_target': False,
            'use_before_target_only': 'Only use this historical postmatch label from earlier fixture dates'}


def team_panel_row(row, status, source=None, member=None):
    panel = {key: row[key] for key in ('cohort', 'season', 'match_id', 'game_date')}
    panel.update(status=status, understat=None, home=None, away=None)
    if status == 'accepted':
        us, original, npxg = source
        panel['understat'] = {
            'match_id': us['provider_match_id'], 'league': us['league'], 'datetime_raw': us['date'],
            'raw_member': member, 'raw_sha256': us['source_payload_sha256'],
            'observed_at_beijing': us['source_fetched_at_beijing'],
            'first_known_at': us['first_known_at'], 'source_published_at': us['source_published_at'],
            'available_as_of_same_fixture': False,
        }
        for pos, role in enumerate(('home', 'away')):
            club = original[SIDES[pos]]
            panel[role] = {'provider_team_id': club['id'], 'provider_team_name': club['title'],
                           'xg': us[f'{role}_xg'], 'xga': us[f'{role}_xga'],
                           'npxg': npxg[pos], 'npxga': npxg[1 - pos]}
    return panel


def pack_panel(rows, output):
    raw = b''.join(json.dumps(row, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode() + b'\n'
                   for row in rows)
    stream = BytesIO()
    with gzip.GzipFile(filename='', fileobj=stream, mode='wb', mtime=0) as archive:
        archive.write(raw)
    packed = stream.getvalue()
    if output is not None:
        output.write_bytes(packed)
    return {'rows': len(rows), 'jsonl_sha256': digest(raw), 'gzip_sha256': digest(packed),
            'bytes': len(packed),
            'by_status': Counter(row['status'] for row in rows),
            'valid_zero_npxg_by_side': {side: sum(row[side] is not None and row[side]['npxg'] == 0 for row in rows)
                                        for side in ('home', 'away')}}


def verify_independent_sources(receipt_path, conflicts):
    receipt = json.loads(receipt_path.read_bytes())
    archive = receipt_path.with_name(receipt['raw_archive'])
    require(digest(archive.read_bytes()) == receipt['raw_archive_sha256'], archive)
    raw = read_members(archive, lambda _: True)
    for key in ('football_data_conflict_event_checks', 'understat_2019_retrieval_checks',
                'interruption_and_resumption_sources'):
        for item in receipt[key]:
            wire = raw[item['raw_member']]
            require(len(wire) == item['bytes'] and digest(wire) == item['sha256'], item['url'])
    confirmed = {item['understat_match_id']: item for item in receipt['football_data_conflict_event_checks']}
    require(len(confirmed) == len(conflicts), 'Independent event count')
    for conflict in conflicts:
        source = confirmed[conflict['understat_raw_match']['id']]
        require(source['football_data_match_id'] == conflict['match_id'], 'Cross-check fixture identity')
        events = json.loads(raw[source['raw_member']])['events']
        event, = [event for event in events if event['id'] == source['espn_event_id']]
        match, = event['competitions']
        sides = {entry['homeAway']: entry for entry in match['competitors']}
        names = [sides[side]['team']['displayName'] for side in ('home', 'away')]
        expected_names = ['AS Roma' if name == 'Roma' else name for name in conflict['after_archived_aliases']]
        score = [int(sides[side]['score']) for side in ('home', 'away')]
        require(names == expected_names and score == conflict['score'] and match['status']['type']['completed'],
                f"ESPN match identity {event['id']}")
        require(datetime.fromisoformat(event['date'].replace('Z', '+00:00')) ==
                datetime.fromisoformat(conflict['football_data_kickoff_utc']), f"ESPN fixture clock {event['id']}")
    probes = receipt['understat_2019_retrieval_checks']
    for row in probes:
        require(row['visible_notice'].encode() in raw[row['raw_member']], row['url'])
    for row in receipt['interruption_and_resumption_sources']:
        require(row['page_witness'].encode().lower() in raw[row['raw_member']].lower(), row['url'])
    return {'archive_sha256': receipt['raw_archive_sha256'], 'fixtures_confirmed_by_espn': len(confirmed),
            'understat_2019_league_json_requests_with_maintenance_page':
                sum(row['season_start_year'] == 2019 and row['route'] == 'getLeagueData' for row in probes)}


def audit(root, panel_output=None):
    study = root / STUDY
    archive_path = study / 'source-assets.tar.gz'
    require(digest(archive_path.read_bytes()) == SOURCE_SHA, archive_path)
    exact = {'ASSET-MANIFEST.json', 'scripts/join_xg.py', 'normalized/closing-proxy.jsonl.gz',
             'normalized/closing-proxy-with-xg.jsonl.gz'}
    members = read_members(archive_path, lambda name: name in exact or name.startswith(('raw/understat/', 'raw/close/')))
    manifest = json.loads(members['ASSET-MANIFEST.json'])
    join_code = members['scripts/join_xg.py']
    require(digest(join_code) == manifest['files']['scripts/join_xg.py'], 'scripts/join_xg.py')
    constants = {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(join_code).body
                 if isinstance(node, ast.Assign) and node.targets[0].id in ('LEAGUES', 'ALIASES')}
    sources = read_football_data(members, manifest)
    pairs, profiles, fields = read_understat(members, manifest, constants['LEAGUES'])
    base = normalized(members, manifest, 'closing-proxy.jsonl')
    joined = normalized(members, manifest, 'closing-proxy-with-xg.jsonl')
    counts, seasons = defaultdict(Counter), defaultdict(Counter)
    fit, seen, first_missing, conflicts, matches, team_panel = [], set(), [], [], [], []
    timings = Counter({'football_data_uk_to_utc_date_changes': 0, 'football_data_uk_to_beijing_date_changes': 0,
                       'understat_clock_equals_football_data_utc_among_accepted': 0})
    aliased_accepted = npxg_differs = 0
    for row, recorded in zip(lines(base), lines(joined), strict=True):
        parsed = dict(recorded)
        has_xg = parsed.pop('xg_understat')
        require(row == parsed and row['match_id'] not in seen, row['match_id'])
        seen.add(row['match_id'])
        utc = certify_csv(row, sources)
        source, reason, clubs = certify_join(row, pairs, profiles, constants['ALIASES'])
        expected = archived_xg(source[0]) if reason == 'accepted' else None
        require(has_xg == expected, row['match_id'])
        if row['partition'] != FIT_PARTITION:
            continue
        fit.append(row)
        profile = profiles.get((row['cohort'], row['season']), {})
        team_panel.append(team_panel_row(row, reason, source, profile.get('understat_raw_member')))
        for count in (counts[row['cohort'], row['season']], seasons[row['season']]):
            count.update(['fixtures', reason])
        timings['football_data_uk_to_utc_date_changes'] += utc.date() != date.fromisoformat(row['game_date'])
        timings['football_data_uk_to_beijing_date_changes'] += utc.astimezone(BEIJING).date() != date.fromisoformat(row['game_date'])
        if reason != 'accepted' and len(first_missing) < 5:
            first_missing.append({**fixture(row), 'reason': reason})
        if reason == 'date_disagreement':
            us, original, _ = source
            us_clock = datetime.fromisoformat(us['date']).replace(tzinfo=timezone.utc)
            conflicts.append({**fixture(row), 'football_data_kickoff_utc': utc.isoformat(),
                              'understat_raw_match': original, 'understat_raw_sha256': us['source_payload_sha256'],
                              'understat_date_minus_football_data_date_days': (us_clock.date() - utc.date()).days,
                              'clock_difference_hours_if_understat_clock_is_utc': (us_clock - utc).total_seconds()/3600,
                              'after_archived_aliases': clubs,
                              'same_score': [us['home_goals'], us['away_goals']] == [row['home_goals'], row['away_goals']]})
        if reason == 'accepted':
            us, original, npxg = source
            clock = datetime.fromisoformat(us['date']).replace(tzinfo=timezone.utc)
            timings['understat_clock_equals_football_data_utc_among_accepted'] += clock == utc
            xg = (has_xg['home'], has_xg['away'])
            diff = any(abs(a - b) > 1e-5 for a, b in zip(xg, npxg, strict=True))
            npxg_differs += diff
            aliased_accepted += clubs != [row['home'], row['away']]
            matches.append((row, has_xg, original, npxg, diff))

    fit_n, matched_n = len(fit), len(matches)
    require((fit_n, matched_n) == (8955, 7222), 'Fit denominator or xG coverage changed')
    id_used = {joined_xg['provider_match_id'] for _, joined_xg, *_ in matches}
    require(len(id_used) == matched_n, 'Understat match reused by different fixtures')
    fd_pairs = {(row['cohort'], row['season'], row['home'], row['away']) for row in fit}
    require(len(fd_pairs) == fit_n, 'Football-Data league-season-ordered-club key repeats')
    require(all(not sources[row['source_file']][0] for row in fit), 'Football-Data fit CSV row missing from fit')

    def example(match):
        row, xg, original, npxg, _ = match
        return {**fixture(row), 'understat_raw_match': original, 'xg_understat': xg,
                'raw_team_history_npxg_home_away': npxg, **profiles[row['cohort'], row['season']]}

    breakdown = []
    for (cohort, season), counts_for_group in sorted(counts.items(), key=lambda item: item[0][::-1]):
        filename = next(row['source_file'] for row in fit if (row['cohort'], row['season']) == (cohort, season))
        _, names, info = sources[filename]
        breakdown.append({'cohort': cohort, 'season': season, 'counts': counts_for_group,
                          'football_data_csv_member': f'raw/close/{filename}', 'football_data_sha256': info['sha256'],
                          'football_data_xg_columns_present': sorted(set(names) & {'HxG', 'AxG', 'npxG', 'npxGA'}),
                          **profiles.get((cohort, season), {})})
    artifacts = read_members(study / 'candidate-and-forward.tar.gz', lambda p: p in (
        'training-xg/artifact.json', 'training-xg/evaluation.json', 'training/evaluation.json'))
    model = json.loads(artifacts['training-xg/artifact.json'])
    eval_xg = json.loads(artifacts['training-xg/evaluation.json'])
    eval_native = json.loads(artifacts['training/evaluation.json'])
    require(model['source_data_sha256'] == digest(joined), 'Historical training input checksum')
    require(eval_xg['population']['fit'] == fit_n and eval_xg['training_xg_pair_count'] == matched_n, 'Historical report')
    xg_ranges = {}
    for side, column in (('home', 0), ('away', 1)):
        for metric, key in (('xg', lambda match: match[1][side]), ('npxg', lambda match: match[3][column])):
            xg_ranges[f'{side}_{metric}'] = {
                edge: {'value': key(witness), **example(witness)} for edge, witness in (
                    ('min', min(matches, key=key)), ('max', max(matches, key=key)))}
    return {
        'archive': str(STUDY / archive_path.name), 'archive_sha256': SOURCE_SHA,
        'join_script_sha256': digest(join_code), 'base_jsonl_sha256': digest(base), 'joined_jsonl_sha256': digest(joined),
        'all_partition_rows_reconciled': len(seen), 'fit_fixtures': fit_n, 'fit_understat_pairs': matched_n,
        'fit_football_data_native_xg_pairs': sum(row['xg'] is not None for row in fit), 'fit_missing': fit_n - matched_n,
        'fit_date_range': span([row['game_date'] for row in fit]),
        'fit_understat_match_datetime_range': span([match[2]['datetime'] for match in matches]),
        'fit_understat_fetched_at_beijing_range': span([match[1]['source_fetched_at'] for match in matches]),
        'by_season': dict(sorted(seasons.items())), 'by_league_season': breakdown,
        'football_data_checked_columns': ['Div', 'Date', 'Time', 'HomeTeam', 'AwayTeam', 'FTHG', 'FTAG', 'FTR'],
        'understat_match_count_all_archived_seasons': len(pairs), 'understat_archived_partitions': len(profiles),
        'understat_fields': fields, 'accepted_with_a_club_alias': aliased_accepted,
        'accepted_with_npxg_different_from_xg_above_1e_5': npxg_differs,
        'team_xg_npxg_research_panel': pack_panel(team_panel, panel_output),
        'penalty_inclusive_xg_witness': example(next(match for match in matches if match[4])),
        'value_extrema_witnesses': xg_ranges, 'time_checks': timings,
        'first_five_missing_in_original_row_order': first_missing, 'date_conflicts': conflicts,
        'training': {'archive_member': 'training-xg/artifact.json', 'version': model['version'],
                     'artifact_sha256': model['artifact_sha256'], 'features': model['features'],
                     'selected_recipe': model['selected_recipe'], 'fit_xg_pairs_without_join': eval_native['training_xg_pair_count']},
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--emit-team-npxg', type=Path, help='Write the optional historical team xG and npxG panel')
    arguments = parser.parse_args()
    result = audit(arguments.data_root, arguments.emit_team_npxg)
    independent = Path(__file__).with_name('independent-source-checks.json')
    if independent.is_file():
        result['independent_sources'] = verify_independent_sources(independent, result['date_conflicts'])
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
