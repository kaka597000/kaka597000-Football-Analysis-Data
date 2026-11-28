"""Replay Inter–Genoa's actual firsts and their differently timed sources."""

import gzip
from hashlib import sha256
import json
from pathlib import Path

from prematch_sources import verify_espn_prematch
from process_check import expected_goals
from publication import validate_identity
from research.analysis_freeze import aware, verify
from result_evidence import endpoint, fotmob, retained
from settlement import DIRECTIONS, read


INTER = 'espn:401874977'


def archived(path):
    return verify(json.loads(gzip.decompress(path.read_bytes())))


def first_record(root, path, fixture, track):
    record = archived(root / path)
    identity = record['fixture']
    at, issued, kickoff = map(aware, (identity['cutoff_at'], record['recorded_at'], fixture['kickoff_at']))
    if (record['match_id'] != INTER or record['track'] != track or record['stage'] != 'prematch'
            or record['evaluation_slot'] != 'FIRST_PREMATCH' or record['revision'] != 1
            or record['previous_sha256'] is not None
            or any(identity[k] != fixture[k] for k in ('match_id', 'cohort', 'home', 'away'))
            or aware(identity['kickoff_at']) != kickoff or not at <= issued < kickoff):
        raise ValueError('Inter source is outside the registered first-issue fixture')
    return record, at, issued


def score_issue(record, primary, top3, direction):
    if len(top3) != 3 or len(set(top3)) != 3 or top3[0] != primary:
        raise ValueError('the original first requires three distinct ordered scores')
    return {'freeze_id': record['freeze_id'], 'sha256': record['record_sha256'],
            'recorded_at': record['recorded_at'],
            'forecast': {'primary': primary, 'top3': top3, 'wdl': DIRECTIONS.get(direction)}}


def inter_firsts(bundle, fixture, as_of):
    root = (bundle / 'evening-display/inter-genoa').resolve()
    if not root.exists():
        return {}
    pair, at, issued = first_record(root, 'pair.json.gz', fixture, 'current-test-pair')
    if as_of < issued:
        return {}
    espn, fm = sorted(read(root / 'receipts.json'), key=lambda item: item['provider'])
    if (espn['provider'], fm['provider']) != ('espn', 'fotmob') or any(ref['match_id'] != INTER for ref in (espn, fm)):
        raise ValueError('Inter source receipts differ from the original fixture')
    espn_raw = retained(root, espn, at)[0]
    fm_raw = retained(root, fm, at)[0]
    verify_espn_prematch(fixture, json.loads(espn_raw), espn['source_url'])
    document = json.loads(fm_raw)
    binding = fixture['fotmob']
    general, header = document['general'], document['header']
    status = header['status']
    endpoint(fm['source_url'], {'www.fotmob.com'}, '/api/data/matchDetails', 'matchId', binding['match_id'])
    if (str(general['matchId']) != binding['match_id'] or str(general['leagueId']) != binding['league_id']
            or general['gender'] != 'male' or [str(team['id']) for team in header['teams']] !=
            [binding['home_id'], binding['away_id']]
            or aware(general['matchTimeUTCDate']) != aware(status['utcTime'])
            or aware(status['utcTime']) != aware(fixture['kickoff_at'])
            or any(status[key] is not False for key in ('started', 'finished', 'cancelled'))):
        raise ValueError('the Inter FotMob fixture or status differs from its registration')
    source, = pair['fixture']['sources']
    if (source['sha256'], source['source_url'], source['captured_at'], source['query_time']) != (
            fm['sha256'], fm['source_url'], fm['captured_at'], fm['requested_at']):
        raise ValueError('Inter numeric input did not use the original FotMob request')
    validate_identity(pair['payload'], pair['fixture'])
    arms = {}
    for arm, name in (('Current', 'current_model'), ('Test', 'test_model')):
        model = pair['payload'][name]
        arms[arm] = score_issue(pair, model['primary'], [row['score'] for row in model['top3']],
                                model.get('wdl_direction'))
    complete, cutoff, signed = first_record(root, 'first.json.gz', fixture, 'comprehensive')
    if as_of < signed:
        return arms
    payload = complete['payload']
    context = payload['source_context']
    if (cutoff < issued or payload['current_test_reference']['sha256'] != pair['record_sha256']
            or context['espn_sha256'] != espn['sha256'] or context['current_fotmob_sha256'] != fm['sha256']
            or payload['lineup_status'] != 'PREDICTED' or document['content']['lineup']['lineupType'] != 'predicted'
            or not complete['selection_audit']['top3_ready']):
        raise ValueError('the Inter comprehensive first changed its source or lineup status')
    home, away = context['historical_xg']
    for side, reference, form in zip(('home', 'away'), (home, away), document['content']['matchFacts']['teamForm']):
        name = Path(reference['path']).stem
        mid = name.removeprefix('match-')
        raw = gzip.decompress((root / (name + '.json.gz')).read_bytes())
        if sha256(raw).hexdigest() != reference['sha256']:
            raise ValueError('Inter historical xG differs from its signed source')
        prior, = (row for row in form if row['linkToMatch'].rsplit('#', 1)[-1] == mid)
        kickoff = prior['date']['utcTime']
        if (not prior[side]['isOurTeam'] or str(prior[side]['id']) != binding[side + '_id']
                or aware(kickoff) >= cutoff):
            raise ValueError('the Inter historical xG context differs in team, venue or timing')
        body = json.loads(raw)
        fotmob({'cohort': fixture['cohort'], 'kickoff_at': kickoff,
                'fotmob': {'match_id': mid, 'league_id': binding['league_id'],
                           'home_id': str(prior['home']['id']), 'away_id': str(prior['away']['id'])}}, body)
        expected_goals(body)
    arms['综合'] = score_issue(complete, payload['primary'], payload['displayed_scores'], payload['wdl'])
    return arms
