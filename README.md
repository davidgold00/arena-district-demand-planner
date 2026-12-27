# Arena District Demand Planner

**When should a business near Madison Square Garden schedule two extra staff-hours?**

This retrospective decision tool uses a dated sports schedule and public hourly subway entries near Madison Square Garden to compare staffing windows. It asks whether scheduled game timing adds useful information beyond ordinary weekday/hour patterns. It is not a store-demand forecast or a claim that subway passengers are attending the arena.

## Result: keep the weekday/hour rule

The held-out 2024–25 New York Rangers evening-game cohort has 34 dates. Both policies allocate the same two adjacent full hours per date, or 68 hours in total.

| Policy | Captured observed station entries |
|---|---:|
| Weekday/hour historical average | 327,589 |
| Event-aware forecast | 326,021 |

The challenger captured **0.48% fewer entries** (seven-month block-bootstrap 95% interval **−1.37% to +0.05%**) and missed the predeclared +10% improvement target. It changed the chosen window on 17 dates. On the 33 dates without a schedule-time disagreement, it still captured 0.37% fewer entries. Do not replace the baseline.

During the 2022–23 tuning period, the baseline beat a fixed event-start heuristic; the event-aware forecast looked slightly better on tuning days but did not replicate. This is a useful negative result: the usual commuting pattern is a strong comparator, and modeling a sports event is not automatically a better decision tool.

[Aggregate replay and source receipts](results/benchmark.json) | [Protocol](PROTOCOL.md)

## Run the offline demonstration

Python 3.12 with NumPy; no API key or live data required for saved review. For the full replay also install Poppler's `pdftotext`.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make test
make demo
python review.py 2024-12-06
```

The first review example uses a July 2, 2024 official season schedule and an independent historical venue/date/time cross-check. It proposes October 12, 2024 from 19:00 through 21:00 local time under the retained rule. The second example shows an original 19:00 start versus a later 19:30 schedule listing, so the review tool abstains rather than pretending the times agree. These are historical cases, not current game times.

For a new data replay:

```sh
make replay
```

The acquisition script downloads the exact league PDFs, independent venue/time metadata and aggregate MTA queries. Raw data stay local; source fingerprints and aggregate decision outputs are saved. MTA historical data may be revised after this snapshot, so a future download may produce different fingerprints and estimates. No row-level customer data or attendance inferred.

## Data and scope

- [MTA 2020–24 hourly ridership](https://data.ny.gov/Transportation/MTA-Subway-Hourly-Ridership-2020-2024/wujg-7c2s) and [2025 onward](https://data.ny.gov/Transportation/MTA-Subway-Hourly-Ridership-Beginning-2025/5wq4-mkjj): station complexes 164 and 318, 34 St-Penn (A/C/E and 1/2/3). Sum ridership across fare strata for both complexes in each local clock-hour. Of 13,103 distinct clock-hours returned, 13,099 have both complexes. No rolling imputations of missing evaluation hours.
- [NHL July 6, 2022 schedule](https://media.nhl.com/site/vasset/public/attachments/2022/07/16302/2022-23%20NHL%20Regular%20Season%20Schedule%20%28by%20Club%29.pdf#page=40), [NHL July 2, 2024 schedule](https://media.nhl.com/site/vasset/public/attachments/2024/07/18238/2024-25%20NHL%20Regular%20Season%20Schedule%20%28By%20Club%29.pdf#page=37). Parsed 82 games and 41 scheduled home dates per season. Separate ESPN historical team schedules confirm venue and check listed time; four original start times differ (three in the earlier season and one later). The model uses original scheduled times, not actual puck drop or final whistle.
- NHL-only pilot. NBA calendars available as graphics or amended schedule vintages did not permit equally auditable preannounced home/date/time extraction for the study window. The scope was narrowed before outcome modeling. NBA, concerts, commuters, transfer activity, and other events remain mixed into ambient subway traffic; the project does not infer their individual contributions.
- Train on 18 eligible Oct–Dec 2022 dates, tune on 22 Jan–Apr 2023 dates, and hold out the full 2024–25 regular season (34 dates). Eight of 82 original home dates are outside the defined evening/candidate-window restriction. Neither 2023–24 nor other arenas or daytime games are evaluated.

## How the decision works

The four candidate full hours start at the first whole clock-hour at or after the preannounced start, between 17:00 and 20:00. Choose one of the three two-hour contiguous pairs. A common weekday/hour forecast averages same weekday and hour observations 4–12 weeks earlier. The event-aware model learns the relative uplift versus that history by hour-from-scheduled-start and weekday/weekend with small-sample shrinkage. All holdout event coefficients and policy selections are frozen before the 2024–25 replay. The four-week availability buffer is a conservative proxy, not a verified historical MTA data publication timestamp.

## AI review workflow

An offline deterministic verifier checks the saved official source, venue/date and time disagreement, ET candidate hours, forecast, retained policy and window. It never exposes the case's observed entry counts to the review packet. Optional local model selection of verified citations can be enabled:

```sh
python review.py 2024-10-12 --model qwen2.5:3b
```

Use a locally installed Ollama model. The model receives only aggregate forecast and schedule facts; it cannot override the source checks, research gate or proposed hours. Missing evidence, conflict, invented citations or unavailable model produce abstention. A human still verifies the latest schedule before staffing. The agent path is covered with scripted responses; independent human review-time benefit has not been measured.

The objective is **captured observed subway entries at an equal 2-hour capacity**, not number of ticket holders, merchant transactions, queue reductions, actual staff labor productivity, sales gains or causal staffing effects. A future retailer pilot would need its own footfall, queue counts and staffing constraints; it should test a real deployment prospectively.
