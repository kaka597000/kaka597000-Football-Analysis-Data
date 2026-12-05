"""Verify the separate comprehensive firsts and their lineup sources."""

import gzip
from hashlib import sha256
import json
import unicodedata

from data_sources.research_supplement import home_away
from process_check import expected_goals
from research.analysis_freeze import aware, verify
from research_program.goal_state_study import sha
from result_evidence import endpoint, espn_event, fotmob, retained
from settlement import DIRECTIONS, read


HAMBURG = 'espn:401884722'
LEEDS = 'espn:401879227'
MANCHESTER = 'espn:401879226'
ANGERS = 'espn:401876394'
TORINO = 'espn:401874826'
STUTTGART = 'espn:401884726'
ELCHE = 'espn:401882793'
IPSWICH = 'espn:401878752'
FOLDERS = {'espn:401875081': 'frosinone-parma', 'espn:401884723': 'mainz-union',
           HAMBURG: 'hamburg-bayern', LEEDS: 'leeds-coventry', MANCHESTER: 'manchester-brentford',
           ANGERS: 'angers-lens', TORINO: 'torino-lazio', STUTTGART: 'stuttgart-frankfurt',
           ELCHE: 'elche-atletico', IPSWICH: 'ipswich-aston-villa'}
OWN_VENUE_PACKETS = {HAMBURG, LEEDS, MANCHESTER, ANGERS, TORINO, STUTTGART, ELCHE, IPSWICH}
ALIASES = {
    'espn:401884723': {
        'home': [('11', 'Ransford-Yeboah Königsdörffer', 'Ransford Königsdörffer')],
        'away': [('1', 'Frederik Ronnow', 'Frederik Rønnow')],
    },
    HAMBURG: {
        'home': [('11', 'Albert Grønbaek', 'Albert Grønbæk'),
                 ('38', 'Alexander Røssing-Lelesiit', 'Alexander Røssing')],
        'away': [('39', 'Bara Sapoko Ndiaye', 'Bara Ndiaye')],
    },
    ANGERS: {
        'home': [('17', 'Joseph Kalulu Kyatengwa', 'Joseph Kalulu')],
        'away': [('38', 'Mezian Soares', 'Mezian Mesloub')],
    },
    ELCHE: {
        'home': [('47', 'Javier Morcillo', 'Javi Morcillo')],
        'away': [('7', 'Lee Kang-In', 'Kang-In Lee')],
    },
    IPSWICH: {
        'home': [('7', 'Fatawu Issahaku', 'Abdul Fatawu')],
        'away': [('3', 'Victor Lindelöf', 'Victor Nilsson Lindelöf'),
                 ('47', 'Alysson', 'Alysson Edward')],
    },
}
SIDES = ('home', 'away')


def name_key(name):
    return ''.join(char for char in unicodedata.normalize('NFKD', name.casefold()) if char.isalnum())


def confirmed_lineups(fixture, root, receipts, at):
    sources = {ref['provider']: ref for ref in receipts}
    if len(receipts) != 2 or set(sources) != {'espn', 'fotmob'}:
        raise ValueError('two distinct lineup sources are required')
    binding = fixture['fotmob']
    mid, cohort = fixture['match_id'], fixture['cohort']
    endpoint(sources['espn']['source_url'], {'site.api.espn.com'},
             f'/apis/site/v2/sports/soccer/{cohort}/summary', 'event', mid.removeprefix('espn:'))
    endpoint(sources['fotmob']['source_url'], {'www.fotmob.com'},
             '/api/data/matchDetails', 'matchId', binding['match_id'])
    espn, fotmob = (json.loads(retained(root, sources[provider], at)[0]) for provider in ('espn', 'fotmob'))
    game = espn_event(fixture, espn)
    home_away(game['competitors'], fixture)
    espn_status = game['status']['type']
    general, header = fotmob['general'], fotmob['header']
    fm_status = header['status']
    lineup = fotmob['content']['lineup']
    ids = [binding[side + '_id'] for side in SIDES]
    if (espn_status['state'] != 'pre' or espn_status['completed'] is not False
            or general['gender'] != 'male' or str(general['matchId']) != binding['match_id']
            or str(general['leagueId']) != binding['league_id']
            or [str(general[side + 'Team']['id']) for side in SIDES] != ids
            or [str(team['id']) for team in header['teams']] != ids
            or aware(fm_status['utcTime']) != aware(general['matchTimeUTCDate'])
            or aware(fm_status['utcTime']) != aware(fixture['kickoff_at'])
            or any(fm_status[field] is not False for field in ('started', 'finished', 'cancelled'))
            or lineup['lineupType'] != 'standard' or str(lineup['matchId']) != binding['match_id']):
        raise ValueError('the lineup sources are not the bound prematch and confirmed squads')
    rosters = home_away(espn['rosters'], fixture)
    result = {}
    for side, side_id in zip(SIDES, ids):
        fm_team = lineup[side + 'Team']
        es = [p for p in rosters[side]['roster'] if p['starter'] is True]
        fm = fm_team['starters']
        espn_players = [p['athlete']['displayName'] for p in es]
        fm_players = [p['name'] for p in fm]
        aliases = ALIASES.get(mid, {}).get(side, [])
        if aliases or mid in OWN_VENUE_PACKETS:
            if sorted(p['jersey'] for p in es) != sorted(p['shirtNumber'] for p in fm):
                raise ValueError('starting jersey lists differ across sources')
        for jersey, espn_name, fm_name in aliases:
            if [(p['jersey'], p['athlete']['displayName']) for p in es if p['jersey'] == jersey] != [(jersey, espn_name)]:
                raise ValueError('known lineup alias does not match ESPN name and jersey')
            if [(p['shirtNumber'], p['name']) for p in fm if p['shirtNumber'] == jersey] != [(jersey, fm_name)]:
                raise ValueError('known lineup alias does not match FotMob name and jersey')
            fm_players[fm_players.index(fm_name)] = espn_name
        if (str(fm_team['id']) != side_id or len(espn_players) != 11 or len(fm_players) != 11
                or len({name_key(name) for name in espn_players}) != 11
                or sorted(map(name_key, espn_players)) != sorted(map(name_key, fm_players))):
            raise ValueError('starting eleven differs across sources')
        formations = {'espn': rosters[side]['formation'], 'fotmob': fm_team['formation']}
        if not all(isinstance(value, str) and value for value in formations.values()):
            raise ValueError('formation label is missing from a lineup source')
        agreed = formations['espn'] == formations['fotmob']
        result[side] = {'formation': formations['fotmob'] if agreed else None, 'players': espn_players}
        if not agreed:
            result[side]['provider_formations'] = formations
    return result


