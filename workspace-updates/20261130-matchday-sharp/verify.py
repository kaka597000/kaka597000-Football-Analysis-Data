"""Verify the append-only 30 November matchday evidence and the selected three."""
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import gzip
import json
import re

ROOT = Path(__file__).resolve().parent

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()

def stamp(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))

def read(name):
    return json.loads((ROOT/name).read_bytes())

def frozen(name):
    record = json.loads(gzip.decompress((ROOT/'forecasts'/name).read_bytes()))
    assert digest({k:v for k,v in record.items() if k!='record_sha256'})==record['record_sha256']
    assert record['stage']=='prematch'
    assert stamp(record['fixture']['cutoff_at'])<=stamp(record['recorded_at'])<stamp(record['fixture']['kickoff_at'])
    return record

def verified_sources():
    refs=read('source-index.json')['sources']
    index={}
    for ref in refs:
        p=(ROOT/ref['archive']).resolve()
        assert p.is_relative_to(ROOT/'sources')
        raw=gzip.decompress(p.read_bytes())
        assert hashlib.sha256(raw).hexdigest()==ref['sha256']
        u=urlsplit(ref.get('source_url',ref.get('url')))
        assert u.scheme=='https' and not u.username and not u.password
        assert not re.search(r'(?:^|[&])(apikey|api_key|access_token|token|password)=',u.query,re.I)
        index[ref['sha256']]=(ref,raw)
    return index

def main():
    source=verified_sources()
    matches=read('forecast.json')['matches']
    schedule=read('schedule.json')['rows']
    rank=frozen('top3.json.gz')
    assert len(matches)==4 and len({m['match_id'] for m in matches})==4
    assert sum(s['status']=='post' and s['in_priority_scope'] for s in schedule)==20
    assert sum(s['status']=='pre' and s['in_priority_scope'] for s in schedule)==4
    assert len(rank['payload']['top3'])==3
    records={}
    for one in matches:
        mid=one['match_id'];key=mid.split(':')[1]
        calc=frozen(key+'-model.json.gz')
        manual=frozen(key+'-analysis.json.gz')
        records[mid]=manual
        assert calc['track']=='sharp-consensus-kernel' and manual['track']=='comprehensive'
        assert mid==calc['match_id']==manual['match_id']
        assert calc['fixture']['kickoff_at']==manual['fixture']['kickoff_at']
        assert stamp(calc['recorded_at'])<=stamp(manual['fixture']['cutoff_at'])
        assert manual['payload']['sharp_model_reference']['sha256']==calc['record_sha256']
        assert manual['payload']['primary']==one['primary']==manual['payload']['top3'][0]
        assert len(set(one['top3']))==3 and one['top3']==manual['payload']['top3']
        assert calc['payload']['primary']==one['model_primary']
        assert calc['payload']['matrix_hash']==digest(calc['payload']['matrix'])
        assert calc['payload']['execution_audit']['source_identity']['commit']==rank['payload']['source_commit']
        fixture=calc['fixture'];q=fixture['total_quote'];cutoff=stamp(fixture['cutoff_at'])
        src,raw=source[q['source_sha256']]
        assert src['captured_at']==q['query_time']
        assert stamp(q['quoted_at'])<=stamp(q['query_time'])<=cutoff
        assert timedelta(0)<=cutoff-stamp(q['quoted_at'])<=timedelta(hours=1)
        entries=json.loads(raw)['data']
        event=next(e for e in entries if e['event_id']==q['provider_match_id'])
        rows=event['odds']['odds']
        assert any(a['bookmaker']==q['bookmaker'] and a['period']=='full_time' and a['market_type']=='totals'
                   and a['as_of']==q['quoted_at'] and a['line']==q['line']
                   and a['prices']=={'over':q['over_odds'],'under':q['under_odds']} for a in rows)
        assert any(a['bookmaker']==q['bookmaker'] and a['period']=='full_time' and a['market_type']=='1x2'
                   and a['as_of'] and timedelta(0)<=cutoff-stamp(a['as_of'])<=timedelta(hours=1)
                   for a in rows)
        for name in ('fixture_sources','market_snapshots'):
            for s in fixture[name]:
                assert s.get('source_sha256',s.get('sha256')) in source
    for seq,pick in enumerate(rank['payload']['top3'],1):
        record=records[pick['match_id']]
        assert pick['rank']==seq and record['record_sha256']==pick['comprehensive_reference']['sha256']
        assert stamp(record['recorded_at'])<=stamp(rank['fixture']['cutoff_at'])
        for field in ('primary','total_line','total_direction','wdl'):
            assert pick[field]==record['payload'][field]
    print(f'{len(source)} source digests, four model and comprehensive pairs, and all three ranked picks verified.')

if __name__=='__main__':
    main()
