"""Test one prespecified promotion within the original R7 three scores."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from result_evidence import kickoff_bounds
from settlement import LOCAL, SCORE_KEYS, load_window, locked_bindings, read
from settlement_additions import added_firsts, verified_window_results


def plan(bundle, at):
    folder = bundle / 'paired-first-agreement'
    path = folder / 'protocol.json'
    protocol = read(path)
    receipt = verify(read(folder / 'protocol-freeze.json'))
    registration = verify(read(bundle / 'weekend-freeze.json'))
    if (receipt['payload']['protocol_sha256'] != sha(path)
            or protocol['implementation_sha256'] != sha(Path(__file__))
            or protocol['original_registration_sha256'] != registration['record_sha256']
            or protocol['cutoff_at'] != at.isoformat()
            or not at <= aware(receipt['recorded_at']) <= datetime.now(timezone.utc)):
        raise ValueError('the original match population or experiment protocol differs')
    fixtures = load_window(bundle, locked_bindings(bundle))
    pairs = added_firsts(bundle, fixtures, at=at)
    selected, excluded, counts = {}, {}, defaultdict(Counter)
    for mid, fixture in fixtures.items():
        kickoff = aware(fixture['kickoff_at'])
        if kickoff <= at:
            excluded[mid] = 'PAST_PLANNED_KICKOFF_AT_REGISTRATION'
            continue
        day = kickoff.astimezone(timezone.utc).date().isoformat()
        window, = (name for name, span in protocol['windows'].items() if span['from'] <= day < span['before'])
        first = fixture['first_issues']['R7']
        current, test = (pairs[mid][arm] for arm in ('Current', 'Test'))
        if (current['sha256'] != test['sha256'] or not aware(current['recorded_at']) <= at < kickoff
                or aware(first['recorded_at']) > at):
            raise ValueError('the two previously observed model results and R7 must be pre-cutoff')
        baseline = {key: first['forecast'][key] for key in SCORE_KEYS}
        original = baseline['top3']
        heads = [current['forecast']['primary'], test['forecast']['primary']]
        if len(original) != 3 or len(set(original)) != 3 or baseline['primary'] != original[0]:
            raise ValueError('R7 must retain its original ordered three scores')
        promoted = heads[0] if heads[0] == heads[1] and heads[0] in original else original[0]
        candidate = dict(baseline, primary=promoted, top3=[promoted, *(s for s in original if s != promoted)])
        switched = promoted != original[0]
        selected[mid] = {'window': window, 'cohort': fixture['cohort'], 'names': fixture['names'],
                         'kickoff_at': fixture['kickoff_at'], 'r7_first_sha256': first['sha256'],
                         'paired_models_first_sha256': current['sha256'], 'current_and_test_primary': heads,
                         'switched': switched, 'forecast': {'r7': baseline, 'paired_agreement': candidate}}
        stats = counts[window, fixture['cohort']]
        stats['eligible'] += 1
        stats['switches'] += switched
    if (selected.keys() & excluded.keys() or set(selected) | set(excluded) != fixtures.keys()
            or not at < min(aware(row['kickoff_at']) for row in selected.values())
            or set(window for window, _ in counts) != protocol['windows'].keys()):
        raise ValueError('the two disjoint prospective time windows must preserve every original fixture')
    return {'scope': 'PROSPECTIVE_FIRST_SCORE_ORDERING_ONLY', 'cutoff_at': at.isoformat(),
            'registered': len(fixtures), 'original_registration_sha256': registration['record_sha256'],
            'windows': {window: {league: count for (group, league), count in sorted(counts.items()) if group == window}
                        for window in protocol['windows']}, 'eligible': len(selected), 'fixtures': selected,
            'excluded': excluded}


def settle(bundle, packet, receipts, at):
    folder = bundle / 'paired-first-agreement'
    path = folder / 'forward.json'
    lock = verify(read(folder / 'forward-freeze.json'))
    issued, cutoff = aware(lock['recorded_at']), aware(packet['cutoff_at'])
    if (lock['stage'] != 'prematch' or sha(path) != lock['payload']['forward_sha256'] or packet != read(path)
            or not cutoff <= issued < min(aware(row['kickoff_at']) for row in packet['fixtures'].values())
            or not issued <= at <= datetime.now(timezone.utc)):
        raise ValueError('use the original prospective packet and a real subsequent observation')
    fixtures = load_window(bundle, locked_bindings(bundle))
    outcomes = verified_window_results(fixtures, bundle, receipts, at)
    original_counts = Counter(fixture['cohort'] for fixture in fixtures.values())
    rows, details = defaultdict(list), {}
    for mid, fixture in packet['fixtures'].items():
        outcome = outcomes[mid]
        earliest, _ = kickoff_bounds(outcome)
        valid = outcome['actual'] is not None and earliest is not None and issued < aware(earliest)
        rows[fixture['window'], fixture['cohort']].append({'id': mid, 'cohort': fixture['cohort'], 'line': None,
            'date': aware(fixture['kickoff_at']).astimezone(LOCAL).date().isoformat(),
            'actual': outcome['actual'] if valid else None, 'forecast': fixture['forecast']})
        details[mid] = {'actual': outcome['actual'], 'eligible_final': valid, 'earliest_start': earliest}
    reports = defaultdict(dict)
    for (window, league), samples in rows.items():
        switched = [row for row in samples if packet['fixtures'][row['id']]['switched']]
        paired = compare(samples, baseline='r7', candidate='paired_agreement')
        if any(paired['paired'][key]['net_hits'] for key in ('score_top3', 'wdl')):
            raise ValueError('agreement reordered the original scores or outcome')
        reports[window][league] = {'original_registered': original_counts[league],
                                   'eligible': len(samples), 'finals': sum(row['actual'] is not None for row in samples),
                                   'switches': len(switched), 'all': paired,
                                   'switched': compare(switched, baseline='r7', candidate='paired_agreement') if switched else None}
    return {'freeze_id': lock['freeze_id'], 'registered': packet['registered'], 'eligible': packet['eligible'],
            'strict_market_eligible': 0, 'windows': dict(reports), 'fixture_evidence': details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--at')
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parent
    cutoff = aware(read(bundle / 'paired-first-agreement/protocol.json')['cutoff_at'])
    result = plan(bundle, cutoff)
    if bool(args.receipts) != bool(args.at):
        parser.error('supply both result receipts and review time')
    if args.receipts:
        result = settle(bundle, result, read(args.receipts), aware(args.at))
    write_new(args.out, result)
