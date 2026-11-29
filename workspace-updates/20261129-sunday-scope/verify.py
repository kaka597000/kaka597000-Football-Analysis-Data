"""Verify the issued records, tournament coverage, and original source/price bytes offline."""
from collections import Counter
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import gzip
import json

ROOT = Path(__file__).resolve().parent

def load(path):
    return json.loads((ROOT / path).read_bytes())

def dt(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    assert stamp.utcoffset() is not None
    return stamp

def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(encoded.encode('utf-8')).hexdigest()

@lru_cache(maxsize=512)
def unpack(path):
    file = (ROOT / path).resolve()
    assert file.is_relative_to(ROOT)
    return gzip.decompress(file.read_bytes())

def verify_source(row):
    body = unpack(row.get('archive') or row['path'])
    assert sha256(body).hexdigest() == row['sha256'] and len(body) == row['bytes']
    return body

def issued(path, expected_stage, expected_track):
    record = json.loads(unpack(path))
    assert digest({k: v for k, v in record.items() if k != 'record_sha256'}) == record['record_sha256']
    assert record['stage'] == expected_stage and record['track'] == expected_track
    times = record['fixture']
    assert dt(times['cutoff_at']) <= dt(record['recorded_at'])
    if expected_stage == 'prematch':
        assert dt(record['recorded_at']) < dt(times['kickoff_at'])
    return record

def main():
    cal, slate, markets = (load(name) for name in ['calendar.json', 'slate.json', 'market.json'])
    rows = slate['fixtures']
    assert len(cal['by_competition']) == 20 and Counter(m['status'] for m in cal['matches']) == {'pre': 41, 'in': 3, 'post': 28}
    expected = {m['id'] for m in cal['matches'] if m['status'] == 'pre'}
    assert expected == {'espn:' + r['mid'] for r in rows} and len(expected) == len(rows) == 41
    for src in load('calendar-sources.json'):
        verify_source(src)
    registered = {}
    for r in rows:
        mid = r['mid']
        rec = issued('forecasts/' + mid + '.json.gz', 'prematch', 'comprehensive')
        assert rec['evaluation_slot'] == 'FIRST_PREMATCH' and rec['match_id'] == 'espn:' + mid
        assert rec['selection_audit']['top3_ready'] and rec['record_sha256'] == r['comprehensive_freeze']['sha256']
        payload = rec['payload']
        assert payload['displayed_scores'] == r['scores'] and len(set(r['scores'])) == 3
        assert (payload['primary'], payload['wdl'], payload['total_line'], payload['total_direction']) == (r['scores'][0], r['wdl'], r['line'], r['direction'])
        factfile = ROOT / payload['facts_archive']
        assert sha256(factfile.read_bytes()).hexdigest() == payload['facts_sha256']
        facts = json.loads(factfile.read_bytes())
        for s in facts['providers'].values():
            verify_source(s)
        for side, histories in facts['recent_venue_league'].items():
            pos = 0 if side == 'home' else 1
            assert len(histories) >= 2
            for item in histories:
                original = json.loads(verify_source(item['source']))
                assert original['header']['status']['finished'] is True
                assert original['header']['teams'][pos]['id'] == facts['teams'][side]['fotmob_id']
                assert dt(original['general']['matchTimeUTCDate']) < dt(rec['fixture']['cutoff_at'])
                groups = original['content']['stats']['Periods']['All']['stats']
                assert any(p['key'] == 'expected_goals' and p['stats'][pos] is not None and float(p['stats'][pos]) == item['xg_for'] and float(p['stats'][1-pos]) == item['xg_against'] for g in groups for p in g['stats'])
        base = issued('models/' + mid + '.json.gz', 'prematch', 'current-test-pair')
        path = 'models/' + mid + '-market.json.gz'
        pair = issued(path, 'prematch', 'current-test-pair') if (ROOT / path).is_file() else base
        assert payload['current_test_reference']['sha256'] == pair['record_sha256'] and pair['match_id'] == rec['match_id']
        for arm in ['current_model', 'test_model']:
            assert payload['model_baselines'][arm]['matrix_hash'] == pair['payload'][arm]['matrix_hash'] == base['payload'][arm]['matrix_hash']
        mk = markets[mid]
        evdoc = json.loads(verify_source(mk['event_source']))
        event, = [v for v in evdoc['data'] if v['id'] == mk['event_id']]
        assert event['home_team']['id'] == mk['provider_home']['id'] and event['away_team']['id'] == mk['provider_away']['id']
        assert dt(event['scheduled_at']) == dt(rec['fixture']['kickoff_at'])
        for q in (mk['total_quote'], mk['comparison_1x2'], mk['previous_same_line']):
            if not q: continue
            source, = [v for v in mk['source_rows'] if v['sha256'] == q['source_sha256']]
            batch = json.loads(verify_source(source))
            game, = [v['odds'] for v in batch['data'] if v['event_id'] == mk['event_id']]
            assert game['stale'] is False and dt(q['quoted_at']) <= dt(q['query_time'])
            assert any(v['bookmaker'] == q['bookmaker'] and v['market_type'] == q['market'] and v['line'] == q['line'] and v['prices'] == q['decimal_odds'] and v['as_of'] == q['quoted_at'] and v['period'] == 'full_time' and v['status'] == 'open' for v in game['odds'])
        if payload['total_quote']:
            assert payload['total_quote'] == mk['total_quote'] and dt(rec['fixture']['cutoff_at']) - dt(payload['total_quote']['quoted_at']) <= timedelta(hours=1)
        registered[rec['match_id']] = rec
    rank = issued('shortlist.json.gz', 'prematch', 'top3-selection')
    assert rank['record_sha256'] == slate['top3_receipt']['sha256'] and set(rank['payload']['full_candidate_ids']) == expected
    assert rank['payload']['ordered_match_ids'] == ['espn:' + x['mid'] for x in rows]
    assert rank['payload']['displayed_slate_sha256'] == sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert [x['match_id'] for x in rank['payload']['top3']] == ['espn:' + i for i in slate['ranked']]
    for i, v in enumerate(rank['payload']['top3'], 1):
        prior = registered[v['match_id']]
        assert v['rank'] == i and v['comprehensive_reference']['sha256'] == prior['record_sha256']
        assert dt(prior['recorded_at']) <= dt(rank['recorded_at'])
        assert all(v[k] == prior['payload'][k] for k in ('primary', 'wdl', 'total_line', 'total_direction'))
    for l in load('live.json')['matches']:
        rec = issued('forecasts/live-' + l['mid'] + '.json.gz', 'live', 'comprehensive')
        assert rec['payload'] == l and all(verify_source(z) for z in l['sources'])
    with ZipFile(next(ROOT.glob('*.xlsx'))) as z:
        assert z.testzip() is None
    print(f"{len(rows)} prematch, 3 live, 28 finals, {sum(r['line'] is not None for r in rows)} fresh totals, {sum(r['direction']!='观望' for r in rows)} total directions; all retained source and issued hashes verified")

if __name__ == '__main__':
    main()
