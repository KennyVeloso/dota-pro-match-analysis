# Dota 2 match analysis

## Comebacks and starting sides

Across 200,737 professional games with complete minute-by-minute gold records, 835 winners had fallen more than 20,000 gold behind. That works out to roughly one comeback in every 240 games. In a separate sample of 52,924 best-of-three opening games, teams playing the Radiant side won 50.4%. Side choice after the coin flip is unrecorded. The yearly charts cover 2016 through September 13, 2026. [Interactive dashboard](https://kennyveloso.github.io/dota-pro-match-analysis/#annual-trends) · [Yearly counts](docs/data/annual-trends.csv)

The Python analysis checks every whole minute against all ten player records. SQL groups each game once and calculates separate annual counts for complete gold graphs and series openers. After extracting the original archive as described below, run `python analysis/annual_trends.py work/raw work/release-v257.zip` to regenerate both charts and the example game. [Analysis code](analysis/annual_trends.py)

## The International, 2016–2026

I confirmed 10 wins after a team fell more than 20,000 gold behind in the world championship. There were complete gold records for 1,706 of 1,726 games across ten editions. The 2026 championship had four such wins. The reported prize pool peaked at $40,018,195 in 2021 and reached $3,906,263 in 2026. The tournament scheduled for 2020 took place in 2021. [Championship games](https://kennyveloso.github.io/dota-pro-match-analysis/#ti-comebacks) · [Prize pools and sources](https://kennyveloso.github.io/dota-pro-match-analysis/#prize-pool)

For 2016–18, I used Valve’s group-stage teams and the championship dates to identify OpenDota’s event games, including tiebreakers. For later editions I used the game IDs credited to Valve’s competitive brackets. I checked gaps in the source archive against OpenDota replays with the same ten-player, minute-by-minute gold checks. Fifteen additional games had complete graphs. Empty comeback fields in the game CSV mark incomplete coverage. [Game records](docs/data/international-games.csv) · [Edition totals and prize sources](docs/data/international-editions.csv)

To rebuild these two dashboard sections after extracting the source archive, run `python analysis/international.py work/raw work/release-v257.zip` and then `python analysis/render_international.py`. The renderer also works offline from the two published CSVs.

## Earlier scheduling analysis

A best-of-three series ends when a team wins two games. I tested whether using the length of earlier series at each tournament would work better than booking two hours for everybody. The test covered 18,603 series from January 1, 2024 through September 13, 2026.

| Plan | Average playing time reserved | Series that would run over |
| --- | ---: | ---: |
| Two hours for every series | 120 minutes | 1,226 of 18,603 (6.6%) |
| Time based on earlier series | 120.1 minutes | 651 of 18,603 (3.5%) |

The second plan would have had 575 fewer overruns. For example, on September 24, 2025, BOOM Esports and Team Aureus needed 126 minutes to play three games. The forecast allowed 130 minutes based on earlier results at that tournament. A production schedule would add time for breaks, pauses and on-air segments separately. [Game one](https://www.opendota.com/matches/8477679684) · [Game two](https://www.opendota.com/matches/8477764945) · [Game three](https://www.opendota.com/matches/8477818904)

A separate test gave every series 130 minutes. That covered 17,923 series (96.3%). The tournament forecast covered 17,952 (96.5%) and reserved 9.9 fewer minutes per series on average.

The forecast looks up the 95th percentile of up to 30 completed series in the same tournament. With fewer than 15 available, it uses a pooled estimate from 2016–2021. I used 2022–2023 to set the 130-minute comparison and calibrate a common allowance for the forecast. Slots round up to five-minute increments. Each test estimate uses only results available before that series started.

I joined match and team records by match ID and grouped Captain’s Mode games by tournament and series ID. Each series needed the same two teams, matching best-of-three format, consecutive non-overlapping games and a second win in its final game. Each row of the downloadable forecast includes the game IDs, actual seconds and both budgets.

[Series-level forecasts (CSV)](docs/data/series-scheduling.csv) · [Reproduce the forecast](analysis/scheduling.py)

## Did a game count twice?

I checked all 233 CSV files in release 257. Its 211,051 match records have 211,051 distinct match IDs. The dashboard’s full match export contains the same IDs once each. Across the scheduling test, all 44,900 game IDs and all 18,603 tournament/series ID pairs are unique.

The source team table has two records for each of 72 matches. Team names or other details differ across those records. Only 22 of these games appear in the scheduling test, each once. The player records and gold samples are unique at their respective levels of one row per player slot or sample number within a match. The ability reference table has seven extra identical rows and plays no part in the scheduling calculation. [Full audit results](docs/data/duplicate-audit.json) · [Duplicate check code](analysis/audit_duplicates.py)

## Wins from ahead and comeback rates

**Did a gold lead at 20 minutes matter in every year of pro Dota 2?** Yes. The leading team won **143,808 of 192,599 eligible games (74.7%)**. The annual rate ranged from **73.2% in 2020** to **78.8% in 2016**. In the partial 2026 season it was **74.5%** through September 13.

[Explore the results](https://kennyveloso.github.io/dota-pro-match-analysis/) · [Download annual counts](docs/data/gold-by-year.csv) · [Download match-level checkpoints](docs/data/match-checkpoints.csv.gz) · [Source dataset, version 257](https://www.kaggle.com/datasets/bwandowando/dota-2-pro-league-matches-2023?datasetVersionNumber=257)

## How big a lead?

Gold buys the items that make a team's heroes stronger. A one-gold advantage and a 5,000-gold advantage both count as playing from ahead, but they tell different stories.

| Lead at 20:00 | Games | Leader wins | Win rate |
| --- | ---: | ---: | ---: |
| 1–999 gold | 25,668 | 13,627 | 53.1% |
| 1,000–2,999 | 46,549 | 28,607 | 61.5% |
| 3,000–4,999 | 38,161 | 27,663 | 72.5% |
| 5,000 or more | 82,221 | 73,911 | 89.9% |

Two games between the same teams illustrate the count. On October 29, 2023, Team Spirit led Gaimin Gladiators by **6,034 gold** at 20:00 and won. Later that day, Gaimin led Spirit by **6,656** at the same checkpoint and lost. Those two matches add two games and one win to the 5,000+ group. [First match](https://www.opendota.com/matches/7406424070) · [Later match](https://www.opendota.com/matches/7406531302)

## Comparing eleven calendar years

The dashboard shows annual counts for the 10:00, 20:00 and 30:00 checkpoints. Every match contributes at most once per checkpoint. Later checkpoints describe games that lasted that long. Rates at different checkpoints therefore reflect somewhat different groups of games.

Two checks address changes in the calendar or in the mix of games:

- **Hold the size of the lead constant.** Apply the pooled frequencies of the four lead-size bands to each year's own win rates. With this common mix, annual minute-20 rates ranged from **72.8% to 78.5%**, compared with 73.2% to 78.8% in the observed games. The dashboard lets you switch between the two views.
- **Use the same part of each year.** Restrict every season to January 1 through September 13, the last date available in 2026. The minute-20 leader still won more than 70% of eligible games in every year. The counts behind this check are in [gold.json](docs/data/gold.json).

These are associations in the published league matches. Team strength, patch changes, tournament coverage and matchups can influence both the lead and the outcome. A fixed amount of gold can also buy different things across patches.

## Getting the game clock right

The release contains 211,051 distinct match IDs. The gold CSV's `minute` field is a one-based position in a sequence. Most sequences start at game time zero, but some start late or skip a sample. For each match I matched the ten player clocks, found the exact elapsed second, and computed Radiant's cumulative gold minus Dire's from the ten player records. I used a checkpoint only when the match-level gold row agreed with that calculation. A positive difference is a Radiant lead; a negative difference is a Dire lead.

Of the 211,051 games, 9,787 had already ended by 20:00, 6,605 lacked a verified clock and player-gold sample, 1,620 lacked the matching team-gold row, and 440 were tied. That leaves **192,599** with an identifiable leader. The SQL compares that leader with the final winner. [SQL query](analysis/gold.sql) · [Coverage counts](docs/data/coverage.json)

## Before the game: do the hero picks help?

I compared two pregame forecasts on Captain's Mode matches with two identified teams and ten distinct hero picks. The first uses team ratings and a Radiant-side adjustment. The second adds a rating for each hero. Both use only results available before the forecast. The models warm up on 2016–2023 and continue updating from completed matches during the 2024–September 2026 test period.

| Forecast | Matches tested | Accuracy | Brier score |
| --- | ---: | ---: | ---: |
| Team ratings | 66,390 | 55.7% | 0.24499 |
| Team ratings and hero picks | 66,390 | 56.2% | 0.24476 |

The gain was small. The 95% paired week-bootstrap interval for the change in Brier score was −0.00065 to +0.00018, and the change varied by year. Lower Brier scores mean the assigned probabilities were closer to the outcomes. The hero model uses individual hero effects; lineup combinations could behave differently. [Forecast code](analysis/draft.py) · [Yearly forecast results](docs/data/draft.json)

## Reproduce the analysis

Use Python 3.11 or later. All scripts use the standard library.

**From the published match-level data**, regenerate the annual gold tables and open the website locally:

```sh
python analysis/summarize.py
python -m unittest discover -s tests
python -m http.server 8000 --directory docs
```

Open `http://localhost:8000`. In the compressed CSV, `radiant_win` is 1 for a Radiant victory and 0 for Dire. Each `gold` column is the verified signed lead at that game minute. A blank marks a missing or ineligible snapshot, and zero marks a tie.

**From the original files**, download [version 257 of BwandoWando's dataset](https://www.kaggle.com/datasets/bwandowando/dota-2-pro-league-matches-2023?datasetVersionNumber=257) as `work/release-v257.zip` (9.23 GB). The archive SHA-256 is `fff6d923e3de6a8623765a91057f2043b7f7a5a182a7d680805b755912307320`. The clock audit streams the player tables directly from the zip.

```sh
python analysis/download.py work/raw --archive work/release-v257.zip
python analysis/clock_audit.py work/release-v257.zip --output work/clocks --jobs 4
python analysis/extract_gold.py --raw work/raw --clocks work/clocks
python analysis/summarize.py
python analysis/draft.py work/raw
python analysis/scheduling.py work/raw
python analysis/audit_duplicates.py work/release-v257.zip --output docs/data/duplicate-audit.json
```

The source spans January 2, 2016 through September 13, 2026. Kaggle lists this release under CC0. The match-level export contains derived checkpoints and outcomes; the complete source remains available from the dataset author.
