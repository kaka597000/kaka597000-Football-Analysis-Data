"""Verify the native HKJC HIL pool sample and its independently retained clocks."""

import argparse
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from research.analysis_freeze import aware
from research_program.goal_state_study import sha, write_new
from settlement import load_window, locked_bindings, read


TARGETS = {'50080472': ('espn:401874977', 'Inter Milan', 'Genoa', 'ISA'),
           '50080490': ('espn:401876387', 'Paris Saint Germain', 'Lorient', 'FFL')}
MAX_AGE_SECONDS = 3600


def original(root, receipt):
    path = (root / receipt['path']).resolve()
    url = urlsplit(receipt['url'])
    at = aware(receipt['response_received_at_utc'])
    if (not path.is_relative_to(root) or sha(path) != receipt['sha256'] or path.stat().st_size != receipt['bytes']
            or (url.scheme, url.netloc, url.path, url.fragment) != ('https', 'info.cld.hkjc.com', '/graphql/base-get/', '')
            or receipt['http_status'] != 200 or receipt['content_encoding'] != 'gzip'
            or not aware(receipt['request_started_at_utc']) <= at <= datetime.now(timezone.utc)):
        raise ValueError('unexpected native response, public source or receipt clock')
    document = json.loads(gzip.decompress(path.read_bytes()))
    if document.get('errors'):
        raise ValueError('native source returned a GraphQL error')
    return {row['id']: row for row in document['data']['matches']}, at


def build(bundle):
    root = (bundle / 'overnight-market/hkjc').resolve()
    catalog_ref, rejected_ref = read(root / 'receipts.json')
    live_ref = read(root / 'hil-receipt.json')
    catalog, catalog_at = original(root, catalog_ref)
    rejected, _ = original(root, rejected_ref)
    matches, observed_at = original(root, live_ref)
    if matches.keys() != TARGETS.keys() or rejected or observed_at <= catalog_at:
        raise ValueError('native schedule and wide-market readback differ')
    fixtures = load_window(bundle, locked_bindings(bundle))
    observed = {}
    for native_id, (mid, home, away, league) in TARGETS.items():
        row, scheduled = matches[native_id], catalog[native_id]
        kickoff = aware(fixtures[mid]['kickoff_at'])
        for entry in (row, scheduled):
            identity = (entry['homeTeam']['name_en'], entry['awayTeam']['name_en'], entry['tournament']['code'])
            if (identity != (home, away, league) or aware(entry['kickOffTime']) != kickoff
                    or entry['status'] != 'PREEVENT' or 'HIL' not in entry['poolInfo']['normalPools']):
                raise ValueError('native event is not the same pending registered fixture')
        pool, = (item for item in row['foPools'] if item['oddsType'] == 'HIL')
        if pool['status'] != 'SELLINGSTARTED':
            raise ValueError('the retained native total is not open')
        main, = (line for line in pool['lines'] if line['main'] is True and line['status'] == 'AVAILABLE')
        quotes = {side['str']: float(side['currentOdds']) for side in main['combinations'] if side['status'] == 'AVAILABLE'}
        if set(quotes) != {'H', 'L'} or len(main['combinations']) != 2 or not all(
                math.isfinite(price) and price > 1 for price in quotes.values()):
            raise ValueError('the main native pool line needs both distinct sides')
        updated = aware(pool['updateAt'])
        if not updated <= observed_at < kickoff:
            raise ValueError('pool or capture time conflicts with the actual prematch observation')
        age = (observed_at - updated).total_seconds()
        observed[mid] = {'official_id': native_id, 'pool_id': pool['id'], 'pool': 'HIL',
                         'line': main['condition'], 'over': quotes['H'], 'under': quotes['L'],
                         'event_status': row['status'], 'pool_inplay_flag': pool['inplay'],
                         'returned_line_count': len(pool['lines']),
                         'pool_update_at': pool['updateAt'], 'pool_clock_age_seconds': age,
                         'passes_one_hour_freshness': age <= MAX_AGE_SECONDS}
    return {'bookmaker': 'HKJC', 'captured_at': observed_at.isoformat(), 'scope': len(TARGETS),
            'time_field': 'foPools.updateAt', 'native_complete_main_lines': len(observed),
            'fresh_native_pool_clock_coverage': sum(row['passes_one_hour_freshness'] for row in observed.values()),
            'strict_original_pick_quote_coverage': 0, 'per_fixture': observed}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    write_new(args.out, build(Path(__file__).resolve().parent))
