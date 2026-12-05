"""Grade the evening list, its underlying firsts and the two dated shortlists."""

import argparse
from collections import Counter
import json
from pathlib import Path

from evening_display import load_preview
from inter_first import archived
from latest_selection import review as review_later
from process_check import expected_goals
from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from result_evidence import retained
from settlement import read


def marks(forecast, actual):
    scores = forecast['top3']
    if len(set(scores)) != len(scores) or len(scores) != 3 or scores[0] != forecast['primary']:
        raise ValueError('expected a unique first and two distinct alternatives')
    h, a = actual
    score = f'{h}-{a}'
    direction = 'home' if h > a else 'away' if h < a else 'draw'
    totals = [sum(map(int, pair.split('-'))) for pair in scores]
    return {
        'rank_hit': scores.index(score) + 1 if score in scores else None,
        'wdl_hit': forecast['wdl'] == direction if forecast['wdl'] else None,
        'total_vs_three': 'above' if h + a > max(totals) else 'below' if h + a < min(totals) else 'inside',
    }


def counts(rows):
    ranks = Counter(row['rank_hit'] for row in rows)
    return {
        'fixtures': len(rows), 'first_hits': ranks[1], 'three_hits': len(rows) - ranks[None],
        'wdl_hits': sum(row['wdl_hit'] is True for row in rows),
        'wdl_eligible': sum(row['wdl_hit'] is not None for row in rows),
        'missed_totals': dict(Counter(row['total_vs_three'] for row in rows if row['rank_hit'] is None)),
    }


def build(bundle, archive):
    lock = verify(read(archive / 'review-freeze.json'))
    at = aware(lock['fixture']['cutoff_at'])
    for filename, key in (('verified.json', 'verified_sha256'), ('receipts.json', 'receipts_sha256'),
                          ('evening-preview.json', 'preview_sha256')):
        if sha(archive / filename) != lock['payload'][key]:
            raise ValueError('result input differs from the frozen review')
    final = read(archive / 'verified.json')
    evening = read(archive / 'evening-preview.json')
    receipts = read(archive / 'receipts.json')
    source_refs = {(row['match_id'], row['provider'], row['path']): row for row in receipts}
    later = review_later(bundle, bundle, receipts, at)
    matches, first, first_seats, issued, _ = load_preview(bundle)
    batch = archived(bundle / 'evening-display/batch.json.gz')
    basis = {row['match_id']: row['basis'] for row in batch['payload']['displayed_rows']}
    if first.keys() - final['final_fixtures'].keys() or later['settled_selected'] != len(later['selected']):
        raise ValueError('the matchday review requires every listed fixture and late selection to be final')

    fixtures, matched, earlier, comprehensive = {}, {}, [], []
    source_arms = {'comprehensive first': '综合', 'Current first': 'Current', 'R7 research first': 'R7'}
    for mid, forecast in first.items():
        result = final['final_fixtures'][mid]
        scope = matches[mid]
        actual = result['actual']
        by_arm = result['score_and_direction']
        if by_arm.get(source_arms[basis[mid]]) != forecast:
            raise ValueError('early first is not eligible or differs from the evening row')
        mark = marks(forecast, actual)
        earlier.append(mark)
        valid = evening['fixtures'][mid]['eligible']
        if valid:
            matched[mid] = mark
        manual = by_arm.get('综合')
        late = later['selected'].get(mid)
        if late and late['comprehensive_revision'] == 1:
            signed = archived(bundle / 'evening-request-0144' / mid.split(':')[1] / 'comprehensive.json.gz')
            added = late['forecasts']['later_comprehensive']
            if (signed['evaluation_slot'] != 'FIRST_PREMATCH' or signed['previous_sha256'] is not None
                    or signed['freeze_id'] != late['freeze_id'] or (manual is not None and manual != added)):
                raise ValueError('a later selection would overwrite an original comprehensive first')
            manual = added
        if manual:
            comprehensive.append((scope['cohort'], marks(manual, actual)))
        refs = result['source_evidence']['final_receipts']
        fm = next(ref for ref in refs if ref['provider'] == 'fotmob')
        raw, _ = retained(bundle, source_refs[mid, 'fotmob', fm['path']], at)
        postmatch = json.loads(raw)
        try:
            xg = list(expected_goals(postmatch))
        except (KeyError, TypeError, ValueError):
            xg = None
        fixtures[mid] = {
            'names': scope['names'], 'cohort': scope['cohort'], 'scheduled': scope['kickoff_at'], 'actual': actual,
            'source_basis': basis[mid], 'forecast': forecast, 'batch_before_kickoff': valid, **mark,
            'comprehensive_first': manual, 'postmatch_fotmob_xg': xg,
        }

    leagues = sorted({row['cohort'] for row in fixtures.values()})
    late_marks = [marks(later['selected'][mid]['forecasts']['later_comprehensive'],
                        later['selected'][mid]['actual']) for mid in later['selected_ids_in_order']]
    return {
        'result_freeze_id': lock['freeze_id'], 'review_cutoff': at.isoformat(),
        'batch_time': issued.isoformat(), 'weekend_registered': len(matches),
        'independent_first_delivery_verified': evening['official_display_eligible'],
        'strict_market_eligible': evening['strict_market_eligible'], 'fixtures': fixtures,
        'all_underlying_pregame_records': counts(earlier), 'pregame_batch_rows': counts(list(matched.values())),
        'pregame_batch_by_league': {
            c: counts([v for m, v in matched.items() if fixtures[m]['cohort'] == c]) for c in leagues},
        'comprehensive_firsts': counts([v for _, v in comprehensive]),
        'comprehensive_firsts_by_league': {c: counts([v for league, v in comprehensive if league == c])
                                          for c in leagues},
        'early_shortlist': {'ids': first_seats, 'counts': counts([matched[mid] for mid in first_seats])},
        'late_shortlist': {'ids': later['selected_ids_in_order'], 'at': later['issued_at'],
                           'counts': counts(late_marks)},
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    write_new(args.out, build(bundle, bundle / args.archive))
