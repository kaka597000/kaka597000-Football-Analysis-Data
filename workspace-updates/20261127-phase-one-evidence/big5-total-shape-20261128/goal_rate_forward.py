"""Replay or settle the fixed score-distribution variants on genuine future fixtures."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import tarfile

from automation.market_identity import scheduled_competition
from goal_rate_calibration import ARMS, forecast, probabilities
from prematch_sources import verified_prematch
from research.analysis_freeze import aware, verify
from research_program import continuation_forward as r7
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from result_evidence import endpoint, kickoff_bounds, retained
from settlement import LOCAL, SCORE_KEYS, load_window, locked_bindings, read
from settlement_additions import verified_window_results
from total_median_forward import candidate as check_original, issue


def verify_daytime(root, selected, at):
    captures = read(root / 'daytime-receipts.json')
    fm_ref = captures['fotmob']
    endpoint(fm_ref['source_url'], {'www.fotmob.com'}, '/api/data/matches', 'date', '20261129')
    raw, _ = retained(root, fm_ref, at)
    fm = {(str(league.get('primaryId') or league['id']), str(event['id'])): event
          for league in json.loads(raw)['leagues'] for event in league['matches']}
    if set(captures['espn']) != {fixture['cohort'] for fixture in selected}:
        raise ValueError('expected one ESPN schedule for every registered daytime league')
    events = {}
    for code, ref in captures['espn'].items():
        endpoint(ref['source_url'], {'site.api.espn.com'}, f'/apis/site/v2/sports/soccer/{code}/scoreboard', 'dates', '20261129')
        raw, _ = retained(root, ref, at)
        board = json.loads(raw)
        if [league['slug'] for league in board['leagues']] != [code]:
            raise ValueError('ESPN schedule competition mismatch')
        events.update({(code, 'espn:' + event['id']): event for event in board['events']})
    for fixture in selected:
        event = events[fixture['cohort'], fixture['match_id']]
        comp, teams = scheduled_competition(event)
        matching = fixture['fotmob']
        other = fm[matching['league_id'], matching['match_id']]
        kickoff = aware(fixture['kickoff_at'])
        status = other['status']
        sides = ('home', 'away')
        if (event['status']['type']['state'] != 'pre' or event['status']['type']['completed'] is not False
                or aware(comp['date']) != kickoff or aware(status['utcTime']) != kickoff or kickoff <= at
                or any('espn:' + teams[side]['id'] != fixture[side] for side in sides)
                or any(str(other[side]['id']) != matching[side + '_id'] for side in sides)
                or any(status[state] is not False for state in ('started', 'finished', 'cancelled'))):
            raise ValueError('daytime schedule sources differ from the original pending scope')


def plan(bundle, data, at):
    root = bundle / 'goal-rate-calibration'
    review = verify(read(root / 'review-freeze.json'))
    protocol = verify(read(root / 'protocol-freeze.json'))
    inputs = review['payload']
    files = ('fit.json', 'verified.json')
    if (inputs['original_protocol_sha256'] != protocol['record_sha256']
            or any(inputs['artifact_sha256'][name] != sha(root / name) for name in files)
            or not aware(protocol['recorded_at']) < aware(review['recorded_at']) <= at <= datetime.now(timezone.utc)):
        raise ValueError('the prospective experiment requires the original completed calibration')
    parameters, evidence = (read(root / name) for name in files)
    scope = load_window(bundle, locked_bindings(bundle))
    # The pre-existing prospective registration binds the six nocturnal and eleven later dates.
    prior_root = bundle / 'paired-first-agreement'
    earlier = verify(read(prior_root / 'forward-freeze.json'))
    prior = read(prior_root / 'forward.json')
    if (sha(prior_root / 'forward.json') != earlier['payload']['forward_sha256']
            or not aware(earlier['recorded_at']) < at or prior['registered'] != len(scope)):
        raise ValueError('the previously verified pending cohort differs')
    unstarted = {mid for mid, fixture in scope.items() if aware(fixture['kickoff_at']) > at}
    if not unstarted or not unstarted <= prior['fixtures'].keys():
        raise ValueError('prospective picks require already verified future fixtures')
    pending_root = (root / 'prematch').resolve()
    receipts = read(pending_root / 'receipts.json')
    latest_pair = {mid for mid in unstarted if prior['fixtures'][mid]['window'] == 'overnight'}
    if {receipt['match_id'] for receipt in receipts} != latest_pair:
        raise ValueError('the closest kickoff wave requires fresh dual-sourced pending evidence')
    for mid in latest_pair:
        pair = [receipt for receipt in receipts if receipt['match_id'] == mid]
        verified_prematch(scope[mid], pending_root, pair, at)
    verify_daytime(pending_root, [scope[mid] for mid in sorted(unstarted - latest_pair)], at)
    paths = data / 'workspace-updates'
    library = paths / '20261123-prematch-literature'
    recipe_bytes = {}
    for code in parameters:
        with tarfile.open(library / 'models' / (code + '.tar.gz')) as stored:
            recipe_bytes[code] = stored.extractfile('main/forward.json').read()
    output = {}
    with (tarfile.open(library / 'first-issues.tar.gz') as firsts,
          tarfile.open(paths / '20261123-all-scope-kpi/forward-first-issues.tar.gz') as prices):
        originals = json.load(firsts.extractfile('receipts.json'))['matches']
        index = json.load(prices.extractfile('issued/receipts.json'))['matches']
        for mid in scope:
            if mid not in unstarted:
                continue
            fixture = scope[mid]
            code = fixture['cohort']
            base = issue(firsts, originals[mid])
            source = issue(prices, index[mid], 'issued/')
            checks = check_original(fixture, base, source, recipe_bytes[code])
            model = json.loads(recipe_bytes[code])
            baseline = fixture['first_issues']['R7']['forecast']
            grid = r7.matrix(r7.frozen_game(base['fixture'], source['payload']), model)
            arms = {'r7': baseline}
            for arm in ARMS:
                updated = probabilities(grid[None, :, :], **parameters[code][arm])[0]
                arms[arm] = forecast(updated, baseline)
            output[mid] = {'cohort': code, 'names': fixture['names'], 'kickoff_at': fixture['kickoff_at'],
                           'window': prior['fixtures'][mid]['window'], 'original_r7_sha256': checks['r7_first_issue_sha256'],
                           'signed_r7_model_sha256': checks['r7_model_sha256'],
                           'historical_choice': evidence['leagues'][code]['selected_on_first_two_score_metrics'],
                           'historical_screen_pass': evidence['leagues'][code]['passed_later_window'],
                           'forecast': arms}
    return {'scope': 'PROSPECTIVE_SCORE_DISTRIBUTION_RESEARCH', 'registered': len(scope), 'eligible': len(output),
            'cutoff_at': at.isoformat(), 'calibration_review_sha256': review['record_sha256'],
            'prematch_receipts_sha256': sha(pending_root / 'receipts.json'),
            'daytime_schedule_receipts_sha256': sha(pending_root / 'daytime-receipts.json'),
            'fixtures': output, 'excluded': {mid: 'PLANNED_KICKOFF_PASSED' for mid in scope if mid not in output}}


def settle(bundle, packet, receipts, at):
    root = bundle / 'goal-rate-calibration'
    path = root / 'forward.json'
    frozen = verify(read(root / 'forward-freeze.json'))
    cutoff, issued = aware(packet['cutoff_at']), aware(frozen['recorded_at'])
    if (frozen['payload']['forward_sha256'] != sha(path) or packet != read(path)
            or not cutoff <= issued < min(aware(f['kickoff_at']) for f in packet['fixtures'].values())
            or not issued <= at <= datetime.now(timezone.utc)):
        raise ValueError('settlement uses the original prospective issue and a later real cutoff')
    scope = load_window(bundle, locked_bindings(bundle))
    statuses = verified_window_results(scope, bundle, receipts, at)
    groups, details = defaultdict(list), {}
    for mid, forecasted in packet['fixtures'].items():
        state = statuses[mid]
        start, _ = kickoff_bounds(state)
        valid = state['actual'] is not None and start is not None and issued < aware(start)
        code = forecasted['cohort']
        groups[forecasted['window'], code].append({'id': mid, 'cohort': code, 'line': None,
            'date': aware(forecasted['kickoff_at']).astimezone(LOCAL).date().isoformat(),
            'actual': state['actual'] if valid else None, 'forecast': {
                arm: {key: pick[key] for key in SCORE_KEYS} for arm, pick in forecasted['forecast'].items()}})
        details[mid] = {'actual': state['actual'], 'eligible_final': valid, 'actual_start': start}
    reports = defaultdict(dict)
    for (window, league), rows in groups.items():
        reports[window][league] = {'registered': len(rows), 'verified_finals': sum(row['actual'] is not None for row in rows),
                                   'pairs': {arm: compare(rows, baseline='r7', candidate=arm) for arm in ARMS}}
    return {'freeze_id': frozen['freeze_id'], 'registered': packet['registered'], 'eligible': packet['eligible'],
            'strict_market_eligible': 0, 'windows': dict(reports), 'fixture_results': details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('data-root', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--plan-at')
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--at')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    if bool(args.receipts) != bool(args.at):
        parser.error('a settlement needs both receipt manifest and actual review time')
    at = aware(args.plan_at or read(bundle / 'goal-rate-calibration/forward.json')['cutoff_at'])
    packet = plan(bundle, args.data_root, at)
    if args.receipts:
        packet = settle(bundle, packet, read(args.receipts), aware(args.at))
    write_new(args.out, packet)
