"""Replay a full scheduled league kickoff group using retained ESPN match clocks."""

import argparse
import json
from pathlib import Path

from opening_progress import espn_opening_status
from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from result_evidence import retained
from settlement import load_window, locked_bindings, read
from settlement_additions import verified_window_results


def build(bundle, root, league, scheduled):
    root = root.resolve()
    fixtures = load_window(bundle, locked_bindings(bundle))
    wave = {mid: fixture for mid, fixture in fixtures.items()
            if fixture['cohort'] == league and aware(fixture['kickoff_at']) == scheduled}
    call = read(root / 'capture.json')
    receipts = read(root / 'receipts.json')
    at = max([aware(call['started_at']), *(aware(ref['captured_at']) for ref in receipts)])
    if (not wave or call['phase'] != 'kickoff' or len(call['selected']) != len(wave)
            or set(call['selected']) != wave.keys() or call['calls_eligible'] != len(wave)
            or len(receipts) != call['responses'] or aware(call['started_at']) < scheduled):
        raise ValueError('observed call scope differs from its registered league kickoff group')
    observed, admissible = {}, []
    for ref in receipts:
        mid = ref['match_id']
        if (mid not in wave or mid in observed or ref['provider'] != 'espn'
                or aware(ref['requested_at']) < scheduled):
            raise ValueError('receipt provider, fixture or clock differs from the kickoff group')
        raw, captured = retained(root, ref, at)
        state = espn_opening_status(wave[mid], ref, json.loads(raw))
        observed[mid] = {'provider_status': state['name'], 'captured_at': captured.isoformat(),
                         'path': ref['path'], 'sha256': ref['sha256']}
        if state['state'] in ('in', 'post'):
            admissible.append(ref)
    outcomes = verified_window_results(wave, root, admissible, at)
    results = {}
    for mid, fixture in wave.items():
        val = outcomes[mid]
        start = val['actual_kickoff_at']
        results[mid] = {'teams': fixture['names'], 'observation': observed.get(mid),
                        'actual_kickoff_at': start,
                        'delay_seconds': (aware(start) - scheduled).total_seconds() if start else None,
                        'kickoff_evidence': val['kickoff_receipts'], 'issues': val['issues']}
    return {'scope': 'REGISTERED_LEAGUE_KICKOFF_GROUP', 'league': league, 'scheduled': scheduled.isoformat(),
            'observed_through': at.isoformat(), 'registered': len(wave), 'responses': call['responses'],
            'verified_actual_starts': sum(val['actual_kickoff_at'] is not None for val in outcomes.values()),
            'verified_finals': sum(val['actual'] is not None for val in outcomes.values()),
            'fixtures': results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--archive', default='opening-bundesliga')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    root = (bundle / args.archive).resolve()
    if root == bundle or not root.is_relative_to(bundle):
        parser.error('the kickoff archive must be within its registered bundle')
    lock = verify(read(root / 'review-freeze.json'))
    payload = lock['payload']
    if (any(sha(root / name) != payload['artifact_sha256'][name]
            for name in ('capture.json', 'original-receipts.json', 'receipts.json'))
            or sha(bundle / 'weekend-freeze.json') != payload['weekend_freeze_sha256']):
        raise ValueError('the kickoff group and registration must use their retained adjudication inputs')
    report = build(bundle, root, payload['league'], aware(lock['fixture']['kickoff_at']))
    write_new(args.out, report)
    if sha(args.out) != payload['artifact_sha256']['verified.json']:
        raise ValueError('the kickoff group replay differs from the completed freeze')
