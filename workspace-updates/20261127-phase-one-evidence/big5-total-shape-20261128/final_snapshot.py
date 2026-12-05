"""Rebuild a frozen weekend score settlement from the original provider receipts."""

import argparse
from datetime import datetime, timezone
from pathlib import Path

from evening_display import replay as replay_evening
from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from settlement import grade, load_window, locked_bindings, read
from settlement_additions import added_firsts, verified_window_results


def build(bundle, receipts, at):
    if at > datetime.now(timezone.utc):
        raise ValueError('settlement cutoff must be an actual review time')
    matches = load_window(bundle, locked_bindings(bundle))
    outcomes = verified_window_results(matches, bundle, receipts, at)
    scored = grade(matches, outcomes, added_firsts(bundle, matches, at=at))
    preview = replay_evening(bundle, bundle, receipts, at)
    league_progress = {league: {key: report[key] for key in
                                ('registered', 'verified_finals', 'verified_actual_starts', 'two_source_finals')}
                       for league, report in scored['competitions'].items()}
    settled = {league: report for league, report in scored['competitions'].items() if report['verified_finals']}
    matches_with_final = {mid: record for mid, record in scored['per_match'].items() if record['actual'] is not None}
    return {'scope': scored['scope'], 'recorded_observations_through': at.isoformat(),
            'registered': scored['registered'], 'verified_finals': scored['verified_finals'],
            'formal_display_eligibility': scored['formal_display_eligibility'],
            'league_progress': league_progress, 'settled_leagues': settled, 'final_fixtures': matches_with_final,
            'local_evening_preview': {key: preview[key] for key in ('registered', 'official_display_eligible',
                                        'already_started_at_local_freeze', 'local_verified_finals',
                                        'strict_market_eligible', 'selected_ids_in_order', 'selected')}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    root = (bundle / args.archive).resolve()
    if root == bundle or not root.is_relative_to(bundle):
        parser.error('the settlement archive must be within its original scope')
    lock = verify(read(root / 'review-freeze.json'))
    payload = lock['payload']
    receipts = root / 'receipts.json'
    if (payload['receipts_sha256'] != sha(receipts)
            or payload['weekend_freeze_sha256'] != sha(bundle / 'weekend-freeze.json')):
        raise ValueError('the original receipt manifest or weekend registration differs')
    result = build(bundle, read(receipts), aware(lock['fixture']['cutoff_at']))
    write_new(args.out, result)
    if sha(args.out) != payload['verified_sha256']:
        raise ValueError('published result snapshot differs from the frozen source replay')
