"""Verify the remaining calendar and the separately requested Norway live match."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from research.analysis_freeze import aware, verify
from research_program.goal_state_study import write_new


ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT.parent / 'big5-total-shape-20261128'
sys.path.insert(0, str(BUNDLE))
from result_evidence import retained
from settlement import load_window, locked_bindings, read


def build():
    sources = read(ROOT / 'receipts.json')
    at = max(aware(ref['captured_at']) for ref in sources.values())
    if at > datetime.now(timezone.utc):
        raise ValueError('future response')
    bodies = {name: json.loads(retained(ROOT, ref, at)[0]) for name, ref in sources.items()}
    scope = load_window(BUNDLE, locked_bindings(BUNDLE))
    closed = read(BUNDLE / 'final-evening-20/verified.json')['final_fixtures']
    remaining = {}
    for mid in scope.keys() - closed.keys():
        row = scope[mid]
        field = 'calendar-' + row['cohort']
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{row['cohort']}/scoreboard?dates=20261129"
        if sources[field]['source_url'] != url:
            raise ValueError('incorrect calendar source')
        event, = (e for e in bodies[field]['events'] if 'espn:' + str(e['id']) == mid)
        game, = event['competitions']
        sides = {t['homeAway']: 'espn:' + t['team']['id'] for t in game['competitors']}
        status = game['status']['type']
        if (sides != {s: row[s] for s in ('home', 'away')} or aware(event['date']) != aware(row['kickoff_at'])
                or status['name'] != 'STATUS_SCHEDULED' or status['state'] != 'pre' or status['completed']
                or aware(sources[field]['captured_at']) >= aware(event['date'])):
            raise ValueError('fixture identity, pregame state or clock differs')
        remaining[mid] = dict(names=row['names'], cohort=row['cohort'], kickoff_at=event['date'], source=field)

    espn = bodies['norway-espn-final']
    fm, live = (bodies[name] for name in ('norway-fotmob-final', 'norway-fotmob-live'))
    game, = espn['header']['competitions']
    sides = {r['homeAway']: r for r in game['competitors']}
    issue = verify(read(ROOT / 'norway-research-first.json'))
    if (issue['stage'] != 'prematch' or issue['match_id'] != 'espn:' + game['id']
            or not aware(issue['recorded_at']) < aware(game['date'])
            or espn['header']['league']['slug'] != 'nor.1'
            or espn['format']['regulation']['periods'] != 2 or espn['format']['regulation']['clock'] != 2700
            or game['status']['type']['name'] != 'STATUS_FULL_TIME' or not game['status']['type']['completed']):
        raise ValueError('Norway competition, issue or regulation result differs')
    for item in (fm, live):
        teams = item['header']['teams']
        if (str(item['general']['matchId']) != '5105059' or item['general']['leagueId'] != 59
                or [t['name'] for t in teams] != [sides[s]['team']['displayName'] for s in ('home', 'away')]
                or aware(item['general']['matchTimeUTCDate']) != aware(game['date'])):
            raise ValueError('Norway live and final documents must identify the same game')
    lines = [sides[s]['linescores'] for s in ('home', 'away')]
    actual = [int(sides[s]['score']) for s in ('home', 'away')]
    status, observed = fm['header']['status'], live['header']['status']
    if (not status['finished'] or status['reason']['short'] != 'FT' or status['awarded'] or status['cancelled']
            or status.get('whoLostOnPenalties') or any(v for k, v in status['halfs'].items() if 'extra' in k.lower())
            or not all(len(v) == 2 for v in lines)
            or actual != [sum(int(half['displayValue']) for half in h) for h in lines]
            or [r['score'] for r in fm['header']['teams']] != actual
            or observed['finished'] or not observed['started'] or observed['scoreStr'].replace(' ', '') != '1-0'):
        raise ValueError('Norway live state or regulation score conflict')
    return dict(
        pending_weekend=dict(sorted(remaining.items(), key=lambda x: (x[1]['kickoff_at'], x[0]))),
        norway=dict(match_id=issue['match_id'], scheduled=game['date'], live_observed=sources['norway-fotmob-live']['captured_at'],
                    live_clock=observed['liveTime']['long'], live_score=observed['scoreStr'],
                    half=[int(h[0]['displayValue']) for h in lines], final=actual,
                    independent_live_pick_receipt=False, research_first_id=issue['freeze_id'],
                    research_firsts=issue['payload']['forecasts']),
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    write_new(parser.parse_args().out, build())
