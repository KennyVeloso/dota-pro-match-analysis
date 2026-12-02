"""Build the dashboard's yearly and all-period character popularity rankings.

To recalculate the CSV from Kaggle release 257, run
python analysis/character_trends.py work/raw --archive work/release-v257.zip
Without arguments, rebuild the dashboard from docs/data/character-rates.csv.
"""
import argparse
import csv
import io
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from fractions import Fraction
from html import escape
from pathlib import Path
from zipfile import ZipFile

from draft import ROOT, load_matches
from render_blocks import fill_blocks


@dataclass(frozen=True)
class CharacterYear:
    name: str
    games: int
    picks: int
    wins: int
    through: date

    @property
    def pick_rate(self):
        return Fraction(self.picks, self.games)

    @property
    def win_rate(self):
        return Fraction(self.wins, self.picks) if self.picks else None


def percent(value):
    return "—" if value is None else f"{float(value):.2%}"


def write_counts(raw, archive, output):
    matches, _ = load_matches(raw)
    with ZipFile(archive) as source, source.open("Constants/Constants.Heroes.csv") as file:
        names = {int(row["id"]): row["localized_name"]
                 for row in csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig", newline=""))}

    games, picks, wins = Counter(), Counter(), Counter()
    through = {}
    for match in matches:
        day = datetime.fromtimestamp(match.start, timezone.utc).date()
        year = day.year
        through[year] = max(through.get(year, day), day)
        games[year] += 1
        for team, won in ((match.radiant, match.won), (match.dire, 1 - match.won)):
            for hero in team:
                picks[year, hero] += 1
                wins[year, hero] += won

    characters = sorted({hero for year, hero in picks})
    with io.StringIO(newline="") as text:
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(("year", "through_date", "character_id", "character", "eligible_games",
                         "picks", "wins", "pick_rate_pct", "win_rate_pct"))
        for year, count in sorted(games.items()):
            for hero in characters:
                chosen, won = picks[year, hero], wins[year, hero]
                writer.writerow((year, through[year].isoformat(), hero, names[hero], count, chosen, won,
                                 f"{100 * chosen / count:.4f}", f"{100 * won / chosen:.4f}" if chosen else ""))
        output.write_bytes(text.getvalue().encode("utf-8"))


def read_counts(path):
    years = defaultdict(dict)
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            year, hero = int(row["year"]), int(row["character_id"])
            if hero in years[year]:
                raise ValueError(f"Duplicate character {hero} in {year}")
            years[year][hero] = CharacterYear(row["character"], int(row["eligible_games"]), int(row["picks"]),
                                              int(row["wins"]), date.fromisoformat(row["through_date"]))
    return years


def popularity_ranking(rows):
    selected = [(hero, row) for hero, row in rows.items() if row.picks]
    return sorted(selected, key=lambda item: (-item[1].picks, item[1].name.casefold(), item[0]))


def combine_years(years):
    picks, wins = Counter(), Counter()
    names = {}
    total_games = 0
    last_date = date.min
    for year, rows in sorted(years.items()):
        coverage = {(r.games, r.through) for r in rows.values()}
        if len(coverage) != 1:
            raise ValueError(f"Inconsistent match coverage for {year}")
        games, through = coverage.pop()
        total_games += games
        last_date = max(last_date, through)
        for hero, row in rows.items():
            picks[hero] += row.picks
            wins[hero] += row.wins
            names[hero] = row.name
    return {hero: CharacterYear(name, total_games, picks[hero], wins[hero], last_date)
            for hero, name in names.items()}


def leader_summary(ranked, annual_firsts=None):
    _, leader = ranked[0]
    tied = [row.name for _, row in ranked if row.picks == leader.picks]
    if len(tied) > 1:
        return f'{" and ".join(tied)} shared first place with {leader.picks:,} picks each.'
    if annual_firsts is not None:
        first_years = sum(ranked[0][0] in firsts for firsts in annual_firsts)
        return f"{leader.name} ranked first overall and in {first_years} of the {len(annual_firsts)} years."
    if len(ranked) == 1:
        return f"{leader.name} was the only character picked."
    runner_up = ranked[1][1]
    margin = leader.picks - runner_up.picks
    return f"{leader.name} led {runner_up.name} by {margin:,} {'pick' if margin == 1 else 'picks'}."


def render(page, years):
    dates = sorted(years)
    if not dates:
        raise ValueError("No character data to rank")
    pooled = combine_years(years)
    all_ranked = popularity_ranking(pooled)
    annual_rankings = {year: popularity_ranking(years[year]) for year in dates}
    if not all_ranked or not all(annual_rankings.values()):
        raise ValueError("Each period needs at least one recorded pick")

    annual_firsts = [{hero for hero, row in ranked if row.picks == ranked[0][1].picks}
                     for ranked in annual_rankings.values()]
    summary = leader_summary(all_ranked, annual_firsts)
    options = []
    for index, period in enumerate(["all", *dates]):
        combined = period == "all"
        ranked = all_ranked if combined else annual_rankings[period]
        coverage = ranked[0][1]
        label = "All years" if combined else str(period)
        result = summary if combined else leader_summary(ranked)
        sample = f"{len(ranked)} characters picked across {coverage.games:,} eligible matches."
        if (combined or period == dates[-1]) and coverage.through < date(dates[-1], 12, 31):
            sample += f" The {dates[-1]} sample ends {coverage.through:%B} {coverage.through.day}."
            if not combined:
                label += " (partial)"
        options.append(f'<option value="{period}" data-index="{index}" data-games="{coverage.games}" '
                       f'data-result="{escape(result)}" data-sample="{escape(sample)}"'
                       f'{" selected" if combined else ""}>{label}</option>')
        if combined:
            reading = [f'<p id="character-result">{escape(result)}</p>',
                       f'<p class="note" id="character-sample">{escape(sample)}</p>']

    table = ['<tbody id="character-rows">']
    previous = None
    for position, (hero, row) in enumerate(all_ranked, 1):
        if row.picks != previous:
            rank = position
        previous = row.picks
        picks = [row.picks]
        wins = [row.wins]
        for year in dates:
            item = years[year].get(hero)
            picks.append(item.picks if item else 0)
            wins.append(item.wins if item else 0)
        rate = percent(row.pick_rate)
        table.append(f'  <tr data-hero="{hero}" data-picks="{",".join(map(str, picks))}" '
                     f'data-wins="{",".join(map(str, wins))}"><td>{rank}</td><th scope="row">{escape(row.name)}</th>'
                     f'<td>{row.picks:,}</td><td><span class="character-pick-rate">'
                     f'<span class="edition-track" aria-hidden="true"><span style="width:{rate}"></span></span>'
                     f'<span>{rate}</span></span></td><td>{percent(row.win_rate)}</td></tr>')
    table.append("</tbody>")
    return fill_blocks(page, "character", {"options": options, "reading": reading, "tables": table})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, nargs="?")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--docs", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    if bool(args.raw) != bool(args.archive):
        parser.error("Supply both the raw directory and --archive to recalculate the counts.")
    data = args.docs / "data/character-rates.csv"
    if args.raw:
        write_counts(args.raw, args.archive, data)
    page_path = args.docs / "index.html"
    page = render(page_path.read_text(encoding="utf-8"), read_counts(data))
    page_path.write_bytes(page.encode("utf-8"))
