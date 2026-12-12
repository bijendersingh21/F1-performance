# F1 Performance Intelligence

Descriptive Formula 1 analytics for the 2022 to 2026 seasons. It explains what happened in races, compares teammates inside the same car, and states the limits of every number it shows. It does not forecast results.

> **Unofficial project.** Not affiliated with, endorsed by or sponsored by Formula 1, the FIA, or any team or driver. Formula 1, F1 and related marks belong to their owners. This is a non-commercial portfolio project.

<img width="1881" height="752" alt="image" src="https://github.com/user-attachments/assets/77e60448-bdda-404b-85bb-6c2508f1b151" />
<img width="976" height="937" alt="image" src="https://github.com/user-attachments/assets/67ce5149-8fa7-49f9-8ed4-7808514d5c36" />


## What it does

| Page | What you can do |
| --- | --- |
| Home | Season KPIs, last Grand Prix podium, top 5 standings, qualifying to grid to race flow chart, car pace bars |
| Races and Circuits | Season calendar (winner, pole, weather, sprint tags) and a searchable circuit table |
| Race Analysis | Eight tabs per race: overview, results, qualifying, quali to race, positions and laps, telemetry, tyres and pit stops, overtakes and weather |
| Standings | Drivers, teams and reliability tabs, cumulative points chart, actual and normalised points |
| Drivers | Six component cards per driver, each with a confidence interval and the season race log |
| Teammates | Simple view for every pair, detailed view for pairs with 15 or more shared starts |
| Teams and Power Units | Car pace (dry, mixed, wet), reliability rate, supplier points share and per-team average |
| Head-to-Head | Top two of the championship by default, or any two drivers, with team context shown |
| Pit, Tyres and Passes | Pit-stop benchmarks per circuit, undercut and overcut rates, tyre stint slopes, overtakes and conversion |
| Era Compare | Season comparison inside one regulation era. Cross-era requests are blocked |

## Design rules

These rules are enforced in the code and shown on the pages.

- **Descriptive only.** No prediction model and no single overall driver rating. Drivers get six separate component ratings.
- **One era at a time.** 2022 to 2025 is one regulation era and 2026 is another. The API rejects comparisons across them.
- **Minimum sample.** Detailed teammate comparison needs at least 15 shared Grand Prix starts in one season, with no pooling across seasons. Below that, the page says "Not enough data to compare".
- **Sprint sessions are excluded** from all displayed results and totals. Sprint points are stored only to check the totals against the official standings.
- **Team names are never merged** across rebrands. Each name is its own entry.
- **Results, not skill.** Comparisons across teams are shown as results. Deep comparison happens only between teammates.
- **Uncertainty is always shown.** Ranges, sample sizes and known limits appear next to the numbers.

## Data sources

