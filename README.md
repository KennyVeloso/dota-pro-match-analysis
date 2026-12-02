# Dota 2 Competitive Analysis

Dota 2 is a five-on-five competitive esport. I studied professional matches played from January 2016 through September 13, 2026. [Explore the interactive dashboard](https://kennyveloso.github.io/dota-pro-match-analysis/) · [Source dataset on Kaggle (v257)](https://www.kaggle.com/datasets/bwandowando/dota-2-pro-league-matches-2023?datasetVersionNumber=257)

## Project highlights

- Analyzed 211,051 professional esports matches with Python and SQL. Neither starting side had a clear advantage overall.
- Reconstructed team leads minute by minute and found a major comeback in about 1 in 240 tracked games.
- Calculated how often teams chose each of 127 characters across 189,441 matches and built a JavaScript dashboard to show how their popularity changed by year.

## Behind the numbers

| Measure | What the records show |
| --- | --- |
| Starting side | I counted each match ID once. Teams on Radiant won **108,108 games (51.2%)** and teams on Dire won **102,943 (48.8%)**. [Match results (compressed CSV)](docs/data/match-checkpoints.csv.gz) |
| Major comebacks | Gold buys equipment. In **835 of 200,737** games with complete gold records, the winner had trailed by more than 20,000 gold at some point. I checked the gold difference at each whole minute against all ten players’ records. [Comebacks by year](https://kennyveloso.github.io/dota-pro-match-analysis/#comebacks) |
| Character popularity | Each year, I divided a character’s picks by the number of tournament drafts with both teams identified and ten distinct characters recorded. Rubick ranked first overall with **47,833 picks** and led in **six of eleven years**. [Character rankings by year](https://kennyveloso.github.io/dota-pro-match-analysis/#character-trends) |

The dashboard also compares starting sides by which team picked characters first and tracks prize pools and comebacks at The International, Dota 2’s world championship. [Side and pick order](https://kennyveloso.github.io/dota-pro-match-analysis/#draft-sides) · [Prize pools](https://kennyveloso.github.io/dota-pro-match-analysis/#prize-pool) · [Championship comebacks](https://kennyveloso.github.io/dota-pro-match-analysis/#ti-comebacks)

## Reproduce the analysis

From the repository root, use Python 3.11 or later to run the checks and serve the dashboard. Open `http://localhost:8000/` in a browser.

```sh
python -m unittest discover -s tests
python -m http.server 8000 --directory docs
```

<details>
<summary>Rebuild the match results, comeback counts, and character rankings from the source files</summary>

Save the 9.23 GB Kaggle archive as `work/release-v257.zip`. The extraction script verifies the source tables against their published checksums. [Source checksums](analysis/source-files.sha256)

```sh
python analysis/download.py work/raw --archive work/release-v257.zip
python analysis/clock_audit.py work/release-v257.zip --output work/clocks
python analysis/extract_gold.py --raw work/raw --clocks work/clocks
python analysis/annual_trends.py work/raw work/release-v257.zip
python analysis/character_trends.py work/raw --archive work/release-v257.zip
python analysis/draft_order.py work/raw
```

</details>
