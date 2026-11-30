"""Offline replay of the actual November 29 displays against regulation finals."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from decimal import Decimal
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import zipfile
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent
BEIJING = ZoneInfo("Asia/Shanghai")
SETTLEMENTS = ("全赢", "半赢", "走盘", "半输", "全输")
LEAGUES = {"eng.1":"英超","esp.1":"西甲","ger.1":"德甲","ita.1":"意甲","fra.1":"法甲",
           "nor.1":"挪超","swe.1":"瑞典超","ned.1":"荷甲","bra.1":"巴甲"}


def stamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.utcoffset() is not None
    return parsed


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    return sha256(raw).hexdigest()


def goals(score):
    home, away = map(int, score.split("-"))
    return home, away


def direction(home, away):
    return "主胜" if home > away else "客胜" if home < away else "平局"


def asian_settlement(total, price_line, side):
    """Settle the published quarter line as one or two equal Asian-line legs."""
    line = Decimal(str(price_line))
    assert side in ("大", "小") and line >= 0 and line * 4 == int(line * 4)
    legs = (line,) if int(line * 4) % 2 == 0 else (line - Decimal(".25"), line + Decimal(".25"))
    sign = 1 if side == "大" else -1
    leg_value = sum((int(total > leg) - int(total < leg)) * sign for leg in legs)
    return {1: "全赢", .5: "半赢", 0: "走盘", -.5: "半输", -1: "全输"}[leg_value / len(legs)]


def read_finals(scope, sources):
    finals = {}
    with zipfile.ZipFile(ROOT / "results-sources.zip") as bundle:
        assert len(set(bundle.namelist())) == len(bundle.namelist()) == 2 * len(scope)
        for mid, entry in scope.items():
            decoded = {}
            for provider, source in sources[mid].items():
                body = bundle.read(source["archive"])
                assert sha256(body).hexdigest() == source["sha256"]
                decoded[provider] = json.loads(body)
            espn, fotmob = decoded["espn"], decoded["fotmob"]
            assert str(espn["header"]["id"]) == mid
            competition, = espn["header"]["competitions"]
            assert competition["status"]["type"]["name"] == "STATUS_FULL_TIME"
            assert fotmob["header"]["status"]["finished"] and fotmob["header"]["status"]["reason"]["short"] == "FT"
            assert not fotmob["header"]["status"].get("awarded")
            fm_id = str(fotmob["general"]["matchId"])
            assert sources[mid]["fotmob"]["url"].endswith("=" + fm_id)
            assert sources[mid]["espn"]["url"].endswith("=" + mid)
            scheduled = stamp(entry["kickoff_utc"])
            assert scheduled == stamp(competition["date"]) == stamp(fotmob["general"]["matchTimeUTCDate"])
            teams = {team["homeAway"]: team for team in competition["competitors"]}
            espn_ids = [str(teams[k]["team"]["id"]) for k in ("home", "away")]
            fotmob_ids = [str(team["id"]) for team in fotmob["header"]["teams"]]
            home, away = [int(teams[k]["score"]) for k in ("home", "away")]
            assert [home, away] == [int(team["score"]) for team in fotmob["header"]["teams"]]
            if entry.get("identity"):
                assert entry["identity"] == {"espn": espn_ids, "fotmob": fotmob_ids}
                assert entry["fotmob_match_id"] == fm_id
            events = {event["type"]["type"]: event["wallclock"] for event in espn.get("keyEvents", [])
                      if event.get("wallclock") and event.get("type", {}).get("type") in ("kickoff", "end-regular-time")}
            if "end-regular-time" in events:
                assert stamp(events["end-regular-time"]) < stamp(sources[mid]["espn"]["observed_at"])
            finals[mid] = dict(score=f"{home}-{away}", espn_ids=espn_ids, kickoff=events.get("kickoff"),
                               regulation_end=events.get("end-regular-time"), fotmob_id=fm_id)
    return finals


def settle(record, mid, match, final):
    fixture, claim = record["fixture"], record["payload"]
    assert record["stage"] == "prematch" and record["track"] == "comprehensive"
    assert record["match_id"] == "espn:" + mid
    assert [fixture[k].split(":")[-1] for k in ("home", "away")] == final["espn_ids"]
    published = stamp(record["recorded_at"])
    assert stamp(fixture["cutoff_at"]) <= published < stamp(fixture["kickoff_at"])
    if final["kickoff"]:
        assert published < stamp(final["kickoff"])
    scores = claim["displayed_scores"]
    assert scores == [claim["primary"], *claim["alternates"]] and len(set(scores)) == len(scores) == 3
    result = final["score"]
    home, away = goals(result)
    outcome = direction(home, away)
    rank = scores.index(result) + 1 if result in scores else 0
    possible = [sum(goals(score)) for score in scores]
    miss = ""
    if not rank:
        total = home + away
        if total > max(possible):
            miss = "高于全部候选"
        elif total < min(possible):
            miss = "低于全部候选"
        elif total in possible:
            miss = "总球已覆盖，主客分配错"
        else:
            miss = "总球在候选区间内但缺这一档"
    quote = fixture.get("total_quote") or {}
    side, line = claim["total_direction"], claim["total_line"]
    size_outcome = "观望"
    if side in ("大", "小"):
        assert quote["match_id"] == record["match_id"] and quote["verified"] and quote["line"] == line
        assert quote["bookmaker"] and min(quote["under_odds"], quote["over_odds"]) > 1
        assert stamp(quote["quoted_at"]) <= stamp(quote["query_time"]) <= stamp(fixture["cutoff_at"])
        assert stamp(fixture["cutoff_at"]) - stamp(quote["quoted_at"]) <= timedelta(hours=1)
        size_outcome = asian_settlement(home + away, line, side)
    pick = claim["wdl"]
    return dict(id=mid, league=match["competition"], home=match["home"], away=match["away"],
                kickoff=stamp(match["kickoff_utc"]).astimezone(BEIJING).strftime("%m-%d %H:%M"),
                issued=record["recorded_at"], version=record["revision"], ordered=scores, actual=result, rank=rank,
                direction=pick, actual_direction=outcome, direction_hit=pick == outcome if pick in ("主胜","平局","客胜") else None,
                line=line, side=side, total=size_outcome, bookmaker=quote.get("bookmaker"),
                quote_basis=quote.get("price_time_basis"), quoted_at=quote.get("quoted_at"),
                main_line=quote.get("asian_main_line_verified"), miss=miss, freeze_id=record["freeze_id"],
                record_sha256=record["record_sha256"], fotmob_id=final["fotmob_id"])


def summarize(rows):
    grades = Counter(r["total"] for r in rows)
    qualified = len(rows) - grades["观望"]
    ranks = Counter(r["rank"] for r in rows)
    directions = [r["direction_hit"] for r in rows if r["direction_hit"] is not None]
    return dict(n=len(rows), top1=ranks[1], top3=ranks[1]+ranks[2]+ranks[3],
                ranks=[ranks[i] for i in (1,2,3)], wdl_hits=sum(directions), wdl_n=len(directions),
                total_quoted=sum(r["line"] is not None for r in rows), total_selected=qualified,
                total_nonpush=qualified-grades["走盘"], total_grades={k:grades[k] for k in (*SETTLEMENTS,"观望")},
                total_source_clocks=dict(Counter(r["quote_basis"] or "未标" for r in rows if r["total"]!="观望")),
                top3_misses=dict(Counter(r["miss"] for r in rows if not r["rank"])))


def materialize():
    scope = json.loads((ROOT/"scope.json").read_bytes())
    sources = json.loads((ROOT/"source-index.json").read_bytes())
    freezes = json.loads(gzip.decompress((ROOT/"forecasts.json.gz").read_bytes()))
    for key, record in freezes.items():
        assert record["record_sha256"] == key == digest({k:v for k,v in record.items() if k != "record_sha256"})
    matches = scope["matches"]
    assert set(sources) == set(matches)
    finals = read_finals(matches, sources)
    all_rows, originals, revisions, by_ref = [], [], [], {}
    for mid, match in matches.items():
        refs = match["published_references"]
        if not refs:
            continue
        first = match["first_ever"]
        versions = [freezes[k] for k in dict.fromkeys([first, *refs])]
        assert versions[0]["evaluation_slot"] == "FIRST_PREMATCH"
        assert all(b["previous_sha256"] == a["record_sha256"] for a,b in zip(versions, versions[1:]))
        for version in versions:
            by_ref[version["record_sha256"]] = settle(version, mid, match, finals[mid])
        all_rows.append(by_ref[refs[0]])
        originals.append(by_ref[first])
        revisions.extend(by_ref[ref] for ref in refs[1:])
    all_rows.sort(key=lambda r:(r["kickoff"],r["id"]))
    day_firsts = [r for r in all_rows if r["version"] == 1]
    by_id = {r["id"]:r for r in all_rows}
    sunday = [by_id[mid] for mid in scope["sunday_order"]]
    early = [r for r in all_rows if r["id"] not in scope["sunday_order"]]
    assert (len(all_rows), len(by_id), len(day_firsts), len(sunday), len(early), len(revisions)) == (48,48,47,41,7,3)
    ranked = {}
    for label, ref in scope["ranked"].items():
        ranked_record = freezes[ref]
        entries = []
        for i,pick in enumerate(ranked_record["payload"]["top3"],1):
            parent = by_ref[pick["comprehensive_reference"]["sha256"]]
            assert parent["id"] == pick["match_id"].split(":")[-1] and parent["ordered"][0] == pick["primary"]
            assert (pick["wdl"],pick["total_direction"],pick["total_line"]) == (parent["direction"],parent["side"],parent["line"])
            assert i == pick["rank"] and stamp(parent["issued"]) <= stamp(ranked_record["recorded_at"]) < stamp(matches[parent["id"]]["kickoff_utc"])
            entries.append(parent)
        ranked[label] = dict(metrics=summarize(entries),ids=[r["id"] for r in entries],sweep=all(r["rank"]==1 for r in entries))
    statistics = dict(day_unique=summarize(all_rows),new_firsts=summarize(day_firsts),
        original_firsts_for_day_matches=summarize(originals),early=summarize(early),sunday=summarize(sunday),
        lineups=summarize(revisions),ranked=ranked,
        sunday_by_league={k:summarize([r for r in sunday if r["league"]==k]) for k in sorted({r["league"] for r in sunday})},
        day_by_league={k:summarize([r for r in all_rows if r["league"]==k]) for k in sorted({r["league"] for r in all_rows})})
    finals_view={k:v["score"] for k,v in finals.items()}
    return dict(metrics=statistics,rows=all_rows, revisions=revisions, finals=finals_view)


def table(rows, revisions):
    out = StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("分组","北京时间开球","赛事","主队","客队","首选","备选一","备选二","实际90分钟","命中位置","推荐方向","实际方向","胜平负命中","原盘口","大小方向","五档结算","机构","报价时钟","赛前冻结时间","冻结ID","冻结SHA256","ESPN ID","FotMob ID"))
    for group, values in (("当日逐场", rows),("23:38首发修订", revisions)):
        for r in values:
            writer.writerow((group,r["kickoff"],LEAGUES[r["league"]],r["home"],r["away"],*r["ordered"],r["actual"],r["rank"] or "未中",
                r["direction"],r["actual_direction"],{True:"中",False:"失",None:"观望"}[r["direction_hit"]],
                r["line"],r["side"],r["total"],r["bookmaker"],r["quote_basis"],r["issued"],r["freeze_id"],r["record_sha256"],r["id"],r["fotmob_id"]))
    return out.getvalue()


def verify_controls(view):
    evidence = json.loads((ROOT/"5dollar-crosscheck.json").read_bytes())
    sources = json.loads((ROOT/"source-index.json").read_bytes())
    assert len(evidence) == len({r["espn_id"] for r in evidence}) == 27
    with zipfile.ZipFile(ROOT/"results-sources.zip") as bundle:
        for row in evidence:
            mid = row["espn_id"]
            vendor = row["identity"]
            assert row["http_status"] == 200 and vendor["status"] == "finished"
            assert tuple(vendor["score"]) == goals(view["finals"][mid])
            assert len(row["half_time_score"]) == 2
            fm = json.loads(bundle.read(sources[mid]["fotmob"]["archive"]))
            assert stamp(vendor["kickoff_utc"]) == stamp(fm["general"]["matchTimeUTCDate"])
    controls = json.loads(gzip.decompress((ROOT/"model-references.json.gz").read_bytes()))
    assert len(controls) == 48 and {r["match_id"][5:] for r in controls} == {r["id"] for r in view["rows"]}
    for role,expected in (("current_model",(4,8,21)),("test_model",(6,10,21))):
        totals = [0,0,0]
        for row in controls:
            result = view["finals"][row["match_id"][5:]]
            assert row["actual"] == result
            first = row["first"][role]
            assert first["status"] == "OBSERVE" and first["total_status"] == "missing"
            totals[0] += result == first["primary"]
            totals[1] += result in first["model_top3"]
            totals[2] += direction(*goals(result)) == first["wdl"]
        assert tuple(totals) == expected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the two derived review files")
    args=parser.parse_args()
    view=materialize()
    verify_controls(view)
    contents={"review.json":json.dumps(view,ensure_ascii=False,indent=2)+"\n",
              "matches.csv":"\ufeff"+table(view["rows"],view["revisions"])}
    for name,body in contents.items():
        target=ROOT/name
        if args.write:
            target.write_bytes(body.encode())
        else:
            assert target.read_bytes()==body.encode(), name
    print("54 verified regulation fixtures, 108 responses, 48 distinct pre-match analyses, 3 additional lineup editions and 3 ranked slates")


if __name__=="__main__":
    main()