| Source | Coverage | Used for |
| --- | --- | --- |
| [Jolpica F1 API](https://api.jolpi.ca/docs/) | 2022 to 2026 | Schedules, results, qualifying, sprint results, standings |
| [OpenF1 API](https://openf1.org/docs/) | 2023 to 2026 | Laps, stints, pit stops, weather, race control, overtakes, intervals, car data and location on demand |

Raw API responses are fetched once and stored unchanged in `data/raw/`. The website never calls the APIs live, except for on-demand telemetry, which is cached locally.

Data in the database at a glance: 93 OpenF1 race sessions, 104,280 lap times, 3,279 pit stops and 1,829 driver-race overtake summaries.

## How it works

```text
Jolpica API (2022-2026)        OpenF1 API (2023-2026)
          \                         /
           Immutable raw cache (data/raw/)
                       |
        Deterministic rebuild (ETL) + OpenF1 sync
                       |
           SQLite database (read-only in the API)
                       |
              FastAPI backend (+ on-demand telemetry)
                       |
        React + TypeScript single-page application
```

Main tables: `seasons`, `circuits`, `drivers`, `driver_source_map`, `constructors`, `engine_supplier`, `races`, `results`, `qualifying`, `pit_stops`, `lap_times`, `overtakes`, plus `sprint_results` and `official_standings` for verification only.

## Methods

**Normalised points.** Grand Prix points divided by the points for a win (25), sprint sessions excluded.

$$
s_i = \frac{p_i}{p_{\max}}
$$

**Car pace.** For race $r$ with $N_r$ starters and mean position $\bar p_r$ of the team's cars (mechanical retirements and disqualifications excluded from the race finish). Dry races have weight 1.0, mixed races 0.5, and wet races are averaged separately.

$$
s_r = \operatorname{clamp}\left(1 - \frac{\bar p_r - 1}{N_r - 1},\ 0,\ 1\right), \qquad \bar s = \frac{\sum_r w_r s_r}{\sum_r w_r}
$$

**Teammate qualifying gap.** Each driver's own best qualifying lap, in seconds, over $n$ shared races, with a 95% $t$-interval.

$$
g_r = \frac{t_{A,r} - t_{B,r}}{1000}, \qquad \bar g = \frac{1}{n}\sum_{r=1}^{n} g_r, \qquad m = t_{n-1,\,0.975}\,\frac{s}{\sqrt{n}}
$$

**Stability check.** The season is split into two halves with means $\bar g_1$ and $\bar g_2$. If the halves differ by more than the margin, a warning is raised and the displayed range is widened.

$$
\left|\bar g_1 - \bar g_2\right| > m
$$

**Overtake opportunity threshold.** Passes within 45 seconds of a pit event are removed. The threshold $\tau$ is the 90th percentile of the gap before the remaining on-track passes. Conversion is overtakes made over opportunities.

$$
P\left(g_{\text{before}} < \tau\right) \ge 0.90, \qquad c_i(\tau) = \frac{O_i}{N_i(\tau)}
$$

On 12 rounds of 2024, after filtering 1,570 pit-cycle passes, 1,035 on-track passes gave $\tau = 1.404$ s. Close attempts use a fixed gap of 0.15 s.

**Power-unit share.** For supplier $m$ in season $y$, with $C_{m,y}$ the teams it supplies and $P_{c,y}$ their Grand Prix points.

$$
S_{m,y} = \frac{\sum_{c \in C_{m,y}} P_{c,y}}{\sum_{c} P_{c,y}}, \qquad \bar P_{m,y} = \frac{\sum_{c \in C_{m,y}} P_{c,y}}{|C_{m,y}|}
$$

**Pit-stop cost.** The typical loss is the median clean pit-lane duration per circuit (no safety car, virtual safety car or red flag).

$$
\Delta = L_{\text{actual}} - \tilde L_{\text{circuit}}
$$

**Tyre stint slope.** Ordinary least squares of clean lap time on tyre age within a stint. No fuel correction is applied, so negative slopes are expected on low-wear stints.

$$
d_\ell \approx \beta_0 + \beta_1 a_\ell
$$

## Quick start

Requirements: Python 3.13 or newer and Node.js 22 or newer.

```bash
# 1. Install the backend
pip install -r requirements.txt

# 2. Fetch raw data (saved once to data/raw/)
python -m f1pi.cli fetch
python -m f1pi.cli openf1-fetch

# 3. Build the database
python -m f1pi.cli rebuild
python -m f1pi.cli openf1-sync

# 4. Check the totals against the official standings
python -m f1pi.cli verify

# 5. Build the frontend
cd frontend
npm install
npm run build
cd ..

# 6. Run the site (default: http://127.0.0.1:8000, API docs at /api/docs)
python -m f1pi.cli serve
```

Run `python -m f1pi.cli --help` to see the exact command names in your version.

**Docker**

```bash
docker build -t f1-performance-intelligence .
docker run -p 8000:8000 f1-performance-intelligence
```

## Project structure

```text
f1-performance-intelligence/
├── data/               raw cache, SQLite database, validated JSON exports
├── docs/               architecture and formulas, build walkthrough
├── frontend/           React + TypeScript + Vite + Tailwind application
├── src/f1pi/
│   ├── ingest/         Jolpica and OpenF1 fetchers, ETL, engine suppliers
│   ├── metrics/        points, teammates, car pace, power units, driver
│   │                   components, head-to-head, tyres, pit stops,
│   │                   overtakes, season comparison
│   ├── db/             schema
│   ├── api/            FastAPI application
│   └── cli.py          command line
├── tests/              unit, database reconciliation and API tests
├── Dockerfile
└── requirements.txt
```

## Testing

```bash
pytest
```

16 automated tests cover the formulas, edge cases, reconciliation of the database with the official standings (Grand Prix plus sprint points match for every driver from 2022 to 2026), and the API routes.

## Limitations

- **Mechanical retirements.** The source labels causes of retirement in detail for 2022, but from mid-2023 it reports most retirements only as "Retired". Retirements are then classified as other with the cause marked uncertain, so reliability figures and the mechanical-retirement exclusion are limited for 2024 to 2026.
- **Source coverage.** Weather, tyre, pit-stop and overtake data come from OpenF1 and start in 2023. Weather is "unknown" for 2022.
- **Overtake threshold.** It is calibrated on 12 rounds of 2024. Opportunity counts exist only for those rounds, while completed overtakes cover all 93 races.
- **Tyres.** No fuel-load correction.
- **Positions hide gap sizes.** Car pace is based on positions, not lap times.
- **Normalised points.** The maximum is fixed at 25, so a fastest-lap point in 2022 to 2024 can push a race value to 1.04.
- **Small samples.** A full season gives wide ranges, and the pages say so.

## Attribution and licence

- Results and timing data come from Jolpica (licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)) and OpenF1. Both are unofficial services.
- Rights to publish the data publicly are being verified before any public deployment. Until then, this project is for personal and portfolio use.
- No official Formula 1, FIA or team logos, photographs or footage are used.
- Code licence: TODO (choose one, for example MIT).

## Author

Bijender Singh
singhbijender0111@gmail.com
