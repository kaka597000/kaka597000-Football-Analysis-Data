"""Screen a narrowly defined 0–1 candidate on the frozen R7 development archive."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from first_order import score_cell
from replay import verified_grids
from research.analysis_freeze import verify
from research_program import continuation_study as archive
from research_program import europe_score_dispersion as source
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from research_program.ucl_zero_goals import IDENTITY
from settlement import read


METRICS = ('score_top1', 'score_top3')


def score_cases(rows, grids, ratios):
    output = []
    for ref, grid in zip(rows, grids, strict=True):
        prior = ref['forecast']['candidate']
        original = prior['top3']
        cells = [score_cell(score) for score in original]
        focus = all(home >= 1 and home >= away for home, away in cells)
        away = float(grid[0, 1])
        first = float(grid[cells[0]])
        third = float(grid[cells[2]])
        third_change = focus and away > 0 and away >= ratios['third'] * third
        first_change = third_change and away >= ratios['primary'] * first
        covered = dict(prior, top3=[*original[:2], '0-1']) if third_change else prior
        promoted = dict(covered, primary='0-1', top3=['0-1', *original[:2]]) if first_change else covered
        output.append({**{key: ref[key] for key in IDENTITY},
                       'forecast': {'r7': prior, 'third': covered, 'primary': promoted},
                       'missing_home_zero_and_away_win': focus,
                       'third_changed': third_change, 'first_changed': first_change,
                       'cell_masses': {'0-1': round(away, 12), 'first': round(first, 12), 'third': round(third, 12)}})
    return output


def summarize(rows):
    selected = [item['actual'] for item in rows if item['missing_home_zero_and_away_win']]
    historical = {'registered': len(rows), 'condition_matches': len(selected),
                  'actual_0_1': sum(goals == [0, 1] for goals in selected),
                  'actual_other_away_clean_sheets': sum(home == 0 and away >= 2 for home, away in selected),
                  'actual_away_wins': sum(home < away for home, away in selected),
                  'third_changes': sum(row['third_changed'] for row in rows),
                  'first_changes': sum(row['first_changed'] for row in rows)}
    for arm in ('third', 'primary'):
        result = compare(rows, baseline='r7', candidate=arm)
        result = {metric: result['paired'][metric] for metric in METRICS}
        historical[arm] = result
    return historical


def run(data, bundle, out):
    work = bundle / 'away-clean-sheet'
    protocol = read(work / 'protocol.json')
    locked = verify(read(work / 'protocol-freeze.json'))
    previous = bundle / 'protocol.json'
    first_order = bundle / 'first-order/protocol.json'
    if (locked['payload']['protocol_sha256'] != sha(work / 'protocol.json')
            or protocol['archive_protocol_sha256'] != sha(previous)
            or protocol['first_order_protocol_sha256'] != sha(first_order)):
        raise ValueError('experimental protocol or original R7 source window differs')
    periods = protocol['windows']
    reports, ledger = {}, []
    with TemporaryDirectory(prefix='big5-away-clean-sheet-') as scratch:
        root = Path(scratch)
        for league, refs in read(previous)['archives'].items():
            league_dir = root / league
            for name, ref in refs.items():
                source.unpack(data, ref, league_dir / name)
            rows, grids = verified_grids(league_dir, league, periods['selection']['from'],
                                         periods['next_season_check']['before'])
            examples = score_cases(rows, grids, protocol['ratios'])
            scope = {}
            for name, span in periods.items():
                subset = [row for row in examples if span['from'] <= row['date'] < span['before']]
                if not subset:
                    raise ValueError('an original time slice is absent')
                scope[name] = summarize(subset)
                ledger.extend(dict(row, period=name) for row in subset)
            if sum(row['registered'] for row in scope.values()) != len(examples):
                raise ValueError('the development windows must cover every original case exactly once')
            result = {}
            for arm, key in (('third', 'score_top3'), ('primary', 'score_top1')):
                checks = {period: {metric: scope[period][arm][metric]['net_hits'] for metric in METRICS}
                          for period in ('same_season_check', 'next_season_check')}
                result[arm] = {'net_hits': checks, 'passes_historical_screen':
                               all(v >= 0 for row in checks.values() for v in row.values())
                               and any(row[key] > 0 for row in checks.values())}
            reports[league] = {'periods': scope, 'screens': result}
    if len({row['id'] for row in ledger}) != len(ledger) or len(ledger) != read(bundle / 'first-order/verified.json')['fixtures']:
        raise ValueError('development scope differs from the original complete archive')
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'verified.json', {'evidence': protocol['evidence'], 'protocol_freeze': locked['freeze_id'],
                                     'registered': len(ledger), 'leagues': reports})
    archive.put(out / 'fixtures.jsonl.gz', ledger)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.data_root, Path(__file__).resolve().parent, args.out)
