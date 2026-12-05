"""Settle the original weekend with additional local Current/Test firsts."""

import argparse
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path

from comprehensive_evidence import FOLDERS, comprehensive_first
from inter_first import INTER, inter_firsts
from prematch_sources import verified_prematch, verify_espn_prematch
from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from result_evidence import kickoff_bounds, verify_results
from settlement import DIRECTIONS, first_opening, grade, load_window, locked_bindings, read


def verified_window_results(fixtures, root, receipts, at):
    outcomes = verify_results(fixtures, root, receipts, at)
    for outcome in outcomes.values():
        _, start = kickoff_bounds(outcome)
        if start:
            limit = aware(start) + timedelta(minutes=90)
            finals = outcome['final_receipts']
            qualified = [ref for ref in finals if aware(ref['captured_at']) >= limit]
            if len(qualified) != len(finals):
                outcome['withheld_final_receipts'] = [ref for ref in finals if aware(ref['captured_at']) < limit]
                outcome['final_receipts'] = qualified
                scores = {tuple(ref['regulation_score']) for ref in qualified}
                sources = {ref['provider'] for ref in qualified}
                outcome['both_providers'] = len(scores) == 1 and sources == {'espn', 'fotmob'}
                outcome['actual'] = list(next(iter(scores))) if len(scores) == 1 else None
                outcome['result_sources'] = sorted(sources)
                issues = set(outcome['issues']) - {'conflicting regulation scores'}
                issues.add('final receipt before 90 minutes of verified actual kickoff')
                if len(scores) > 1:
                    issues.add('conflicting regulation scores')
                outcome['issues'] = sorted(issues)
        if outcome['actual'] is not None and not outcome['both_providers']:
            outcome['actual'] = None
            outcome['issues'] = sorted({*outcome['issues'], 'awaiting independent regulation score'})
    return outcomes


def source_identity(row):
    return row['source_url'], row.get('sha256') or row['raw_sha256'], row.get('captured_at') or row['query_time']


