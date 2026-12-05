"""Fit league-specific goal rate offsets and a two-pace score distribution."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from replay import verified_grids
from research.analysis_freeze import verify
from research_program import all_scope_model as model
from research_program import continuation_study as archive
from research_program import europe_score_dispersion as original
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from research_program.ucl_zero_goals import IDENTITY
from settlement import read


GOALS = np.column_stack((model.H.ravel(), model.A.ravel()))
TOTAL = GOALS.sum(axis=1)
SCORES = ('score_top1', 'score_top3')
ARMS = ('rate', 'two_pace')


def log_base(grids, shifts):
    prior = np.log(np.maximum(grids.reshape(-1, len(TOTAL)), 1e-300))
    return prior[None, :, :] + np.asarray(shifts)[:, None, None] * TOTAL


def normalized(offset, prior):
    shifted = prior + GOALS @ offset
    return shifted - logsumexp(shifted, axis=-1, keepdims=True)


def fit(grids, actual, shifts, penalty, bound):
    prior = log_base(grids, shifts)
    row = np.arange(len(grids))
    home, away = np.asarray(actual, dtype=int).T
    target = np.ravel_multi_index((home, away), model.H.shape)

    def loss(offset):
        log_prob = normalized(offset, prior)
        observed = log_prob[:, row, target]
        combined = logsumexp(observed, axis=0)
        shares = np.exp(observed - combined)
        means = np.exp(log_prob) @ GOALS
        gradient = (np.sum(shares[:, :, None] * means, axis=(0, 1)) - np.asarray(actual).sum(axis=0)
                    + 2 * penalty * offset)
        return -combined.sum() + len(grids) * np.log(len(shifts)) + penalty * (offset @ offset), gradient

    result = minimize(loss, np.zeros(2), method='L-BFGS-B', jac=True,
                      bounds=[(-bound, bound)] * 2, options={'ftol': 1e-12, 'gtol': 1e-8, 'maxiter': 100})
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError('goal rate calibration did not converge')
    return [round(float(value), 10) for value in result.x]


def probabilities(grids, offset, shifts):
    log_prob = normalized(np.asarray(offset), log_base(grids, shifts))
    return np.exp(log_prob).mean(axis=0).reshape(grids.shape)


def forecast(grid, baseline):
    scores = model.top_three_scores(grid)
    return dict(baseline, primary=scores[0], top3=scores)


def outside_total_range(picks, actual):
    totals = [sum(map(int, value.split('-'))) for value in picks['top3']]
    return not min(totals) <= sum(actual) <= max(totals)


def evaluate(rows, grids, matrices):
    ledger = []
    for index, row in enumerate(rows):
        baseline = row['forecast']['candidate']
        all_picks = {'r7': baseline, **{name: forecast(matrices[name][index], baseline) for name in ARMS}}
        actual = tuple(row['actual'])
        tiles = {'r7': grids[index], **{name: matrices[name][index] for name in ARMS}}
        nll = {name: round(float(-np.log(max(1e-300, matrix[actual]))), 10) for name, matrix in tiles.items()}
        ledger.append({**{k: row[k] for k in IDENTITY}, 'forecast': all_picks,
                       'logloss': nll,
                       'outside_three_totals': {name: outside_total_range(pick, actual) for name, pick in all_picks.items()}})
    report = {}
    for arm in ARMS:
        pair = compare(ledger, baseline='r7', candidate=arm)
        report['r7'] = {'metrics': pair['tracks']['r7']['metrics']}
        report[arm] = {'metrics': pair['tracks'][arm]['metrics'], 'paired': pair['paired'],
                       'first_changed': sum(row['forecast']['r7']['primary'] != row['forecast'][arm]['primary'] for row in ledger),
                       'three_changed': sum(set(row['forecast']['r7']['top3']) != set(row['forecast'][arm]['top3'])
                                            for row in ledger)}
    for arm, stats in report.items():
        stats['outside_three_totals'] = sum(row['outside_three_totals'][arm] for row in ledger)
        stats['logloss'] = round(float(np.mean([row['logloss'][arm] for row in ledger])), 10)
    return report, ledger


def run(data, bundle, out):
    root = bundle / 'goal-rate-calibration'
    protocol_path, archive_path = root / 'protocol.json', bundle / 'protocol.json'
    protocol = read(protocol_path)
    original_plan = read(archive_path)
    mark = verify(read(root / 'protocol-freeze.json'))
    if (mark['payload']['protocol_sha256'] != sha(protocol_path)
            or protocol['source_window_sha256'] != sha(archive_path)
            or protocol['implementation_sha256'] != sha(Path(__file__))
            or protocol['windows'] != original_plan['windows']
            or list(protocol['estimators']) != list(ARMS)):
        raise ValueError('the fixed experiment and original chronological scope must match')
    dates = protocol['windows']
    reports, parameters, ledger = {}, {}, []
    fit_count = 0
    with TemporaryDirectory(prefix='big5-goal-rate-') as scratch:
        for league, inputs in original_plan['archives'].items():
            folder = Path(scratch) / league
            for kind, location in inputs.items():
                original.unpack(data, location, folder / kind)
            rows, grids = verified_grids(folder, league, dates['fit']['from'], dates['evaluation']['before'])
            spans = {period: [i for i, row in enumerate(rows) if w['from'] <= row['date'] < w['before']]
                     for period, w in dates.items()}
            if any(not indices for indices in spans.values()) or sum(map(len, spans.values())) != len(rows):
                raise ValueError('historical windows must cover the original fixture set exactly')
            selected = spans['fit']
            fit_count += len(selected)
            cases = [rows[index]['actual'] for index in selected]
            fitted = {arm: {'shifts': shifts, 'offset': fit(grids[selected], cases, shifts, **protocol['fit_options'])}
                      for arm, shifts in protocol['estimators'].items()}
            parameters[league] = fitted
            reports[league] = {'fit_fixtures': len(selected), 'periods': {}}
            for period in ('selection', 'evaluation'):
                use = spans[period]
                phase = grids[use]
                updated = {arm: probabilities(phase, **recipe) for arm, recipe in fitted.items()}
                report, phase_ledger = evaluate([rows[i] for i in use], phase, updated)
                reports[league]['periods'][period] = {'registered': len(use), 'arms': report}
                ledger.extend(dict(row, period=period) for row in phase_ledger)
            chosen, trials = ('r7', *ARMS), reports[league]['periods']['selection']['arms']
            admissible = [arm for arm in chosen if all(trials[arm]['metrics'][metric]['hits'] >=
                                                       trials['r7']['metrics'][metric]['hits'] for metric in SCORES)]
            choice = min(admissible, key=lambda arm: (
                *[-trials[arm]['metrics'][metric]['hits'] for metric in SCORES], chosen.index(arm)))
            comparison = reports[league]['periods']['evaluation']['arms'][choice]
            nets = {metric: comparison.get('paired', {}).get(metric, {}).get('net_hits', 0) for metric in SCORES}
            reports[league].update(selected_on_first_two_score_metrics=choice, evaluation_net=nets,
                                   passed_later_window=min(nets.values()) >= 0 and max(nets.values()) > 0)
    if len({row['id'] for row in ledger}) != len(ledger) or fit_count + len(ledger) != mark['payload']['registered']:
        raise ValueError('original records or paired denominators differ')
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'fit.json', parameters)
    write_new(out / 'verified.json', {'protocol_freeze': mark['freeze_id'], 'evidence': protocol['evidence'],
        'fitted': fit_count, 'evaluated': len(ledger), 'leagues': reports})
    archive.put(out / 'fixtures.jsonl.gz', ledger)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.data_root, Path(__file__).resolve().parent, args.out)
