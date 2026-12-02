# Dota 2 match analysis

## How much playing time should an organizer reserve?

A best-of-three series ends when a team wins two games. I tested two scheduling plans on 18,603 completed series from January 1, 2024 through September 13, 2026.

| Plan | Average time reserved | Series within the estimate |
| --- | ---: | ---: |
| Fixed slot | 130 minutes | 17,923 of 18,603 (96.3%) |
| Tournament forecast | 120.1 minutes | 17,952 of 18,603 (96.5%) |

The forecast budgeted 9.9 fewer minutes per series on average. The test measures total game-clock minutes. A production schedule would add breaks, pauses and on-air segments separately.

The forecast looks up the 95th percentile of the previous 30 completed series in the same tournament. With fewer than 15 available, it uses a pooled estimate from 2016–2021. I used 2022–2023 to set the fixed slot and calibrate a common allowance for the forecast. Both plans round up to five-minute increments. Each test estimate uses only results available before that series started.

I joined match and team records by match ID and grouped Captain’s Mode games by tournament and series ID. Each series needed the same two teams, matching best-of-three format, consecutive non-overlapping games and a second win in its final game. Each row of the downloadable forecast includes the game IDs, actual seconds and both budgets.

[Scheduling dashboard](https://kennyveloso.github.io/dota-pro-match-analysis/#scheduling) · [Series-level forecasts (CSV)](docs/data/series-scheduling.csv) · [Reproduce the forecast](analysis/scheduling.py)

## Wins from ahead and comeback rates

**Did a gold lead at 20 minutes matter in every year of pro Dota 2?** Yes. The leading team won **143,808 of 192,599 eligible games (74.7%)**. The annual rate ranged from **73.2% in 2020** to **78.8% in 2016**. In the partial 2026 season it was **74.5%** through September 13.

[Explore the results](https://kennyveloso.github.io/dota-pro-match-analysis/) · [Download annual counts](docs/data/gold-by-year.csv) · [Download match-level checkpoints](docs/data/match-checkpoints.csv.gz) · [Source dataset, version 257](https://www.kaggle.com/datasets/bwandowando/dota-2-pro-league-matches-2023/versions/257)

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

**From the original files**, download [version 257 of BwandoWando's dataset](https://www.kaggle.com/datasets/bwandowando/dota-2-pro-league-matches-2023/versions/257) as `work/release-v257.zip` (9.23 GB). The archive SHA-256 is `fff6d923e3de6a8623765a91057f2043b7f7a5a182a7d680805b755912307320`. The clock audit streams the player tables directly from the zip.

```sh
python analysis/download.py work/raw --archive work/release-v257.zip
python analysis/clock_audit.py work/release-v257.zip --output work/clocks --jobs 4
python analysis/extract_gold.py --raw work/raw --clocks work/clocks
python analysis/summarize.py
python analysis/draft.py work/raw
python analysis/scheduling.py work/raw
```

The source spans January 2, 2016 through September 13, 2026. Kaggle lists this release under CC0. The match-level export contains derived checkpoints and outcomes; the complete source remains available from the dataset author.
