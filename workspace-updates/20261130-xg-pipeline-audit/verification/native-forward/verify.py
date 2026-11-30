"""Verify the positive control, locked current windows and byte-identical first issues."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def gz_rows(path):
    with gzip.open(path, 'rt') as handle:
        return [json.loads(line) for line in handle]


def run(source, study, snapshot, prospective):
    sys.path.insert(0, str(source))
    from scripts.issue_kpi_possession import _native_predictor, issue, read
    from scripts.kpi_possession_experiment import load_artifact
    model = load_artifact(study/'artifact.json', study/'protocol.json')
    panels = study/'inputs/market-panels'
    archived = next(r for r in gz_rows(study/'forecasts/supplementary.jsonl.gz')
                    if r['match_id'] == 'football-data:a74d4474914ece3a5e970458')
    inputs = gz_rows(panels/'supplementary-inputs.jsonl.gz')
    labels = {r['match_id']: r for r in gz_rows(panels/'supplementary-labels.jsonl.gz')}
    target = next(r for r in inputs if r['match_id'] == archived['match_id'])
    history = [{**r, **labels[r['match_id']]} for r in inputs
               if r['cohort'] == target['cohort'] and r['game_date'] < target['game_date']]
    selection_lock = read(study/'selection-lock.json')
    prepare = _native_predictor(history, model['eras']['early'], snapshot, selection_lock)
    predict, audit = prepare(target)
    positive = predict(target, {})
    assert positive['active_sides'] == archived['active_sides'] == 1
    assert positive['lambda_delta'] == archived['lambda_delta']
    assert len(audit['verified']) == 8 and len(audit['window_match_ids']) == 12
    report = {'schema': 'POS_NATIVE_INPUT_VERIFICATION_V1',
              'scope': 'Present-time offline wiring checks; no historical as-of certification or new issuance.',
              'source_files_sha256': {name: digest(source/name) for name in
                                      ('scripts/issue_kpi_possession.py', 'scripts/kpi_possession_native_input.py',
                                       'scripts/kpi_possession_statsbomb.py', 'scripts/kpi_possession_experiment.py')},
              'registered_file_sha256': {name: digest(study/name) for name in
                                         ('artifact.json', 'protocol.json', 'selection-lock.json',
                                          'forecasts/supplementary.jsonl.gz')},
              'positive': {'match_id': target['match_id'], 'cohort': target['cohort'], 'game_date': target['game_date'],
                           'active_sides': positive['active_sides'], 'route': positive['route'],
                           'lambda_delta': positive['lambda_delta'], 'sealed_lambda_delta': archived['lambda_delta'],
                           'native_input': audit},
              'negative': [], 'existing_first_issues': []}

    history_path = prospective/'canonical-history-2627.jsonl'
    canonical = [json.loads(s) for s in history_path.read_text().splitlines()]
    fixtures = read(prospective/'prepared-fixtures.json')
    prepare = _native_predictor(canonical, model['eras']['modern'], snapshot, selection_lock)
    all_ids = set()
    reasons = Counter()
    for fixture in fixtures:
        target = {k: fixture[k] for k in ('match_id', 'cohort', 'home_name', 'away_name')}
        target.update(game_date=fixture['kickoff_at'][:10], season='2627')
        predict, audit = prepare(target)
        prediction = predict(target, {})
        assert prediction['active_sides'] == 0 and not audit['verified']
        all_ids.update(audit['window_match_ids'])
        reasons.update(audit['reason_by_match'].values())
        report['negative'].append({'match_id': target['match_id'], 'active_sides': prediction['active_sides'],
                                   'reason_by_match': audit['reason_by_match'], 'observed_at': audit['observed_at']})
    assert len(fixtures) == 4 and len(all_ids) == 47 and reasons == {'NO_NATIVE_SEASON_IN_SNAPSHOT': 48}
    report['negative_summary'] = {'fixtures': len(fixtures), 'distinct_prior_matches': len(all_ids),
                                  'prior_match_reasons': dict(reasons), 'history_sha256': digest(history_path)}
    original = study/'forward-issuance'
    with TemporaryDirectory() as folder:
        clone = Path(folder)/'issuance'
        shutil.copytree(original, clone)
        result = issue(fixtures, artifact=study/'artifact.json', protocol=study/'protocol.json',
                       evidence_root=prospective, out=clone, universe=prospective/'registered-fixture-universe.json',
                       selection_lock=study/'selection-lock.json', history=history_path, statsbomb_cache=snapshot)
        assert result['frozen'] == 4
        for mid, record in result['matches'].items():
            file = record['record_file']
            assert (clone/file).read_bytes() == (original/file).read_bytes()
            report['existing_first_issues'].append({'match_id': mid, 'record_file': file,
                'recorded_at': record['recorded_at'], 'record_sha256': record['record_sha256'],
                'file_sha256': digest(original/file), 'byte_identical': True})
        report['original_plan_sha256'] = result['plan_sha256']
    report['verification_completed_at'] = datetime.now(timezone.utc).isoformat()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'study', 'snapshot', 'prospective'):
        parser.add_argument('--' + name, required=True, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), ensure_ascii=False, indent=2, allow_nan=False))
