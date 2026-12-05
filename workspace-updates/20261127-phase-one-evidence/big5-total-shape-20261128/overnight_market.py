"""Compare the fixed R7 recipe using a later public provider snapshot."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import tarfile
import unicodedata
from urllib.parse import parse_qs, urlsplit

from prematch_sources import verified_prematch
from research.analysis_freeze import aware, verify
from research_program import all_scope_model as model
from research_program import continuation_forward as r7
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from result_evidence import kickoff_bounds, retained
from settlement import LOCAL, SCORE_KEYS, load_window, locked_bindings, read
from settlement_additions import verified_window_results
from total_median_forward import candidate as verify_original, issue


def name(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if c.isalnum())


def normal_response(root, receipt, at, path, query):
    url = urlsplit(receipt['source_url'])
    if (url.scheme, url.netloc, url.path, url.fragment, parse_qs(url.query)) != (
            'https', 'api.infersports.dev', path, '', query):
        raise ValueError('unexpected public provider endpoint')
    body, captured = retained(root, receipt, at)
    if len(body) != receipt['bytes'] or receipt['authorization_header_sent'] is not False:
        raise ValueError('the anonymous source body differs from its original receipt')
    return json.loads(body), captured


def quote_set(response, book, captured, at, max_age):
    if response['stale'] is not False:
        return None, 'PROVIDER_MARKED_STALE'
    envelope = aware(response['as_of'])
    if envelope > captured:
        return None, 'PROVIDER_CLOCK_AFTER_CAPTURE'
    markets = defaultdict(list)
    for quote in response['odds']:
        market = quote['market_type']
        if (quote['bookmaker'] != book or (quote['period'], quote['format'], quote['status']) !=
                ('full_time', 'decimal', 'open') or market not in ('1x2', 'totals')):
            continue
        required = ('home', 'draw', 'away') if market == '1x2' else ('over', 'under')
        prices = quote['prices']
        if (set(prices) != set(required) or any(type(value) not in (int, float)
                                                or not math.isfinite(value) or value <= 1 for value in prices.values())):
            continue
        quoted = aware(quote['as_of'])
        if not quoted <= envelope or not 0 <= (at - quoted).total_seconds() <= max_age:
            continue
        line = quote['line']
        if market == '1x2' and line is not None:
            continue
        if market == 'totals':
            if model.actual_line({'total': {'line': line}}) is None:
                continue
            components = quote.get('handicap_components')
            expected = None if float(line * 2).is_integer() else [line - .25, line + .25]
            if components != expected or any(quote.get(f'{side}_line', line) != line for side in required):
                continue
        markets[market].append(quote)
    odds_1x2 = markets['1x2']
    if len(odds_1x2) != 1:
        return None, 'NO_UNIQUE_FRESH_COMPLETE_1X2'
    totals = markets['totals']
    counts = defaultdict(int)
    for row in totals:
        counts[row['line']] += 1
    totals = [row for row in totals if counts[row['line']] == 1]
    if not totals:
        return None, 'NO_FRESH_COMPLETE_TOTAL'
    # The line with the smallest absolute margin-free deviation from even prices.
    total = min(totals, key=lambda row: (abs(row['prices']['over'] /
                  (row['prices']['over'] + row['prices']['under']) - .5), row['line']))
    return {'h2h': odds_1x2[0], 'total': total,
            'quote_separation_seconds': abs((aware(odds_1x2[0]['as_of']) - aware(total['as_of'])).total_seconds())}, None


def plan(bundle, data, at):
    root = bundle / 'overnight-market'
    old_path, revised_path = root / 'protocol.json', root / 'protocol-revision.json'
    config = read(revised_path)
    first = verify(read(root / 'protocol-freeze.json'))
    mark = verify(read(root / 'protocol-revision-freeze.json'))
    weekend = verify(read(bundle / 'weekend-freeze.json'))
    receipts_path = root / 'receipts.json'
    if (first['payload']['protocol_sha256'] != sha(old_path) or mark['payload']['protocol_sha256'] != sha(revised_path)
            or mark['previous_sha256'] != first['record_sha256'] or mark['revision'] != 2
            or config != dict(read(old_path), script_sha256=sha(Path(__file__)))
            or config['receipts_sha256'] != sha(receipts_path) or config['original_window_sha256'] != weekend['record_sha256']
            or config['cutoff_at'] != at.isoformat() or not at <= aware(mark['recorded_at']) <= datetime.now(timezone.utc)):
        raise ValueError('the frozen protocol, source receipts and cutoff disagree')
    fixtures = load_window(bundle, locked_bindings(bundle))
    target = config['fixtures']
    future = {mid for mid, f in fixtures.items() if at < aware(f['kickoff_at']) and aware(f['kickoff_at']).date() == at.date()}
    if (set(target) != future or not target or len(fixtures) != config['original_registered']
            or aware(mark['recorded_at']) >= min(aware(fixtures[mid]['kickoff_at']) for mid in future)):
        raise ValueError('use the full registered UTC-evening slate still pending at the observed cutoff')
    receipts = read(receipts_path)
    catalog, seen = normal_response(root, receipts['calendar'], at, '/v1/events', {
        'sport': ['football'], 'date': [at.date().isoformat()], 'timezone': ['UTC'],
        'status': ['scheduled'], 'limit': ['200']})
    events = defaultdict(list)
    for event in catalog['data']:
        events[event['id']].append(event)

    sources = data / 'workspace-updates'
    recipes = {}
    for league in {fixtures[mid]['cohort'] for mid in target}:
        with tarfile.open(sources / '20261123-prematch-literature' / 'models' / (league + '.tar.gz')) as archive:
            recipes[league] = archive.extractfile('main/forward.json').read()
    output = {}
    with (tarfile.open(sources / '20261123-prematch-literature/first-issues.tar.gz') as r7_archive,
          tarfile.open(sources / '20261123-all-scope-kpi/forward-first-issues.tar.gz') as r5_archive):
        r7_index = json.load(r7_archive.extractfile('receipts.json'))
        r5_index = json.load(r5_archive.extractfile('issued/receipts.json'))
        for mid, provider_event in target.items():
            fixture = fixtures[mid]
            league = fixture['cohort']
            refs = receipts['fixtures'][mid]
            espn, fotmob = verified_prematch(fixture, root, [refs['espn'], refs['fotmob']], at)
            sides = {row['homeAway']: row['team'] for row in espn['header']['competitions'][0]['competitors']}
            matching, = events[provider_event]
            if (matching['status'] != 'scheduled' or matching['sport'] != 'football'
                    or matching['league'] != config['provider_leagues'][league]
                    or aware(matching['scheduled_at']) != aware(fixture['kickoff_at'])):
                raise ValueError('provider calendar cohort or kickoff differs')
            identity = {}
            for side in ('home', 'away'):
                given = matching[side + '_team']
                alternate = config['reviewed_names'].get(fixture[side], '')
                official = [sides[side][key] for key in ('displayName', 'shortDisplayName')]
                fm = fotmob['general'][side + 'Team']['name']
                variants = [x for x in [*official, fm, alternate] if x and name(x) == name(given['name'])]
                if not variants:
                    raise ValueError('provider team name does not match retained sources')
                identity[side] = {'provider_team': given, 'names_corroborating_provider_name': variants}
            prices, observed = normal_response(root, refs['prices'], at, f'/v1/events/{provider_event}/odds',
                                               {'markets': ['1x2,totals'], 'format': ['decimal'], 'period': ['full_time']})
            if prices['event_id'] != provider_event or seen > observed:
                raise ValueError('provider event or source chronology differs')
            selected, reason = quote_set(prices, config['bookmaker'], observed, at, config['max_quote_age_seconds'])
            reference = issue(r7_archive, r7_index['matches'][mid])
            original_inputs = issue(r5_archive, r5_index['matches'][mid], 'issued/')
            recipe = recipes[league]
            linkage = verify_original(fixture, reference, original_inputs, recipe)
            game = r7.frozen_game(reference['fixture'], original_inputs['payload'])
            recipe = json.loads(recipe)
            forecasts = {'r7_original': fixture['first_issues']['R7']['forecast']}
            if selected:
                h2h = selected['h2h']['prices']
                total = dict(selected['total']['prices'], line=selected['total']['line'])
                for arm, inputs in (
                    ('no_market', dict(h2h=None, total=None, paired_market=False)),
                    ('new_1x2', dict(h2h=h2h, total=None, paired_market=False)),
                    ('new_pair', dict(h2h=h2h, total=total, paired_market=True)),
                ):
                    forecasts[arm] = r7.predict(dict(game, **inputs), recipe)[0]
            output[mid] = {'cohort': league, 'names': fixture['names'], 'kickoff_at': fixture['kickoff_at'],
                           'r7_first_issue_sha256': linkage['r7_first_issue_sha256'], 'provider_event_id': provider_event,
                           'provider_team_mapping': identity, 'selected_provider_quotes': selected,
                           'exclusion': reason, 'forecast': forecasts}
    return {'bookmaker': config['bookmaker'], 'clock_basis': 'INFERSPORTS_ROW_AS_OF',
            'strict_bookmaker_native_clock_verified': False, 'cutoff_at': at.isoformat(),
            'original_registered': len(fixtures), 'subset_registered': len(target),
            'eligible_market_pairs': sum(row['selected_provider_quotes'] is not None for row in output.values()),
            'fixtures': output}


def settle(bundle, packet, issued, lock, receipts, at):
    if not issued <= at <= datetime.now(timezone.utc):
        raise ValueError('review must follow the real prospective freeze')
    fixtures = load_window(bundle, locked_bindings(bundle))
    evidence = verified_window_results(fixtures, bundle, receipts, at)
    leagues, phases = defaultdict(list), {}
    for mid, fixture in packet['fixtures'].items():
        result = evidence[mid]
        start, _ = kickoff_bounds(result)
        valid = result['actual'] is not None and start is not None and issued < aware(start)
        phases[mid] = {'actual': result['actual'], 'eligible': valid,
                       'actual_kickoff_at': result['actual_kickoff_at'], 'source_evidence': result}
        leagues[fixture['cohort']].append({'id': mid, 'cohort': fixture['cohort'], 'line': None,
            'date': aware(fixture['kickoff_at']).astimezone(LOCAL).date().isoformat(),
            'actual': result['actual'] if valid else None,
            'forecast': {arm: {key: pick[key] for key in SCORE_KEYS} for arm, pick in fixture['forecast'].items()}})
    original = read(bundle / 'weekend.json')['fixture_counts']
    return {'freeze_id': lock['freeze_id'], 'original_registered': len(fixtures),
            'subset_registered': packet['subset_registered'], 'strict_market_eligible': 0,
            'leagues': {league: {'original_registered': original[league], 'subset_registered': len(rows),
                          'verified_finals': sum(row['actual'] is not None for row in rows),
                          'versus_original': compare(rows, baseline='r7_original', candidate='new_pair'),
                          'versus_1x2_only': compare(rows, baseline='new_1x2', candidate='new_pair'),
                          'versus_no_market': compare(rows, baseline='no_market', candidate='new_pair')}
                        for league, rows in leagues.items()}, 'fixture_evidence': phases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('data-root', 'out'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--at')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    folder = bundle / 'overnight-market'
    cutoff = aware(read(folder / 'protocol-revision.json')['cutoff_at'])
    packet = plan(bundle, args.data_root, cutoff)
    if bool(args.receipts) != bool(args.at):
        parser.error('supply both result receipts and the observation cutoff')
    if args.receipts:
        lock = verify(read(folder / 'forward-freeze.json'))
        issued = aware(lock['recorded_at'])
        reference = folder / 'forward.json'
        if (lock['stage'] != 'prematch' or lock['payload']['forward_sha256'] != sha(reference)
                or packet != read(reference) or not cutoff <= issued <
                min(aware(row['kickoff_at']) for row in packet['fixtures'].values())):
            raise ValueError('pre-kickoff market comparison differs from its freeze')
        packet = settle(bundle, packet, issued, lock, read(args.receipts), aware(args.at))
    write_new(args.out, packet)
