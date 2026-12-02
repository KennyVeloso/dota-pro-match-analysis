"""Rebuild The International's edition totals and game-level evidence.

Use the v257 raw directory and zip from analysis/download.py. Cache public Valve
and OpenDota responses locally so the dataset and the charts can be rebuilt.
"""
import argparse
import csv
import io
import json
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from annual_trends import THRESHOLD, read_period, verified_curve, winner_deficit
from download import ROOT
from draft import numeric_id, records

LEAGUES = {2016: 4664, 2017: 5401, 2018: 9870, 2019: 10749, 2021: 13256,
           2022: 14268, 2023: 15728, 2024: 16935, 2025: 18324, 2026: 19719}
VALVE = "https://www.dota2.com/webapi/IDOTA2League/GetLeagueData/v001?league_id="
OPENDOTA = "https://api.opendota.com/api"
POSTPONEMENT = "https://www.dota2.com/newsentry/2200515455800410421"
EARLY_POOLS = {
    2016: (20_770_460, "https://www.guinnessworldrecords.com/news/2016/10/chinese-gaming-team-wins-largest-prize-for-an-esports-competition-ever-448932"),
    2017: (24_787_916, "https://www.dota2.com/international2018/battlepass/"),
}
# Local group-stage start, first playoff day, and midnight after the final, in UTC.
# In 2016–18 the public brackets omit single-game series or group tiebreakers.
EARLY_WINDOWS = {
    2016: ("2016-08-03T07:00", "2016-08-08T07:00", "2016-08-14T07:00", 16),
    2017: ("2017-08-02T07:00", "2017-08-07T07:00", "2017-08-13T07:00", 18),
    2018: ("2018-08-15T07:00", "2018-08-20T07:00", "2018-08-26T07:00", 18),
}


