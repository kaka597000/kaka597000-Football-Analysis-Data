#!/usr/bin/env python3
"""Read-only audit of the registered Big Five histories and their xG sources."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tarfile
import unicodedata
from urllib.parse import parse_qs, urlsplit


LEAGUES = {
    "eng.1": ("EPL", "ENG"),
    "esp.1": ("La_liga", "ESP"),
    "ger.1": ("Bundesliga", "GER"),
    "ita.1": ("Serie_A", "ITA"),
    "fra.1": ("Ligue_1", "FRA"),
}
PROVENANCE_KEYS = {"process", "process_evidence"}
XG_KEYS = ("xg_evidence", "home_xg", "away_xg")
CN = timezone(timedelta(hours=8))
REGISTRY = Path("WCPP/runtime/active-model.json")
CANONICAL = Path("WCPP/data/unified/WCPP_统一赛事库.sqlite")
CANONICAL_BEFORE = Path("WCPP/reports/5dollar-history-20261010/database-before.sqlite")
MODEL_DIR = Path("WCPP/models")
UNDERSTAT_STAGE = Path("WCPP/data/staging/systematic-20261015/understat")
RESEARCH = Path("recovered-audit-history-20261102/WCPP/reports/systematic-optimization-20261015/datasets")
REFERENCE_CSV = Path("WCPP/research/dixon-coles-reference-20261012-0956/source-snapshot/data/premier-league")
CONTINUED_DIR = MODEL_DIR / "ml-continued-20261012"
SHADOW_DIR = MODEL_DIR / "systematic-20261015-xg-shadow-001"
RETAINED_RUNTIME = Path("WCPP/runtime/retained-j1/source/runtime")
SOURCE_CHECKPOINT = "4566742fa0933c22e09c245a7d9ec8848f7c3f3c"
CODE_FILES = (
    "runtime/prediction_engine.py",
    "runtime/v5/cli.py",
    "runtime/v5/weighted_model.py",
    "runtime/v4/main_model.py",
    "runtime/v6/train_registered.py",
    "runtime/data_sources/history_process.py",
    "runtime/v6/ml_model.py",
    "runtime/database/cli.py",
    "runtime/database/store.py",
    "runtime/v7/export_training.py",
    "runtime/optimization/dataset.py",
)

TRAINING_SQL = """SELECT * FROM training_90
WHERE competition = ? AND date BETWEEN ? AND ? ORDER BY date, match_id"""
EVIDENCE_SQL = """SELECT o.obs_id, o.source_key, o.competition, o.date, o.home_id,
o.away_id, o.h90, o.a90, o.score_scope, o.provider, o.observed_at,
o.first_known_at, CASE WHEN o.provider = 'football-data' THEN o.raw_json END AS fd_raw_json,
s.path, s.url, s.sha256, s.observed_at AS source_observed_at
FROM match_evidence e
CROSS JOIN observations o ON o.obs_id = e.obs_id
CROSS JOIN sources s ON s.source_id = o.source_id
WHERE e.match_id = ?"""
FACT_SQL = """SELECT f.match_id, f.date, f.home, f.away, l.home_goals, l.away_goals,
x.first_known_at, x.payload
FROM facts x JOIN fixtures f USING(match_id) JOIN labels l USING(match_id)
WHERE x.provider = 'understat' AND x.kind = 'xg' AND f.cohort = ?"""


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def read_verified(path, expected):
    body = path.read_bytes()
    check(sha(body) == expected, f"Checksum mismatch: {path.name}")
    return json.loads(body)


def archive_path(value):
    """Resolve historical absolute workspace references against the selected root."""
    path = Path(value)
    if path.is_absolute():
        return path.relative_to("/workspace")
    return path


def connect(path):
    wal = path.with_name(path.name + "-wal")
    check(not wal.exists() or wal.stat().st_size == 0, f"Snapshot has live WAL: {path.name}")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def point(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def beijing(value):
    return point(value).astimezone(CN).isoformat() if value else None


def observed_span(values):
    dates = sorted(point(value) for value in values if value)
    return [dates[i].astimezone(CN).isoformat() for i in (0, -1)] if dates else None


def name_key(value):
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def pair_score(row):
    return row["home_goals"], row["away_goals"]


def valid_xg(values):
    return all(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 30
               for value in values)


def build_redirects(db):
    redirects = dict(db.execute("SELECT old_id, new_id FROM team_redirects"))

    def resolve(team):
        seen = set()
        while team in redirects:
            check(team not in seen, "Cyclic Canonical team redirects")
            seen.add(team)
            team = redirects[team]
        return team

    return resolve


def xg_fields(value):
    if isinstance(value, dict):
        for key, nested in value.items():
            compact = re.sub("[^a-z]", "", key.lower())
            if compact in {"xg", "xga", "hxg", "axg", "homexg", "awayxg"} or "expectedgoal" in compact:
                yield key
            yield from xg_fields(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from xg_fields(nested)


def history_fields(rows):
    output = {}
    for name in XG_KEYS:
        counts = Counter()
        for row in rows:
            if name not in row:
                counts["absent"] += 1
            elif row[name] is None:
                counts["null"] += 1
            elif type(row[name]) in (int, float) and math.isnan(row[name]):
                counts["nan"] += 1
            elif type(row[name]) in (int, float) and row[name] == 0:
                counts["numeric_zero"] += 1
            else:
                counts["other_present"] += 1
        output[name] = {field: counts[field] for field in
                        ("absent", "null", "nan", "numeric_zero", "other_present")}
    return output


def check_base_history(root, cohort, current, test, summary, enricher):
    seed_path = archive_path(summary["history_source"])
    seed = read_json(root / seed_path)
    history = test["history"]
    check(current["history"] == current["anchor"]["history"] == seed, f"Seed history mismatch: {cohort}")
    check([{k: v for k, v in row.items() if k not in PROVENANCE_KEYS} for row in history] == seed,
          f"Non-process lineage differs: {cohort}")
    rows = []
    for row in seed:
        item = dict(row)
        if row.get("api_evidence"):
            item["api_evidence"] = dict(row["api_evidence"])
            item["api_evidence"]["source_path"] = str(root / archive_path(item["api_evidence"]["source_path"]))
        rows.append(item)
    rows, process = enricher(rows, archive_root=root / "WCPP/reports")
    for original, replay in zip(history, rows, strict=True):
        expected = original.get("process_evidence", {}).copy()
        actual = replay.get("process_evidence", {}).copy()
        if expected and actual:
            expected["source_path"] = (root / archive_path(expected["source_path"])).resolve()
            actual["source_path"] = Path(actual["source_path"]).resolve()
        check(expected == actual and original.get("process") == replay.get("process"),
              f"Archived process enrichment mismatch: {original['match_id']}")
    return {
        "seed_json": seed_path.as_posix(),
        "seed_json_sha256": file_sha(root / seed_path),
        "seed_rows": len(seed),
        "test_only_extended_fields": sorted({key for row in history for key in PROVENANCE_KEYS if key in row}),
        "history_rows_identical_except_reproduced_process": True,
        "ordered_match_id_sha256": sha("\n".join(row["match_id"] for row in history).encode()),
        "current_history_field_counts": dict(Counter(key for row in seed for key in row)),
        "test_history_field_counts": dict(Counter(key for row in history for key in row)),
        "score_basis_counts": dict(Counter(row["score_basis"] for row in seed)),
        "observed_at_beijing": observed_span(row["observed_at"] for row in seed),
        "first_known_non_null": sum(row.get("first_known_at") is not None for row in seed),
        "process_replay": process,
        "current_xg_history_fields": history_fields(seed),
        "test_xg_history_fields": history_fields(history),
    }


def audit_score_sources(root, cohort, history, observations, seed_json, resolve, provider5):
    files = {}
    checks, score_keys, target_xg = Counter(), Counter(), Counter()
    for row in history:
        ev = row.get("api_evidence") or row["score_evidence"]
        provider, source_id = ev["source_key"].split(":", 1)
        source = archive_path(ev["source_path"])
        if source not in files:
            body = (root / source).read_bytes()
            document = json.loads(body)
            wrapper = document.get("response", document)
            events = wrapper["data" if provider == "5dollar" else "events"]
            files[source] = ({str(x["id"]): x for x in events}, sha(body), ev["query_time"])
        events, score_sha, score_query = files[source]
        raw = events[source_id]
        check(score_query == ev["query_time"], f"Different observation times for score file: {source.name}")
        if provider == "5dollar":
            day = raw["kickoff_utc"][:10]
            score = raw["goals"]["home"], raw["goals"]["away"]
            teams = tuple(provider5.get(str(raw["teams"][side]["id"])) for side in ("home", "away"))
            score_keys.update((raw.get("statistics") or {}).keys())
        else:
            event = raw["competitions"][0]
            sides = {item["homeAway"]: item for item in event["competitors"]}
            day = event["date"][:10]
            score = tuple(int(sides[side]["score"]) for side in ("home", "away"))
            teams = tuple("espn:" + str(sides[side]["team"]["id"]) for side in ("home", "away"))
        check((day, score) == (row["date"], pair_score(row)), f"Raw score mismatch: {cohort} {source_id}")
        checks["score_event_id_date_90_minute_score"] += 1
        checks["score_event_canonical_teams"] += tuple(resolve(team) for team in teams) == (
            resolve(row["home"]), resolve(row["away"]))
        target_xg.update(set(xg_fields(raw)))
        linked = observations[row["match_id"]]
        checks["sqlite_provider_id_path_time_and_score"] += any(
            o["source_key"] == ev["source_key"] and archive_path(o["path"]) == source
            and o["date"] == row["date"] and o["score_scope"] == "regulation_90"
            and (o["h90"], o["a90"]) == pair_score(row) and o["observed_at"] == score_query
            and o["sha256"] == score_sha for o in linked if o["path"])
        venue = row["neutral_evidence"]
        espn_id = parse_qs(urlsplit(venue["source_url"]).query)["event"][0]
        venue_path = Path(seed_json).parent / "history-venue-evidence" / f"{cohort}-{espn_id}.json"
        wrapper = read_json(root / venue_path)
        response = wrapper["response"]
        raw_hash = sha(json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode())
        observed = response["header"]["competitions"][0]["neutralSite"]
        check(raw_hash == venue["response_sha256"] == wrapper["response_sha256"]
              and wrapper["query_time"] == venue["query_time"] == row["observed_at"]
              and observed is row["neutral"] is venue["neutral_site"],
              f"Venue evidence mismatch: {row['match_id']}")
        checks["espn_venue_response_hash_and_observation"] += 1
    sample = history[0]
    sample_ev = sample.get("api_evidence") or sample["score_evidence"]
    return {
        "score_source": provider,
        "counts": dict(checks),
        "score_payload_xg_keys_and_match_counts": dict(target_xg),
        "five_dollar_statistics_keys_and_match_counts": dict(score_keys),
        "score_file_observed_at_beijing": observed_span(x[2] for x in files.values()),
        "score_files": [{"path": path.as_posix(), "sha256": value[1],
                         "observed_at_beijing": beijing(value[2])} for path, value in sorted(files.items())],
        "venue_evidence_dir": (Path(seed_json).parent / "history-venue-evidence").as_posix(),
        "example": {
            "match_id": sample["match_id"], "date": sample["date"], "home": sample["home"],
            "away": sample["away"], "goals": list(pair_score(sample)), "neutral": sample["neutral"],
            "source_key": sample_ev["source_key"], "source_path": archive_path(sample_ev["source_path"]).as_posix(),
            "first_known_at": sample["first_known_at"],
        },
    }


def audit_tree(model, artifact, report):
    rows = artifact["history"]
    booster = model.lgb.Booster(model_str=artifact["booster_model"])
    names = [name for name in model.FEATURES if "_xg" in name]
    indices = [model.FEATURES.index(name) for name in names]
    check(artifact["code_hash"] == model.code_hash() and artifact["config"] == model.CONFIG,
          f"Runtime model or configuration mismatch: {artifact['cohort']}")
    check(booster.feature_name() == artifact["feature_names"] == model.FEATURES,
          f"Persisted model feature order mismatch: {artifact['cohort']}")
    split, gain = (dict(zip(booster.feature_name(), booster.feature_importance(kind).tolist()))
                   for kind in ("split", "gain"))
    stats = {name: Counter() for name in names}
    folds = {}
    for label, block in zip(("fit", "selection", "test"), model.chronological_split(rows)):
        targets = []
        for month in {row["date"][:7] for row in block}:
            matches = [row for row in block if row["date"][:7] == month]
            if sum(row["date"] < matches[0]["date"] for row in rows) >= model.CONFIG["warmup_matches"]:
                targets.extend(matches)
        check({row["date"][:7] for row in targets}
              == {fold["first_target"][:7] for fold in report["folds"][label]},
              f"Deployment target scope mismatch: {artifact['cohort']} {label}")
        folds[label] = len(targets)
        for target in targets:
            # Rate inputs cannot affect the six xG columns being checked.
            for features in model.feature_matrix(rows, target, (1., 1.)):
                for name, index in zip(names, indices):
                    value = features[index]
                    state = "nan" if math.isnan(value) else "zero" if value == 0 else "other"
                    stats[name][state] += 1
    check(2 * folds["fit"] == report["train_feature_rows"], "Original initial feature row count differs")
    evidence_rows = sum(bool(row.get("xg_evidence")) for row in rows)
    check(evidence_rows == artifact["feature_xg_match_count"] == report["feature_xg_match_count"],
          "Stored xG match counter differs from history")
    for name in names:
        check(gain[name] == artifact["feature_importance_gain"][name], "Saved xG gain mismatch")
    return {
        "lightgbm_load_passed": True,
        "model_code_hash_verified": True,
        "reported_xg_evidence_rows": evidence_rows,
        "process_evidence_rows": artifact["feature_process_match_count"],
        "alpha": artifact["alpha"],
        "feature_count": booster.num_feature(),
        "tree_count": booster.num_trees(),
        "zero_as_missing": "[zero_as_missing: 1]" in artifact["booster_model"],
        "deployment_fit_targets_by_fold": folds,
        "deployment_fit_team_side_rows": 2 * sum(folds.values()),
        "xg_columns": {name: {
            "nan": stats[name]["nan"], "zero": stats[name]["zero"], "other": stats[name]["other"],
            "tree_splits": split[name], "gain": gain[name],
        } for name in names},
    }


def check_xg_value_semantics(model):
    observed = "2026-10-10T00:40:00+00:00"
    row = {
        "observed_at": observed, "home_xg": 0., "away_xg": 1.25,
        "xg_evidence": {"source_url": "https://example.com/xg", "query_time": observed},
    }
    check(model.xg_values(row, home=True) == [0., 1.25]
          and model.xg_values(row, home=False) == [1.25, 0.],
          "A valid measured zero did not survive xG loading")
    row.pop("xg_evidence")
    check(model.xg_values(row, home=True) is None, "Historical xG was accepted without evidence")
    return {"fixture": "SYNTHETIC_FIELD_SEMANTICS_ONLY", "with_provenance": [0., 1.25],
            "without_provenance": None}


def stage_understat(root, input_archive):
    stage = root / UNDERSTAT_STAGE
    meta = read_json(stage / "source-audit.json")
    normal = {}
    with (stage / "rows.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            check(row["provider_match_id"] not in normal, "Duplicate Understat match in staging")
            normal[row["provider_match_id"]] = row
    archive_meta = read_json(input_archive.with_name("source-assets-readback.json"))
    archive_hash = file_sha(input_archive)
    check(archive_hash == archive_meta["archive_sha256"], "Long-term archive checksum differs")
    records, receipts = defaultdict(list), defaultdict(list)
    with tarfile.open(input_archive, "r:gz") as archive:
        manifest = json.load(archive.extractfile("ASSET-MANIFEST.json"))
        for req in meta["requests"]:
            relative = archive_path(req["decoded_json_file"])
            suffix = relative.relative_to(UNDERSTAT_STAGE)
            member = "raw/understat/" + suffix.as_posix()
            expected = req["decoded_sha256"]
            raw = read_verified(root / relative, expected)
            check(manifest["files"][member] == sha(archive.extractfile(member).read()) == expected,
                  f"Original and repackaged Understat payloads differ: {member}")
            start = req["season_start_year"]
            folder = suffix.parts[0]
            league = next(code for code, (slug, _) in LEAGUES.items() if slug == folder)
            completed = 0
            for item in raw["dates"]:
                if not item["isResult"]:
                    continue
                linked = normal[item["id"]]
                values = tuple(float(item["xG"][key]) for key in "ha")
                check(valid_xg(values) and values == (linked["home_xg"], linked["away_xg"])
                      and linked["date"] == item["datetime"]
                      and linked["source_fetched_at_beijing"] == req["fetched_at_beijing"]
                      and linked["source_payload_sha256"] == expected,
                      f"Normalized Understat xG differs: {item['id']}")
                records[league].append({
                    "id": item["id"], "date": item["datetime"][:10],
                    "raw_wall_time_unzoned": item["datetime"], "season": f"{start}/{str(start + 1)[-2:]}",
                    "home": item["h"]["title"], "away": item["a"]["title"],
                    "score": tuple(int(item["goals"][key]) for key in "ha"),
                    "values": values, "first_known_at": linked["first_known_at"],
                    "source_url": req["requested_url"], "capture": req["fetched_at_beijing"],
                    "sha256": expected,
                })
                completed += 1
            check(completed == req["completed_matches"], f"Completed Understat count differs: {member}")
            receipts[league].append({
                "starting_year": start, "schedule_rows": len(raw["dates"]), "completed": completed,
                "workspace_path": relative.as_posix(), "archive_member": member,
                "sha256": expected, "observed_at_beijing": req["fetched_at_beijing"],
            })
    check(sum(map(len, records.values())) == len(normal) == meta["aggregate_rows"], "Understat archive count mismatch")
    return records, receipts, archive_hash


def understat_overlap(rows, canonical, sources, known, aliases, resolve):
    selected, misses, counts = {}, [], Counter()
    teams_by_season = defaultdict(list)
    raw_windows = [r for r in sources if rows[0]["date"] <= r["date"] <= rows[-1]["date"]]
    for raw in sources:
        homes, aways = (known.get(name_key(raw[side]), aliases.get(name_key(raw[side]), set()))
                        for side in ("home", "away"))
        if len(homes) == len(aways) == 1:
            teams_by_season[raw["season"], next(iter(homes)), next(iter(aways))].append(raw)
    for row in rows:
        match_id = row["match_id"]
        fixture = canonical[match_id]
        home, away = map(resolve, (row["home"], row["away"]))
        pair = teams_by_season[fixture["season"], home, away]
        same_day = [raw for raw in pair if row["date"] == raw["date"]]
        if len(same_day) == 1 and pair_score(row) == same_day[0]["score"]:
            raw = same_day[0]
            selected[match_id] = raw
            counts["exact_display_names"] += (name_key(raw["home"]), name_key(raw["away"])) == (
                name_key(row["display_home"]), name_key(row["display_away"]))
            counts["canonical_aliases_without_research_crosswalk"] += (
                aliases.get(name_key(raw["home"])) == {home}
                and aliases.get(name_key(raw["away"])) == {away})
            if fixture["kickoff_utc"]:
                kickoff = point(fixture["kickoff_utc"]).astimezone(timezone.utc).replace(tzinfo=None)
                counts["exact_raw_clock_vs_canonical_utc"] += datetime.fromisoformat(
                    raw["raw_wall_time_unzoned"]) == kickoff
            else:
                counts["canonical_kickoff_absent"] += 1
            continue
        reason = "NO_UNIQUE_ORIENTED_SOURCE_FIXTURE_AND_SCORE"
        candidates = same_day or pair
        if len(same_day) == 0 and len(pair) == 1 and pair[0]["score"] == pair_score(row):
            reason = "UNIQUE_ORIENTED_SEASON_PAIR_WITH_DATE_CONFLICT"
        if not candidates:
            candidates = [raw for raw in teams_by_season[fixture["season"], away, home]
                          if raw["date"] == row["date"]]
            if candidates:
                reason = "HOME_AWAY_CONFLICT"
        misses.append({
            "match_id": match_id, "reason": reason, "canonical_date": row["date"],
            "canonical_kickoff_at_beijing": beijing(fixture["kickoff_utc"]),
            "canonical_display_teams": [row["display_home"], row["display_away"]],
            "canonical_score": list(pair_score(row)),
            "source_records": [{
                "provider_match_id": raw["id"], "source_date": raw["date"],
                "source_time_with_timezone_undeclared": raw["raw_wall_time_unzoned"],
                "source_oriented_names": [raw["home"], raw["away"]], "source_score": list(raw["score"]),
                "source_observed_at_beijing": raw["capture"],
                "raw_clock_minus_canonical_utc_hours": round((
                    datetime.fromisoformat(raw["raw_wall_time_unzoned"])
                    - point(fixture["kickoff_utc"]).astimezone(timezone.utc).replace(tzinfo=None)
                ).total_seconds() / 3600, 6) if fixture["kickoff_utc"] else None,
            } for raw in candidates],
        })
    return selected, {
        "raw_completed_all_seasons": len(sources),
        "raw_completed_in_inclusive_training_date_window": len(raw_windows),
        "raw_provider_id_string_overlap": len({r["id"] for r in sources} & set(canonical) & {r["match_id"] for r in rows}),
        "strict_oriented_date_and_score_overlap": len(selected),
        "diagnostic_alias_and_clock_counts_within_strict_overlap": dict(counts),
        "raw_first_known_non_null": sum(r["first_known_at"] is not None for r in sources),
        "strict_matched_with_zero_on_either_side": sum(0 in raw["values"] for raw in selected.values()),
        "strict_matched_source_observed_at_beijing": observed_span(raw["capture"] for raw in selected.values()),
        "unmatched": misses,
    }


def research_overlap(db, cohort, rows, upstream):
    history = {r["match_id"]: r for r in rows}
    matched, facts = {}, list(db.execute(FACT_SQL, (cohort,)))
    rejections = dict(db.execute("SELECT match_id, reason FROM rejections"))
    for fact in facts:
        match_id = fact["match_id"]
        if match_id not in history:
            continue
        row = history[match_id]
        raw = json.loads(fact["payload"])
        check((fact["date"], fact["home"], fact["away"], fact["home_goals"], fact["away_goals"])
              == (row["date"], row["home"], row["away"], row["home_goals"], row["away_goals"]),
              f"Research label identity differs: {cohort} {match_id}")
        earlier = upstream[match_id]
        check(raw["provider_match_id"] == earlier["id"]
              and (raw["home_xg"], raw["away_xg"]) == earlier["values"]
              and raw["source_payload_sha256"] == earlier["sha256"] and fact["first_known_at"] is None,
              f"Research xG fact differs from original archive: {cohort} {match_id}")
        check(match_id not in matched, f"Duplicate research xG fact: {match_id}")
        matched[match_id] = earlier
    return matched, {
        "xg_facts_all_seasons": len(facts),
        "xg_facts_in_inclusive_training_date_window": sum(
            rows[0]["date"] <= fact["date"] <= rows[-1]["date"] for fact in facts),
        "exact_active_match_ids_and_labels_with_xg_facts": len(matched),
        "active_ids_excluded_by_research_snapshot": dict(Counter(
            rejections[match_id] for match_id in history if match_id in rejections)),
        "matched_first_known_non_null": 0,
    }


def candidate_tree_evidence(model, candidate):
    booster = model.lgb.Booster(model_str=candidate["booster_model"])
    check(booster.feature_name() == candidate["feature_names"], "Inactive v7 feature order differs")
    return {name: count for name, count in zip(booster.feature_name(), booster.feature_importance("split").tolist())
            if "_xg" in name}


def football_data_lineage(root, history, observations, before, resolve, candidate):
    files, pairs = {}, {}
    counters = Counter()
    old_xg = {r["match_id"]: r for r in candidate["history"] if r.get("xg_evidence")}
    selected_columns = ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HxG", "AxG")
    for row in history:
        mid = row["match_id"]
        found = {}
        for o in observations[mid]:
            raw = json.loads(o["fd_raw_json"]) if o["fd_raw_json"] else {}
            if not raw or raw.get("HxG") in (None, "") or raw.get("AxG") in (None, ""):
                continue
            values = float(raw["HxG"]), float(raw["AxG"])
            check(valid_xg(values), f"Invalid archived HxG/AxG value: {mid}")
            counters["raw_numeric_pair_observations_in_sqlite"] += 1
            if ((o["competition"], o["date"], resolve(o["home_id"]), resolve(o["away_id"]),
                 o["h90"], o["a90"], o["score_scope"])
                != (row["cohort"], row["date"], resolve(row["home"]), resolve(row["away"]),
                    *pair_score(row), "regulation_90")):
                continue
            found[o["obs_id"]] = (o, raw, values)
        if not found:
            check(mid not in old_xg, f"Candidate xG history missing from SQLite: {mid}")
            continue
        check(len({p[2] for p in found.values()}) == 1 and mid in old_xg, f"Unresolved HxG/AxG lineage: {mid}")
        old_evidence = old_xg[mid]["xg_evidence"]
        o, raw, values = found[old_evidence["obs_id"]]
        check(values == (old_xg[mid]["home_xg"], old_xg[mid]["away_xg"])
              and o["observed_at"] == old_evidence["query_time"] == o["source_observed_at"]
              and o["first_known_at"] is None, f"Candidate xG evidence differs: {mid}")
        earlier = {item["obs_id"]: item for item in before.execute(EVIDENCE_SQL, (mid,))}
        old_obs = earlier[o["obs_id"]]
        check(dict(old_obs) == dict(o), f"October 10 pre-import backup xG observation differs: {mid}")
        counters["identical_observation_id_in_pre_import_backup"] += 1
        if (o["home_id"], o["away_id"]) != (row["home"], row["away"]):
            counters["canonical_team_redirect_required_for_selected_observation"] += 1
        source = archive_path(o["path"])
        if source not in files:
            check(file_sha(root / source) == o["sha256"], f"Archived CSV byte checksum differs: {source.name}")
            with (root / source).open(encoding="utf-8-sig", newline="") as stream:
                keys = {tuple(r.get(k) for k in selected_columns) for r in csv.DictReader(stream)}
            files[source] = (keys, {"path": source.as_posix(), "source_url": o["url"],
                                    "sha256": o["sha256"], "observed_at_beijing": beijing(o["observed_at"])})
        check(tuple(raw.get(k) for k in selected_columns) in files[source][0], f"Original CSV row missing: {mid}")
        pairs[mid] = {"values": values, "source_url": o["url"], "capture": o["observed_at"],
                      "sha256": o["sha256"], "obs_id": o["obs_id"]}
    return pairs, {
        "exact_active_history_overlap": len(pairs),
        "source_capture_at_beijing": observed_span(fact["capture"] for fact in pairs.values()),
        "xg_pair_with_numeric_zero_either_side": sum(0 in fact["values"] for fact in pairs.values()),
        "files": [value[1] for _, value in sorted(files.items())],
        "checks": dict(counters),
        "example": next(({"match_id": key, "observation_id": fact["obs_id"], "xg": list(fact["values"])}
                         for key, fact in pairs.items()), None),
    }


def frozen_pairs(root, runtime, registry, model):
    data = defaultdict(list)
    for path in sorted((root / "big5-prematch-20261129/models").glob("*/pair.json")):
        pair = read_json(path)
        if pair["route_key"] not in LEAGUES:
            continue
        cohort = pair["route_key"]
        entry = registry["models"][cohort]
        execution = pair["execution_audit"]
        current, test = pair["current_model"], pair["test_model"]
        check(execution["registry_sha256"] == file_sha(root / REGISTRY)
              and execution["current"]["artifact_sha256"] == entry["artifact_sha256"]
              and execution["test"]["artifact_sha256"] == entry["test_artifact_sha256"]
              and execution["current"]["engine_sha256"] == file_sha(runtime / "v5/weighted_model.py")
              and execution["test"]["engine_sha256"] == file_sha(runtime / "v6/ml_model.py")
              and test["ml"]["xg_training_match_count"] == 0,
              f"Frozen execution receipt differs: {path.parent.name}")
        check(all(model.legacy.digest(item["matrix"]) == item["matrix_hash"] for item in (current, test)),
              f"Frozen matrix checksum differs: {path.parent.name}")
        for features in test["ml"]["feature_values"]:
            for index, name in enumerate(model.FEATURES):
                if "_xg" in name:
                    expected = 0. if name.endswith("_coverage") else None
                    check(features[index] == expected, f"Frozen xG feature differs: {path.parent.name}")
        data[cohort].append((path.relative_to(root), pair))
    check(set(data) == set(LEAGUES), "Missing real pair receipts for at least one cohort")
    return data


def prior_only_preview(model, history, facts, fixture):
    cutoff = point(fixture["cutoff_at"])
    target_date = fixture.get("date") or point(fixture["kickoff_at"]).date().isoformat()
    rows = []
    for original in history:
        row = dict(original)
        fact = facts.get(row["match_id"])
        if fact and row["date"] < target_date and point(fact["capture"]) <= cutoff:
            row["home_xg"], row["away_xg"] = fact["values"]
            row["observed_at"] = max(row["observed_at"], fact["capture"], key=point)
            row["xg_evidence"] = {
                "source_url": fact["source_url"], "query_time": fact["capture"], "first_known_at": None,
            }
        rows.append(row)
    features = model.feature_matrix(rows, fixture, (1., 1.))
    by_side = {}
    for side, values in zip(("home", "away"), features):
        by_side[side] = {name: None if math.isnan(values[index]) else float(values[index])
                         for index, name in enumerate(model.FEATURES) if name.startswith("own_") and "_xg" in name}
    return {
        "eligible_prior_history_rows_at_archived_cutoff": sum("xg_evidence" in row for row in rows),
        "coverage_and_means": by_side,
    }


def candidate_entrypoints(root, runtime, source_display, model, checks, shadow):
    policy = read_json(root / SHADOW_DIR / "shadow-policy.json")
    expected_dataset = archive_path(shadow["dataset"])
    recovered_dataset = RESEARCH / expected_dataset.name
    shadow_tool = Path("optimization_tools/xg_shadow.py")

    def optimization_fingerprint(base):
        files = {p.name: file_sha(p) for p in (base / "optimization").glob("*.py")
                 if not p.name.startswith("test_")}
        return model.legacy.digest(files)

    return {
        "working_directory": "workspace root",
        "v7_retrain_read_only_inputs_verified": checks,
        "v7_historical_development_refit_argv": [
            "football-venv/bin/python", f"{source_display}/runtime/v7/train.py",
            "--registry", (CONTINUED_DIR / "active-registry-snapshot.json").as_posix(),
            "--data", (CONTINUED_DIR / "data-final").as_posix(),
            "--cohort", "eng.1", "--out", "<new-research-directory>",
        ],
        "v7_explicit_future_research_argv": [
            "football-venv/bin/python", f"{source_display}/runtime/v7/predict.py",
            (CONTINUED_DIR / "eng.1/artifact.json").as_posix(),
            "<verified-genuine-future-fixture.json>", "--out", "<new-output.json>",
        ],
        "same_source_understat_shadow": {
            "recipe": policy["configuration"],
            "active": policy["active_switch"],
            "retained_tool": (RETAINED_RUNTIME / shadow_tool).as_posix(),
            "expected_tool_sha256": policy["source_sha256"],
            "current_tool_sha256": file_sha(runtime / shadow_tool),
            "retained_tool_sha256": file_sha(root / RETAINED_RUNTIME / shadow_tool),
            "expected_optimization_sha256": shadow["optimization_code_hash"],
            "current_optimization_sha256": optimization_fingerprint(runtime),
            "retained_optimization_sha256": optimization_fingerprint(root / RETAINED_RUNTIME),
            "fixed_original_dataset_path": expected_dataset.as_posix(),
            "original_dataset_path_drift": file_sha(root / expected_dataset / "research.sqlite")
            != read_json(root / expected_dataset / "manifest.json")["files"]["research.sqlite"],
            "recovered_dataset": recovered_dataset.as_posix(),
            "recovered_dataset_full_manifest_passed": all(
                file_sha(root / recovered_dataset / name) == digest for name, digest in
                read_json(root / recovered_dataset / "manifest.json")["files"].items()),
            "default_live_tool_status": "BLOCKED_SOURCE_AND_DATASET_FINGERPRINT_MISMATCH",
            "new_candidate_entrypoint": f"{source_display}/runtime/optimization_tools/candidate.py finalize",
            "new_candidate_inputs": "Use a separately locked run spec and the hash-verified recovered dataset at its actual path. Keep Understat in a single provider channel and retain its snapshot observation time. For a future fixture pin the newly verified artifact and use the independent predict/freeze entrypoint.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--source-repo", type=Path, default=Path("football-xg-audit-source-20261130"))
    parser.add_argument("--output", type=Path, help="Write JSON to this path. Default is standard output.")
    args = parser.parse_args()
    root = args.workspace_root.resolve()
    source = root / args.source_repo
    runtime = source / "runtime"
    repo = Path(__file__).resolve().parents[3].name
    source_archive = Path(repo) / "workspace-updates/20261123-kpi-optimization/source-assets.tar.gz"
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(runtime / part) for part in ("v6", "v7", "data_sources")]
    import ml_model as model
    import continued_model
    from history_process import enrich

    registry, running, all_active_ids = read_json(root / REGISTRY), {}, set()
    check(registry["version"] == "WCPP-DUAL-4" and registry["status"] == "ACTIVE_RESEARCH",
          "Unexpected active registry")
    pairs = frozen_pairs(root, runtime, registry, model)
    code = {
        "verified_source_head": subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip(),
        "earliest_recovered_source_checkpoint": SOURCE_CHECKPOINT,
        "files": {name: file_sha(source / name) for name in CODE_FILES},
        "lightgbm_version": model.lgb.__version__,
        "source_compatibility_manifest": "runtime/ml-source-compatibility.json",
    }
    summary = {r["cohort"]: r for r in read_json(root / MODEL_DIR / "weighted-20261012/training-summary.json")}
    older_summary = read_json(root / MODEL_DIR / "ml-20261012/training-summary.json")
    continued_registry = read_json(root / "WCPP/runtime/training-candidates.json")
    v7_data = {r["cohort"]: r for r in read_json(root / CONTINUED_DIR / "data-final/data-audit.json")}
    v7_reproduction, shadow_example = {}, None
    shadow_index = {r["cohort"]: r for r in read_json(
        root / MODEL_DIR / "systematic-20261015-xg-shadow-001/candidate-index.json")}
    understat, source_receipts, archive_hash = stage_understat(root, root / source_archive)
    research_paths = {name: RESEARCH / name / "research.sqlite" for name in ("run-001", "run-002")}
    research_manifests = {name: read_json((root / path).with_name("manifest.json"))
                          for name, path in research_paths.items()}
    for name, path in research_paths.items():
        check(file_sha(root / path) == research_manifests[name]["files"]["research.sqlite"],
              f"Original research manifest checksum differs: {name}")

    with (closing(connect(root / CANONICAL)) as canon, closing(connect(root / CANONICAL_BEFORE)) as before,
          closing(connect(root / research_paths["run-001"])) as run1,
          closing(connect(root / research_paths["run-002"])) as run2):
        resolve = build_redirects(canon)
        alias_index, known = defaultdict(set), defaultdict(set)
        for scope, name, team in canon.execute("SELECT scope, alias, team_id FROM aliases "
                                               "UNION SELECT scope, name, team_id FROM teams"):
            alias_index[scope, name_key(name)].add(resolve(team))
        for cohort, title, team in run2.execute(
                "SELECT competition, provider_name, canonical_team_id FROM provider_identity WHERE provider='understat'"):
            known[cohort, name_key(title)].add(resolve(team))
        provider5 = {provider_id: resolve(team) for provider_id, team in canon.execute(
            "SELECT provider_id, team_id FROM provider_team_ids WHERE provider='5dollar'")}
        canonical_view = canon.execute("SELECT sql FROM sqlite_master WHERE name='training_90'").fetchone()[0]
        for cohort, (_, scope) in LEAGUES.items():
            entry = registry["models"][cohort]
            current_path = archive_path(entry["artifact_path"])
            test_path = archive_path(entry["test_artifact_path"])
            current = read_verified(root / current_path, entry["artifact_sha256"])
            test = read_verified(root / test_path, entry["test_artifact_sha256"])
            current_report = read_json((root / current_path).with_name("report.json"))
            test_report = read_json((root / test_path).with_name("report.json"))
            check(model.legacy.digest(current_report) == current["report_hash"]
                  and model.legacy.digest(test_report) == test["report_hash"], f"Report digest differs: {cohort}")
            check(current["anchor"]["code_hash"] == model.legacy.code_hash()
                  and current["anchor"]["config"] == model.legacy.CONFIG
                  and current["anchor"]["execution_recipe"] == "baseline", f"Current anchor mismatch: {cohort}")
            original_summary = next(r for r in older_summary if r["cohort"] == cohort)
            check(entry["artifact_sha256"] == summary[cohort]["artifact_sha256"]
                  and entry["test_artifact_sha256"] == original_summary["artifact_sha256"],
                  f"Training summary and active artifact checksums differ: {cohort}")
            rows = test["history"]
            ids = {r["match_id"] for r in rows}
            check(len(ids) == len(rows) and not ids & all_active_ids, f"Duplicate active match ID: {cohort}")
            all_active_ids.update(ids)
            opts = (cohort, rows[0]["date"], rows[-1]["date"])
            canonical = {r["match_id"]: r for r in canon.execute(TRAINING_SQL, opts)}
            for row in rows:
                match = canonical[row["match_id"]]
                check((match["date"], resolve(match["home_id"]), resolve(match["away_id"]), match["h90"], match["a90"])
                      == (row["date"], resolve(row["home"]), resolve(row["away"]), *pair_score(row)),
                      f"Unified view has different active score identity: {row['match_id']}")
            observations = {row["match_id"]: list(canon.execute(EVIDENCE_SQL, (row["match_id"],))) for row in rows}
            history = check_base_history(root, cohort, current, test, summary[cohort], enrich)
            scorer = audit_score_sources(root, cohort, rows, observations, history["seed_json"], resolve, provider5)
            staged, overlap = understat_overlap(
                rows, canonical, understat[cohort], {n: v for (c, n), v in known.items() if c == cohort},
                {n: v for (s, n), v in alias_index.items() if s == scope}, resolve)
            _, research1 = research_overlap(run1, cohort, rows, staged)
            accepted, research2 = research_overlap(run2, cohort, rows, staged)
            continued = continued_registry["models"][cohort]
            continued_path = archive_path(continued["artifact_path"])
            candidate = read_verified(root / continued_path, continued["artifact_sha256"])
            v7_input_path = archive_path(v7_data[cohort]["history_path"])
            input_rows = read_verified(root / v7_input_path, v7_data[cohort]["history_sha256"])
            check(input_rows == candidate["history"] and candidate["code_hash"] == continued_model.code_hash()
                  and candidate["config"] == continued_model.CONFIG,
                  f"Inactive v7 input/code mismatch: {cohort}")
            v7_reproduction[cohort] = {
                "history_path": v7_input_path.as_posix(), "history_sha256": v7_data[cohort]["history_sha256"],
                "candidate_history_and_live_v7_model_code_match": True,
            }
            fd, fd_profile = football_data_lineage(root, rows, observations, before, resolve, candidate)
            fd_profile["stored_training_date_precedes_capture"] = sum(
                rows[-1]["date"] < point(fact["capture"]).date().isoformat() for fact in fd.values())
            fd_profile["captured_before_both_active_builds"] = sum(
                point(fact["capture"]) < min(point(current["built_at"]), point(test["built_at"])) for fact in fd.values())
            fd_profile["share_of_active_history"] = len(fd) / len(rows)
            shadow = shadow_index[cohort]
            shadow_path = archive_path(shadow["artifact"])
            shadow_artifact = read_verified(root / shadow_path, shadow["sha256"])
            if cohort == "eng.1":
                shadow_example = shadow_artifact
            shadow_booster = (root / shadow_path).with_name(shadow_artifact["booster_file"])
            check(file_sha(shadow_booster) == shadow_artifact["booster_sha256"] and not shadow_artifact["active"],
                  f"Historical xG shadow integrity differs: {cohort}")
            example_path, example = pairs[cohort][0]
            example_fixture = example["test_model"]["input"]
            running[cohort] = {
                "history_n": len(rows),
                "stored_training_date_window": list(opts[1:]),
                "current": {"path": current_path.as_posix(), "verified_sha256": entry["artifact_sha256"],
                            "wrapper": current["version"], "runtime_version": current["anchor"]["version"],
                            "recipe": current["anchor"]["execution_recipe"],
                            "context_xg": current["context_modules"]["xg"],
                            "built_at_beijing": beijing(current["built_at"]), "formal_promotion": False},
                "test": {"path": test_path.as_posix(), "verified_sha256": entry["test_artifact_sha256"],
                         "runtime_version": test["version"], "built_at_beijing": beijing(test["built_at"]),
                         "deep_check": audit_tree(model, test, test_report)},
                "history": history,
                "canonical_view": {"all_window_rows": len(canonical), "history_exact_id_date_teams_score": len(ids)},
                "retained_raw_provider_evidence": scorer,
                "understat_raw": {**overlap, "source_receipts": source_receipts[cohort]},
                "understat_research_sqlite": {"run-001": research1, "run-002": research2},
                "contemporary_football_data": fd_profile,
                "source_overlap_by_active_id": {
                    "football_data_and_raw_understat_strict": len(fd.keys() & staged.keys()),
                    "football_data_and_run_002": len(fd.keys() & accepted.keys()),
                    "football_data_or_raw_understat_strict": len(fd.keys() | staged.keys()),
                },
                "existing_inactive_v7": {
                    "path": continued_path.as_posix(), "verified_sha256": continued["artifact_sha256"],
                    "version": candidate["version"], "history_rows": len(candidate["history"]),
                    "xg_rows": sum(bool(row.get("xg_evidence")) for row in candidate["history"]),
                    "initial_fit_targets_with_at_least_one_side_finite_xg": candidate["data_coverage"]["xg_feature_rows_fit"],
                    "xg_tree_splits_in_final_refit": candidate_tree_evidence(model, candidate),
                    "acceptance_vs_current": continued["accepted_vs_current"],
                    "acceptance_vs_previous": continued["accepted_vs_previous"],
                },
                "existing_inactive_understat_shadow": {
                    "path": shadow_path.as_posix(), "verified_sha256": shadow["sha256"],
                    "built_at_beijing": beijing(shadow_artifact["created_at"]),
                    "tree_xg_value_splits": shadow_artifact["xg_value_tree_splits"],
                    "tree_xg_mask_splits": shadow_artifact["xg_mask_tree_splits"],
                    "out_of_fold_target_matches_with_at_least_three_prior_xg_on_each_side": shadow_artifact["xg_oof_bilateral_targets_ge3"],
                    "artifact_xg_training_status": shadow_artifact["xg_training_status"],
                },
                "real_archived_paired_outputs_verified": [path.as_posix() for path, _ in pairs[cohort]],
                "prior_only_feature_preview": {
                    "archived_fixture_reference": example_path.as_posix(),
                    "archived_cutoff_at_beijing": beijing(example_fixture["cutoff_at"]),
                    "original_xg_fields_in_runtime_output_verified_missing": True,
                    "separate_source_rehearsal_football_data": prior_only_preview(model, rows, fd, example_fixture),
                    "separate_source_rehearsal_understat_run_002": prior_only_preview(model, rows, accepted, example_fixture),
                    "mode": "FEATURE_ONLY_REHEARSAL_NO_PREDICTION_NO_PERFORMANCE_CLAIM",
                },
            }

    csvs = sorted((root / REFERENCE_CSV).glob("*/results.csv"))
    reference_dates = []
    for path in csvs:
        with path.open(newline="") as stream:
            reference_dates.extend(row["date"] for row in csv.DictReader(stream))
    earliest, latest = min(reference_dates), max(reference_dates)
    result = {
        "scope": "Five adult men's domestic regular leagues; score basis regulation_90",
        "registry": {"path": REGISTRY.as_posix(), "sha256": file_sha(root / REGISTRY),
                     "version": registry["version"], "route_count": len(registry["models"])},
        "source": code,
        "read_only_sqlite": {
            "current_snapshot": CANONICAL.as_posix(), "capture_before_5dollar_import": CANONICAL_BEFORE.as_posix(),
            "current_snapshot_sha256": file_sha(root / CANONICAL),
            "capture_before_5dollar_import_sha256": file_sha(root / CANONICAL_BEFORE),
            "training_90_view": canonical_view, "audit_training_query": TRAINING_SQL,
            "audit_observation_query": EVIDENCE_SQL, "research_fact_query": FACT_SQL,
            "original_research_snapshots": {name: {
                "path": path.as_posix(), "sha256": research_manifests[name]["files"]["research.sqlite"],
                "manifest_created_at_beijing": beijing(research_manifests[name]["created_at"]),
            } for name, path in research_paths.items()},
        },
        "understat_preserved_archive": {"path": source_archive.as_posix(), "sha256": archive_hash},
        "old_dixon_coles_research_csv": {
            "path": REFERENCE_CSV.as_posix(), "csv_files": len(csvs), "rows": len(reference_dates),
            "source_date_window": [earliest, latest],
            "active_eng_1_overlap": sum(running["eng.1"]["stored_training_date_window"][0] <= d
                                        <= running["eng.1"]["stored_training_date_window"][1] for d in reference_dates),
        },
        "totals": {
            "unique_training_match_ids": len(all_active_ids),
            "real_archived_paired_outputs_verified": sum(len(v["real_archived_paired_outputs_verified"]) for v in running.values()),
            "active_test_xg_evidence_rows": sum(v["test"]["deep_check"]["reported_xg_evidence_rows"] for v in running.values()),
            "active_test_process_rows": sum(v["test"]["deep_check"]["process_evidence_rows"] for v in running.values()),
            "active_test_deployment_fit_team_side_rows": sum(v["test"]["deep_check"]["deployment_fit_team_side_rows"] for v in running.values()),
            "raw_understat_completed_all_seasons": sum(v["understat_raw"]["raw_completed_all_seasons"] for v in running.values()),
            "raw_understat_completed_in_training_date_windows": sum(v["understat_raw"]["raw_completed_in_inclusive_training_date_window"] for v in running.values()),
            "raw_understat_exact_active_overlap": sum(v["understat_raw"]["strict_oriented_date_and_score_overlap"] for v in running.values()),
            "run_001_xg_exact_active_overlap": sum(v["understat_research_sqlite"]["run-001"]["exact_active_match_ids_and_labels_with_xg_facts"] for v in running.values()),
            "run_002_xg_exact_active_overlap": sum(v["understat_research_sqlite"]["run-002"]["exact_active_match_ids_and_labels_with_xg_facts"] for v in running.values()),
            "football_data_xg_same_match_before_active_build": sum(v["contemporary_football_data"]["captured_before_both_active_builds"] for v in running.values()),
            "football_data_or_raw_understat_strict_overlap": sum(v["source_overlap_by_active_id"]["football_data_or_raw_understat_strict"] for v in running.values()),
        },
        "leagues": running,
        "xg_value_loading_probe": check_xg_value_semantics(model),
        "candidate_entrypoints": candidate_entrypoints(root, runtime, source.relative_to(root).as_posix(),
                                                       model, v7_reproduction, shadow_example),
        "interpretation": {
            "documented_inputs": "Weighted v5 trains from the five retained, pre-audited history JSON files; Current executes its v4 baseline anchor. The retained v6 training entry reads weighted artifact history, enriches only 5Dollar shots on/off target and possession, and calls v6 train.",
            "missing_stage": "Neither that score/venue JSON projection nor history_process.enrich copies a provider xG observation or performs an xG join. The stored report is a truthy-xg_evidence row count, and no fitted xG split exists. This is missing feature assembly, including contemporary HxG/AxG outside the selected score/venue rows.",
            "original_reproduction": "Replaying active input assembly on the original weighted histories produces identical test rows, including zero xG-evidence matches. The active inference path only reads the registered immutable fitted history and cannot acquire training xG from the fixture or a newly acquired SQLite/CSV record.",
            "unknown_old_command": "The training histories, summaries, providers, hashes and repeated enrichment survive. The exact bespoke October 10 history-selection SQL, original invocation arguments and upstream first publication times are unproven; the shown SQL is the audit query and source view.",
            "feature_definition": "At each target date the six most recent strictly earlier matches of each team in that cohort are searched for complete paired xG with HTTPS provenance and query_time no later than row observed_at. Own xG/xGA are means over available pairs. Coverage is number of pairs divided by max(1, number of recent games). Missing means are NaN in memory and JSON null in archived output; numeric zero is a valid observed xG. Two team rows per target, 38 features including six xG columns.",
            "archive_join": "Strict raw Understat linkage uses cohort, season, unambiguous registered team IDs and orientation, exact stored calendar date and the agreeing 90-minute result. Provider-native ID strings are not Canonical match IDs. Unzoned wall-clock comparisons are diagnostic. Unresolved date and orientation conflicts remain outside the strict count.",
            "before_fit_vs_asof": "October 10 HxG/AxG was in the pre-import SQLite snapshot before October 12 model builds. All five training-date endpoints are earlier than October 10. October 15 Understat capture is later than the builds. Earlier targets all predate those captures. Earliest publication remains unknown.",
            "candidate_input": "Use separate same-provider historical channels with match ID, home/away, 90-minute score, observation timestamp and raw hash. At a newly issued fixture only use completed prior rows captured by the cutoff. Keep missing masks. Refit a separately named candidate with a same-sample no-xG control and lock the evaluation splits; test on new frozen predictions. The preview above only checks feature input feasibility at an archived cutoff.",
        },
    }
    output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
