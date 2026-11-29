"""Audit alternative decisions already retained in the sealed market controls."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys


def compare_wdl(rows, markets, forecasts):
    from research_program.kpi_stage1_scorecard import build_scorecard
    from research_program.market_baseline import _opinions, _valid_prices

    directions = {'home', 'draw', 'away'}
    predictions = {'lowest_price': {}, 'frozen_replay': {}}
    ties, missing = [], []
    changes = Counter()
    for row in rows:
        mid = row['match_id']
        b0 = forecasts[mid]['B0'] or {}
        original, issued = b0.get('wdl'), b0.get('issued_wdl')
        prices = markets[mid].get('wdl_prices')
        if _valid_prices(prices, directions):
            from_prices = _opinions(prices)
            if 'issued_wdl' in b0 and issued != from_prices:
                raise ValueError(f'sealed B0 issued direction conflicts with prices for {mid}')
            if from_prices is None:
                ties.append({'match_id': mid, 'lowest_sides': [side for side in sorted(prices)
                                                                if prices[side] == min(prices.values())]})
        if 'issued_wdl' not in b0:
            missing.append(mid)
        if original in directions and issued in directions and original != issued:
            changes[f'{original}_to_{issued}'] += 1
        predictions['frozen_replay'][mid] = {'wdl': original}
        predictions['lowest_price'][mid] = {'wdl': issued}
    card = build_scorecard(rows, predictions, candidate='lowest_price', baselines=('frozen_replay',))
    resolved_ids = {row['match_id'] for row in card['rows'] if row['result'] is not None}
    return {'planned': card['planned'], 'resolved': card['resolved'],
            'frozen_replay': card['tracks']['frozen_replay']['metrics']['wdl'],
            'lowest_price': card['tracks']['lowest_price']['metrics']['wdl'],
            'paired_lowest_price_minus_frozen_replay': card['paired']['frozen_replay']['wdl'],
            'changed_directions_where_both_issued': sum(changes.values()), 'direction_changes': dict(changes),
            'tied_minimum_prices': len(ties), 'tied_prices_with_resolved_result': sum(
                item['match_id'] in resolved_ids for item in ties), 'price_ties': ties,
            'missing_issued_wdl_field': missing}


def compare_sharp_quarters(rows, forecasts):
    from research_program.kpi_stage1_scorecard import build_scorecard

    predictions = {'strict_full_win': {}, 'legacy_unit_net': {}}
    for row in rows:
        mid = row['match_id']
        sharp = forecasts[mid]['sharp'] or {}
        for track, field in (('strict_full_win', 'total_direction'), ('legacy_unit_net', 'legacy_total_direction')):
            predictions[track][mid] = {'line': sharp.get('line'), 'total_direction': sharp.get(field)}
    card = build_scorecard(rows, predictions, candidate='strict_full_win', baselines=('legacy_unit_net',))
    flips, comparable = [], 0
    for row in card['rows']:
        strict, legacy = (row['tracks'][name] for name in ('strict_full_win', 'legacy_unit_net'))
        if not all('actual_ou' in track['issued'] for track in (strict, legacy)):
            continue
        comparable += 1
        mid = row['match_id']
        strict_side, legacy_side = (predictions[name][mid]['total_direction']
                                    for name in ('strict_full_win', 'legacy_unit_net'))
        if strict_side != legacy_side:
            flips.append({'match_id': mid, 'game_date': row['game_date'], 'line': row['line'], 'result': row['result'],
                          'strict_side': strict_side, 'legacy_side': legacy_side,
                          'strict_settlement': strict['total_settlement'], 'legacy_settlement': legacy['total_settlement']})
    return {'planned': card['planned'], 'common_directions': comparable, 'direction_flips': len(flips), 'flips': flips,
            'tracks': {name: {'strict_full_win_metric': track['metrics']['actual_ou'],
                              'settlements': track['total_settlements']} for name, track in card['tracks'].items()},
            'paired_strict_minus_legacy': card['paired']['legacy_unit_net']['actual_ou']}


def audit(panels, forecasts, out):
    from research_program.future_validation import write_new
    from scripts import kpi_possession_score as review

    checked, specs, provenance = review._preflight(panels, forecasts)
    names = ('selection', '2025-26', '2026-27', 'certified_archive')
    labels = review._read_labels(panels, specs, {name: checked[name] for name in names})
    results = {}
    for name in names:
        markets, _ = checked[name]
        results[name] = [review._result_row(market, labels[name][mid]) for mid, market in markets.items()]
    comparisons = {name: compare_wdl(results[name], *checked[name]) for name in names}
    rows, (markets, picks) = results['certified_archive'], checked['certified_archive']
    big_five = [row for row in rows if row['cohort'] in review.LEAGUES]
    quarters = [row for row in rows if review._is_quarter(row['line'])]
    comparisons['certified_big_five'] = compare_wdl(big_five, markets, picks)
    comparisons['certified_quarter_lines'] = compare_wdl(quarters, markets, picks)
    result = {'schema': 'WCPP-POSSESSION-CONTROL-CONVENTIONS-1', 'provenance': provenance,
              'b0_wdl': {'frozen_replay_field': 'wdl', 'lowest_price_field': 'issued_wdl',
                         'lowest_price_rule': 'unique minimum of the same named book 1X2 decimals',
                         'groups': comparisons},
              'sharp_quarter_lines': {'strict_field': 'total_direction', 'legacy_field': 'legacy_total_direction',
                                      **compare_sharp_quarters(quarters, picks)}}
    write_new(out, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('source', 'panels', 'forecasts', 'out'):
        parser.add_argument(f'--{option}', type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    sys.path[:0] = [str(source / 'runtime'), str(source)]
    result = audit(args.panels, args.forecasts, args.out)
    print(json.dumps({'output': str(args.out), 'b0_groups': list(result['b0_wdl']['groups']),
                      'sharp_quarter_direction_flips': result['sharp_quarter_lines']['direction_flips']}))


if __name__ == '__main__':
    main()
