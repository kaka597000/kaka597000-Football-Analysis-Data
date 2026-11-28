"""Replay the later three-match assessment against the original research firsts."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from inter_first import archived
from prematch_sources import verified_prematch
from publication import validate_identity
from research.analysis_freeze import aware
from research_program.goal_state_study import write_new
from research_program.paired_kpi_inference import compare
from result_evidence import kickoff_bounds
from settlement import DIRECTIONS, LOCAL, SCORE_KEYS, load_window, locked_bindings, read
from settlement_additions import verified_window_results


def load(bundle, matches):
    root = bundle / 'evening-request-0144'
    market_root = bundle / 'overnight-market'
    sources = read(market_root / 'receipts.json')['fixtures']
    shortlist = archived(root / 'shortlist.json.gz')
    identity, body = shortlist['fixture'], shortlist['payload']
    cutoff, issued, schedule = (aware(identity['cutoff_at']), aware(shortlist['recorded_at']), aware(identity['kickoff_at']))
    selection = body['top3']
    requested = {'espn:' + mid for mid in body['filtered_universe']}
    slots = [slot['match_id'] for slot in selection]
    if (shortlist['stage'], shortlist['track'], shortlist['revision']) != ('prematch', 'top3-selection', 1):
        raise ValueError('the original later shortlist freeze is required')
    if (not cutoff <= issued < schedule or shortlist['selection_audit']['n'] != 3
            or len(requested) != len(body['filtered_universe']) or len(requested) != 5
            or requested != {mid for mid, f in matches.items() if aware(f['kickoff_at']) == schedule}
            or len(set(slots)) != len(slots) or not set(slots) <= requested
            or [slot['rank'] for slot in selection] != [1, 2, 3]):
        raise ValueError('scope, original ranking or pre-kickoff clock differs')
    for mid in requested:
        refs = sources[mid]
        verified_prematch(matches[mid], market_root.resolve(), [refs['espn'], refs['fotmob']], cutoff)
    result = {}
    for slot in selection:
        mid = slot['match_id']
        source = matches[mid]
        expected = sources[mid]
        directory = root / mid.removeprefix('espn:')
        manual, pair = (archived(directory / (arm + '.json.gz')) for arm in ('comprehensive', 'pair'))
        info = manual['payload']
        firsts = {arm: aware(record['recorded_at']) for arm, record in (('manual', manual), ('pair', pair))}
        original_order = [(item['provider'], item['source_url'], item['sha256'], item['captured_at'])
                          for item in (expected['espn'], expected['fotmob'])]
        for record in (manual, pair):
            current = record['fixture']
            timestamps = [(row['provider'], row['source_url'], row['sha256'], row['captured_at'])
                          for row in current['sources']]
            if (record['stage'] != 'prematch' or any(current[k] != source[k] for k in ('match_id', 'home', 'away', 'cohort'))
                    or aware(current['kickoff_at']) != schedule or sorted(timestamps) != sorted(original_order)
                    or not max(aware(ref[3]) for ref in timestamps) <= aware(current['cutoff_at']) <=
                    aware(record['recorded_at']) <= cutoff):
                raise ValueError('same-match reply source or cutoff changed')
        if (manual['track'], pair['track']) != ('comprehensive', 'current-test-pair'):
            raise ValueError('the pair and analyst tracks must retain their distinct roles')
        if (manual['record_sha256'] != slot['comprehensive_reference']['sha256']
                or pair['record_sha256'] != info['current_test_reference']['sha256']
                or firsts['pair'] > aware(manual['fixture']['cutoff_at'])
                or manual['selection_audit']['top3_ready'] is not True
                or slot['primary'] != info['primary'] or slot['wdl'] != info['wdl']
                or slot['total_direction'] != '观望' or slot['total_line'] is not None):
            raise ValueError('frozen advisory row, numerical reference or ranking differs')
        validate_identity(pair['payload'], pair['fixture'])
        first = source['first_issues']['R7']['forecast']
        arms = {'r7': {key: first[key] for key in SCORE_KEYS}, 'later_comprehensive': {
                         'primary': info['primary'], 'top3': info['displayed_scores'], 'wdl': DIRECTIONS[info['wdl']]}}
        for field, arm in (('current_model', 'later_current'), ('test_model', 'later_test')):
            pick = pair['payload'][field]
            arms[arm] = {'primary': pick['primary'], 'top3': [entry['score'] for entry in pick['top3']],
                         'wdl': DIRECTIONS.get(pick.get('wdl_direction'))}
        if any(len(set(arm['top3'])) != 3 or arm['primary'] != arm['top3'][0] for arm in arms.values()):
            raise ValueError('ordered exact scores must retain three distinct members')
        result[mid] = {'name': source['names'], 'cohort': source['cohort'], 'kickoff_at': source['kickoff_at'],
                       'comprehensive_revision': manual['revision'], 'paired_model_revision': pair['revision'],
                       'freeze_id': manual['freeze_id'], 'forecasts': arms}
    return shortlist, requested, result


def review(bundle, evidence, receipts, at):
    matches = load_window(bundle, locked_bindings(bundle))
    shortlist, requested, selected = load(bundle, matches)
    issued = aware(shortlist['recorded_at'])
    if not issued <= at <= datetime.now(timezone.utc):
        raise ValueError('the review cutoff must be real and follow the preserved revision')
    outcome = verified_window_results(matches, evidence, receipts, at)
    details, leagues = {}, defaultdict(list)
    for mid, value in selected.items():
        result = outcome[mid]
        start, _ = kickoff_bounds(result)
        eligible = result['actual'] is not None and start is not None and issued < aware(start)
        forecast = value['forecasts']['later_comprehensive']
        actual = result['actual'] if eligible else None
        actual_score = '-'.join(map(str, actual)) if eligible else None
        key = value['cohort']
        leagues[key].append({'id': mid, 'cohort': key, 'actual': actual, 'line': None,
                             'date': aware(value['kickoff_at']).astimezone(LOCAL).date().isoformat(),
                             'forecast': value['forecasts']})
        details[mid] = dict(value, actual=result['actual'], earliest_start=start, eligible=eligible,
                            exact_first_hit=actual_score == forecast['primary'] if eligible else None,
                            three_hit=actual_score in forecast['top3'] if eligible else None)
    by_league = {league: {arm: compare(rows, baseline='r7', candidate=arm)
                          for arm in ('later_comprehensive', 'later_current', 'later_test')}
                 for league, rows in leagues.items()}
    return {'freeze_id': shortlist['freeze_id'], 'issued_at': issued.isoformat(), 'original_registered': len(matches),
            'request_scope': sorted(requested), 'selected_ids_in_order': list(selected),
            'settled_selected': sum(row['eligible'] for row in details.values()), 'strict_market_eligible': 0,
            'independent_first_delivery_verified': 0, 'by_league': by_league, 'selected': details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('evidence-root', 'receipts', 'out'):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--at', required=True)
    args = parser.parse_args()
    write_new(args.out, review(Path(__file__).resolve().parent, args.evidence_root,
                               read(args.receipts), aware(args.at)))
