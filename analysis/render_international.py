"""Render the two championship sections from the published CSVs. No network required."""
import argparse
import csv
import re
from html import escape
from pathlib import Path

from annual_trends import THRESHOLD
from download import ROOT
from international import EARLY_WINDOWS, OPENDOTA, VALVE


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def value_bar(value, maximum, label):
    width = 100 * value / maximum if maximum else 0
    return (f'<span class="edition-value"><span class="edition-track" aria-hidden="true">'
            f'<span style="width:{width:.2f}%"></span></span><span>{label}</span></span>')


def replay_graph(row):
    return f'https://www.opendota.com/matches/{int(row["match_id"])}/graphs'


def replay_evidence(games, editions_by_year, played, checked, confirmed):
    original = sum(r["gold_source"] == "Kaggle v257" for r in games)
    incomplete = sum(r["gold_source"] == "Incomplete graph" for r in games)
    recovered = sorted((r for r in games if r["gold_source"] == "OpenDota"),
                       key=lambda r: (-int(r["winner_deficit"]), int(r["match_id"])))
    if not played or len(games) != played or original + len(recovered) != checked or checked + incomplete != played:
        raise ValueError("Replay sources and championship coverage disagree")
    additional = sum(r["comeback"] == "1" for r in recovered)
    if additional:
        finding = f'The replays account for {additional:,} of the {confirmed:,} confirmed comebacks.'
    else:
        finding = f'The replays added no comebacks to the {confirmed:,} already confirmed.'
    summary = [
        f'<p>The Kaggle archive lacked a complete gold history for <strong>{played - original:,} of {played:,} '
        'championship games</strong>. I matched those games to OpenDota replays by match ID. '
        'I added up the gold for each team’s five players and checked that the difference matched the replay '
        'graph at every full minute.</p>',
        '<dl class="replay-counts">',
        f'  <div><dt>Complete in the archive</dt><dd>{original:,}</dd></div>',
        f'  <div class="recovered"><dt>Recovered from replays</dt><dd>{len(recovered):,}</dd></div>',
        f'  <div><dt>Still incomplete</dt><dd>{incomplete:,}</dd></div>',
        '</dl>',
        f'<p><strong>Coverage went from {original / played:.1%} to {checked / played:.1%}.</strong> '
        f'{finding} Games with incomplete records have unknown comeback status.</p>',
    ]
    example = []
    if recovered:
        largest = recovered[0]
        example = [
            f'<p class="note">Among the games I recovered, the largest deficit a winning team faced was <a href="{replay_graph(largest)}">'
            f'{int(largest["winner_deficit"]):,} gold in {int(largest["year"])}</a>. A major comeback requires '
            f'a deficit of more than {THRESHOLD:,} gold.</p>'
        ]
    rows = []
    for game in recovered:
        match, year = int(game["match_id"]), int(game["year"])
        league = int(editions_by_year[game["year"]]["league_id"])
        tournament = f"{OPENDOTA}/leagues/{league}/matches" if year in EARLY_WINDOWS else VALVE + str(league)
        rows.append(f'<tr><td><a href="{tournament}" aria-label="{year} championship match records">{year}</a></td>'
                    f'<th scope="row"><a href="{replay_graph(game)}" '
                    f'aria-label="Replay graph for {year} game {match}">{match}</a></th>'
                    f'<td>{int(game["winner_deficit"]):,} gold</td></tr>')
    return {"replay-summary": summary, "replay-example": example, "replay-rows": rows}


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
        url = replay_graph(r)
        game_rows.append(f'<tr><th scope="row">{r["year"]}</th><td><a href="{url}">{label}</a></td>'
                         f'<td>{int(r["winner_deficit"]):,} gold</td></tr>')
    sections = {"comeback-summary": summary, "prize-summary": prizes, "count-rows": count_rows,
                "prize-rows": prize_rows, "game-rows": game_rows, **replay_evidence(games, by_year, played, checked, total)}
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
