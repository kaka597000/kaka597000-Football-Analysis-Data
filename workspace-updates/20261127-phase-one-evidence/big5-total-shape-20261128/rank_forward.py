"""Freeze and settle the five registered Serie A first-score comparisons."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare

from rank_diagnostics import directional_first
from result_evidence import kickoff_bounds
from settlement import load_window, locked_bindings, read
from settlement_additions import verified_window_results


def plan(bundle):
    root = bundle / 'score-ranks'
    research = verify(read(root / 'review-freeze.json'))
    screened = root / 'verified.json'
    if research['payload']['verified_sha256'] != sha(screened):
        raise ValueError('the historical rank diagnostics differ from their freeze')
    if not read(screened)['draw_vs_one_goal_screen']['ita.1']['passes_historical_screen']:
        raise ValueError('the Serie A rule did not pass its fixed historical screen')
    weekend = verify(read(bundle / 'weekend-freeze.json'))
    fixtures = load_window(bundle, locked_bindings(bundle))
    rows = {}
    for mid, fixture in fixtures.items():
        if fixture['cohort'] != 'ita.1':
            continue
        issue = fixture['first_issues']['R7']
        baseline = issue['forecast']
        original = baseline['top3']
        first = '-'.join(map(str, directional_first([tuple(map(int, s.split('-'))) for s in original],
                                                  baseline['wdl'])))
        candidate = dict(baseline, primary=first, top3=[first, *(s for s in original if s != first)])
        if len(original) != 3 or original[0] != baseline['primary'] or len(set(original)) != 3:
            raise ValueError('the original Serie A first issue lacks its ordered three')
        rows[mid] = {'match_id': mid, 'cohort': fixture['cohort'], 'kickoff_at': fixture['kickoff_at'],
                     'names': fixture['names'], 'r7_first_issue_sha256': issue['sha256'],
                     'switched': first != baseline['primary'],
                     'forecast': {'r7': baseline, 'wdl_aligned': candidate}}
    if len(rows) != read(bundle / 'weekend.json')['fixture_counts']['ita.1']:
        raise ValueError('the new track must keep the entire original Serie A scope')
    return {'scope': 'SERIE_A_PROSPECTIVE_FIRST_SCORE_RANK_COMPARISON',
            'weekend_freeze_sha256': weekend['record_sha256'],
            'development_review_sha256': research['record_sha256'],
            'registered': len(rows), 'fixtures': rows}


def read_forward(bundle):
    root = bundle / 'score-ranks'
    lock = verify(read(root / 'serie-a-forward-freeze.json'))
    stored = root / 'serie-a-forward.json'
    packet = plan(bundle)
    deadline = min(aware(row['kickoff_at']) for row in packet['fixtures'].values())
    issued = aware(lock['recorded_at'])
    if (not aware(lock['fixture']['cutoff_at']) <= issued < deadline
            or aware(lock['fixture']['kickoff_at']) != deadline
            or lock['stage'] != 'prematch' or lock['revision'] != 1
            or lock['payload']['plan_sha256'] != sha(stored) or read(stored) != packet):
        raise ValueError('the Serie A candidate was not fixed before its complete prospective window')
    return packet, issued, lock['freeze_id']


def settle(bundle, evidence, receipts, at):
    packet, issued, freeze_id = read_forward(bundle)
    if at < issued or at > datetime.now(timezone.utc):
        raise ValueError('settlement cutoff must be real and after prospective freeze')
    fixtures = load_window(bundle, locked_bindings(bundle))
    outcomes = verified_window_results(fixtures, evidence, receipts, at)
    rows, details = [], {}
    local = ZoneInfo('Asia/Shanghai')
    for mid, fixture in packet['fixtures'].items():
        result = outcomes[mid]
        start, _ = kickoff_bounds(result)
        reason = None
        if result['actual'] is None:
            reason = 'AWAITING_DUAL_REGULATION_FINAL'
        elif start is None:
            reason = 'ACTUAL_START_UNVERIFIED'
        elif aware(start) <= issued:
            reason = 'FREEZE_NOT_BEFORE_ACTUAL_START'
        scores = {arm: {field: forecast[field] for field in ('primary', 'top3', 'wdl')}
                  for arm, forecast in fixture['forecast'].items()}
        rows.append({'id': mid, 'cohort': fixture['cohort'], 'line': None,
                     'date': aware(fixture['kickoff_at']).astimezone(local).date().isoformat(),
                     'actual': None if reason else result['actual'], 'forecast': scores})
        details[mid] = {'actual': result['actual'], 'actual_kickoff_at': result['actual_kickoff_at'],
                        'exclusion': reason, 'evidence': result}
    switched = [row for row in rows if packet['fixtures'][row['id']]['switched']]
    return {'freeze_id': freeze_id, 'registered': len(rows), 'registered_switches': len(switched),
            'eligible_finals': sum(row['actual'] is not None for row in rows),
            'all': compare(rows, baseline='r7', candidate='wdl_aligned'),
            'switches': compare(switched, baseline='r7', candidate='wdl_aligned'),
            'fixtures': details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--at')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    if any((args.evidence_root, args.receipts, args.at)):
        if not all((args.evidence_root, args.receipts, args.at)):
            parser.error('results require the evidence root, original receipts and actual review cutoff')
        report = settle(bundle, args.evidence_root, read(args.receipts), aware(args.at))
    else:
        report = plan(bundle)
    write_new(args.out, report)
