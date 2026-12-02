"""Audit repeated match IDs, entity keys and identical rows in the pinned Kaggle ZIP.

An identical row has the same parsed field values after dropping the CSV export
index. Event tables can legitimately repeat observations. This is a read-only
audit; it does not delete source records.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile


# Empty string means one row per match. Other event tables have no assumed key.
POSITIONS = {"main_metadata": "", "teams": "", "players": "player_slot",
             "radiant_gold_adv": "minute", "radiant_exp_adv": "minute",
             "picks_bans": "order", "draft_timings": "order"}


def count_group(rows, offset, position):
    content, keys = set(), set()
    n = missing = keyed = 0
    for row in rows:
        n += 1
        content.add(tuple(row[offset:]))
        if position is not None:
            value = row[position] if position >= 0 else "match"
            if not value:
                missing += 1
                continue
            key, dot, fraction = value.partition(".")
            keys.add(key if dot and fraction and not fraction.strip("0") else value)
            keyed += 1
    exact = n - len(content)
    repeated = keyed - len(keys)
    return Counter(rows=n, identicalExtraRows=exact, groupsWithIdenticalRows=int(exact > 0),
                   extraRowsAtKey=repeated, groupsWithRepeatedKey=int(repeated > 0),
                   missingKeyRows=missing)


def scan_part(job):
    archive, member = job
    csv.field_size_limit(128 * 1024 * 1024)
    name = Path(member).stem
    with ZipFile(archive) as release:
        def groups():
            with release.open(member) as binary, io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                columns = next(reader)
                offset = int(columns[0] == "" or columns[0].startswith("Unnamed:"))
                field = POSITIONS.get(name)
                position = columns.index(field) if field else (-1 if field == "" else None)
                if "match_id" not in columns:
                    yield None, reader, offset, position
                    return
                id_pos = columns.index("match_id")
                for match, rows in groupby(reader, lambda r: int(r[id_pos])):
                    yield match, rows, offset, position

        ids, split, repeated_team_ids = set(), set(), set()
        counts = Counter()
        for match, rows, offset, position in groups():
            block = count_group(rows, offset, position)
            counts.update(block)
            if name == "teams" and (block["rows"] > 1 or match in ids):
                repeated_team_ids.add(match)
            if match is not None:
                if match in ids:
                    split.add(match)
                ids.add(match)
        # Some exports place additional rows for a match later in the file.
        # Recombine just those groups to count duplicates across both positions.
        if split:
            joined = defaultdict(list)
            for match, rows, offset, position in groups():
                if match in split:
                    block = list(rows)
                    counts.subtract(count_group(block, offset, position))
                    joined[match].extend(block)
            for rows in joined.values():
                counts.update(count_group(rows, offset, position))
    return name, member, ids, counts, repeated_team_ids


def check_exports(directory, canonical, repeated_teams):
    def summarize(counts):
        return {"matchIdEntries": counts.total(), "distinctMatchIds": len(counts),
                "repeatedMatchIdEntries": counts.total() - len(counts),
                "idsOutsideMatchList": len(counts.keys() - canonical)}

    with gzip.open(directory / "match-checkpoints.csv.gz", "rt", newline="") as f:
        match_ids = Counter(int(r["match_id"]) for r in csv.DictReader(f))
    with (directory / "nouns-renewal-2022.csv").open(newline="") as f:
        case_ids = Counter(int(r["match_id"]) for r in csv.DictReader(f))
    series, games = Counter(), Counter()
    with (directory / "series-scheduling.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            series[row["league_id"], row["series_id"]] += 1
            games.update(map(int, row["match_ids"].split()))
    return {"matchCheckpoints": {**summarize(match_ids), "sourceMatchesMissing": len(canonical - match_ids.keys())},
            "scheduling": {**summarize(games), "seriesRows": series.total(), "distinctSeries": len(series),
                           "matchesWithRepeatedSourceTeamRows": len(repeated_teams & games.keys())},
            "sponsorship": summarize(case_ids)}


def audit(archive, jobs, directory):
    totals = defaultdict(Counter)
    all_ids = defaultdict(set)
    repeated_teams = set()
    with ZipFile(archive) as z:
        files = sorted((f for f in z.infolist() if f.filename.endswith(".csv")),
                       key=lambda f: -f.file_size)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for name, member, ids, counts, repeated in pool.map(scan_part, [(archive, f.filename) for f in files]):
            if not all_ids[name].isdisjoint(ids):
                raise ValueError(f"Match IDs span multiple {name} partitions, including {member}")
            all_ids[name].update(ids)
            totals[name].update(counts)
            repeated_teams.update(repeated)
    canonical = all_ids["main_metadata"]
    result = {}
    for name, counts in sorted(totals.items()):
        row = {"rows": counts["rows"], "identicalExtraRows": counts["identicalExtraRows"]}
        if all_ids[name]:
            row.update(distinctMatchIds=len(all_ids[name]), idsOutsideMatchList=len(all_ids[name]-canonical),
                       matchesWithIdenticalRows=counts["groupsWithIdenticalRows"])
        if name in POSITIONS:
            row.update(key="match_id" + (" + " + POSITIONS[name] if POSITIONS[name] else ""),
                       extraRowsAtKey=counts["extraRowsAtKey"], matchesWithRepeatedKey=counts["groupsWithRepeatedKey"],
                       missingKeyRows=counts["missingKeyRows"])
        result[name] = row
    with archive.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return {"release": 257, "archiveSha256": digest, "csvFiles": len(files), "tables": result,
            "dashboardExports": check_exports(directory, canonical, repeated_teams)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--dashboard-data", type=Path, default=Path(__file__).resolve().parents[1] / "docs/data")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.archive, args.jobs, args.dashboard_data)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
