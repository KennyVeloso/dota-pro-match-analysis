"""Compare draft order with match outcomes in Kaggle release 257.

Run with the raw directory from download.py to rebuild the CSV and dashboard.
With no arguments, rebuild the dashboard from the published yearly counts.
"""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from download import PERIODS, ROOT
from draft import numeric_id, records
from render_blocks import fill_blocks
from scheduling import load_series


SCOPES = ("all", "openers")
SIDES = ("radiant", "dire")
PICK_ORDERS = ("first", "second")
# Each game pairs these two side/pick combinations and has exactly one winner.
OPPONENT = {"radiant_first": "dire_second", "radiant_second": "dire_first",
            "dire_first": "radiant_second", "dire_second": "radiant_first"}
CSV_PATH = ROOT / "docs/data/draft-order.csv"
PAGE_PATH = ROOT / "docs/index.html"


def first_picker(picks):
    """Return 0 (Radiant) or 1 (Dire) for an unambiguous ten-character draft."""
    if len(picks) != 10:
        return None
    orders, teams, heroes = zip(*picks)
    if min(orders) < 0 or len(set(orders)) != 10 or 0 in heroes or len(set(heroes)) != 10:
        return None
    if teams.count(0) != 5 or teams.count(1) != 5:
        return None
    first, second = sorted(picks)[:2]
    return first[1] if first[1] != second[1] else None


