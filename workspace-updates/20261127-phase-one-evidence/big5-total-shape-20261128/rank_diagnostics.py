"""Attribute R7 score misses by the position of the regulation result."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from research.analysis_freeze import verify
from research_program.goal_state_study import sha, write_new

from settlement import read


def outcome(goals):
    home, away = goals
    return (home > away) - (home < away)


def directional_first(scores, wdl):
    first = scores[0]
    direction = {'away': -1, 'draw': 0, 'home': 1}.get(wdl)
    first_direction = outcome(first)
    if ({first_direction, direction} not in ({-1, 0}, {0, 1}) or abs(first[0] - first[1]) > 1):
        return first
    return next((score for score in scores[1:] if outcome(score) == direction and abs(score[0] - score[1]) <= 1), first)


def measure(rows):
    ranks, misses, changes = Counter(), Counter(), Counter()
    for row in rows:
        forecast = row['forecast']['r7']
        choices = forecast['top3']
        if len(choices) != 3 or len(set(choices)) != 3 or choices[0] != forecast['primary']:
            raise ValueError('R7 score evidence must retain the original three in order')
        actual = tuple(row['actual'])
        scores = [tuple(map(int, text.split('-'))) for text in choices]
        if (any(len(score) != 2 or any(type(goal) is not int or goal < 0 for goal in score)
                for score in (actual, *scores))):
            raise ValueError('rank comparison requires verified regulation scores')
        moved = directional_first(scores, forecast['wdl'])
        if moved != scores[0]:
            changes['switched'] += 1
            changes['gain'] += moved == actual
            changes['loss'] += scores[0] == actual
        if actual in scores:
            ranks[scores.index(actual) + 1] += 1
            continue
        ranks[0] += 1
        if outcome(actual) not in set(map(outcome, scores)):
            misses['no_actual_outcome_in_three'] += 1
        if sum(actual) > max(map(sum, scores)):
            misses['above_total_span'] += 1
        if sum(actual) < min(map(sum, scores)):
            misses['below_total_span'] += 1
        if min(abs(actual[0] - home) + abs(actual[1] - away) for home, away in scores) == 1:
            misses['one_goal_from_nearest_score'] += 1

    n = len(rows)
    triple = n - ranks[0]
    return {
        'registered_development_cases': n,
        'played_from': min(row['date'] for row in rows),
        'played_through': max(row['date'] for row in rows),
        'r7_exact_rank': {f'rank{i}': ranks[i] for i in (1, 2, 3)} | {'outside_three': ranks[0]},
        'r7_first_hits': ranks[1],
        'r7_three_hits': triple,
        'always_promote_second_paired': {'gain': ranks[2], 'loss': ranks[1], 'net': ranks[2] - ranks[1]},
        'always_promote_third_paired': {'gain': ranks[3], 'loss': ranks[1], 'net': ranks[3] - ranks[1]},
        'draw_vs_one_goal_rank_switch': {**{name: changes[name] for name in ('switched', 'gain', 'loss')},
                                          'net': changes['gain'] - changes['loss']},
        'additional_hits_to_reach_first_20_pct': max(0, (n + 4) // 5 - ranks[1]),
        'additional_hits_to_reach_three_40_pct': max(0, (2 * n + 4) // 5 - triple),
        'outside_three_overlap_diagnostics': {
            'no_actual_outcome_in_three': misses['no_actual_outcome_in_three'],
            'actual_outcome_in_three': ranks[0] - misses['no_actual_outcome_in_three'],
            'above_total_span': misses['above_total_span'],
            'below_total_span': misses['below_total_span'],
            'one_goal_from_nearest_score': misses['one_goal_from_nearest_score'],
        },
    }


def replay(bundle):
    study = bundle / 'first-order'
    original = verify(read(study / 'review-freeze.json'))
    scope = bundle / 'score-ranks'
    declaration = verify(read(scope / 'protocol-freeze.json'))
    frozen_rule = scope / 'protocol.json'
    if (sha(frozen_rule) != declaration['payload']['protocol_sha256']
            or read(frozen_rule)['original_review_sha256'] != original['record_sha256']):
        raise ValueError('score rank protocol differs from its original scope')
    for name, checksum in original['payload']['artifact_sha256'].items():
        if sha(study / name) != checksum:
            raise ValueError('the archived development inputs differ from their original freeze')
    verified = read(study / 'verified.json')
    protocol = read(study / 'protocol.json')['windows']
    cases = defaultdict(list)
    identities = set()
    with gzip.open(study / 'fixtures.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            period, league = row['period'], row['cohort']
            window = protocol[period]
            if row['id'] in identities or not window['from'] <= row['date'] < window['before']:
                raise ValueError('duplicate historical fixture or date outside its locked period')
            identities.add(row['id'])
            cases[(league, period)].append(row)
    if len(identities) != verified['fixtures'] or set(cases) != {
            (league, period) for league in verified['leagues'] for period in protocol}:
        raise ValueError('the archive does not reproduce the complete league and date scopes')
    reports, screens = {}, {}
    for league, periods in verified['leagues'].items():
        reports[league] = {}
        for period, expected in periods['periods'].items():
            values = measure(cases[(league, period)])
            old = expected['arms']['r7']['score']
            if (values['registered_development_cases'] != expected['n']
                    or values['r7_first_hits'] != old['score_top1']['hits']
                    or values['r7_three_hits'] != old['score_top3']['hits']):
                raise ValueError('rank attribution changed the original R7 score counts')
            reports[league][period] = values
        deltas = {period: values['draw_vs_one_goal_rank_switch']['net']
                  for period, values in reports[league].items()}
        screens[league] = {'period_net_first_hits': deltas,
                           'passes_historical_screen': min(deltas.values()) >= 0 and max(deltas.values()) > 0}
    return {'scope': 'HISTORICAL_DEVELOPMENT_R7_SCORE_RANKS',
            'source_review_sha256': original['record_sha256'],
            'protocol_freeze_id': declaration['freeze_id'],
            'draw_vs_one_goal_screen': screens,
            'registered_development_cases': len(identities), 'league_windows': reports}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    write_new(args.out, replay(Path(__file__).resolve().parent))
