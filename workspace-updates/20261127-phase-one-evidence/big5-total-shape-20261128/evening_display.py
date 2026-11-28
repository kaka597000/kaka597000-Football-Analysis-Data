"""Replay the exact 20 local preview rows and the original recommended three."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from inter_first import archived
from research.analysis_freeze import aware
from research_program.goal_state_study import sha, write_new
from research_program.paired_kpi_inference import compare
from result_evidence import kickoff_bounds
from settlement import DIRECTIONS, load_window, locked_bindings, read
from settlement_additions import added_firsts, verified_window_results


SCORE_FIELDS = ('primary', 'top3', 'wdl')


def load_preview(bundle):
    root = bundle / 'evening-display'
    matches = load_window(bundle, locked_bindings(bundle))
    batch, top = (archived(root / file) for file in ('batch.json.gz', 'top3.json.gz'))
    recorded, selected_at = map(aware, (batch['recorded_at'], top['recorded_at']))
    local = ZoneInfo('Asia/Shanghai')
    start, end = aware('2026-11-28T00:00:00+08:00'), aware('2026-11-29T05:00:00+08:00')
    expected = [mid for mid, fixture in sorted(matches.items(), key=lambda item: (item[1]['kickoff_at'], item[0]))
                if start <= aware(fixture['kickoff_at']) < end]
    rows = batch['payload']['displayed_rows']
    if ([row['match_id'] for row in rows] != expected or batch['payload']['registered'] != len(expected)
            or batch['track'] != 'big-five-evening-displayed-evidence' or batch['stage'] != 'review'
            or batch['payload']['original_weekend_sha256'] != sha(bundle / 'weekend.json')
            or batch['payload']['top3_freeze_sha256'] != top['record_sha256']
            or not selected_at <= recorded):
        raise ValueError('the 20 preview rows differ from the frozen Beijing window')
    known = added_firsts(bundle, matches, at=recorded)
    chosen = {}
    for row in rows:
        mid = row['match_id']
        fixture = matches[mid]
        if row['basis'] == 'R7 research first':
            issue = fixture['first_issues']['R7']
        else:
            arm = {'Current first': 'Current', 'comprehensive first': '综合'}[row['basis']]
            issue = known[mid][arm]
        source = issue['forecast']
        values = {key: row[key] for key in SCORE_FIELDS}
        values['wdl'] = DIRECTIONS.get(values['wdl'], values['wdl'])
        if (row['freeze_sha256'] != issue['sha256'] or aware(issue['recorded_at']) > recorded
                or aware(row['kickoff_at']) != aware(fixture['kickoff_at'])
                or values != {key: source[key] for key in SCORE_FIELDS}
                or len(set(values['top3'])) != 3 or values['primary'] != values['top3'][0]):
            raise ValueError('a preview row differs from its real first record')
        chosen[mid] = values
    shortlist = top['payload']['top3']
    ids = [slot['match_id'] for slot in shortlist]
    if (top['track'] != 'top3-selection' or top['stage'] != 'prematch'
            or len(ids) != 3 or len(set(ids)) != 3
            or [slot['rank'] for slot in shortlist] != [1, 2, 3]
            or not top['selection_audit']['n'] == len(ids) or any(mid not in chosen for mid in ids)
            or not selected_at < aware(top['fixture']['kickoff_at']) ==
            min(aware(matches[mid]['kickoff_at']) for mid in ids)):
        raise ValueError('selected three differ from the original eligible listing')
    for slot in shortlist:
        mid = slot['match_id']
        issue = known[mid]['综合']
        if (slot['comprehensive_reference']['sha256'] != issue['sha256']
                or aware(issue['recorded_at']) > selected_at
                or slot['primary'] != chosen[mid]['primary'] or DIRECTIONS[slot['wdl']] != chosen[mid]['wdl']
                or slot['total_line'] is not None or slot['total_direction'] != '观望'):
            raise ValueError('selected slot differs from the original comprehensive first')
    return matches, chosen, ids, recorded, local


def replay(bundle, evidence_root, receipts, at):
    matches, chosen, ids, recorded, local = load_preview(bundle)
    if not recorded <= at <= datetime.now(timezone.utc):
        raise ValueError('preview review needs a real cutoff after the local freeze')
    outcome = verified_window_results(matches, evidence_root, receipts, at)
    rows, fixtures, excluded = {}, {}, []
    for mid, selected in chosen.items():
        source = matches[mid]
        actual = outcome[mid]
        clock = actual['actual_kickoff_at']
        earliest, latest = kickoff_bounds(actual)
        eligible = actual['actual'] is not None and earliest is not None and recorded < aware(earliest)
        if latest and aware(latest) <= recorded:
            excluded.append(mid)
        baseline = source['first_issues']['R7']['forecast']
        rows[mid] = {'id': mid, 'cohort': source['cohort'], 'line': None,
                     'date': aware(source['kickoff_at']).astimezone(local).date().isoformat(),
                     'actual': actual['actual'] if eligible else None,
                     'forecast': {'r7': {k: baseline[k] for k in SCORE_FIELDS}, 'preview': selected}}
        fixtures[mid] = {'actual': actual['actual'], 'actual_kickoff_at': clock, 'eligible': eligible}
        if 'kickoff_window' in actual:
            fixtures[mid]['kickoff_window'] = actual['kickoff_window']
    group = {league: compare([row for row in rows.values() if row['cohort'] == league],
                             baseline='r7', candidate='preview')
             for league in sorted({row['cohort'] for row in rows.values()})}
    top = {mid: {**fixtures[mid],
                'first_hit': (('-'.join(map(str, rows[mid]['actual'])) == chosen[mid]['primary'])
                              if fixtures[mid]['eligible'] else None),
                'three_hit': (('-'.join(map(str, rows[mid]['actual'])) in chosen[mid]['top3'])
                              if fixtures[mid]['eligible'] else None)}
           for mid in ids}
    selected_comparison = compare([rows[mid] for mid in ids], baseline='r7', candidate='preview')
    return {'scope': 'LOCAL_PREVIEW_INDEPENDENT_DELIVERY_UNCERTIFIED', 'registered': len(chosen),
            'official_display_eligible': 0, 'local_frozen_at': recorded.isoformat(),
            'already_started_at_local_freeze': excluded,
            'local_verified_finals': sum(row['eligible'] for row in fixtures.values()),
            'strict_market_eligible': 0, 'by_league': group, 'selected_ids_in_order': ids,
            'selected': top, 'selected_comparison': selected_comparison, 'fixtures': fixtures}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('evidence-root', 'receipts', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--at', required=True)
    args = parser.parse_args()
    write_new(args.out, replay(Path(__file__).resolve().parent, args.evidence_root,
                               read(args.receipts), aware(args.at)))
