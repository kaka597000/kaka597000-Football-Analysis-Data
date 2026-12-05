"""Test whether the R7 total-goal median improves first-score ordering."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from first_order import score_cell
from replay import verified_grids
from research.analysis_freeze import verify
from research_program import all_scope_model as base
from research_program import continuation_study as archive
from research_program import europe_score_dispersion as source
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from research_program.ucl_zero_goals import IDENTITY
from settlement import read


TOTALS = (base.H + base.A).ravel()
METRICS = ('score_top1', 'score_top3')


def reorder(original, grid):
    scores = original['top3']
    cells = [score_cell(score) for score in scores]
    masses = np.bincount(TOTALS, weights=grid.ravel())
    median = int(np.searchsorted(np.cumsum(masses), 0.5))
    first_total = sum(cells[0])
    result = base.RESULT[cells[0]]
    first = scores[0]
    if first_total != median:
        first = next((score for score, cell in zip(scores[1:], cells[1:], strict=True)
                      if sum(cell) == median and base.RESULT[cell] == result), first)
    ordered = [first, *(score for score in scores if score != first)]
    return (dict(original, primary=first, top3=ordered), median, first_total,
            [round(float(grid[cell]), 12) for cell in cells])


def run(data, bundle, out):
    work = bundle / 'total-median'
    protocol_file = work / 'protocol.json'
    protocol = read(protocol_file)
    lock = verify(read(work / 'protocol-freeze.json'))
    prior = bundle / 'protocol.json'
    period_file = bundle / 'away-clean-sheet/protocol.json'
    windows = protocol['windows']
    if (lock['payload']['protocol_sha256'] != sha(protocol_file)
            or protocol['original_archive_protocol_sha256'] != sha(prior)
            or protocol['original_window_protocol_sha256'] != sha(period_file)
            or windows != read(period_file)['windows']):
        raise ValueError('fixed protocol or original R7 date scope differs')
    reports, ledger = {}, []
    with TemporaryDirectory(prefix='big5-total-median-') as scratch:
        for league, refs in read(prior)['archives'].items():
            folder = Path(scratch) / league
            for name, ref in refs.items():
                source.unpack(data, ref, folder / name)
            rows, grids = verified_grids(folder, league, windows['selection']['from'],
                                         windows['next_season_check']['before'])
            scope = {}
            for period, span in windows.items():
                subset = []
                for row, grid in zip(rows, grids, strict=True):
                    if not span['from'] <= row['date'] < span['before']:
                        continue
                    original = row['forecast']['candidate']
                    candidate, median, first_total, masses = reorder(original, grid)
                    subset.append({**{key: row[key] for key in IDENTITY},
                                   'window': period, 'median_total': median,
                                   'original_first_total': first_total, 'original_score_masses': masses,
                                   'switched': candidate['primary'] != original['primary'],
                                   'forecast': {'r7': original, 'total_median': candidate}})
                if not subset:
                    raise ValueError('an original R7 date window is absent')
                paired = compare(subset, baseline='r7', candidate='total_median')
                metrics = {key: paired['paired'][key] for key in METRICS}
                if metrics['score_top3']['gained'] or metrics['score_top3']['lost']:
                    raise ValueError('ordering changed original three-score membership')
                scope[period] = {'registered': len(subset), 'switched': sum(row['switched'] for row in subset),
                                 **metrics}
                ledger.extend(subset)
            if sum(row['registered'] for row in scope.values()) != len(rows):
                raise ValueError('the chronological windows do not cover the original scope')
            net = [scope[p]['score_top1']['net_hits'] for p in ('same_season_check', 'next_season_check')]
            reports[league] = {'periods': scope, 'passes_historical_screen': min(net) >= 0 and max(net) > 0}
    if len({row['id'] for row in ledger}) != len(ledger) or len(ledger) != lock['payload']['original_fixtures']:
        raise ValueError('the full original R7 research denominator has changed')
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'verified.json', {'evidence': protocol['evidence'], 'protocol_freeze': lock['freeze_id'],
                                     'registered': len(ledger), 'leagues': reports})
    archive.put(out / 'fixtures.jsonl.gz', ledger)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.data_root, Path(__file__).resolve().parent, args.out)
