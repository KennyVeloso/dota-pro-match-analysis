"""Render the two championship sections from the published CSVs. No network required."""
import argparse
import csv
import re
from html import escape
from pathlib import Path

from download import ROOT


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def value_bar(value, maximum, label):
    width = 100 * value / maximum if maximum else 0
    return (f'<span class="edition-value"><span class="edition-track" aria-hidden="true">'
            f'<span style="width:{width:.2f}%"></span></span><span>{label}</span></span>')


def render(page, editions, games):
    held = [r for r in editions if r["held"] == "1"]
    peak = max(held, key=lambda r: int(r["prize_usd"]))
    peak_wins = max(int(r["comebacks"]) for r in held)
    peak_years = [r["year"] for r in held if int(r["comebacks"]) == peak_wins]
    total = sum(int(r["comebacks"]) for r in held)
    checked = sum(int(r["checked"]) for r in held)
    played = sum(int(r["played"]) for r in held)
    by_year = {r["year"]: r for r in held}
    def millions(row):
        return f'${int(row["prize_usd"]) / 1_000_000:.2f} million'
    summary = [f'<p class="edition-stat">{total} <span>confirmed comebacks</span></p>',
               f'<p>I could check the full gold history for <strong>{checked:,} of {played:,} games</strong>. '
               f'The highest count was <strong>{peak_wins} in {" and ".join(peak_years)}</strong>.</p>']
    prizes = [f'<p class="edition-stat">{millions(peak).replace(" million", "M")} <span>peak prize pool in {peak["year"]}</span></p>',
              f'<p>The pool rose from <strong>{millions(held[0])} in {held[0]["year"]}</strong> to its '
              f'{peak["year"]} peak. It fell to {millions(by_year["2024"])} in 2024, then reached '
              f'<strong>{millions(held[-1])} in {held[-1]["year"]}</strong>.</p>']
    count_rows, prize_rows = [], []
    for r in editions:
        y = r["year"]
        prefix = f'<tr data-year="{y}"><th scope="row">{y}</th>'
        source = escape(r["prize_source"], quote=True)
        if r["held"] == "0":
            gap = f'<a href="{source}">Tournament postponed to 2021</a>'
            count_rows.append(prefix + f'<td colspan="2" class="edition-gap">{gap}</td></tr>')
            prize_rows.append(prefix + f'<td class="edition-gap">{gap}</td></tr>')
            continue
        wins, amount = int(r["comebacks"]), int(r["prize_usd"])
        counts = value_bar(wins, peak_wins, str(wins))
        count_rows.append(prefix + f'<td>{counts}</td><td>{r["checked"]} / {r["played"]}</td></tr>')
        link = f'<a href="{source}" aria-label="{y} prize pool, ${amount:,}, source">${amount:,}</a>'
        prize_rows.append(prefix + f'<td>{value_bar(amount, int(peak["prize_usd"]), link)}</td></tr>')
    matches = [r for r in games if r["comeback"] == "1"]
    if len(matches) != total:
        raise ValueError("Game and edition counts disagree")
    game_rows = []
    for r in sorted(matches, key=lambda a: int(a["match_id"]), reverse=True):
        winner, opponent = escape(r["winner"]), escape(r["opponent"])
        label = (f"{winner} over {opponent}" if winner and opponent else f'Game {r["match_id"]}')
        url = f'https://www.opendota.com/matches/{int(r["match_id"])}/graphs'
        game_rows.append(f'<tr><th scope="row">{r["year"]}</th><td><a href="{url}">{label}</a></td>'
                         f'<td>{int(r["winner_deficit"]):,} gold</td></tr>')
    sections = {"comeback-summary": summary, "prize-summary": prizes, "count-rows": count_rows,
                "prize-rows": prize_rows, "game-rows": game_rows}
    for key, lines in sections.items():
        pattern = rf"(?m)^([ ]*)<!-- ti:{key} -->\n[\s\S]*?^\1<!-- /ti:{key} -->"
        def block(match):
            indent = match[1]
            return ("\n" + indent).join([indent + f"<!-- ti:{key} -->", *lines, f"<!-- /ti:{key} -->"])
        page, count = re.subn(pattern, block, page)
        if count != 1:
            raise ValueError(f"Expected one {key} section")
    return page


def publish(docs):
    index = docs / "index.html"
    page = render(index.read_text(encoding="utf-8"), read_rows(docs / "data/international-editions.csv"),
                  read_rows(docs / "data/international-games.csv"))
    index.write_bytes(page.encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, default=ROOT / "docs")
    publish(parser.parse_args().docs)