def model_firsts(bundle, root, fixtures, old, *, at, require_source_provenance=False):
    if not root.exists():
        return {}
    lock = verify(read(root / 'native-firsts-freeze.json'))
    locked_at = aware(lock['recorded_at'])
    if at < locked_at:
        return {}
    source = root / 'native-firsts.json'
    spec = read(source)
    if (lock['stage'] != 'prematch' or lock['payload']['weekend_freeze_sha256'] != old['record_sha256']
            or lock['payload']['native_firsts_sha256'] != sha(source)
            or lock['payload']['first_pairs'] != len(spec) or spec.keys() - fixtures.keys()):
        raise ValueError('native first references differ from their registered addition')
    additions = {}
    for mid, data in spec.items():
        raw = bundle / data['raw_receipt']
        original = data['receipt']
        if sha(raw) != data['receipt_archive_sha256']:
            raise ValueError('retained pair archive checksum differs')
        record = verify(json.loads(gzip.decompress(raw.read_bytes())))
        fixture, expected = record['fixture'], fixtures[mid]
        if (mid in additions or record['record_sha256'] != original['sha256']
                or record['freeze_id'] != original['freeze_id'] or record['recorded_at'] != original['recorded_at']
                or record['stage'] != 'prematch' or record['track'] != 'current-test-pair' or record['revision'] != 1
                or record['evaluation_slot'] != 'FIRST_PREMATCH' or record['previous_sha256'] is not None
                or any(fixture[k] != expected[k] for k in ('match_id', 'cohort', 'home', 'away'))
                or aware(fixture['kickoff_at']) != aware(expected['kickoff_at'])
                or not aware(fixture['cutoff_at']) <= aware(record['recorded_at'])
                <= locked_at < aware(expected['kickoff_at'])):
            raise ValueError('added Current/Test first differs from fixed fixture or chronology')
        provenance = data.get('source_provenance')
        if require_source_provenance and provenance not in ('DUAL_RECEIPTS', 'ESPN_QUERY_CLOCK'):
            raise ValueError('new first-issue evidence requires explicit clock provenance')
        count = 1 if provenance == 'ESPN_QUERY_CLOCK' else 2
        stored_sources = {source_identity(item) for item in fixture['sources']}
        source_receipts = {source_identity(item) for item in data['sources']}
        if stored_sources != source_receipts or len(source_receipts) != count or len(data['sources']) != count:
            raise ValueError('additional pair source identities differ from its freeze')
        for item in data['sources']:
            path = bundle / item['file']
            observed = source_identity(item)[2]
            body = gzip.decompress(path.read_bytes())
            if (sha(path) != item['archive_sha256']
                    or sha256(body).hexdigest() != item['sha256']
                    or aware(observed) > aware(fixture['cutoff_at'])):
                raise ValueError('additional pair source bytes or cutoff differ')
            if provenance == 'ESPN_QUERY_CLOCK':
                verify_espn_prematch(expected, json.loads(body), item['source_url'])
        if provenance == 'DUAL_RECEIPTS':
            sources = [dict(item, path=item['file']) for item in data['sources']]
            verified_prematch(expected, bundle.resolve(), sources, aware(fixture['cutoff_at']))
        arms = {}
        reference = {'freeze_id': record['freeze_id'], 'sha256': record['record_sha256'],
                     'recorded_at': record['recorded_at']}
        for arm, field in (('Current', 'current_model'), ('Test', 'test_model')):
            pick = record['payload'][field]
            frozen = pick['primary'], [item['score'] for item in pick['top3']]
            display = data['arms'][field]
            if (len(frozen[1]) != 3 or len(set(frozen[1])) != 3 or frozen[0] != frozen[1][0]
                    or (display['primary'], display['top3']) != frozen or display['status'] != pick['recommendation_status']
                    or display['line_available'] != (pick['total'] is not None)):
                raise ValueError('display values differ from the added original model pair')
            arms[arm] = dict(reference, forecast={'primary': frozen[0], 'top3': frozen[1],
                                                 'wdl': DIRECTIONS.get(pick.get('wdl_direction'))})
        additions[mid] = arms
    return additions


def added_firsts(bundle, fixtures, *, at):
    old = verify(read(bundle / 'weekend-freeze.json'))
    additions = first_opening(bundle, fixtures)
    for name in ('first-order', 'native-coverage', 'native-coverage-germany', 'native-coverage-malaga',
                 'native-coverage-late-night', 'native-coverage-0345', 'native-coverage-sunday'):
        native = model_firsts(bundle, bundle / name, fixtures, old, at=at,
                              require_source_provenance=name != 'first-order')
        if additions.keys() & native.keys():
            raise ValueError('an additional pair would overwrite a previous first issue')
        additions.update(native)
    for mid in FOLDERS.keys() & additions.keys():
        comprehensive = comprehensive_first(bundle, fixtures[mid], additions[mid]['Current'], as_of=at)
        if comprehensive:
            additions[mid]['综合'] = comprehensive
    if INTER in fixtures:
        inter = inter_firsts(bundle, fixtures[INTER], at)
        if inter:
            if INTER in additions:
                raise ValueError('Inter firsts would replace a previous pair')
            additions[INTER] = inter
    return additions


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('evidence-root', 'receipts', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--at', required=True)
    args = parser.parse_args()
    at = aware(args.at)
    if at > datetime.now(timezone.utc):
        raise ValueError('review cutoff must be an actual time')
    bundle = Path(__file__).resolve().parent
    lock = verify(read(bundle / 'first-order/native-firsts-freeze.json'))
    if at < aware(lock['recorded_at']):
        raise ValueError('review cutoff predates the registered native first additions')
    fixtures = load_window(bundle, locked_bindings(bundle))
    verified = verified_window_results(fixtures, args.evidence_root, read(args.receipts), at)
    write_new(args.out, grade(fixtures, verified, added_firsts(bundle, fixtures, at=at)))
