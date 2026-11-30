"""Verify the delivered evidence and print its xG training and POS activation funnels."""

import gzip
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    listed = set()
    for line in (ROOT / 'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        path = (ROOT / name).resolve()
        require(path.is_relative_to(ROOT) and name not in listed, f'invalid evidence path {name}')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, f'evidence changed: {name}')
        listed.add(name)
    archive = read('archive/archive-join-audit.json')
    with gzip.open(ROOT / 'archive/understat-team-xg-npxg.jsonl.gz', 'rt') as stream:
        rows = [json.loads(line) for line in stream]
    require(len({r['match_id'] for r in rows}) == len(rows) == archive['fit_fixtures'], 'fit identity mismatch')
    paired = [r for r in rows if r['status'] == 'accepted']
    require(len(paired) == archive['fit_understat_pairs'], 'Understat join count mismatch')
    for r in paired:
        for side, other in (('home', 'away'), ('away', 'home')):
            item = r[side]
            require(all(math.isfinite(item[k]) and item[k] >= 0 for k in ('xg', 'npxg')), 'invalid xG pair')
            require(abs(item['npxg'] - r[other]['npxga']) < 1e-5, 'oriented team npxG mismatch')
    overlay_path = ROOT / 'archive/verified-date-conflict-overlay.jsonl'
    overlay = [json.loads(line) for line in overlay_path.read_text().splitlines()]
    conflicts = {row['match_id'] for row in rows if row['status'] == 'date_disagreement'}
    require({row['match_id'] for row in overlay} == conflicts and len(overlay) == len(conflicts) == 8,
            'supplemental fixture identities differ from the original date conflicts')
    native_ids = [row['understat']['match_id'] for row in paired] + [str(row['understat_match_id']) for row in overlay]
    require(len(set(native_ids)) == len(native_ids) == 7230, 'duplicate or missing supplemental Understat match')
    for row in overlay:
        cutoff = datetime.fromisoformat(row['data_available_at'])
        evidence = [datetime.fromisoformat(row[field]) for field in
                    ('understat_observed_at', 'verification_sources_observed_at', 'cross_source_verified_at')]
        require(cutoff.tzinfo is not None and cutoff == max(evidence) and row['available_as_of_same_fixture'] is False,
                'supplemental identity predates its verification evidence')
    fit = read('verification/train-with-xg.json')['xg_training_preflight']['gated_fit']
    reject = read('verification/train-without-xg-rejection.json')['xg_training_preflight']
    require(fit['same_match_xg_pairs_postmatch_only'] == len(paired), 'raw pair count differs from trainer')
    require(2 * fit['both_teams_prior_xg_matches'] > fit['eligible_matches'], 'fit threshold did not pass')
    require(reject['status'] == 'INSUFFICIENT_PRIOR_XG_COVERAGE', 'missing-input run did not reject')
    active = read('active/active-xg-audit.json')['totals']
    scores = read('verification/pos-score-gates.json')['all']['panels']
    native = read('possession/possession_funnel.json')['panels']
    with gzip.open(ROOT / 'verification/pos-strict-results.json.gz', 'rt') as stream:
        strict = json.load(stream)['panels']
    for name in ('2025-26', '2026-27', 'certified_archive', 'supplementary'):
        counted = native[name]['node_4_values_and_n']['active_sides_per_target']
        triggered, total = counted['1'] + counted['2'], sum(counted.values())
        require((triggered, total) == (scores[name]['feature_triggered_matches'], scores[name]['total_matches']),
                f'{name} scorer and per-fixture trace disagree')
        group = strict[name]['all']
        require(('paired' in group) == bool(triggered), f'{name} comparison gate mismatch')
        print(f'{name}: POS {triggered}/{total}; fallback {scores[name]["fallback_routes"]}')
    print(f'Understat xG {len(paired)}/{len(rows)}; fit fixtures with bilateral prior xG '
          f'{fit["both_teams_prior_xg_matches"]}/{fit["eligible_matches"]}')
    print(f'Active ML-0.1 retained xG {active["active_test_xg_evidence_rows"]}/{active["unique_training_match_ids"]}')
    print(f'Additional verified date conflicts {len(overlay)}; remaining unmatched {len(rows) - len(native_ids)}')
    print(f'Verified {len(listed)} evidence files.')


if __name__ == '__main__':
    main()
