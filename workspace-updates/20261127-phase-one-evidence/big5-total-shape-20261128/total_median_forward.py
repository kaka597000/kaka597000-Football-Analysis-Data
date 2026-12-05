"""Rebuild the prospective first-score comparison from original R7 issues."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import tarfile

import numpy as np

from automation.market_identity import scheduled_competition
from research.analysis_freeze import aware, verify
from research_program import all_scope_model as base
from research_program import continuation_forward as r7
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from result_evidence import endpoint, kickoff_bounds, retained
from settlement import LOCAL, SCORE_KEYS, load_window, locked_bindings, read
from settlement_additions import verified_window_results
from total_median import reorder


def current_schedule(root, at, leagues):
    captures = read(root / 'schedule/receipts.json')
    expected = {(cohort, day) for cohort in leagues for day in ('20261128', '20261129')}
    if len(captures) != len(expected) or {(r['cohort'], r['date']) for r in captures} != expected:
        raise ValueError('retain distinct official captures for both days in each passing league')
    events = {}
    for ref in captures:
        cohort = ref['cohort']
        endpoint(ref['source_url'], {'site.api.espn.com'},
                 f'/apis/site/v2/sports/soccer/{cohort}/scoreboard', 'dates', ref['date'])
        body, received = retained(root.resolve(), ref, at)
        board = json.loads(body)
        if ref['provider'] != 'espn' or [row['slug'] for row in board['leagues']] != [cohort]:
            raise ValueError('new current schedule is not the bound ESPN league')
        for event in board['events']:
            mid = 'espn:' + str(event['id'])
            if mid in events and events[mid]['event'] != event:
                raise ValueError('the two schedule captures disagree on the same fixture')
            events[mid] = {'event': event, 'cohort': cohort, 'received': received.isoformat(),
                           'sha256': ref['sha256']}
    return events


def issue(archive, reference, prefix=''):
    item = verify(json.load(archive.extractfile(prefix + reference['file'])))
    if (item['record_sha256'] != reference['sha256'] or item['freeze_id'] != reference['id']
            or item['recorded_at'] != reference['recorded_at'] or item['stage'] != 'prematch'
            or item['evaluation_slot'] != 'FIRST_PREMATCH' or item['revision'] != 1
            or item['previous_sha256'] is not None):
        raise ValueError('archived source differs from its original first-issue index')
    return item


def candidate(fixture, original, source, recipe_bytes):
    original_payload, old = original['payload'], fixture['first_issues']['R7']
    source_fixture, source_payload = source['fixture'], source['payload']
    r7_fixture = original['fixture']
    recipe = json.loads(recipe_bytes)
    model_hash = sha256(recipe_bytes).hexdigest()
    cutoff = aware(r7_fixture['cutoff_at'])
    kickoff = aware(fixture['kickoff_at'])
    if (any(record[key] != fixture[key] for record in (r7_fixture, source_fixture)
            for key in ('match_id', 'cohort', 'home', 'away'))
            or any(aware(record['kickoff_at']) != kickoff for record in (r7_fixture, source_fixture))
            or not aware(source_fixture['cutoff_at']) <= aware(source['recorded_at']) <= cutoff
            <= aware(original['recorded_at']) < kickoff
            or original['record_sha256'] != old['sha256'] or original['freeze_id'] != old['freeze_id']
            or original_payload['input_sha256'] != source['record_sha256']
            or original_payload['model_sha256'] != model_hash
            or recipe['competition'] != fixture['cohort'] or recipe['through'] != original_payload['training_through']
            or recipe['through'] >= cutoff.astimezone(timezone.utc).date().isoformat()):
        raise ValueError('the original fixture, data, recipe or issue time changed')
    game = r7.frozen_game(r7_fixture, source_payload)
    grid = r7.matrix(game, recipe)
    forecast = base.pick(grid, base.actual_line(game))
    quality = original_payload['quality']
    result_probs = [float(grid[mask].sum()) for mask in (base.H > base.A, base.H == base.A, base.H < base.A)]
    if (forecast != original_payload['forecasts']['candidate'] or forecast != old['forecast']
            or not np.allclose([grid.max(), np.partition(grid.ravel(), -3)[-3:].sum(), *result_probs],
                               [quality['p_first'], quality['p_three'], *quality['wdl']], atol=2e-9, rtol=0)):
        raise ValueError('the original R7 ordered scores or signed probabilities did not reproduce')
    forecast, median, first_total, scores = reorder(old['forecast'], grid)
    return {'r7_first_issue_sha256': old['sha256'], 'r5_input_sha256': source['record_sha256'],
            'r7_model_sha256': model_hash, 'r7_training_through': recipe['through'],
            'r7_original_score_masses': scores, 'median_total': median, 'r7_first_total': first_total,
            'switched': forecast['primary'] != old['forecast']['primary'],
            'forecast': {'r7': old['forecast'], 'total_median': forecast}}


def plan(bundle, data, at):
    root = bundle / 'total-median'
    window = verify(read(bundle / 'weekend-freeze.json'))
    review = verify(read(root / 'review-freeze.json'))
    report = root / 'verified.json'
    if (review['payload']['artifact_sha256']['verified.json'] != sha(report)
            or not aware(review['recorded_at']) <= at <= datetime.now(timezone.utc)):
        raise ValueError('prospective decision must follow the authenticated historical check')
    leagues = {cohort for cohort, result in read(report)['leagues'].items() if result['passes_historical_screen']}
    fixtures = load_window(bundle, locked_bindings(bundle))
    schedule = current_schedule(root, at, leagues)
    registered = Counter(row['cohort'] for row in fixtures.values())
    rows, exclusions = {}, {}
    sources = data / 'workspace-updates'
    r7_directory = sources / '20261123-prematch-literature'
    recipes = {}
    for cohort in leagues:
        with tarfile.open(r7_directory / 'models' / (cohort + '.tar.gz')) as original:
            recipes[cohort] = original.extractfile('main/forward.json').read()
    with (tarfile.open(r7_directory / 'first-issues.tar.gz') as r7_archive,
          tarfile.open(sources / '20261123-all-scope-kpi/forward-first-issues.tar.gz') as r5_archive):
        r7_index = json.load(r7_archive.extractfile('receipts.json'))
        r5_index = json.load(r5_archive.extractfile('issued/receipts.json'))
        for mid, fixture in fixtures.items():
            cohort = fixture['cohort']
            if cohort not in leagues:
                exclusions[mid] = 'LEAGUE_HISTORICAL_SCREEN_NOT_PASSED'
                continue
            if aware(fixture['kickoff_at']) <= at:
                exclusions[mid] = 'ORIGINAL_PLANNED_KICKOFF_ALREADY_PASSED'
                continue
            source = schedule[mid]
            latest = source['event']
            match, teams = scheduled_competition(latest)
            state = match['status']['type']
            event_status = latest['status']['type']
            if (source['cohort'] != cohort or aware(match['date']) != aware(fixture['kickoff_at'])
                    or any('espn:' + str(teams[side]['id']) != fixture[side] for side in ('home', 'away'))
                    or (state['state'], state['completed']) != ('pre', False)
                    or (event_status['state'], event_status['completed']) != ('pre', False)):
                raise ValueError('fresh schedule does not confirm the pending bound fixture: ' + mid)
            first = issue(r7_archive, r7_index['matches'][mid])
            prices = issue(r5_archive, r5_index['matches'][mid], 'issued/')
            entry = candidate(fixture, first, prices, recipes[cohort])
            rows[mid] = {key: fixture[key] for key in ('match_id', 'cohort', 'kickoff_at', 'home', 'away', 'names')}
            rows[mid].update(entry, current_schedule={key: source[key] for key in ('received', 'sha256')})
    qualified = Counter(row['cohort'] for row in rows.values())
    if not rows or rows.keys() & exclusions.keys() or set(rows) | set(exclusions) != fixtures.keys():
        raise ValueError('the prospective exclusions must account for the entire original registration')
    return {'scope': 'PROSPECTIVE_RESEARCH_FIRST_SCORE_ONLY', 'cutoff_at': at.isoformat(),
            'historical_review_sha256': review['record_sha256'], 'original_window_sha256': window['record_sha256'],
            'schedule_receipts_sha256': sha(root / 'schedule/receipts.json'), 'registered': len(fixtures),
            'by_league': {league: {'registered': size, 'eligible': qualified[league],
                                   'switched': sum(row['switched'] for row in rows.values() if row['cohort'] == league)}
                          for league, size in registered.items()},
            'prospective_fixtures': rows, 'excluded': exclusions}


def checked_plan(bundle, data):
    root = bundle / 'total-median'
    lock = verify(read(root / 'forward-freeze.json'))
    recorded = root / 'forward.json'
    cutoff, issued, deadline = (aware(lock['fixture']['cutoff_at']), aware(lock['recorded_at']),
                                aware(lock['fixture']['kickoff_at']))
    result = plan(bundle, data, cutoff)
    if (lock['stage'] != 'prematch' or lock['revision'] != 1 or not cutoff <= issued < deadline
            or min(aware(record['kickoff_at']) for record in result['prospective_fixtures'].values()) != deadline
            or lock['payload']['plan_sha256'] != sha(recorded) or read(recorded) != result):
        raise ValueError('the rebuilt comparison differs from its pre-kickoff freeze')
    return result, issued, lock['freeze_id']


def settle(bundle, packet, issued, freeze_id, evidence, receipts, at):
    if not issued <= at <= datetime.now(timezone.utc):
        raise ValueError('requires a real review cutoff after the prospective freeze')
    fixtures = load_window(bundle, locked_bindings(bundle))
    matches = packet['prospective_fixtures']
    outcomes = verified_window_results(fixtures, evidence, receipts, at)
    by_league, details = {}, {}
    for mid, fixture in matches.items():
        result = outcomes[mid]
        start, _ = kickoff_bounds(result)
        actual = result['actual']
        valid = actual is not None and start is not None and issued < aware(start)
        forecasts = {name: {key: forecast.get(key) for key in SCORE_KEYS}
                     for name, forecast in fixture['forecast'].items()}
        row = {'id': mid, 'cohort': fixture['cohort'], 'actual': actual if valid else None, 'line': None,
               'date': aware(fixture['kickoff_at']).astimezone(LOCAL).date().isoformat(), 'forecast': forecasts}
        by_league.setdefault(fixture['cohort'], []).append(row)
        details[mid] = {'eligible_final': valid, 'actual_kickoff_at': result['actual_kickoff_at'],
                        'actual': actual, 'source': result}
    results = {}
    for league, rows in by_league.items():
        switched = [row for row in rows if matches[row['id']]['switched']]
        results[league] = dict(packet['by_league'][league],
                               eligible_finals=sum(row['actual'] is not None for row in rows),
                               settled_switches=sum(row['actual'] is not None for row in switched),
                               all=compare(rows, baseline='r7', candidate='total_median'),
                               switches=compare(switched, baseline='r7', candidate='total_median') if switched else None)
    return {'freeze_id': freeze_id, 'registered': packet['registered'], 'by_league': packet['by_league'],
            'compared_leagues': results, 'fixture_evidence': details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--plan-at')
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--at')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    if args.plan_at:
        if any((args.evidence_root, args.receipts, args.at)):
            parser.error('use --plan-at or the evidence review options')
        document = plan(bundle, args.data_root, aware(args.plan_at))
    else:
        document, issue_time, reference = checked_plan(bundle, args.data_root)
        if any((args.evidence_root, args.receipts, args.at)):
            if not all((args.evidence_root, args.receipts, args.at)):
                parser.error('results require the evidence root, original receipts and actual review cutoff')
            document = settle(bundle, document, issue_time, reference, args.evidence_root,
                              read(args.receipts), aware(args.at))
    write_new(args.out, document)
