"""Build the dashboard's character comparison from the published yearly counts.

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


FIRST, LAST = 2024, 2025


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


def comparison_row(before, after):
    earlier, later = before.win_rate, after.win_rate
    change = ""
    if earlier is not None and later is not None:
        difference = 100 * (later - earlier)
        direction = "fell" if difference < 0 else "rose" if difference > 0 else ""
        sign = "−" if difference < 0 else "+" if difference > 0 else ""
        change = f'<small class="character-delta {direction}">{sign}{float(abs(difference)):.2f} pts</small>'
    return (f'<tr><th scope="row">{escape(after.name)}</th><td>{percent(before.pick_rate)}</td>'
            f'<td>{percent(after.pick_rate)}</td><td>{percent(earlier)}</td><td>{percent(later)}{change}</td></tr>')


def render(page, years):
    first, last = years[FIRST], years[LAST]
    eligible = [hero for hero in first if first[hero].picks and hero in last and last[hero].picks]
    ranked = sorted(eligible, key=lambda hero: (first[hero].pick_rate - last[hero].pick_rate, hero))[:10]
    if len(ranked) < 10:
        raise ValueError("Ten characters must have picks in both comparison years")
    first_total, last_total = first[ranked[0]].games, last[ranked[0]].games
    ranking = (f'<p>These ten had the largest increases in pick rate from {FIRST} to {LAST} among the '
               f'{len(eligible)} characters played in both years. The comparison covers '
               f'<strong>{first_total + last_total:,} professional games</strong> with two identified teams '
               'and all ten character choices recorded.</p>')
    options, tables, reading = [], [], []
    dates = sorted(years)
    for start, end in zip(dates, dates[1:]):
        baseline, current = years[start], years[end]
        left, right = baseline[ranked[0]], current[ranked[0]]
        comparable = [hero for hero in ranked if baseline[hero].picks and current[hero].picks]
        lower = sum(current[hero].win_rate < baseline[hero].win_rate for hero in comparable)
        result = f"{lower} of {len(comparable)} characters picked in both years had a lower win rate in {end}."
        sample = f"{left.games:,} eligible games in {start} and {right.games:,} in {end}."
        partial = end == dates[-1] and right.through < date(end, 12, 31)
        label = f"{start} to {end}"
        if partial:
            label += " (partial)"
            sample += f" The {end} sample ends {right.through:%B} {right.through.day}."
        default = (start, end) == (FIRST, LAST)
        options.append(f'<option value="{end}" data-first="{start}" data-last="{end}" data-result="{escape(result)}" '
                       f'data-sample="{escape(sample)}"{" selected" if default else ""}>{label}</option>')
        tables.append(f'<tbody data-end-year="{end}"{"" if default else " hidden"}>')
        tables.extend("  " + comparison_row(baseline[hero], current[hero]) for hero in ranked)
        tables.append("</tbody>")
        if default:
            reading = [f'<p id="character-result">{escape(result)}</p>',
                       f'<p class="note" id="character-sample">{escape(sample)}</p>']
    return fill_blocks(page, "character", {"ranking": [ranking], "options": options, "reading": reading, "tables": tables})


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