def pick_position(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return -1
    return int(value) if value >= 0 and value.is_integer() else -1


def count_drafts(raw):
    openers = {series.matches[0] for series in load_series(raw)}
    seen = set()
    counts = defaultdict(Counter)
    through = {}
    for period in PERIODS:
        folder = raw / period
        games = {}
        for row in records(folder / "main_metadata.csv"):
            match = int(row["match_id"])
            if match in seen:
                raise ValueError(f"Repeated match ID {match} in the match metadata")
            seen.add(match)
            winner = {"true": 0, "false": 1}.get(row["radiant_win"].lower())
            if numeric_id(row["game_mode"]) != 2 or not numeric_id(row["duration"]) or winner is None:
                continue
            day = row["start_date_time"][:10]
            if day:
                games[match] = (day, winner)

        picks = defaultdict(list)
        for row in records(folder / "picks_bans.csv"):
            if row["is_pick"].lower() == "true":
                match = int(row["match_id"])
                if match in games:
                    picks[match].append((pick_position(row["order"]), pick_position(row["team"]),
                                         numeric_id(row["hero_id"])))

        for match, (day, winner) in games.items():
            year = int(day[:4])
            first = first_picker(picks.get(match, ()))
            for scope in (SCOPES if match in openers else ("all",)):
                key = (year, scope)
                group = counts[key]
                group["candidate_games"] += 1
                if first is not None:
                    order = "first" if first == winner else "second"
                    group[f"{order}_pick_wins"] += 1
                    group[f"{SIDES[winner]}_{order}_wins"] += 1
                    through[key] = max(through.get(key, day), day)
    if sum(c["candidate_games"] for (year, scope), c in counts.items() if scope == "openers") != len(openers):
        raise ValueError("Some series openers have no match result")
    return counts, through


def percent(wins, games):
    return f"{100 * wins / games:.2f}%" if games else "—"


def write_counts(raw, destination):
    counts, through = count_drafts(raw)
    with destination.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        side_fields = [f"{combo}_{field}" for combo in OPPONENT for field in ("wins", "games", "win_pct")]
        writer.writerow(["year", "scope", "through_date", "candidate_games", "eligible_games",
                         "first_pick_wins", "second_pick_wins", "first_pick_win_pct", "second_pick_win_pct",
                         *side_fields])
        for (year, scope), c in sorted(counts.items()):
            first, second = c["first_pick_wins"], c["second_pick_wins"]
            games = first + second
            rates = [percent(w, games).removesuffix("%") if games else "" for w in (first, second)]
            breakdown = []
            for combo, opponent in OPPONENT.items():
                won = c[f"{combo}_wins"]
                played = won + c[f"{opponent}_wins"]
                breakdown.extend((won, played, percent(won, played).removesuffix("%") if played else ""))
            writer.writerow([year, scope, through.get((year, scope), ""), c["candidate_games"], games,
                             first, second, *rates, *breakdown])


def side_table(scope, rows, labels):
    fields = [f"{combo}_{unit}" for combo in OPPONENT for unit in ("wins", "games")]
    total = {field: sum(int(row[field]) for row in rows) for field in fields}
    hidden = "" if scope == "all" else " hidden"
    lines = [f'<tbody data-scope="{scope}"{hidden}>']
    for row in [dict(year="all", **total), *sorted(rows, key=lambda r: r["year"])]:
        year = row["year"]
        cells = [f'<th scope="row">{labels.get(year, "All years")}</th>']
        for combo in OPPONENT:
            wins, games = int(row[combo + "_wins"]), int(row[combo + "_games"])
            cells.append(f'<td data-matchup="{combo}" data-wins="{wins}" data-games="{games}">'
                         f'{percent(wins, games)}</td>')
        lines.append(f'  <tr data-year="{year}">{"".join(cells)}</tr>')
    lines.append('</tbody>')
    return lines, total


def side_cards(total):
    lines = []
    for side in SIDES:
        name = side.title()
        lines.extend([f'<section class="draft-side-card" aria-labelledby="draft-{side}-title">',
                      f'  <header class="side-heading"><h4 id="draft-{side}-title">{name}</h4>'
                      f'<span id="{side}-draft-period" hidden></span></header>', '  <dl class="side-metrics">'])
        for order in PICK_ORDERS:
            key = f"{side}_{order}"
            wins, games = total[key + "_wins"], total[key + "_games"]
            lines.extend([f'    <div class="pick-{order}"><dt>{order.title()} pick</dt>',
                          f'      <dd><strong id="{key}-rate">{percent(wins, games)}</strong>'
                          f'<span id="{key}-count">{wins:,} wins in {games:,} games</span></dd></div>'])
        lines.extend(['  </dl>', f'  <figure class="side-history" id="{side}-history" hidden>',
                      '    <figcaption>Win rate by year</figcaption>',
                      f'    <div class="side-plot" id="{side}-draft-plot"></div>',
                      '  </figure>', '</section>'])
    return lines


def render(page, rows):
    years = sorted({r["year"] for r in rows})
    last_date = max(r["through_date"] for r in rows)
    partial = last_date[5:] != "12-31"
    labels = {y: y + (" (partial)" if partial and y == last_date[:4] else "") for y in years}
    options = [f'<option value="{y}">{labels[y]}</option>' for y in years]
    tables = []
    side_tables = []
    side_totals = {}
    totals = {}
    for scope in SCOPES:
        subset = [r for r in rows if r["scope"] == scope]
        yearly = {r["year"]: (int(r["first_pick_wins"]), int(r["second_pick_wins"])) for r in subset}
        if len(yearly) != len(subset) or set(yearly) != set(years):
            raise ValueError(f"Incomplete or duplicate yearly counts for {scope}")
        side_body, side_totals[scope] = side_table(scope, subset, labels)
        side_tables.extend(side_body)
        first_total = sum(first for first, _ in yearly.values())
        second_total = sum(second for _, second in yearly.values())
        totals[scope] = (first_total, second_total)
        hidden = "" if scope == "all" else " hidden"
        tables.append(f'<tbody data-scope="{scope}"{hidden}>')
        for year, (first, second) in [("all", totals[scope]), *sorted(yearly.items())]:
            games = first + second
            label = labels.get(year, "All years")
            tables.append(f'  <tr data-year="{year}" data-first="{first}" data-second="{second}">'
                          f'<th scope="row">{label}</th><td>{games:,}</td>'
                          f'<td>{percent(first, games)}</td><td>{percent(second, games)}</td></tr>')
        tables.append('</tbody>')

    first, second = totals["all"]
    games = first + second
    summary = ['<div class="draft-pair">']
    for label, key, wins in [("First pick", "first", first), ("Second pick", "second", second)]:
        summary.append(f'  <div><h3>{label}</h3><p class="draft-rate" id="draft-{key}-rate">'
                       f'{percent(wins, games)}</p><p id="draft-{key}-wins">{wins:,} wins</p></div>')
    bar_hidden = "" if games else " hidden"
    summary += ['</div>', f'<div class="draft-bar" id="draft-bar" aria-hidden="true"{bar_hidden}>'
                f'<span id="draft-first-bar" style="width:{100 * first / games if games else 0:.4f}%"></span></div>',
                f'<p class="draft-sample" id="draft-sample">{games:,} games with a complete draft.</p>']
    end = date.fromisoformat(last_date)
    openers = sum(int(row["candidate_games"]) for row in rows if row["scope"] == "openers")
    cutoff = [f'<p class="note">Draft order was verified in {sum(totals["openers"]):,} of {openers:,} '
              'best-of-three opening games. Each team must have five recorded character picks. Bans are skipped. '
              f'The {end.year} sample ends {end:%B} {end.day}. The coin-flip winner is unrecorded.</p>']
    period = ['<p class="note side-period"><span id="draft-chart-hint" hidden>'
              'Select a year on either chart to see the win counts. </span>'
              f'The {end.year} sample ends {end:%B} {end.day}.</p>']
    return fill_blocks(page, "draft-order", {"years": options, "summary": summary, "tables": tables, "coverage": cutoff,
                                             "side-cards": side_cards(side_totals["all"]), "side-tables": side_tables,
                                             "side-period": period})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("raw", type=Path, nargs="?")
    args = ap.parse_args()
    if args.raw:
        write_counts(args.raw, CSV_PATH)
    page = render(PAGE_PATH.read_text(encoding="utf-8"), list(records(CSV_PATH)))
    PAGE_PATH.write_bytes(page.encode("utf-8"))
