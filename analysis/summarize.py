"""Rebuild the public gold tables with Python and SQLite from match-checkpoints.csv.gz."""
import csv
import gzip
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/data"
BANDS = {"all":"Any lead", "under1k":"1–999 gold", "1to3k":"1,000–2,999 gold",
         "3to5k":"3,000–4,999 gold", "5kplus":"5,000+ gold"}


def summarize():
    with sqlite3.connect(":memory:") as db:
        db.execute("""CREATE TABLE matches(match_id INTEGER PRIMARY KEY, date TEXT NOT NULL, duration_seconds INTEGER,
                      radiant_win INTEGER CHECK(radiant_win IN (0,1)), gold10 INTEGER, gold20 INTEGER, gold30 INTEGER)""")
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", encoding="utf-8", newline="") as source:
            reader = csv.reader(source)
            assert next(reader) == ["match_id","date","duration_seconds","radiant_win","gold10","gold20","gold30"]
            db.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?,?)", ([v if v != "" else None for v in r] for r in reader))
        total, first, last = db.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM matches").fetchone()
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute(Path(__file__).with_name("gold.sql").read_text(encoding="utf-8"))]
        # Compare the same calendar window in each season because 2026 is partial.
        calendar = [dict(r) for r in db.execute("""
            SELECT CAST(substr(date,1,4) AS INTEGER) AS year, COUNT(*) AS n,
                   SUM((gold20 > 0) = radiant_win) AS wins
            FROM matches WHERE gold20 <> 0 AND substr(date,6,5) <= ?
            GROUP BY year ORDER BY year
        """, (last[5:],))]
        sides = [dict(r) for r in db.execute("""
            SELECT CASE WHEN gold20 > 0 THEN 'Radiant' ELSE 'Dire' END AS leader,
                   COUNT(*) AS n, SUM((gold20 > 0) = radiant_win) AS wins
            FROM matches WHERE gold20 <> 0 GROUP BY leader ORDER BY leader
        """)]
    groups = {(r["year"],r["minute"],r["band"]): r for r in rows}
    years = sorted({r["year"] for r in rows if r["year"]})
    at20 = groups[0, 20, "all"]
    # Direct standardization: assign every year the same pooled lead-size mix.
    standardized = []
    for minute in (10,20,30):
        weights = {band: groups[0,minute,band]["n"] / groups[0,minute,"all"]["n"] for band in BANDS if band != "all"}
        for year in years:
            if all((year,minute,b) in groups for b in weights):
                rate = sum(w * groups[year,minute,b]["wins"] / groups[year,minute,b]["n"] for b,w in weights.items())
                standardized.append(dict(year=year,minute=minute,rate=rate))
    summary = dict(years=years, firstDate=first, lastDate=last,
                   overview=dict(matches=total, eligible20=at20["n"], wins20=at20["wins"]),
                   bands=[dict(id=k,label=v) for k,v in BANDS.items()], rows=rows, standardized=standardized,
                   sameCalendarWindow20=calendar, sides20=sides)
    (DATA / "gold.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (DATA / "gold-by-year.csv").open("w", newline="", encoding="utf-8") as out:
        writer=csv.DictWriter(out, fieldnames=["year","minute","band","n","wins","win_pct"], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, "win_pct": round(100*r["wins"]/r["n"],3)})
    print(json.dumps(summary["overview"]))


if __name__ == "__main__":
    summarize()
