#!/usr/bin/env python3
"""Reproduce the registered POS forecasts and audit their prior-fixture coverage."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import file_digest, sha256
import json
from math import isfinite
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True

WORKSPACE = Path('/workspace')
STUDY_DIR = Path(__file__).resolve().parents[2] / '20261129-five-league-possession-npxg'
SHANGHAI = ZoneInfo('Asia/Shanghai')
UTC = ZoneInfo('UTC')
SIDES = ('home', 'away')
SHOT_FIELDS = tuple(f'{side}_{field}' for side in SIDES
                    for field in ('sum_npxg', 'pos_npxg', 'penalty_xg'))
REASONS = ('NO_PRIOR_FIXTURES', 'FEWER_THAN_SIX_PRIOR_FIXTURES', 'MISSING_NATIVE_SHOT_RECORD',
           'NON_NATIVE_SHOT_RECORD', 'INCOMPLETE_NATIVE_SHOT_RECORD',
           'INVALID_NATIVE_SHOT_VALUES', 'MIXED_NATIVE_SHOT_SOURCES', 'GOAL_ONLY_SELECTION', 'eligible')
CLOCK_FIELDS = ('game_date', 'kickoff_at', 'cutoff_at', 'quoted_at', 'observed_at', 'source_observed_at', 'available_at',
                'first_known_at', 'source_first_known_at')
POPULATIONS = {'supplementary': '2015/16 date-isolated positive control',
               'selection': '2024/25 selection-year replay, separate from holdouts',
               '2025-26': '2025/26 holdout, historical quote proxy',
               '2026-27': '2026/27 through 11/08 holdout, historical quote proxy',
               'certified_archive': 'Bookmaker-clock certified archive, POS history date-isolated'}


def load(path):
    return json.loads(path.read_bytes())


def checksum(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def clock(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError(f'Missing timezone in {value!r}')
    return result


def clock_summary(rows, fields=CLOCK_FIELDS):
    result = {}
    for field in fields:
        counts, values = Counter(), []
        for row in rows:
            value = row.get(field)
            if value is None:
                counts['null' if field in row else 'absent'] += 1
                continue
            try:
                value = value if field == 'game_date' else clock(value).astimezone(SHANGHAI)
                values.append(value)
            except (TypeError, ValueError):
                counts['invalid'] += 1
        result[field] = {'present': len(values), **{k: counts[k] for k in ('absent', 'null', 'invalid')},
                         'min': min(values) if values else None, 'max': max(values) if values else None}
        if values and field != 'game_date':
            for bound in ('min', 'max'):
                result[field][bound] = result[field][bound].isoformat()
    return result


def counts(values, keys):
    observed = Counter(values)
    return {key: observed[key] for key in keys}


def value_kind(value):
    if value is None:
        return 'null'
    if type(value) not in (int, float):
        return 'wrong_type'
    if not isfinite(value):
        return 'nonfinite'
    if value < 0:
        return 'negative'
    return 'zero' if value == 0 else 'positive'


def feature_values(rows):
    return {field: counts((value_kind(row.get(field)) if field in row else 'absent' for row in rows),
                          ('positive', 'zero', 'null', 'absent', 'nonfinite', 'negative', 'wrong_type'))
            for field in SHOT_FIELDS}


def verify_release(args, exp, work):
    registry = load(args.study / 'proof/verification/reproduction.json')
    source_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=args.source, text=True).strip()
    require(source_commit == registry['source_commit'], 'unexpected registered POS source revision')
    cached_native = args.research / 'statsbomb'
    events_dir = args.raw_replay_dir or cached_native
    if args.rebuild_native:
        events_dir = work / 'raw'
        subprocess.run([sys.executable, '-B', 'scripts/kpi_possession_statsbomb.py',
                        '--out-dir', str(events_dir), '--cache-dir', str(cached_native / 'snapshot'), '--offline'],
                       cwd=args.source, check=True)
    native_proof = load(cached_native / 'coverage.json')
    native_digests = {filename: checksum(events_dir / filename) for filename in native_proof['outputs']}
    require(all(value == native_proof['outputs'][filename]['sha256'] for filename, value in native_digests.items()),
            'native input SHA-256 differs')
    events = events_dir / 'matches.jsonl'
    canonical = args.research / 'prospective/canonical-history-2627.jsonl'
    protocol, artifact = (args.study / name for name in ('protocol.json', 'artifact.json'))
    lock = load(args.study / 'selection-lock.json')
    original = load(args.study / 'forecasts/manifest.json')
    require(checksum(artifact) == lock['artifact_file_sha256'] == original['artifact_file_sha256'],
            'artifact digest differs')
    require(checksum(protocol) == lock['protocol_sha256'] == original['protocol_sha256'],
            'protocol digest differs')
    require(checksum(canonical) == original['certified_history_sha256'], 'canonical history digest differs')
    require(native_digests['matches.jsonl'] == original['native_input_sha256'], 'frozen input does not match events')
    output = work / 'replay'
    subprocess.run([sys.executable, '-B', 'scripts/kpi_possession_experiment.py', 'predict',
                    '--panels', str(args.study / 'inputs/market-panels'), '--protocol', str(protocol),
                    '--artifact', str(artifact), '--events', str(events), '--certified-history', str(canonical),
                    '--out', str(output)], cwd=args.source, check=True)
    forecast_digests = {}
    for path in sorted((args.study / 'forecasts').iterdir()):
        name = str(path.relative_to(args.study))
        digest = checksum(path)
        require(digest == registry['independent_rebuild_identical_bytes'][name], f'registered bytes differ {name}')
        require(path.read_bytes() == (output / path.name).read_bytes(), f'official replay bytes differ {name}')
        forecast_digests[path.name] = digest
    report = {'source_commit': source_commit, 'protocol_sha256': checksum(protocol),
              'artifact_file_sha256': checksum(artifact), 'canonical_history_sha256': checksum(canonical),
              'sealed_forecasts_commit': registry['sealed_unlabelled_predictions_commit'],
              'replayed_identical_files_sha256': forecast_digests,
              'native_output_sha256': native_digests, 'native_extract_rebuilt_and_compared': events_dir != cached_native}
    return output, events_dir, canonical, exp.load_artifact(artifact, protocol), report


def inspect_snapshot(snapshot, statsbomb, events):
    raw, catalog_proof = snapshot.read('data/competitions.json')
    fixtures, latest, catalog_seasons = {}, defaultdict(set), Counter()
    for item in json.loads(raw):
        competition = item['competition_id']
        if competition not in statsbomb.LEAGUES or item['competition_gender'] != 'male':
            continue
        league = statsbomb.LEAGUES[competition][0]
        start = int(item['season_name'].split('/')[0])
        catalog_seasons[league, start] += 1
        raw, proof = snapshot.read(f"data/matches/{competition}/{item['season_id']}.json")
        for fixture in statsbomb.league_season(item, json.loads(raw), proof):
            fixtures[fixture.record['source_match_id']] = fixture
            latest[league].add(fixture.record['game_date'])
    require(set(fixtures) == {row['source_match_id'] for row in events}, 'pinned catalog and derived IDs disagree')
    file_paths = (f"data/events/{r['source_match_id']}.json" for r in events)
    blobs = {path: snapshot.blobs[path][1] for path in file_paths}
    require(all((snapshot.cache / path).is_file() and (snapshot.cache / path).stat().st_size == size
                for path, size in blobs.items()), 'local pinned event cache incomplete')
    return fixtures, {
        'provider': statsbomb.SOURCE, 'commit': statsbomb.COMMIT,
        'tree_fingerprint_sha256': statsbomb.TREE_FINGERPRINT, 'catalog': catalog_proof,
        'event_blobs_local': len(blobs), 'event_blob_bytes': sum(blobs.values()),
        'historical_first_known_time_verified': False,
        'catalog_competition_season_entries': {league: {year: catalog_seasons[league, year]
                                                       for year in (2015, 2024, 2025, 2026)}
                                               for league in sorted(latest)},
        'last_regular_fixture_date_by_league': {league: max(days) for league, days in sorted(latest.items())},
        'archive_match_clocks': clock_summary(events, ('game_date', 'available_at', 'source_first_known_at')),
    }


def upstream_profile(event_rows, primitives, diagnostics):
    records = {row['source_match_id']: row for row in event_rows}
    shots = [shot for shot in primitives if shot['source_match_id'] in records]
    usable = [row for row in event_rows if row['paired_usable']]
    issues = Counter(issue['reason'] for row in diagnostics if row['source_match_id'] in records
                     for issue in row['issues'])
    return {'catalog_matches': len(event_rows), 'raw_streams_read': sum(r['event_count'] is not None for r in event_rows),
            'two_sided_feature_records': len(usable),
            'extraction_issues_before_aggregation': dict(issues),
            'incomplete_record_side_reasons': dict(Counter(
                reason for row in event_rows for side in SIDES for reason in row[f'{side}_unavailable_reasons'])),
            'extracted_shot_primitives': len(shots), 'penalty_primitives': sum(s['is_penalty'] for s in shots),
            'shot_xg': counts((value_kind(s['shot_xg']) for s in shots),
                              ('positive', 'zero', 'null', 'nonfinite', 'negative', 'wrong_type')),
            'with_period_native_id_and_owner': sum(
                s['period'] in (1, 2) and type(s['possession_id']) is int and s['possession_id'] > 0
                and type(s['possession_team_id']) is int for s in shots),
            'nonpenalty_shooter_owner_conflicts': sum(
                not s['is_penalty'] and s['team_id'] != s['possession_team_id'] for s in shots),
            'game_date_min_max': [min((r['game_date'] for r in event_rows), default=None),
                                  max((r['game_date'] for r in event_rows), default=None)]}


def audit_group(targets, forecasts, history, original_rows, bindings, identity, exp, team_model):
    chain_counts, calendar = Counter(), Counter()
    windows, prior, cutoff_comparisons = [], [], Counter()
    match_cases, traced = [], {}
    for row in targets:
        forecast = forecasts[row['match_id']]
        own_events = bindings.get(row['match_id'])
        chain_counts['target_own_native_record'] += own_events is not None
        chain_counts['target_own_valid_record'] += own_events is not None and own_events['paired_usable']
        chain_counts['active_target_without_own_native_record'] += (
            forecast['active_sides'] > 0 and own_events is None)
        chain_counts['fallback_target_with_own_valid_record'] += (
            not forecast['active_sides'] and own_events is not None and own_events['paired_usable'])
        if row['cohort'] not in exp.COHORTS:
            require(not forecast['history'], 'out-of-scope POS history')
            continue
        r = exp.normal(row)
        selected = {}
        for side in SIDES:
            same_team = history.teams.get((r['cohort'], r['season'], r[side]), [])
            before = [p for p in same_team if p['game_date'] < r['game_date']]
            window = team_model._window(same_team, r[side], r['cohort'], r['season'], r['game_date'])
            actual = forecast['history'][side]
            require([p['match_id'] for p in window] == actual['match_ids']
                    == [p['match_id'] for p in reversed(history.before(r, side))], 'prior window differs')
            _, _, reason = team_model._native_samples(window, False)
            require(reason == actual['fallback_reason'], 'fallback reason differs')
            for name, values in (('season_pool', same_team), ('date_eligible', before), ('selected', window)):
                chain_counts[f'{name}_refs'] += len(values)
                chain_counts[f'{name}_refs_native'] += sum('shots' in p for p in values)
                chain_counts[f'{name}_refs_paired_valid'] += sum(
                    p.get('shots', {}).get('paired_usable') is True for p in values)
            calendar['same_day_candidates_excluded'] += sum(
                p['game_date'] == r['game_date'] for p in same_team)
            calendar['later_day_candidates_excluded'] += sum(
                p['game_date'] > r['game_date'] for p in same_team)
            calendar['selected_at_or_after_target_date'] += sum(p['game_date'] >= r['game_date'] for p in window)
            calendar['selected_cohort_season_or_team_conflicts'] += sum(
                (p['cohort'], p['season']) != (r['cohort'], r['season']) or r[side] not in (p['home'], p['away'])
                for p in window)
            if row.get('kickoff_at'):
                local_target = clock(row['kickoff_at']).astimezone(SHANGHAI).date()
                local_window = []
                for p in same_team:
                    kickoff = clock(original_rows[p['match_id']]['kickoff_at'])
                    if kickoff.astimezone(SHANGHAI).date() < local_target:
                        local_window.append(p['match_id'])
                calendar['shanghai_date_counterfactual_sides_checked'] += 1
                calendar['shanghai_date_counterfactual_window_membership_changed'] += (
                    set(local_window[-team_model.WINDOW:]) != set(actual['match_ids']))
            for p in window:
                ref = original_rows[p['match_id']]
                prior.append(ref)
                if p['match_id'] in bindings:
                    require(identity._identity(ref) == identity._identity(bindings[p['match_id']]),
                            'native identity key differs')
                if ref.get('kickoff_at'):
                    kickoff = clock(ref['kickoff_at'])
                    calendar['selected_kickoff_utc_day_mismatch'] += (
                        kickoff.astimezone(UTC).date().isoformat() != ref['game_date'])
                    calendar['selected_kickoff_shanghai_day_differs'] += (
                        kickoff.astimezone(SHANGHAI).date().isoformat() != ref['game_date'])
                cutoff = row.get('cutoff_at')
                if cutoff:
                    observed = ref.get('observed_at')
                    cutoff_comparisons['selected_prior_kickoffs_before_target_cutoff'] += (
                        bool(ref.get('kickoff_at')) and clock(ref['kickoff_at']) < clock(cutoff))
                    cutoff_comparisons['selected_prior_result_observed_by_target_cutoff'] += (
                        bool(observed) and clock(observed) <= clock(cutoff))
                    cutoff_comparisons['selected_prior_result_observed_later'] += (
                        bool(observed) and clock(observed) > clock(cutoff))
                    event = bindings.get(p['match_id'], {})
                    first_known = event.get('source_first_known_at')
                    cutoff_comparisons['matched_feature_first_known_by_target_cutoff'] += (
                        bool(first_known) and clock(first_known) <= clock(cutoff))
            for p in window:
                _, _, reason = team_model._native_samples([p] * team_model.WINDOW, False)
                chain_counts[f'selected_ref_{reason or "eligible"}'] += 1
            windows.append(actual)
            selected[side] = window
        traced[row['match_id']] = selected
        match_cases.append(forecast)
    linked_ids = {r['match_id'] for r in prior if r['match_id'] in bindings}
    linked_events = [bindings[match_id] for match_id in sorted(linked_ids)]
    forecast_rows = [forecasts[r['match_id']] for r in targets]
    return {
        'target_matches': len(targets), 'in_scope_target_matches': len(match_cases),
        'cohorts': dict(sorted(Counter(r['cohort'] for r in targets).items())),
        'match_and_prior_identity': {'prior_refs_possible_for_in_scope_targets': len(windows) * team_model.WINDOW,
                                     'target_own_archive_match': chain_counts['target_own_native_record'],
                                     'target_own_paired_valid': chain_counts['target_own_valid_record'],
                                     'active_target_without_own_archive_match':
                                         chain_counts['active_target_without_own_native_record'],
                                     'fallback_target_with_own_valid_record':
                                         chain_counts['fallback_target_with_own_valid_record'],
                                     'distinct_selected_prior_fixtures': len({r['match_id'] for r in prior}),
                                     'distinct_selected_prior_fixtures_bound_to_events': len(linked_ids)},
        'node_3_time': {
            **{key: chain_counts[key] for key in
               (f'{stage}_refs{kind}' for stage in ('season_pool', 'date_eligible', 'selected')
                for kind in ('', '_native', '_paired_valid'))},
            'team_side_date_checks': dict(sorted(calendar.items())),
            'target_clocks': clock_summary(targets),
            'selected_prior_schedule_clocks': clock_summary(prior),
            'selected_prior_event_record_clocks': clock_summary(
                linked_events, ('game_date', 'available_at', 'source_first_known_at')),
            'historical_cutoff_clock_checks': dict(sorted(cutoff_comparisons.items())),
        },
        'node_4_values_and_n': {
            'numeric_field_states_by_distinct_bound_prior': feature_values(linked_events),
            'selected_prior_ref_status': {reason: chain_counts[f'selected_ref_{reason}'] for reason in REASONS},
            'prior_count_on_in_scope_team_sides': counts((h['window_n'] for h in windows), range(team_model.WINDOW + 1)),
            'targets_with_two_six_fixture_sides': sum(all(h['window_n'] == team_model.WINDOW
                                                         for h in r['history'].values()) for r in match_cases),
            'active_sides_per_target': counts((r['active_sides'] for r in forecast_rows), (0, 1, 2)),
        },
        'node_5_fallback': {
            'team_side_first_reason': counts((h['fallback_reason'] or 'eligible' for h in windows), REASONS),
            'team_side_input_source': counts((h['source'] for h in windows),
                                             ('goals', 'league_mean', 'statsbomb_open_data')),
            'match_route': counts((r['route'] for r in forecast_rows), ('sharp', 'B0', 'goals', 'native', 'unavailable')),
            'B0_fallback_matches': [
                {'target': fixture_identity(row, identity), 'sharp_status': (r['sharp'] or {}).get('status'),
                 'sharp_reason': (r['sharp'] or {}).get('reason'),
                 'sharp_constraint_error': (r['sharp'] or {}).get('constraint_error')}
                for row, r in zip(targets, forecast_rows) if r['route'] == 'B0'],
            'unequal_arm_payloads': sum(r['sum'] != r['pos'] for r in forecast_rows),
            'different_primary_score_predictions': sum(
                r['sum']['primary'] != r['pos']['primary'] for r in forecast_rows if r['sum'] and r['pos']),
            'nonzero_lambda_delta_matches': sum(any(r['lambda_delta'].values()) for r in forecast_rows),
        },
    }, traced


def fixture_identity(row, identity):
    league, season, day, home, away = identity._identity(row)
    return {'match_id': row['match_id'], 'cohort': league, 'season_start': season, 'game_date': day,
            'home': row.get('home_name', row['home']), 'away': row.get('away_name', row['away']),
            'home_key': home, 'away_key': away}


def raw_schedule_receipt(row, prospective):
    evidence = row['source']
    file = prospective / evidence['file']
    require(checksum(file) == evidence['sha256'], 'ESPN schedule receipt digest differs')
    raw = load(file)
    event, = (event for event in raw['events'] if f"espn:{event['id']}" == row['match_id'])
    competition, = event['competitions']
    clubs = {team['homeAway']: f"espn:{team['team']['id']}" for team in competition['competitors']}
    kickoff = clock(event['date'])
    require(raw['leagues'][0]['slug'] == row['cohort'] and event['season']['slug'].startswith(row['season'] + '-')
            and clubs == {side: row[side] for side in SIDES} and kickoff == clock(row['kickoff_at'])
            and kickoff.astimezone(UTC).date().isoformat() == row['game_date']
            and competition['status']['type']['name'] == row['provider_status'],
            'raw ESPN schedule does not match the historical fixture')
    return {'source': 'ESPN raw schedule', 'home_id': clubs['home'], 'away_id': clubs['away'],
            'kickoff_beijing': kickoff.astimezone(SHANGHAI).isoformat(),
            'observed_beijing': clock(evidence['captured_at']).astimezone(SHANGHAI).isoformat(),
            'status': row['provider_status'], 'source_sha256': evidence['sha256'], 'url': evidence['url']}


def understat_witnesses(study, modern_audit, identity):
    path = study.parent / '20261123-kpi-optimization/source-assets.tar.gz'
    require(checksum(path) == modern_audit['source_assets_sha256'], 'Understat source archive digest differs')
    results = defaultdict(list)
    with tarfile.open(path, 'r:gz') as archive:
        for record in modern_audit['understat']['observations']:
            if record['season_start'] != '2026':
                continue
            member = record['member']
            raw = archive.extractfile(member).read()
            require(sha256(raw).hexdigest() == record['sha256'], 'Understat league payload digest differs')
            payload = json.loads(raw)
            require(set(payload) == {'dates', 'players', 'teams'}, 'unexpected Understat league schema')
            normalized = {r['provider_match_id']: r for r in map(json.loads, archive.extractfile(
                member.replace('league-data.json', 'rows.jsonl')))}
            for item in payload['dates']:
                if not item['isResult']:
                    continue
                r = normalized[str(item['id'])]
                require(r['source_payload_sha256'] == record['sha256'], 'normalized Understat source digest differs')
                key = identity._identity({'cohort': record['league'], 'season': r['season'],
                                          'game_date': item['datetime'][:10],
                                          'home': item['h']['title'], 'away': item['a']['title']})
                results[key].append({
                    'provider_match_id': str(item['id']),
                    'archive_member': member,
                    'observed_beijing': r['source_fetched_at_beijing'],
                    'first_known_at': r['first_known_at'],
                    'source_sha256': record['sha256'],
                    'fixture_fields': sorted(item),
                    'source_url': record['source_url'],
                })
    return results


def unmatched_examples(targets, traced, schedule, bindings, identity, exp, prospective, understat, snapshot_report):
    examples = []
    for league in sorted(exp.COHORTS):
        candidates = sorted((r for r in targets if r['cohort'] == league),
                            key=lambda r: (r['game_date'], r['match_id']))
        case = None
        for target in candidates:
            side_rows = traced[target['match_id']]
            for selected in side_rows['home']:
                prior = schedule[selected['match_id']]
                sources = understat.get(identity._identity(prior), ())
                if len(sources) == 1 and clock(prior['kickoff_at']) < clock(sources[0]['observed_beijing']) <= clock(
                        target['cutoff_at']):
                    case = target, side_rows, prior, sources[0]
                    break
            if case is not None:
                break
        require(case is not None, f'no pre-cutoff Understat summary example for {league}')
        target, side_rows, prior, available_summary = case
        require(prior['match_id'] not in bindings and all(len(side_rows[s]) == 6 for s in SIDES),
                'unexpected unmatched witness')
        catalog_entries = snapshot_report['catalog_competition_season_entries'][league][2026]
        examples.append({
            'target': fixture_identity(target, identity),
            'target_cutoff_beijing': clock(target['cutoff_at']).astimezone(SHANGHAI).isoformat(),
            'target_own_native_record': target['match_id'] in bindings,
            'prior_window_match_ids': {side: [row['match_id'] for row in side_rows[side]] for side in SIDES},
            'prior_window_native_matches': {side: sum(row['match_id'] in bindings for row in side_rows[side])
                                            for side in SIDES},
            'one_prior_fixture': fixture_identity(prior, identity),
            'one_prior_schedule_receipt': raw_schedule_receipt(prior, prospective),
            'same_league_and_season_pinned_statsbomb_catalog_entries': catalog_entries,
            'verified_precutoff_understat_aggregate': available_summary,
            'eligible_native_game_snapshot_at_cutoff_verified': any(
                clock(event['source_first_known_at']) <= clock(target['cutoff_at'])
                for event in (bindings.get(prior['match_id']),)
                if event and event.get('source_first_known_at')),
        })
    return examples


def positive_control(targets, forecasts, traced, bindings, snapshot, fixtures, statsbomb, team_model, identity):
    target, = (r for r in targets if r['game_date'] == '2016-04-03'
               and identity.club_key('eng.1', r['home']) == 'leicester'
               and identity.club_key('eng.1', r['away']) == 'southampton')
    forecast = forecasts[target['match_id']]
    require(forecast['route'] == 'native' and any(forecast['lambda_delta'].values()), 'positive control missing')
    windows = traced[target['match_id']]
    active_sides = [side for side in SIDES if forecast['history'][side]['uses_shots']]
    raw_shot_groups = defaultdict(list)
    for side in active_sides:
        for p in windows[side]:
            source = bindings[p['match_id']]
            rebuilt, shots, _ = statsbomb.build_match(snapshot, fixtures[source['source_match_id']])
            require(rebuilt == source, 'positive-control raw event blob did not reproduce its stats')
            by_possession = Counter((s['period'], s['team_id'], s['possession_id'])
                                    for s in shots if not s['is_penalty'])
            group_key, group_size = max(by_possession.items(), key=lambda item: item[1])
            raw_shot_groups[side].append({
                'match': fixture_identity(p, identity), 'statsbomb_match_id': source['source_match_id'],
                'statsbomb_url': source['source_url'], 'statsbomb_sha256': source['source_sha256'],
                'event_rows': source['event_count'], 'shot_primitives': len(shots),
                'multi_shot_possession_groups': sum(n > 1 for n in by_possession.values()),
                'example_native_group': dict(zip(('period', 'team_id', 'possession_id'), group_key))
                | {'shots': group_size},
                'derived_fields': {field: source[field] for field in SHOT_FIELDS},
            })
    side = active_sides[0]
    base_samples = team_model._native_samples(windows[side], False)
    audit_clock = '2099-01-01T00:00:00+00:00'
    shifted = [dict(row, available_at=audit_clock, shots=dict(row['shots'], available_at=audit_clock,
                                                             source_first_known_at=audit_clock))
               for row in windows[side]]
    target_club = identity.club_key(target['cohort'], target[side])
    time_gate = team_model._window(shifted, target_club, target['cohort'],
                                   windows[side][0]['season'], target['game_date'])
    require(len(time_gate) == team_model.WINDOW and base_samples == team_model._native_samples(time_gate, False),
            'an availability field affects the official gate')
    covered_without_own_data, = (row for row in targets if row['match_id'] not in bindings
                                 and forecasts[row['match_id']]['active_sides'])
    zero_id, zero_record = next((match_id, r) for match_id, r in bindings.items()
                                if r['paired_usable'] and r['away_sum_npxg'] == r['away_pos_npxg'] == 0)
    rebuilt, _, _ = statsbomb.build_match(snapshot, fixtures[zero_record['source_match_id']])
    require(rebuilt == zero_record and rebuilt['away_shot_count'] == 0, 'observed zero was not reproducible')
    value_checks = {}
    for name, value in (('real_zero', 0.), ('injected_null', None), ('injected_nan', float('nan')),
                        ('injected_infinity', float('inf'))):
        shot = dict(zero_record, away_pos_npxg=value)
        _, _, reason = team_model._native_samples([{'shots': shot}] * team_model.WINDOW, False)
        value_checks[name] = reason or 'eligible'
    return {
        'target': fixture_identity(target, identity), 'route': forecast['route'],
        'target_own_native_record': target['match_id'] in bindings,
        'active_sides': active_sides, 'home_and_away_prior_window_match_ids':
            {s: [row['match_id'] for row in windows[s]] for s in SIDES},
        'home_and_away_history': {s: {key: forecast['history'][s][key] for key in ('source', 'fallback_reason')}
                                  for s in SIDES},
        'arm_forecasts': {arm: {key: forecast[arm][key] for key in ('mu_home', 'mu_away', 'primary')}
                          for arm in ('sum', 'pos')},
        'lambda_delta': forecast['lambda_delta'],
        'active_target_without_own_record': {
            'target': fixture_identity(covered_without_own_data, identity),
            'active_sides': forecasts[covered_without_own_data['match_id']]['active_sides'],
        },
        'raw_readback_of_six_fixtures_per_active_side': raw_shot_groups,
        'observed_zero_and_value_guard': {
            'fixture': fixture_identity(next(r for r in targets if r['match_id'] == zero_id), identity),
            'statsbomb_match_id': zero_record['source_match_id'], 'raw_sha256': zero_record['source_sha256'],
            'away_nonpenalty_shots': zero_record['away_shot_count'],
            'away_sum_npxg': zero_record['away_sum_npxg'], 'away_pos_npxg': zero_record['away_pos_npxg'],
            'paired_usable': zero_record['paired_usable'], 'single_fixture_value_guard_probe': value_checks,
        },
        'availability_field_diagnostic': {
            'only_this_probe_copies_the_real_input_with_future_clock_values': True,
            'future_value_beijing': clock(audit_clock).astimezone(SHANGHAI).isoformat(),
            'still_admitted_by_registered_window_and_shot_filters': len(time_gate),
            'native_samples_unchanged': True,
        },
    }


def check_forward(study, model, canonical_path, issue, exp, analysis_freeze):
    directory = study / 'forward-issuance'
    proof = load(directory / 'verification.json')
    records = {}
    for filename, digest in proof['record_bytes_sha256'].items():
        require(checksum(directory / filename) == digest, f'forward frozen bytes differ {filename}')
    for match_id, check in sorted(proof['checks'].items()):
        receipt = check['receipt']
        record = analysis_freeze.verify(load(directory / receipt['record_file']))
        payload = record['payload']
        require(record['record_sha256'] == receipt['record_sha256'] and record['match_id'] == match_id
                and record['evaluation_slot'] == 'FIRST_PREMATCH'
                and payload['plan_sha256'] == proof['plan_sha256']
                and checksum(canonical_path) == payload['history_sha256'],
                'forward first issue binding differs')
        cutoff = clock(record['fixture']['cutoff_at'])
        require(cutoff <= clock(record['recorded_at']) < clock(record['fixture']['kickoff_at']),
                'forward issue lies outside recorded pregame window')
        canonical = issue._history_rows(canonical_path, set(proof['checks']), cutoff)
        history = exp.History.from_completed(canonical, {})
        frozen = payload['predictions']
        replica = exp.forecast_one(payload['model_input'], history, model['eras']['modern'], frozen)
        require(replica == frozen, f'forward forecast differs for {match_id}')
        records[match_id] = {'record_file': receipt['record_file'],
                             'record_bytes_sha256': proof['record_bytes_sha256'][receipt['record_file']],
                             'record_sha256': record['record_sha256'], 'freeze_id': record['freeze_id'],
                             'recorded_at_beijing': clock(record['recorded_at']).astimezone(SHANGHAI).isoformat(),
                             'route': frozen['route'], 'active_sides': frozen['active_sides'],
                             'side_prior_count': {side: frozen['history'][side]['window_n'] for side in SIDES}}
    return {'first_issue_count': len(records), 'original_prediction_payloads_reproduced': len(records),
            'plan_sha256': proof['plan_sha256'], 'records': records}


def audit(args, work):
    sys.path[:0] = [str(args.source / 'runtime'), str(args.source)]
    from research import analysis_freeze
    from research_program import kpi_possession_identity as identity
    from research_program import kpi_possession_team as team_model
    from scripts import issue_kpi_possession as issue
    from scripts import kpi_possession_experiment as exp
    from scripts import kpi_possession_statsbomb as statsbomb

    replay, events_dir, canonical_path, model, proof = verify_release(args, exp, work)
    native_rows = exp.read_rows(events_dir / 'matches.jsonl')
    primitives = exp.read_rows(events_dir / 'shots.jsonl')
    diagnostics = exp.read_rows(events_dir / 'diagnostics.jsonl')
    canonical = exp.read_rows(canonical_path)
    snapshot = statsbomb.Snapshot(args.research / 'statsbomb/snapshot', offline=True)
    fixtures, snapshot_report = inspect_snapshot(snapshot, statsbomb, native_rows)
    snapshot_report['prior_registered_extraction_rechecked_beijing'] = load(
        args.research / 'statsbomb/coverage.json')['checked_at_beijing']
    manifest = load(replay / 'manifest.json')
    alternate = load(args.study / 'proof/source-audit/modern/archived-source-schema-audit.json')
    understat = understat_witnesses(args.study, alternate, identity)
    detail_receipts = exp.read_rows(args.study / 'proof/source-audit/modern/archived-source-observations.jsonl')
    own_match_detail_observations = {}
    for provider in ('FotMob', 'ESPN'):
        details = [r for r in detail_receipts if r['provider'] == provider and r['fixture_cohort'] in exp.COHORTS]
        own_match_detail_observations[provider] = {
            'raw_verified': sum(r['raw_verified'] for r in details),
            'observed_after_own_match_kickoff': sum(clock(r['observed_at']) > clock(r['source_kickoff_at'])
                                                    for r in details),
            'observation_clocks_beijing': clock_summary(details, ('observed_at',)),
        }
    panels, examples, positive = {}, [], {}
    for name in exp.PANELS:
        panel_dir = args.study / 'inputs/market-panels'
        targets, _ = exp.read_panel(panel_dir, name, 'inputs')
        forecasts = exp.keyed(exp.read_rows(replay / f'{name}.jsonl.gz'))
        if name == 'certified_archive':
            completed, seasons = canonical, {'2627'}
        else:
            labels, _ = exp.read_panel(panel_dir, name, 'labels')
            labels = exp.keyed(labels)
            completed = [{**row, **labels[row['match_id']]} for row in targets]
            seasons = {row['season'] for row in targets}
        upstream = [row for row in native_rows if row['season'] in seasons]
        bindings, joins = identity.bind_events(completed if name == 'certified_archive' else targets, upstream)
        require(joins == manifest['panels'][name]['binding'], f'canonical join differs for {name}')
        history, by_id = exp.History.from_completed(completed, bindings), exp.keyed(completed)
        group, traced = audit_group(targets, forecasts, history, by_id, bindings, identity, exp, team_model)
        panels[name] = {'role': POPULATIONS[name],
                        'node_1_source': upstream_profile(upstream, primitives, diagnostics),
                        'node_2_schedule_join': {**joins, **group.pop('match_and_prior_identity')},
                        'completed_schedule_fixtures': len(history.seen),
                        **group}
        if name == 'certified_archive':
            scopes = {scope: [r for r in targets if (r['cohort'] in exp.COHORTS) == in_scope]
                      for scope, in_scope in (('big_five', True), ('outside_big_five', False))}
            panels[name]['certified_scope_breakdown'] = {
                scope: {'target_matches': len(rows),
                        'cohorts': dict(sorted(Counter(row['cohort'] for row in rows).items())),
                        'history_team_sides': sum(len(forecasts[row['match_id']]['history']) for row in rows),
                        'active_matches': sum(forecasts[row['match_id']]['active_sides'] > 0 for row in rows),
                        'actual_routes': dict(Counter(forecasts[row['match_id']]['route'] for row in rows))}
                for scope, rows in scopes.items()}
            examples = unmatched_examples(scopes['big_five'], traced, by_id, bindings, identity, exp,
                                          args.research / 'prospective', understat, snapshot_report)
        elif name == 'supplementary':
            positive = positive_control(targets, forecasts, traced, bindings, snapshot,
                                        fixtures, statsbomb, team_model, identity)
    return {
        'schema': 'WCPP-POSSESSION-FUNNEL-AUDIT-1',
        'scope': {'modern_holdouts': ['2025-26', '2026-27'],
                  'modern_holdout_n': sum(panels[name]['target_matches'] for name in ('2025-26', '2026-27')),
                  'certified_market_n': panels['certified_archive']['target_matches'],
                  'clock_range_timezone': 'Asia/Shanghai for timestamp ranges. game_date preserves source date.'},
        'verified_release': proof,
        'pinned_statsbomb_snapshot': snapshot_report,
        'tested_modern_alternatives': {
            'qualified_native_covered_matches': alternate['qualified_native_covered_matches'],
            'understat_league_aggregate_responses': alternate['understat']['league_responses'],
            'understat_aggregate_fixture_rows': alternate['understat']['aggregate_fixture_rows'],
            'FotMob_five_league_detail_responses': alternate['by_provider']['FotMob']['big_five_responses'],
            'FotMob_five_league_shots_with_xg': alternate['by_provider']['FotMob']['big_five_shots_with_xg'],
            'FotMob_five_league_detail_with_native_chain_field':
                alternate['by_provider']['FotMob']['five_league_responses_with_a_native_chain_field'],
            'ESPN_five_league_detail_responses': alternate['by_provider']['ESPN']['big_five_responses'],
            'ESPN_five_league_detail_with_shot_xg': alternate['by_provider']['ESPN']['big_five_games_with_shot_xg'],
            'target_own_match_details_observation': own_match_detail_observations,
            'evidence_file': 'proof/source-audit/modern/archived-source-schema-audit.json',
        },
        'registered_gates': {
            'prior_window': team_model.WINDOW, 'minimum_paired_native_matches_per_side': team_model.WINDOW,
            'minimum_active_sides_per_target': 1, 'required_numeric_values_in_each_prior_match': list(SHOT_FIELDS),
            'identity_key': ['league', 'season_start_year', 'source_match_date', 'home_club_key', 'away_club_key'],
            'match_dates_require_strictly_earlier_same_season_and_cohort': True,
            'event_available_at_read_by_history_or_native_sample_filters': False,
            'event_source_first_known_at_read_by_history_or_native_sample_filters': False,
            'certified_target_cutoff_read_by_pos_history_filters': False,
            'availability_during_2015_16_unverified': True,
            'season_pool_before_date_filter_is_retrospective_only': True,
            'fallback_precedence_when_no_active_side': ['sharp', 'B0', 'goals in scope', 'unavailable out of scope'],
            'first_reason_depends_on_newest_first_order': True,
            'filenames': ['scripts/kpi_possession_experiment.py', 'scripts/kpi_possession_statsbomb.py',
                          'runtime/research_program/kpi_possession_identity.py',
                          'runtime/research_program/kpi_possession_team.py', 'scripts/issue_kpi_possession.py'],
        },
        'panels': panels,
        'unmatched_modern_prior_examples': examples,
        'positive_control_2015_16': positive,
        'forward_frozen_readback': check_forward(args.study, model, canonical_path, issue, exp, analysis_freeze),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=WORKSPACE / 'football-possession-source-20261129')
    parser.add_argument('--study', type=Path, default=STUDY_DIR)
    parser.add_argument('--research', type=Path, default=WORKSPACE / 'kpi-possession-research-20261129')
    parser.add_argument('--out', type=Path, default=Path(__file__).with_name('possession_funnel.json'))
    raw = parser.add_mutually_exclusive_group()
    raw.add_argument('--rebuild-native', action='store_true', help='rerun the original offline 6.7 GB event extraction')
    raw.add_argument('--raw-replay-dir', type=Path, help='compare an already rebuilt official event extraction')
    args = parser.parse_args()
    for name in ('source', 'study', 'research', 'out', 'raw_replay_dir'):
        path = getattr(args, name)
        if path is not None:
            setattr(args, name, path.resolve())
    with TemporaryDirectory(prefix='.possession-audit-', dir=args.out.parent) as tmp:
        report = audit(args, Path(tmp))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
