from datetime import datetime, timedelta
from pathlib import Path
from html.parser import HTMLParser
import gzip
import hashlib
import json

ROOT = Path(__file__).resolve().parent

def stamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))

def digest(obj):
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def frozen(filename):
    record = json.loads(gzip.decompress((ROOT / 'forecasts' / filename).read_bytes()))
    body = {name: value for name, value in record.items() if name != 'record_sha256'}
    assert record['record_sha256'] == digest(body)
    assert stamp(record['fixture']['cutoff_at']) <= stamp(record['recorded_at']) < stamp(record['fixture']['kickoff_at'])
    return record

class TableRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = 0
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        if tag == 'tbody':
            self.in_body = True
        elif tag == 'tr' and self.in_body:
            self.rows += 1

    def handle_endtag(self, tag):
        if tag == 'tbody':
            self.in_body = False

def main():
    source = {}
    for row in json.loads((ROOT / 'source-index.json').read_bytes()):
        original = gzip.decompress((ROOT / row['archive']).read_bytes())
        assert hashlib.sha256(original).hexdigest() == row['sha256']
        source[row['sha256']] = (row, json.loads(original))
    view = json.loads((ROOT / 'forecast.json').read_bytes())
    matches = view['fixtures']
    assert len(matches) == len({row['id'] for row in matches}) == 6
    assert [r['kickoff_beijing'] for r in matches] == sorted(r['kickoff_beijing'] for r in matches)
    assert sum(not r['ascertainment']['in_priority_scope'] for r in matches) == 2
    assert all(r['ascertainment']['tier'] == 'tier2_standard' for r in matches)
    comp = {}
    for row in matches:
        mid = row['id']
        model = frozen(mid+'-model.json.gz')
        combined = frozen(mid+'-analysis.json.gz')
        comp[mid] = combined
        p = model['payload']
        assert model['match_id'] == combined['match_id'] == 'espn:' + mid
        assert combined['payload']['sharp_model_reference']['sha256'] == model['record_sha256']
        assert p['model_version'] == view['model'] and p['matrix_hash'] == digest(p['matrix'])
        assert p['top3'] == row['model_top3'] and len(set(p['top3'])) == 3 and p['primary'] == p['top3'][0]
        assert p['match_alerts']['prediction_modified'] is False
        assert p['execution_audit']['source_identity']['commit'] == view['main']
        quote = model['fixture']['total_quote']
        assert quote['line'] == row['actual_line']
        assert model['fixture']['market_snapshots'] and all(k['source_sha256'] in source for k in model['fixture']['market_snapshots'])
        assert all(k['sha256'] in source for k in model['fixture']['fixture_sources'])
        assert timedelta(0) <= stamp(model['fixture']['cutoff_at']) - stamp(quote['quoted_at']) <= timedelta(hours=1)
        assert stamp(quote['quoted_at']) <= stamp(quote['query_time']) <= stamp(model['fixture']['cutoff_at'])
        receipt, original = source[quote['source_sha256']]
        ev = next(d for d in original['data'] if d['event_id'] == quote['provider_match_id'])
        assert stamp(receipt['captured_at']) == stamp(quote['query_time'])
        assert any(r['line'] == quote['line'] and r['bookmaker'] == quote['bookmaker'] and r['as_of'] == quote['quoted_at']
                   and r['market_type'] == 'totals' and r['status'] == 'open'
                   and r['prices'] == {'over':quote['over_odds'], 'under':quote['under_odds']} for r in ev['odds']['odds'])
        settlement = p['full_win_total']['settlements'][row['model_total_direction']]
        assert abs(row['model_total_probability'] - settlement['win']/(1-settlement['push'])) < 1e-12
    ranked = frozen('top3.json.gz')
    assert ranked['freeze_id'] == view['ranking_freeze_id']
    assert ranked['payload']['top3'] == view['ranked'] and len(view['ranked']) == 3
    for i, pick in enumerate(view['ranked'], 1):
        c = comp[pick['id']]
        assert pick['reference']['sha256'] == c['record_sha256'] and pick['rank'] == i
        assert pick['primary'] == c['payload']['primary'] and pick['line'] == c['payload']['total_line']
    parser = TableRows()
    parser.feed((ROOT / '六场赛前全景.html').read_text(encoding='utf-8'))
    assert parser.rows == 6
    comparison = json.loads((ROOT / 'same-input-comparison.json').read_bytes())
    assert len(comparison) == 6 and all(d['same_delivered_outputs'] and d['max_consensus_abs'] == d['max_kernel_abs'] == 0.0 for d in comparison)
    print(f'{len(source)} original inputs, 6 frozen model/comprehensive pairs, 3 ranked selections, and 6 display rows verified.')

if __name__ == '__main__':
    main()
