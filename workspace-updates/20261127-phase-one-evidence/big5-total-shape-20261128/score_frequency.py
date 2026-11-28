"""Apply one league-specific score-frequency correction to the fixed R7 matrix."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from replay import verified_grids
from research.analysis_freeze import verify
from research_program import all_scope_model as model
from research_program import continuation_study as archive
from research_program import europe_score_dispersion as source
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from research_program.ucl_zero_goals import IDENTITY
from settlement import read


METRICS = ('score_top1', 'score_top3')
RESULT_MASKS = (model.H > model.A, model.H == model.A, model.H < model.A)


def estimate(grids, scores, *, prior, min_expected):
    expected = grids.sum(axis=0)
    observed = np.zeros_like(expected, dtype=int)
    for home, away in scores:
        observed[home, away] += 1
    eligible = expected >= min_expected
    factors = np.ones_like(expected)
    factors[eligible] = (observed[eligible] + prior) / (expected[eligible] + prior)
    cells = [{'score': f'{home}-{away}', 'observed': int(observed[home, away]),
              'expected': round(float(expected[home, away]), 10),
              'factor': round(float(factors[home, away]), 12)}
             for home, away in zip(*np.nonzero(eligible), strict=True)]
    return factors, cells


def apply(grid, factors, baseline):
    updated = grid * factors
    for mask in RESULT_MASKS:
        mass = grid[mask].sum()
        if mass > 0:
            updated[mask] *= mass / updated[mask].sum()
    if any(abs(grid[mask].sum() - updated[mask].sum()) > 1e-12 for mask in RESULT_MASKS):
        raise ValueError('the calibration changed a result marginal')
    top3 = model.top_three_scores(updated)
    return dict(baseline, primary=top3[0], top3=top3)


def run(data, bundle, out):
    root = bundle / 'score-frequency'
    protocol_path = root / 'protocol.json'
    archive_path = bundle / 'protocol.json'
    protocol = read(protocol_path)
    frozen = verify(read(root / 'protocol-freeze.json'))
    original = read(archive_path)
    if (frozen['payload']['protocol_sha256'] != sha(protocol_path)
            or protocol['implementation_sha256'] != sha(Path(__file__))
            or protocol['original_archive_protocol_sha256'] != sha(archive_path)
            or protocol['windows'] != original['windows']):
        raise ValueError('the calibration scope differs from its preregistered historical windows')
    windows = protocol['windows']
    output, ledger = {}, []
    fitted_count = 0
    with TemporaryDirectory(prefix='big5-score-frequency-') as stage:
        for league, refs in original['archives'].items():
            for name, spec in refs.items():
                source.unpack(data, spec, Path(stage) / league / name)
            rows, grids = verified_grids(Path(stage) / league, league, windows['fit']['from'],
                                         windows['evaluation']['before'])
            splits = {name: [i for i, row in enumerate(rows) if span['from'] <= row['date'] < span['before']]
                      for name, span in windows.items()}
            if any(not indices for indices in splits.values()) or sum(map(len, splits.values())) != len(rows):
                raise ValueError('each fixture must be in exactly one historical period')
            fit = splits['fit']
            fitted_count += len(fit)
            factors, cells = estimate(grids[fit], [rows[i]['actual'] for i in fit], **protocol['estimator'])
            report = {}
            for window in ('selection', 'evaluation'):
                cases = []
                for i in splits[window]:
                    row = rows[i]
                    prior = row['forecast']['candidate']
                    candidate = apply(grids[i], factors, prior)
                    cases.append({**{key: row[key] for key in IDENTITY},
                                  'period': window, 'forecast': {'r7': prior, 'score_frequency': candidate}})
                paired = compare(cases, baseline='r7', candidate='score_frequency')
                report[window] = {'registered': len(cases), 'tracks': paired['tracks'], 'paired': paired['paired'],
                                  'first_scores_changed': sum(r['forecast']['r7']['primary'] !=
                                                              r['forecast']['score_frequency']['primary'] for r in cases),
                                  'three_score_sets_changed': sum(set(r['forecast']['r7']['top3']) !=
                                                                 set(r['forecast']['score_frequency']['top3']) for r in cases)}
                ledger.extend(cases)
            nets = {key: [result['paired'][key]['net_hits'] for result in report.values()] for key in METRICS}
            output[league] = {'fit_fixtures': len(fit), 'adjusted_score_cells': cells, 'periods': report,
                              'passes_historical_screen': min(nets['score_top1']) >= 0 and max(nets['score_top1']) > 0
                              and min(nets['score_top3']) >= 0}
    if len({row['id'] for row in ledger}) != len(ledger) or fitted_count + len(ledger) != frozen['payload']['registered']:
        raise ValueError('original records or paired denominator differ')
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'verified.json', {'protocol_freeze': frozen['freeze_id'], 'evidence': protocol['evidence'],
                                     'fitted': fitted_count, 'evaluated': len(ledger), 'leagues': output})
    archive.put(out / 'fixtures.jsonl.gz', ledger)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.data_root, Path(__file__).resolve().parent, args.out)
