"""Verify the original two issues and their contemporaneous inputs offline."""
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",",":"), sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def stamp(s):
    t = datetime.fromisoformat(s.replace("Z","+00:00"))
    assert t.utcoffset() is not None
    return t


def main():
    index = json.loads((ROOT/"source-index.json").read_bytes())
    data = {}
    for name, source in index.items():
        raw = gzip.decompress((ROOT/source["path"]).read_bytes())
        assert hashlib.sha256(raw).hexdigest() == source["sha256"]
        data[name] = json.loads(raw)
    for team, mid, state, provider in (("pachuca","401931983","live","evt_WB74Z0R6"),("cruz","401932000","prematch","evt_QND377CS")):
        record = json.loads((ROOT/(team+"-freeze.json")).read_bytes())
        assert record["record_sha256"] == digest({k:v for k,v in record.items() if k!="record_sha256"})
        assert record["stage"] == state and record["match_id"] == "espn:"+mid
        p, fixture = record["payload"],record["fixture"]
        assert p["primary"] == p["displayed_scores"][0] and p["displayed_scores"] == [p["primary"],*p["alternates"]]
        assert len(set(p["displayed_scores"]))==3
        known = {s["sha256"] for s in index.values()}
        assert all(s["sha256"] in known for s in p["sources"])
        assert data[team+"-0"]["header"]["id"] == mid
        comp, = data[team+"-0"]["header"]["competitions"]
        assert stamp(comp["date"]) == stamp(fixture["kickoff_at"])
        if state == "live":
            assert comp["status"]["type"]["name"]=="STATUS_HALFTIME"
            assert [int(t["score"]) for t in sorted(comp["competitors"], key=lambda v:v["homeAway"]=="away")]==[2,0]
            assert stamp(record["recorded_at"]) > stamp(fixture["kickoff_at"])
        else:
            assert comp["status"]["type"]["state"]=="pre"
            assert stamp(record["recorded_at"]) < stamp(fixture["kickoff_at"])
        quote=p["total_quote"]
        archive=next(k for k,v in index.items() if v["sha256"]==quote["source_sha256"])
        market=next(d["odds"] for d in data[archive]["data"] if d["event_id"]==provider)
        assert market["stale"] is False
        line=next(r for r in market["odds"] if r["market_type"]=="totals" and r["period"]=="full_time" and
                  r["bookmaker"]==quote["bookmaker"] and r["line"]==quote["line"])
        assert line["status"]=="open" and line["prices"]=={"over":quote["over_odds"],"under":quote["under_odds"]}
        assert line["as_of"]==quote["quoted_at"]
        assert stamp(quote["quoted_at"]) <= stamp(quote["query_time"]) <= stamp(fixture["cutoff_at"]) <= stamp(record["recorded_at"])
    print("Verified two distinct stages, original freezes, score order, match identities and quoted markets.")


if __name__ == "__main__":
    main()