def same_venue_process(bundle, fixture, root, receipts, at):
    """Replay one retained same-venue league match on each side."""
    ref, = (ref for ref in receipts if ref['provider'] == 'fotmob')
    upcoming = json.loads(retained(root, ref, at)[0])
    spec = read(root / 'process.json')
    for index, side in enumerate(SIDES):
        row = spec[side]
        prior = row['prior_match_id']
        history, = (match for match in upcoming['content']['matchFacts']['teamForm'][index]
                    if match['linkToMatch'].rsplit('#', 1)[-1] == prior)
        path = (bundle / row['file']).resolve()
        expected_teams = [str(history[s]['id']) for s in SIDES]
        when = history['date']['utcTime']
        if (not path.is_relative_to(bundle.resolve()) or not history[side]['isOurTeam']
                or expected_teams[index] != fixture['fotmob'][side + '_id']
                or not aware(when) < aware(row['observed_at']) <= at):
            raise ValueError('the form source, chronology or venue differs')
        endpoint(row['source_url'], {'www.fotmob.com'}, '/api/data/matchDetails', 'matchId', prior)
        source = gzip.decompress(path.read_bytes())
        if sha256(source).hexdigest() != row['sha256']:
            raise ValueError('the form original response differs from its receipt')
        body = json.loads(source)
        previous = {'cohort': fixture['cohort'], 'kickoff_at': when,
                    'fotmob': {'match_id': prior, 'league_id': fixture['fotmob']['league_id'],
                               'home_id': expected_teams[0], 'away_id': expected_teams[1]}}
        score = fotmob(previous, body)
        goals = expected_goals(body)
        if (list(score) != row['score'] or list(goals) != row['xg_home_away']
                or [str(value) for value in score] != [history['tooltipText'][s + 'Score'] for s in SIDES]):
            raise ValueError('the process fields differ from the original match')
    return spec


def comprehensive_first(bundle, fixture, pair, *, as_of):
    mid = fixture['match_id']
    root = (bundle / 'comprehensive' / FOLDERS[mid]).resolve()
    if not root.exists():
        return None
    record = verify(json.loads(gzip.decompress((root / 'first.json.gz').read_bytes())))
    issued = aware(record['recorded_at'])
    if as_of < issued:
        return None
    identity, payload = record['fixture'], record['payload']
    at, kickoff = map(aware, (identity['cutoff_at'], fixture['kickoff_at']))
    receipts = read(root / 'receipts.json')
    process = root / 'process.json' if mid in OWN_VENUE_PACKETS else bundle / 'recent-process/verified.json'
    if (record['match_id'] != mid or record['stage'] != 'prematch' or record['track'] != 'comprehensive'
            or record['revision'] != 1 or record['previous_sha256'] is not None
            or record['evaluation_slot'] != 'FIRST_PREMATCH'
            or any(identity[key] != fixture[key] for key in ('match_id', 'cohort', 'home', 'away'))
            or aware(identity['kickoff_at']) != kickoff
            or not aware(pair['recorded_at']) <= at <= issued < kickoff
            or payload['current_test_reference']['sha256'] != pair['sha256']
            or payload['lineup_receipts_sha256'] != sha(root / 'receipts.json')
            or payload['recent_process_sha256'] != sha(process)
            or not record['selection_audit']['top3_ready']):
        raise ValueError('comprehensive first or input chronology differs from the registered fixture')
    if confirmed_lineups(fixture, root, receipts, at) != payload['lineup_evidence']['xi']:
        raise ValueError('confirmed lineup differs from the frozen comprehensive first')
    if mid in OWN_VENUE_PACKETS:
        same_venue_process(bundle, fixture, root, receipts, at)
    picks = payload['displayed_scores']
    if len(picks) != 3 or len(set(picks)) != 3 or picks[0] != payload['primary']:
        raise ValueError('the frozen comprehensive first requires three distinct ordered scores')
    return {'freeze_id': record['freeze_id'], 'sha256': record['record_sha256'],
            'recorded_at': record['recorded_at'],
            'forecast': {'primary': picks[0], 'top3': picks, 'wdl': DIRECTIONS[payload['wdl']]}}
