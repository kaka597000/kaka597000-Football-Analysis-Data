#!/usr/bin/env python3
"""Independently settle frozen phase-one predictions and audit their scorecard."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import statistics


TRACKS = ('candidate', 'B0', 'D1')
BASELINES = TRACKS[1:]
TARGETS = {'score_top1': 20.0, 'score_top3': 40.0, 'wdl': 65.0, 'actual_ou': 70.0}
TOTAL = 'actual_ou'
EXACT = ('score_top1', 'score_top3')
STATES = {2: 'FULL_WIN', 1: 'HALF_WIN', 0: 'PUSH', -1: 'HALF_LOSS', -2: 'FULL_LOSS'}
COUNTS = {'full': 86, 'big_five': 45, 'nonpush_quarter': 47}
TIERS = ('100', '50', '30', '20', 'selected_three')
BEIJING = timezone(timedelta(hours=8))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


class Audit:
    def __init__(self):
        self.checked = 0
        self.failures = 0
        self.samples = []

    def check(self, name, computed, reported):
        if isinstance(computed, dict) and isinstance(reported, dict):
            for key, value in computed.items():
                self.check(f'{name}.{key}', value, reported.get(key, '<missing>'))
            return
        if isinstance(computed, list) and isinstance(reported, list) and len(computed) == len(reported):
            for index, (a, b) in enumerate(zip(computed, reported)):
                self.check(f'{name}[{index}]', a, b)
            return
        self.checked += 1
        if isinstance(computed, float) and type(reported) in (int, float):
            equal = math.isclose(computed, reported, rel_tol=1e-11, abs_tol=1e-10)
        elif isinstance(computed, bool) or isinstance(reported, bool):
            equal = computed is reported
        else:
            equal = computed == reported
        if not equal:
            self.failures += 1
            if len(self.samples) < 100:
                self.samples.append({'field': name, 'computed': computed, 'reported': reported})


def percent(hits, n):
    return 100 * hits / n if n else None


def wilson(hits, n):
    if n == 0:
        return None
    z = 1.959963984540054
    center = hits + z * z / 2
    offset = z * math.sqrt(hits * (n - hits) / n + z * z / 4)
    scale = 100 / (n + z * z)
    return [0.0 if hits == 0 else scale * (center - offset),
            100.0 if hits == n else scale * (center + offset)]


def rate(hits, n):
    return {'hits': hits, 'n': n, 'rate_pct': percent(hits, n), 'wilson_ci_95_pct': wilson(hits, n)}


def quarter(value):
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        return None
    scaled = value * 4
    return int(scaled) if math.isfinite(scaled) and scaled == int(scaled) else None


def score_pair(value):
    if not isinstance(value, str):
        return None
    parts = value.split('-')
    if len(parts) != 2 or any(not (1 <= len(part) <= 2) or not part.isascii() or not part.isdecimal()
                             or len(part) > 1 and part[0] == '0' for part in parts):
        return None
    return tuple(map(int, parts))


def settlement(actual_goals, line, direction):
    goals = 4 * actual_goals
    brackets = (line - 1, line + 1) if line % 2 else (line, line)
    signed = sum((goals > leg) - (goals < leg) for leg in brackets)
    return STATES[signed if direction == 'over' else -signed]


def grade_forecast(forecast, result, actual_line):
    forecast = forecast if isinstance(forecast, dict) else {}
    first = score_pair(forecast.get('primary'))
    displayed = forecast.get('top3')
    displayed = [score_pair(pick) for pick in displayed] if isinstance(displayed, list) else []
    has_top3 = (first is not None and len(displayed) == 3 and None not in displayed
                and len(set(displayed)) == 3 and displayed[0] == first)
    wdl = forecast.get('wdl')
    side = forecast.get('total_direction')
    line, alias = forecast.get('total_line'), forecast.get('line')
    forecast_line = quarter(line if line is not None else alias)
    if line is not None and alias is not None and forecast_line != quarter(alias):
        forecast_line = None
    valid = (first is not None, has_top3, wdl in ('home', 'draw', 'away'),
             side in ('over', 'under') and actual_line is not None and forecast_line == actual_line)
    issued = [metric for metric, present in zip(TARGETS, valid) if present]
    outcomes = dict.fromkeys(TARGETS)
    total_settlement, top3_miss = None, None
    if result is not None:
        actual_total = sum(result)
        actual_wdl = 'home' if result[0] > result[1] else 'away' if result[0] < result[1] else 'draw'
        if first is not None:
            outcomes['score_top1'] = first == result
        if has_top3:
            outcomes['score_top3'] = result in displayed
            if not outcomes['score_top3']:
                totals = {sum(pair) for pair in displayed}
                if actual_total < min(totals) or actual_total > max(totals):
                    top3_miss = 'beyond_envelope'
                elif actual_total not in totals:
                    top3_miss = 'missing_total_band'
                else:
                    top3_miss = 'same_total_wrong_split'
        if 'wdl' in issued:
            outcomes['wdl'] = wdl == actual_wdl
        if TOTAL in issued:
            total_settlement = settlement(actual_total, forecast_line, side)
            if total_settlement != 'PUSH':
                outcomes[TOTAL] = total_settlement == 'FULL_WIN'
    return {'issued': issued, 'outcomes': outcomes, 'total_settlement': total_settlement,
            'prediction_line': None if forecast_line is None else forecast_line / 4, 'top3_miss': top3_miss}


def reconstruct_rows(scope, forecasts, reported, audit):
    ids = [row['match_id'] for row in forecasts]
    if len(ids) != len(set(ids)) or ids != [row['match_id'] for row in reported]:
        raise ValueError(f'{scope} 预测与成绩的逐场顺序或唯一身份不同')
    for forecast, label in zip(forecasts, reported, strict=True):
        mid, day = forecast['match_id'], forecast['game_date']
        label_result = label['result']
        if label_result is not None and (not isinstance(label_result, list) or len(label_result) != 2
                                         or any(type(goals) is not int or goals < 0 for goals in label_result)):
            raise ValueError(f'{scope} {mid} 非法赛果')
        actual = None if label_result is None else tuple(label_result)
        line = quarter(forecast['line'])
        push = line is not None and actual is not None and 4 * sum(actual) == line
        quarter_nonpush = line is not None and actual is not None and line % 2 == 1
        tracks = {name: grade_forecast(forecast['forecasts'].get(name), actual, line) for name in TRACKS}
        for name in TRACKS:
            pick = forecast['forecasts'].get(name)
            if isinstance(pick, dict) and pick.get('match_id', mid) != mid:
                raise ValueError(f'{scope} {mid} {name} 预测身份不符')
        row = {'match_id': mid, 'game_date': day, 'line': None if line is None else line / 4,
               'common_total_push': push, 'nonpush_quarter': quarter_nonpush, 'tracks': tracks}
        audit.check(f'{scope}.rows.{mid}', row, label)
        yield {**row, 'resolved': actual is not None, 'big_five': label['big_five']}


def net_points(records, roster_n):
    wins = sum(candidate is True for _, candidate, _ in records)
    baseline_wins = sum(baseline is True for _, _, baseline in records)
    gains = sum(candidate is True and baseline is not True for _, candidate, baseline in records)
    losses = sum(baseline is True and candidate is not True for _, candidate, baseline in records)
    n = len(records)
    return {'n': n, 'coverage_pct': percent(n, roster_n), 'candidate_hits': wins,
            'baseline_hits': baseline_wins, 'corrected': gains, 'lost': losses, 'tied': n - gains - losses,
            'net': wins - baseline_wins, 'delta_pp': percent(wins - baseline_wins, n),
            'match_dates': len({day for day, _, _ in records})}


def pairing(records, roster_n):
    shared = [entry for entry in records if None not in entry[1:]]
    common = net_points(shared, roster_n)
    return ({**common, 'common_n': common['n'], 'common_coverage_pct': common['coverage_pct'],
             'full_denominator': net_points(records, roster_n)}, shared)


def outcome(rows, track, metric):
    return [row['tracks'][track]['outcomes'][metric] for row in rows]


def pair_rows(rows, metric, baseline):
    return [(row['game_date'], row['tracks']['candidate']['outcomes'][metric],
             row['tracks'][baseline]['outcomes'][metric]) for row in rows
            if metric != TOTAL or not row['common_total_push']]


def scope_summary(rows):
    n = len(rows)
    resolved = sum(row['resolved'] for row in rows)
    whole_push = sum(row['common_total_push'] for row in rows)
    tracks = {}
    for track in TRACKS:
        states = Counter(row['tracks'][track]['total_settlement'] for row in rows)
        metrics = {}
        for metric, target in TARGETS.items():
            values = outcome(rows, track, metric)
            hits, effective = values.count(True), n - values.count(None)
            issued = sum(metric in row['tracks'][track]['issued'] for row in rows)
            full = n - whole_push if metric == TOTAL else n
            resolved_n = resolved - whole_push if metric == TOTAL else resolved
            exact_rate, exact_ci, scored_rate = percent(hits, full), wilson(hits, full), percent(hits, effective)
            metrics[metric] = {'hits': hits, 'effective_n': effective, 'rate_pct': scored_rate,
                               'wilson_ci_95_pct': wilson(hits, effective), 'target_pct': target,
                               'delta_target_pp': None if scored_rate is None else scored_rate - target,
                               'issued': issued, 'issued_coverage_pct': percent(issued, n),
                               'coverage_pct': percent(effective, n),
                               'whole_pushes': states['PUSH'] if metric == TOTAL else 0,
                               'resolved_gate_n': resolved_n, 'resolved_gate_rate_pct': percent(hits, resolved_n),
                               'full_n': full, 'full_rate_pct': exact_rate, 'full_wilson_ci_95_pct': exact_ci,
                               'full_delta_target_pp': None if exact_rate is None else exact_rate - target,
                               'full_target_met': None if exact_rate is None else exact_rate >= target,
                               'stably_above_target': None if exact_ci is None else exact_ci[0] > target}
        tracks[track] = {'metrics': metrics, 'total_settlements': {state: states[state] for state in STATES.values()}}
    pairs = {baseline: {metric: pairing(pair_rows(rows, metric, baseline), n)[0] for metric in TARGETS}
             for baseline in BASELINES}
    return {'planned': n, 'resolved': resolved, 'unresolved': n - resolved,
            'match_dates': len({row['game_date'] for row in rows}), 'common_total_pushes': whole_push,
            'valid_actual_lines': sum(row['line'] is not None for row in rows), 'tracks': tracks, 'paired': pairs}


def frozen_memberships(forecasts, panel, audit, name):
    ids = [row['match_id'] for row in forecasts]
    by_id = {row['match_id']: row for row in forecasts}
    scores = {mid: by_id[mid]['eligibility']['score'] for mid in ids}
    ranked = sorted((mid for mid in ids if scores[mid] is not None), key=lambda mid: (-scores[mid], mid))
    memberships = {'100': ids}
    for mid, entry in by_id.items():
        audit.check(f'{name}.frozen.{mid}.eligibility', {'game_date': entry['game_date'],
                                                        'eligible': scores[mid] is not None}, entry['eligibility'])
    for tier in ('50', '30', '20'):
        boundary = panel['tiers'][tier]['threshold']
        cutoff, breaker = boundary['score'], boundary['match_id']
        qualifies = {mid for mid in ranked if scores[mid] > cutoff or scores[mid] == cutoff and mid <= breaker}
        for mid, entry in by_id.items():
            audit.check(f'{name}.frozen.{mid}.in_top_{tier}', mid in qualifies, entry['eligibility'][f'in_top_{tier}'])
        memberships[tier] = [mid for mid in ranked if mid in qualifies]
    return memberships, ranked


def shortlist(forecasts, rules, ranked, memberships, audit, name):
    event_days = defaultdict(set)
    for row in forecasts:
        event_days[row['game_date']].add(row['match_id'])
    days = sorted(event_days)
    audit.check(f'{name}.rule.days', days, sorted(rules))
    matches = {tier: set(ids) for tier, ids in memberships.items()}
    selected = dict((tier, {}) for tier in TIERS)
    for day in days:
        saved = rules[day]
        blocked = set(saved.get('unavailable_at_common_cutoff', {}))
        audit.check(f'{name}.rule.{day}.blocked_mids_are_in_scope', True, blocked <= event_days[day])
        legal = [] if saved['clock_mode'] == 'NO_COMMON_CUTOFF' else [
            mid for mid in ranked if mid in event_days[day] and mid not in blocked]
        audit.check(f'{name}.rule.{day}', {'candidate_ids': sorted(event_days[day]), 'eligible_ids': legal,
                                          'selected_ids': legal[:3], 'eligible_for_three': len(legal) >= 3}, saved)
        for tier, ids in matches.items():
            selected[tier][day] = [mid for mid in legal if mid in ids][:3]
        selected['selected_three'][day] = legal[:3]
    return selected


def daily_summary(selection, rows_by_id):
    days = sorted(selection)
    values = {day: [rows_by_id[mid] for mid in selection[day]] for day in days}
    three = [day for day in days if len(values[day]) == 3]
    span = (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days + 1 if days else 0
    results = {track: {metric: dict.fromkeys(days) for metric in TARGETS} for track in TRACKS}
    for day in three:
        for track in TRACKS:
            for metric in TARGETS:
                grades = outcome(values[day], track, metric)
                if None not in grades:
                    results[track][metric][day] = all(grades)
    tracks = {}
    for track in TRACKS:
        metrics = {}
        for metric in TARGETS:
            grades = tuple(results[track][metric].values())
            hits = grades.count(True)
            metrics[metric] = {'all_days': rate(hits, len(days)), 'three_match_days': rate(hits, len(three)),
                               'scorable_days': rate(hits, len(days) - grades.count(None)),
                               'calendar_days': rate(hits, span)}
        tracks[track] = {'metrics': metrics}
    paired = {base: {metric: pairing([(day, results['candidate'][metric][day], results[base][metric][day])
                                     for day in days], len(days))[0] for metric in TARGETS} for base in BASELINES}
    return {'all_days': len(days), 'days_with_three': len(three), 'days_with_fewer': len(days) - len(three),
            'calendar_days': span, 'first_date': days[0] if days else None, 'last_date': days[-1] if days else None,
            'days_without_selection': sum(not ids for ids in selection.values()), 'selected_ids_by_date': selection,
            'tracks': tracks, 'paired': paired}


def miss_summary(rows):
    summary = {}
    for track in TRACKS:
        counter = Counter(row['tracks'][track]['top3_miss'] for row in rows)
        counter.pop(None, None)
        total = sum(counter.values())
        summary[track] = {'misses': total, **{key: rate(counter[key], total) for key in (
            'beyond_envelope', 'missing_total_band', 'same_total_wrong_split')},
            'absent_from_displayed_totals': rate(counter['beyond_envelope'] + counter['missing_total_band'], total)}
    return summary


def quantile(ordered, p):
    pos = p * (len(ordered) - 1)
    low, high = math.floor(pos), math.ceil(pos)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def bootstrap(records, draws, seed):
    day_blocks = defaultdict(lambda: [0, 0])
    for day, candidate, baseline in records:
        bucket = day_blocks[day]
        bucket[0] += int(candidate is True) - int(baseline is True)
        bucket[1] += 1
    dates = sorted(day_blocks)
    result = {'draws': draws, 'seed': seed, 'date_n': len(dates), 'date_index_sha256': digest(canonical(dates)),
              'mean_pp': None, 'mean_net': None, 'ci_95_pp': None, 'ci_95_net': None}
    if len(dates) < 2:
        return result
    blocks = [day_blocks[day] for day in dates]
    # Sample positions in the actual day list. Equal-size blocks remain distinct.
    rng = random.Random(seed)
    nets, percentages = [], []
    for _ in range(draws):
        net, population_n = map(sum, zip(*rng.choices(blocks, k=len(dates))))
        nets.append(net)
        percentages.append(percent(net, population_n))
    sorted_nets, sorted_percentages = sorted(nets), sorted(percentages)
    return {**result, 'mean_pp': statistics.fmean(percentages), 'mean_net': statistics.fmean(nets),
            'ci_95_pp': [quantile(sorted_percentages, p) for p in (.025, .975)],
            'ci_95_net': [quantile(sorted_nets, p) for p in (.025, .975)]}


def bootstrap_check(rows, panel, audit, name):
    draws, seed = (panel['bootstrap'][key] for key in ('draws', 'seed'))
    checked = {}
    for metric in EXACT:
        arms = {}
        for track in TRACKS:
            records = [(row['game_date'], row['tracks'][track]['outcomes'][metric], False) for row in rows]
            replay = bootstrap(records, draws, seed)
            arms[track] = {**replay, 'observed_rate_pct': panel['full']['tracks'][track]['metrics'][metric]['full_rate_pct'],
                           'observed_hit_count': sum(value is True for _, value, _ in records)}
        comparisons = {}
        for baseline in BASELINES:
            paired = pair_rows(rows, metric, baseline)
            point, shared = pairing(paired, len(rows))
            reference = panel['full']['paired'][baseline][metric]
            common = bootstrap(shared, draws, seed)
            full = common if len(shared) == len(paired) else bootstrap(paired, draws, seed)
            result = {}
            for kind, estimate, original, observed in (('common', common, reference, point),
                                                        ('full', full, reference['full_denominator'],
                                                         point['full_denominator'])):
                values = {**estimate, 'observed_net': observed['net'], 'observed_pp': observed['delta_pp']}
                for field in ('pp', 'net'):
                    released = original[f'date_block_ci_95_{field}']
                    repeated = estimate[f'ci_95_{field}']
                    audit.check(f'{name}.{metric}.{baseline}.{kind}.ci_available.{field}',
                                repeated is not None, released is not None)
                    values[f'reported_ci_95_{field}'] = released
                    values[f'ci_endpoint_difference_{field}'] = (None if repeated is None or released is None else
                                                                 [a - b for a, b in zip(repeated, released, strict=True)])
                result[kind] = values
            comparisons[baseline] = result
        checked[metric] = {'marginal': arms, 'paired': comparisons}
    return checked


def certified_scope_checks(summaries):
    checked = {}
    for scope, expected in COUNTS.items():
        scored = summaries[scope]
        n, resolved, line_n, push = (scored[key] for key in (
            'planned', 'resolved', 'valid_actual_lines', 'common_total_pushes'))
        tracks = {}
        for name in TRACKS:
            total = scored['tracks'][name]['metrics'][TOTAL]
            tracks[name] = {'aligned_n': total['issued'], 'settled_n': total['effective_n'],
                            'pushes': total['whole_pushes'], 'coverage_pct': percent(total['issued'], n)}
        strict = n > 0 and n == resolved == line_n and all(
            (row['aligned_n'], row['settled_n'], row['pushes']) == (n, n - push, push) for row in tracks.values())
        complete = n > 0 and all(metric['effective_n'] == metric['full_n']
                                 for row in scored['tracks'].values() for metric in row['metrics'].values())
        checked[scope] = {'expected_n': expected, 'observed_n': n, 'count_matches': n == expected,
                          'resolved_n': resolved, 'valid_actual_lines': line_n, 'pushes': push,
                          'strict_settlement_aligned': strict, 'coverage_complete': complete, 'tracks': tracks,
                          'count_and_coverage_pass': n == expected and strict and complete}
    return checked


def recheck_panel(name, panel, directory, lock_hash, audit):
    forecast_file = directory / f'{name}-forecasts.jsonl.gz'
    forecast_bytes = forecast_file.read_bytes()
    forecast_hash = digest(forecast_bytes)
    if forecast_hash != panel['locked_model']['frozen_forecasts_sha256']:
        raise ValueError(f'{name} 冻结预测散列与回执不同')
    if lock_hash != panel['locked_model']['sha256']:
        raise ValueError(f'{name} 参数锁散列与回执不同')
    forecasts = [json.loads(value) for value in gzip.decompress(forecast_bytes).splitlines() if value]
    selected_raw = (directory / f'{name}-selected.json').read_bytes()
    rules = json.loads(selected_raw)
    rows = list(reconstruct_rows(name, forecasts, panel['rows'], audit))
    by_id = {row['match_id']: row for row in rows}
    memberships, ranked = frozen_memberships(forecasts, panel, audit, name)
    daily = shortlist(forecasts, rules, ranked, memberships, audit, name)
    memberships['selected_three'] = [mid for ids in daily['selected_three'].values() for mid in ids]

    summaries = {'full': scope_summary(rows)}
    audit.check(f'{name}.full', summaries['full'], panel['full'])
    audit.check(f'{name}.full.match_ids', list(by_id), panel['full']['match_ids'])
    tier_summaries, daily_summaries = {}, {}
    for tier in TIERS:
        summary = scope_summary([by_id[mid] for mid in memberships[tier]])
        summary['cohort_coverage_pct'] = percent(summary['planned'], len(rows))
        tier_summaries[tier] = summary
        audit.check(f'{name}.tiers.{tier}', summary, panel['tiers'][tier])
        audit.check(f'{name}.tiers.{tier}.match_ids', memberships[tier], panel['tiers'][tier]['match_ids'])
        chosen = [mid for ids in daily[tier].values() for mid in ids]
        date_summary = daily_summary(daily[tier], by_id)
        date_summary['per_match'] = scope_summary([by_id[mid] for mid in chosen])
        audit.check(f'{name}.daily.{tier}', date_summary, panel['selection']['by_tier'][tier])
        date_summary.pop('selected_ids_by_date')
        daily_summaries[tier] = date_summary

    for scope in ('big_five', 'nonpush_quarter'):
        cohort = [row for row in rows if row[scope]]
        summaries[scope] = scope_summary(cohort)
        audit.check(f'{name}.cohorts.{scope}', summaries[scope], panel['cohorts'][scope])
        audit.check(f'{name}.cohorts.{scope}.match_ids', [row['match_id'] for row in cohort],
                    panel['cohorts'][scope]['match_ids'])
    cert = certified_scope_checks(summaries)
    audit.check(f'{name}.certified_scope_checks', cert, panel['certified_scope_checks'])
    misses = miss_summary(rows)
    audit.check(f'{name}.top3_misses', misses, panel['top3_misses'])
    full = summaries['full']['tracks']['candidate']['metrics']
    audit.check(f'{name}.rollout', {'all_point_targets_met': all(v['full_target_met'] is True for v in full.values()),
                                    'all_stably_above_target': all(v['stably_above_target'] is True
                                                                  for v in full.values())}, panel['rollout'])
    modes = Counter(rule['clock_mode'] for rule in rules.values())
    audit.check(f'{name}.selection.rule', {'clock_modes': dict(modes), 'structure_verified': True,
                                          'reconstructed_cutoff_days': sum(rule.get('cutoff_basis') ==
                                                                           'EARLIEST_KICKOFF_PROXY'
                                                                           for rule in rules.values())},
                panel['selection']['rule'])
    return {'forecasts_sha256': forecast_hash, 'daily_freeze_sha256': digest(selected_raw), 'scopes': summaries,
            'tiers': tier_summaries, 'daily_3_of_3': daily_summaries, 'certified_scope_checks': cert,
            'top3_misses': misses, 'top1_top3_date_bootstrap': bootstrap_check(rows, panel, audit, name)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scorecard', required=True, type=Path)
    parser.add_argument('--forecasts-dir', type=Path, help='Defaults to the scorecard directory')
    parser.add_argument('--out', type=Path, default=Path(__file__).with_name('recalc-receipt.json'))
    args = parser.parse_args()
    directory = args.forecasts_dir or args.scorecard.parent
    card_bytes = args.scorecard.read_bytes()
    scorecard = json.loads(card_bytes)
    if digest(canonical(scorecard['panels'])) != scorecard['panels_sha256']:
        raise ValueError('封存评分面板散列不符')
    audit = Audit()
    panel_checks = {}
    for name, panel in scorecard['panels'].items():
        if not name or Path(name).name != name or panel['schema'] != 'WCPP-PHASE1-EVALUATION-1':
            raise ValueError('无效面板名或不支持的评估格式')
        panel_checks[name] = recheck_panel(name, panel, directory, scorecard['lock_sha256'], audit)
    receipt = {'schema': 'WCPP-PHASE1-INDEPENDENT-RECHECK-1',
               'checked_at_beijing': datetime.now(BEIJING).isoformat(),
               'scorecard_sha256': digest(card_bytes), 'panels_sha256': scorecard['panels_sha256'],
               'lock_sha256': scorecard['lock_sha256'],
               'deterministic_checks': {'pass': audit.failures == 0, 'checked': audit.checked,
                                        'mismatch_count': audit.failures, 'examples': audit.samples},
               'bootstrap': {'method': '从排序的实际比赛日列表有放回抽整日', 'rng': 'Python MT19937',
                             'notes': '使用登记的种子、抽样次数与相同合格日期。区间端点可随独立随机数序列波动。'
                                      '逐窗口列出原区间、复算区间、端点差、观察净场和独立抽样均值。'},
               'evidence': '从已封存逐场预测独立结算。90分钟比分和五大联赛标签取自封存评分明细，'
                           '共同截止可用性取自封存逐日回执。', 'panels': panel_checks}
    if args.out.resolve() == args.scorecard.resolve() or args.out.resolve().parent == directory.resolve() and (
            args.out.name == 'single-evaluation.json' or args.out.name.endswith(('-selected.json', '-forecasts.jsonl.gz'))):
        raise ValueError('复算收据需要独立输出路径')
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, allow_nan=False, indent=2) + '\n', encoding='utf-8')
    print(f'确定性核对 {audit.checked} 项，差异 {audit.failures} 项。收据 {args.out}')
    return int(audit.failures > 0)


if __name__ == '__main__':
    raise SystemExit(main())
