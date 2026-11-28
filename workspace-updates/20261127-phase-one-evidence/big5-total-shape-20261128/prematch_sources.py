"""Verify public prematch summaries against a previously locked fixture."""

import json

from data_sources.research_supplement import home_away
from research.analysis_freeze import aware
from result_evidence import endpoint, espn_event, retained


def verify_espn_prematch(fixture, body, source_url):
    event = fixture['match_id'].removeprefix('espn:')
    endpoint(source_url, {'site.api.espn.com'},
             f"/apis/site/v2/sports/soccer/{fixture['cohort']}/summary", 'event', event)
    game = espn_event(fixture, body)
    home_away(game['competitors'], fixture)
    status = game['status']['type']
    if status['state'] != 'pre' or status['completed'] is not False:
        raise ValueError('ESPN must show the registered upcoming fixture')


def verified_prematch(fixture, root, receipts, cutoff):
    sources = {ref['provider']: ref for ref in receipts}
    kickoff = aware(fixture['kickoff_at'])
    if len(receipts) != 2 or set(sources) != {'espn', 'fotmob'} or cutoff >= kickoff:
        raise ValueError('two original source receipts before kickoff are required')
    for ref in receipts:
        if (ref['match_id'] != fixture['match_id']
                or not aware(ref['requested_at']) <= aware(ref['captured_at']) <= cutoff):
            raise ValueError('receipt identity or prematch clock differs')
    binding = fixture['fotmob']
    endpoint(sources['fotmob']['source_url'], {'www.fotmob.com'},
             '/api/data/matchDetails', 'matchId', binding['match_id'])
    espn, fotmob = (json.loads(retained(root, sources[provider], cutoff)[0]) for provider in ('espn', 'fotmob'))
    verify_espn_prematch(fixture, espn, sources['espn']['source_url'])
    general, header = fotmob['general'], fotmob['header']
    fm_status = header['status']
    ids = [binding[side + '_id'] for side in ('home', 'away')]
    if (general['gender'] != 'male' or str(general['matchId']) != binding['match_id']
            or str(general['leagueId']) != binding['league_id']
            or [str(general[side + 'Team']['id']) for side in ('home', 'away')] != ids
            or [str(team['id']) for team in header['teams']] != ids
            or aware(fm_status['utcTime']) != aware(general['matchTimeUTCDate'])
            or aware(fm_status['utcTime']) != kickoff
            or any(fm_status[field] is not False for field in ('started', 'finished', 'cancelled'))):
        raise ValueError('ESPN and FotMob must match the bound upcoming fixture and status')
    return espn, fotmob