def cached_json(cache, name, url):
    path = cache / (name + ".json")
    if path.exists():
        return json.loads(path.read_bytes())
    request = Request(url, headers={"User-Agent": "KennyVeloso-DotaDashboard/1.0"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=30) as source:
                content = source.read()
            result = json.loads(content)
            temp = path.with_suffix(".tmp")
            temp.write_bytes(content)
            temp.replace(path)
            return result
        except HTTPError as error:
            if attempt == 3 or (error.code != 429 and error.code < 500):
                raise
            time.sleep(int(error.headers.get("Retry-After", 15)))
    raise RuntimeError(f"Could not download {url}")


def bracket_games(group):
    if "allstar" in group["name"].lower().replace(" ", "").replace("-", ""):
        return
    for node in group["nodes"]:
        for game in node["matches"]:
            if game["winning_team_id"] and game["winning_team_id"] in (node["team_id_1"], node["team_id_2"]):
                yield int(game["match_id"]), game["winning_team_id"]
    for child in group["node_groups"]:
        yield from bracket_games(child)


def championship_games(year, valve, cache):
    if year not in EARLY_WINDOWS:
        return dict(pair for group in valve["node_groups"] if group["phase"] in (2, 3)
                    for pair in bracket_games(group))
    start, playoffs, end, expected_teams = EARLY_WINDOWS[year]
    start, playoffs, end = (datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp()
                            for t in (start, playoffs, end))
    teams = {s[key] for s in valve["series_infos"] if start <= s["start_time"] < playoffs
             for key in ("team_id_1", "team_id_2")}
    if len(teams) != expected_teams or 0 in teams:
        raise ValueError(f"Unexpected group-stage field in {year}")
    history = cached_json(cache, f"od-league-{year}", f"{OPENDOTA}/leagues/{LEAGUES[year]}/matches")
    return {int(m["match_id"]): m["radiant_team_id" if m["radiant_win"] else "dire_team_id"]
            for m in history if start <= m["start_time"] < end
            and m.get("radiant_team_id") in teams and m.get("dire_team_id") in teams
            and isinstance(m.get("radiant_win"), bool)}


def replay_depth(cache, match, league, winning_team):
    data = cached_json(cache, f"od-match-{match}", f"{OPENDOTA}/matches/{match}")
    if data.get("match_id") != match or data.get("leagueid") != league or data.get("game_mode") != 2:
        raise ValueError(f"Unexpected replay for championship match {match}")
    won = data.get("radiant_win")
    side_ids = (data.get("radiant_team_id"), data.get("dire_team_id"))
    if winning_team in side_ids and side_ids[0] != side_ids[1]:
        official_result = winning_team == side_ids[0]
        if won is not None and won != official_result:
            raise ValueError(f"Replay and bracket disagree for {match}")
        won = official_result
    if not isinstance(won, bool):
        raise ValueError(f"Cannot identify the winning side for {match}")
    players = [(match, p["player_slot"], json.dumps(p.get("times")), json.dumps(p.get("gold_t")))
               for p in data.get("players", [])]
    gold = dict(enumerate(data.get("radiant_gold_adv") or []))
    curve = verified_curve(players, gold, data["duration"])
    depth = winner_deficit(curve, won) if curve is not None else None
    names = tuple((data.get(side + "_team") or {}).get("name", "") for side in ("radiant", "dire"))
    return won, depth, names


def edition(year, raw, archive, cache):
    league = LEAGUES[year]
    source = VALVE + str(league)
    valve = cached_json(cache, f"valve-{year}", source)
    if valve["info"]["league_id"] != league:
        raise ValueError(f"Unexpected Valve league for {year}")
    ids = championship_games(year, valve, cache)
    if not ids:
        raise ValueError(f"No championship games in {year}")
    period = "202608" if year == 2026 else str(year)
    checked, _ = read_period(raw, archive, period, ids)
    gold = {mid: (won, depth) for mid, _, won, depth in checked}
    teams = {int(r["match_id"]): r
             for r in records(raw / period / "teams.csv") if int(r["match_id"]) in ids}
    games = []
    for match in sorted(ids):
        won, depth = gold.get(match, (None, None))
        team = teams.get(match, {})
        names = tuple(team.get(side + ".name", "") for side in ("radiant", "dire"))
        if won is not None:
            match_winner = numeric_id(team.get(("radiant" if won else "dire") + ".team_id"))
            if match_winner and match_winner != ids[match]:
                raise ValueError(f"Source and bracket disagree for {match}")
        origin = "Kaggle v257"
        if depth is None:
            previous_result = won
            won, depth, api_names = replay_depth(cache, match, league, ids[match])
            if previous_result is not None and previous_result != won:
                raise ValueError(f"Conflicting winners for match {match}")
            names = tuple(a or b for a, b in zip(names, api_names))
            origin = "OpenDota" if depth is not None else "Incomplete graph"
        comeback = None if depth is None else int(depth > THRESHOLD)
        games.append({"year": year, "match_id": match, "gold_source": origin, "winner_deficit": depth,
                      "comeback": comeback, "winner": names[0 if won else 1] if comeback else "",
                      "opponent": names[1 if won else 0] if comeback else ""})
    amount, prize_source = EARLY_POOLS.get(year, (valve["prize_pool"]["total_prize_pool"], source))
    if amount <= 0:
        raise ValueError(f"Missing prize pool for {year}")
    summary = {"year": year, "held": 1, "league_id": league, "played": len(games),
               "checked": sum(g["comeback"] is not None for g in games),
               "comebacks": sum(g["comeback"] == 1 for g in games), "prize_usd": amount,
               "prize_source": prize_source}
    return summary, games


def write_csv(path, rows):
    content = io.StringIO(newline="")
    writer = csv.DictWriter(content, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(content.getvalue().encode("utf-8"))
    temp.replace(path)


def publish(raw, archive, cache, output, jobs):
    cache.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    editions = []
    games = []
    with ProcessPoolExecutor(jobs) as workers:
        results = [workers.submit(edition, y, raw, archive, cache) for y in LEAGUES]
        for result in results:
            summary, matches = result.result()
            editions.append(summary)
            games.extend(matches)
    if len({row["match_id"] for row in games}) != len(games):
        raise ValueError("A game was assigned to more than one edition")
    editions.append({"year": 2020, "held": 0, "prize_source": POSTPONEMENT})
    write_csv(output / "international-editions.csv", sorted(editions, key=lambda r: r["year"]))
    write_csv(output / "international-games.csv", games)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("--cache", type=Path, default=ROOT / "work/international")
    p.add_argument("--output", type=Path, default=ROOT / "docs/data")
    p.add_argument("--jobs", type=int, default=3)
    opts = p.parse_args()
    publish(opts.raw, opts.archive, opts.cache, opts.output, opts.jobs)
