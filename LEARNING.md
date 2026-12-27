# Learning Log: AgentWeather

After each session, add 3-5 lines: what I did, why, and what I'd get wrong if quizzed.

## Concept checklist (tick when I can explain it without notes)
- [ ] Why time series needs a time-based split (and what random splits leak)
- [ ] Shifting targets 24h ahead; why the newest 24h have no target
- [ ] Naive baseline (value 24h ago) and why every model must beat it
- [ ] RMSE vs MAE vs R2: what each tells me, when they disagree
- [ ] Imputation options (forward fill, interpolation, source fallback) and their trade-offs
- [ ] Fusing multiple sources: average vs priority vs separate features
- [ ] Time-based features and derived features (rate of change, rolling averages) without leakage
- [ ] Feature Store vs Model Registry: what each is for
- [ ] Statistical vs classical ML vs deep learning for forecasting: strengths and weaknesses
- [ ] One model per metric vs one multi-output model
- [ ] Why a new model replaces the current one only if validation improves
- [ ] SHAP/LIME: what the explanations mean and their limits
- [ ] Data drift vs model drift; how each is detected; what a threshold means
- [ ] LangGraph: nodes, shared state, edges; how state persists between runs
- [ ] LLM fallbacks and logging (latency, status, failures)
- [ ] Rule-based hazard alerts vs LLM-written alert text
- [ ] GitHub Actions: schedules, secrets, running scripts on cron and on a trigger

## Sessions
### 2026-11-19 to 2026-11-21 (Step 1: Project Rules, Concepts & Open-Meteo API Exploration)
- **Did:**
  - Reviewed project rules, non-negotiables, and the 11-step plan from `docs/AgentWeather_Project_Brief.md`.
  - Chose city: **Karachi** (`lat=24.8608`, `lon=67.0104`) and planned data sources: **Open-Meteo** (Weather Forecast + Archive + Air Quality) as primary + **OpenWeather Air Pollution** as 2nd source for fusion.
  - Set up `.gitignore` to keep `.env`, caches, venvs, and local data/models out of git.
  - Practiced the **5-step API schema exploration workflow** (skim docs -> raw `requests.get(..., timeout=15)` + `raise_for_status()` -> inspect `keys()` & `hourly_units` -> check sample values/types/nulls -> map to clean DataFrame).
  - Rewrote Open-Meteo exploration from scratch using plain `requests` + `pandas` (`pd.DataFrame(json_response["hourly"])`) instead of the `openmeteo_requests` SDK across Forecast Weather, Historical Weather Archive, and Air Quality endpoints.
  - Verified exact Open-Meteo units (`°C`, `%`, `mm`, `km/h`, `°`, `μg/m³`, `USAQI`), ISO 8601 timestamp parsing (`str` -> `datetime64[us, UTC]` via `pd.to_datetime(..., utc=True)`), and missingness (`df.isna().mean() * 100`).
- **Key findings & concepts learned:**
  - **Train/serve skew:** Training on one source (e.g., Open-Meteo AQI) and serving live on a different source (e.g., AQICN street sensor) creates a distribution mismatch that hurts accuracy and causes false data drift. Feed the exact same source(s) in training and live inference; live-only APIs (like AQICN) should only be fallbacks.
  - **Why backfill is required (not 24h live collection):** Shifting 24h ahead eats the newest 24 rows (so 24h of data = 0 labeled rows). Models (SARIMAX/Prophet, Random Forest, LSTM) need months of hourly history for training + time-based validation. Hourly job = ingest + Forecast Agent; Daily/drift job = Training pipeline.
  - **Features vs. Targets:** 6 metrics = **8 target columns** at `t + 24h` (`aqi`, `temp`, `precip_mm`, `rain_prob`, `humidity`, `uv`, `wind_speed`, `wind_dir`), created with `.shift(-24)`. Features (`X` at time `t`, past/present only): current readings + pollutants (`pm2_5`, `pm10`), cyclical encodings (`wind_dir_sin/cos`, `hour_sin/cos`, `month_sin/cos`), time features, lags (`1h`, `3h`, `24h`), rate of change (`diff_1h`, `diff_3h`), and rolling stats (`6h`, `24h`).
  - **`.shift(-24)` missing-hours trap:** `.shift(-24)` shifts by 24 *rows*, not 24 *hours*—missing hours silently misalign targets and lags. Always reindex onto a complete hourly grid (`freq="h"`) and impute before shifting/lagging.
  - **Source fusion & imputation:** Fusion = priority/fallback, average, or separate features. Imputation = forward-fill (`ffill`), linear interpolation, or same-hour averages. Ground stations (OpenAQ, Meteostat) can go offline; airport stations (Meteostat/Jinnah Airport) have high uptime but lack UV and rain probability.
  - **Open-Meteo quirks verified:**
    - Forecast Weather API: `0%` missing across all 7 weather columns.
    - Historical Weather Archive: `0%` missing for temp, humidity, precipitation, wind speed & direction; **`100%` missing** for `uv_index` and `precipitation_probability`; has a **~2–5 day delay** (requesting today/tomorrow UTC gives `400 Bad Request` -> backfill needs Archive for older dates + Forecast `past_days` for recent days).
    - Air Quality API: **`0%` missing** for `us_aqi`, `pm2_5`, `pm10`, and **`uv_index`** across historical dates (solves historical `uv_index`).
    - Historical `precipitation_probability` can be modeled via a binary target `will_rain = (precipitation > 0)` predicting probability.
  - **Debugging habits & bugs fixed:** Print `response.text` before `raise_for_status()` on `400` errors; always pass `timeout=15`; don't combine `past_days` with `start_date`/`end_date`; don't pass `hourly_units` (scalars) to `pd.DataFrame`; don't request weather variables from the Air Quality endpoint (`'undefined'`); watch unit differences across APIs (Open-Meteo wind is `km/h`, OpenWeather is `m/s`).
- **Would get wrong / still unsure (review before next quiz):**
  - What goes wrong when running `df['temp'].shift(-24)` with missing hours in the table (and how to prevent it).
  - Why linear interpolation (using hour before + hour after) cannot be used on the newest live hour.
  - Why we fetch and store timestamps in `UTC` instead of Karachi local time (`Asia/Karachi`).
  - Next to test: OpenWeather Air Pollution API schema & AQI scale (1–5 vs. Open-Meteo `us_aqi` 0–500).


### 2026-11-21 Afternoon (Deep-Dive on Open-Meteo Endpoints, Rain Probability & Backfill vs. Hourly Pipeline)
- **Did:**
  - Walked through all 3 Open-Meteo exploration scripts one by one (`explore_openmeteo.py`, `explore_openmeteo_historical_weather.py`, `explore_openmeteo_air_quality.py`) to understand every parameter and how each endpoint fits into training vs. live forecasting.
- **Key findings & concepts learned:**
  - **What `json_response["hourly"]` brings:** A dictionary of equal-length lists (`time` + each requested variable) where each index lines up across keys, so `pd.DataFrame(json_response["hourly"])` turns each key into a column and each index into an hourly row.
  - **Forecast endpoint (`v1/forecast`) params & cutoff:**
    - `relative_humidity_2m` is standard Humidity (%) measured at 2 meters above ground.
    - `past_days` controls how many past full days to fetch (max `92`); in hourly live runs we use `past_days=2` (48 past hours) so 24h lags and rolling averages compute cleanly with no `NaN`s.
    - `forecast_days=1` includes today's 24 hours (`00:00`–`23:00` UTC). Because it includes future hours of today, our code must truncate them with `df = df[df["time"] <= pd.Timestamp.now(tz="UTC").floor("h")]` (e.g., at 5:54 PM, keep rows up to 5:00 PM and drop 6:00 PM onward).
  - **Historical Weather (`archive-api`) + Air Quality (`air-quality-api`) merge:**
    - Archive Weather covers older months (temp, humidity, precipitation, wind speed & direction) up to ~5 days ago; Forecast `past_days` stitches on the last ~5 days.
    - Air Quality (`air-quality-api`) has **both** history and live (`us_aqi`, `pm2_5`, `pm10`, `uv_index`) with no 5-day delay; merging it with Weather on `time` (UTC) supplies `uv_index` for every historical hour.
  - **Rain probability without a historical `precipitation_probability` feature:** Like a spam filter, we don't need `precipitation_probability` as an input feature during training or live runs. Historical weather records whether it rained (`precipitation > 0` -> `1`, else `0`); training a classifier on that binary target and calling `predict_proba` outputs rain probability (0–100%), keeping training and live features 100% identical.
  - **Backfill vs. Hourly Pipeline:**
    - **Backfill:** Runs **once** at the start to load months of historical hourly rows into Hopsworks for EDA and initial model training.
    - **Hourly Pipeline:** Runs **every hour** via GitHub Actions to append 1 new row (using ~48 past hours to compute 24h lags/rolling stats) so the Forecast Agent can predict 24h ahead.
    - Both reuse the **exact same** cleaning, fusion, imputation, and feature-engineering code—only the date range changes.
  - **Defensive overlap & deduplication (`Archive` + `Forecast`):**
    - Intentionally overlap Archive Weather and Forecast Weather (`past_days=7`) by 1–2 days instead of risking a 24h gap from off-by-one/timezone bugs.
    - Make sure both DataFrames have the exact same columns, stack with Archive first (`pd.concat([archive_df, forecast_df], ignore_index=True)`), then deduplicate (`drop_duplicates(subset=["time"], keep="first")`), sort by `time`, and check `assert df["time"].is_unique`.
    - **Why Archive wins (`keep="first"`):** Archive (ERA5 reanalysis) is verified 2–5 days later by ECMWF using real stations, balloons, ships, and satellites—making it closer to ground truth than Forecast API's real-time run, which we only use for the newest ~5 days and live hours.
- **Would get wrong / still unsure (review before next quiz):**
  - Why we fetch and store timestamps in `UTC` instead of Karachi local time (`Asia/Karachi`).
  - Next step: test **OpenWeather Air Pollution API** (`scripts/explore_openweather.py`) to finish Step 1.

### 2026-11-22 (Time-Series Foundations Locked In: Shifting, Hourly Grid, Imputation & UTC)
- **Did:**
  - Walked through every detail of `.shift(-24)`, hourly grid reindexing (`asfreq("h")`), linear interpolation vs. forward-fill (`ffill`), UTC timestamps, and production repo layout (`src/` by pipeline stage).
- **Key concepts locked in:**
  - **Why & where `.shift(-24)` happens:** `model.fit(X, y)` needs today's features (`X`) and tomorrow's real answer (`y`) side-by-side on the same row. `.shift(-24)` runs in the **Training Pipeline** (and EDA), not the hourly Feature Pipeline. Every day, the newest 24 rows have `NaN` targets until the next 24 hours arrive (e.g., at Nov 21 12:00 AM, Nov 20's 24 rows have `NaN` targets; at Nov 22 12:00 AM, Nov 21's data gives Nov 20 its real targets while Nov 21's 24 rows wait with `NaN`).
  - **Preventing missing-hour shift bugs (5-step pandas pattern):**
    `df = df.sort_values("time").set_index("time").asfreq("h").ffill(limit=6).reset_index()`
    (`asfreq("h")` inserts `NaN` rows for any skipped clock hours so every consecutive row is strictly 1 hour apart before computing lags, rolling averages, or `.shift(-24)`).
  - **Linear interpolation vs. Forward-fill (`ffill(limit=6)`):**
    - Linear interpolation draws a straight line between a point *before* and a point *after* a gap. It cannot work on the newest live hour (right now) because the future hour after it hasn't happened yet—and using it on training history peeks into the future (data leakage).
    - `ffill(limit=6)` only uses past data (safe for both training and live with zero leakage) and caps filling at 6 hours so a long outage doesn't copy 2 PM's 36°C into 3 AM; outages > 6h fall back to the 2nd API or same-hour past average.
  - **Why UTC everywhere:** OpenWeather, Hopsworks, and GitHub Actions all use UTC—keeping ingestion, storage, and training in UTC prevents silent 5-hour misalignment and DST bugs. Convert to `Asia/Karachi` (`UTC+5`) only for dashboard/report display.
  - **Repo layout plan:** Keep exploration scripts in `scripts/`, and put production code under `src/` organized by pipeline stage (`ingestion/`, `features/`, `training/`, `agents/`).
- **Next step:**
  - Test **OpenWeather Air Pollution API** (`scripts/explore_openweather.py`) with `.env` + `python-dotenv` to finish Step 1.

### 2026-11-22 Late Night (Step 1 Complete: OpenWeather Air Pollution API & Source Fusion Locked In)
- **Did:**
  - Removed unused `openmeteo-requests`, `requests-cache`, and `retry-requests` from `pyproject.toml`.
  - Stored `OPEN_WEATHER_API_KEY` safely in `.env` (gitignored) and built `scripts/open_weather_schema/explore_open_weather.py` using `https://`, `python-dotenv`, `requests` (`timeout=15`, `raise_for_status()`), and `pd.json_normalize`.
  - Verified OpenWeather Historical Air Pollution (`/data/2.5/air_pollution/history`) for Karachi across 2 months (`1,417` hourly rows, 0 missing hours, no 5-day delay).
- **Key findings & decisions locked in (`project-context.md`):**
  - OpenWeather `start`/`end` require **Unix epoch seconds** (integers via `int(pd.Timestamp(..., tz="UTC").timestamp())`), and `dt` converts back via `pd.to_datetime(df["dt"], unit="s", utc=True)`.
  - OpenWeather returns nested dicts (`dt`, `main.aqi`, `components.*`), flattened in 1 line with `pd.json_normalize(json_response["list"])`.
  - **Scale trap caught:** OpenWeather `main.aqi` is on a **1–5 scale**, while Open-Meteo `us_aqi` is on a **0–500 US EPA scale**—never average them! Both report `pm2_5` and `pm10` in `μg/m³`.
  - **1-year completeness check (silent row-drop proof):**
    - OpenWeather (`2025-11-21` to `2026-11-21`): returned **`8,305`** rows instead of `8,761` (**456 hours / ~19 days silently omitted** even though `df.isna().mean() * 100` showed `0.0%`!). Proves why `asfreq("h")` is required.
    - Open-Meteo Historical Weather (`2025-11-21` to `2026-11-15`, 360 days): **`8,640` rows** (0 skipped hours, `0.0%` `NaN`).
    - Open-Meteo Air Quality (`2025-11-21` to `2026-11-21`, 366 days): **`8,784` rows** (0 skipped hours, `0.0%` `NaN`).
    - Confirms **Open-Meteo primary + OpenWeather backup/extra gases** is the right choice for Karachi.
  - **Fusion strategy decided:** **Source Priority** — Open-Meteo primary, OpenWeather fallback on `pm2_5`/`pm10` (`fillna`), plus OpenWeather extra gases (`co`, `no2`, `o3`, `so2`) as additional features.
- **Next step:**
  - **Step 2:** Set up **Hopsworks free tier** account/API key and build the modular Feature Pipeline under `src/`.

### 2026-11-25 to 2026-11-30 (Step 2 Part 1: Modular Ingestion & Source Fusion in `src/ingestion/fetch.py`)
- **Did:**
  - Built and verified all 4 production ingestion functions in `src/ingestion/fetch.py`: `fetch_om_air_quality`, `fetch_om_weather`, `fetch_openweather_air_pollution`, and `fetch_and_fuse`.
  - Verified full 1-year fusion for Karachi (`2025-11-29` to `2026-11-29`): **`(8782, 15)`** clean UTC hourly rows with `0` nulls on all Open-Meteo + fused `pm2_5`/`pm10` columns and the expected **`504` nulls** (`8,782 - 8,278`) on OpenWeather-only columns (`ow_aqi`, `co`, `no2`, `o3`, `so2`).
- **Key concepts & bugs fixed:**
  - **Boundary-based routing (`cutoff = now - 7 days`):** Using two independent `if` blocks (`start <= cutoff` → Archive up to `min(end, cutoff)`; `end >= cutoff` → Forecast from `max(start, cutoff)`) handles 2-day live runs, 14-day tests, outage recovery, and 1-year backfills with zero duplicate code.
  - **Two different API cleanups:** Archive `dropna(subset=["temperature_2m"])` removes unprocessed trailing `NaN` rows before `concat` + `drop_duplicates(keep="first")`; Forecast `df.loc[df["time"] <= now.floor("h")]` keeps past/current hours (`<=`) and drops future hours.
  - **OpenWeather Unix `end` inclusive fix:** Adding `+ pd.Timedelta(hours=23, minutes=59, seconds=59)` to `pd.Timestamp(end, tz="UTC")` prevents missing 23 hours of the `end` day compared to Open-Meteo.
  - **Outer merge + Source Priority:** `pd.merge(..., on="time", how="outer", validate="one_to_one")` keeps all `8,782` hourly rows (avoiding `how="inner"` deleting 504 hours); `om_pm2_5.fillna(ow_pm2_5)` makes Open-Meteo primary and OpenWeather backup; `us_aqi` (0–500) and `ow_aqi` (1–5) stay separate.
  - **Pandas/Python gotchas fixed:** Reassigning non-in-place pandas calls (`df = df.rename(...)`, `df = df.dropna(...)`), `df.loc[...]` vs `df[...]` for type checkers, `{var}` makes a set (not a string), and passing `(start, end)` instead of hardcoded dates in `fetch_and_fuse`.
- **Would get wrong / still unsure (review before next quiz):**
  - Primary vs. backup order in `om_pm2_5.fillna(ow_pm2_5)` (Open-Meteo is primary, OpenWeather is backup).
  - Why `how="outer"` (not `how="inner"`) is required when merging sources with missing hours.
- **Next step:**
  - Build `src/features/engineering.py` (complete hourly grid `asfreq("h")`, past-only imputation `ffill(limit=6)` + expanding same-hour mean, cyclical/derived features, and 24h-ahead targets).

### 2026-12-03 to 2026-12-15 (Steps 2 & 3 Complete: `engineering.py`, `feature_pipeline.py`, Hopsworks Feature Store & 1-Year Backfill)
- **Did:**
  - Built and verified all 5 functions in `src/features/engineering.py`: `impute_hourly_data`, `add_time_and_cyclical_features`, `add_derived_features`, `build_features`, and `add_targets` (producing `89` clean feature columns + `10` 24h-ahead target columns).
  - Built `src/pipelines/feature_pipeline.py` with `argparse` (`--mode hourly` for 2-day live runs; `--mode backfill --days 365` for 1-year backfill).
  - Created Feature Group `karachi_weather_features` (v1) in Hopsworks Feature Store (`primary_key=["city", "timestamp_s"]`, `event_time="time"`), smoke-tested `--mode hourly` (`46` rows), and ran the full 1-year backfill (**`8,758` rows**, `2025-12-15 00:00 UTC` → `2026-12-14 21:00 UTC`, `0` nulls).
- **Key concepts & bugs fixed:**
  - **Past-only imputation without leakage:** `asfreq("h")` + `ffill(limit=6)` + `groupby(df.index.hour)[col].transform(lambda s: s.expanding().mean().shift(1))` dropped all `504` OpenWeather nulls to `0`. Unlike `df.interpolate()`, which peeks backward from future rows during training (data leakage + train/serve skew), expanding past-only same-hour mean behaves identically in training and live inference.
  - **Cyclical encoding:** `sin`/`cos` pairs for `hour`, `day_of_week`, `month`, and `wind_direction_10m` (`np.sin(np.deg2rad(...))`, `np.cos(np.deg2rad(...))`) preserve circular continuity (`23:00` next to `00:00`, `359°` next to `1°`) alongside raw integer columns for EDA/trees.
  - **Warm-up `NaN`s vs. Target `NaN`s:** `shift(24)` and `rolling(24)` create `24` leading `NaN` rows (dropped in `build_features` so Hopsworks stores `0` nulls); `shift(-24)` in `add_targets` creates `24` trailing `NaN` rows (kept for live forecasting). Used `np.where(future_precip.isna(), np.nan, (future_precip > 0).astype(float))` so `NaN > 0` doesn't turn unlabeled rows into fake `0.0` rain labels.
  - **Hopsworks upsert & schema enforcement:** `primary_key=["city", "timestamp_s"]` (integer Unix seconds since `1970-01-01 UTC`) ensures `fg.insert()` upserts overlapping hours with zero duplicates. Caught a real schema bug: `ow_aqi` was `int64` (`bigint`) on the 2-day test (0 nulls) but promoted to `float64` (`double`) on the 1-year backfill (504 imputed nulls) — fixed permanently with `df["ow_aqi"] = df["ow_aqi"].round().astype("int64")`.
  - **Env var naming catch:** Kept `.env` keys in `ALL_CAPS` (`HOPSWORKS_API_KEY`, `HOPSWORKS_PROJECT`) matching `src/config.py` and GitHub Actions Secrets.
- **Would get wrong / still unsure (review before next quiz):**
  - Why `df.interpolate()` causes future leakage in historical training even though it acts like `ffill` on the newest live row.
  - Why `ow_aqi` failed Hopsworks schema validation on backfill after passing the 2-day hourly test (and how we fixed it).
- **Next step:**
  - **Step 4:** Thorough EDA on all 6 Karachi metrics (reading directly from Hopsworks Feature Store + calling `add_targets()`).

### 2026-12-16 to 2026-12-17 (Step 4 Complete: Thorough EDA on All 6 Karachi Metrics)
- **Did:**
  - Created branch `feat/eda`, installed `matplotlib`, `seaborn`, `ipykernel`, and built `notebooks/eda.ipynb` reading `8,758` rows directly from Hopsworks Feature Store (`karachi_weather_features` v1).
  - Generated and saved 4 reusable EDA charts to `reports/eda/`: `distributions.png`, `monthly_trends.png`, `hourly_cycle.png`, and `correlations.png`.
- **Key Karachi findings & concepts learned:**
  - **Distributions & hazard levels:** `precipitation` is heavily zero-inflated (**93.6% dry hours**, only **6.4%** rainy, max `7.8 mm`); `uv_index` spikes at `0.0` (nighttime) and reaches **`11.7`** (Extreme UV); `us_aqi` reaches **`177`** (Unhealthy); `temperature_2m` spans `9.3°C–41.2°C`; `wind_direction_10m` is **bimodal** (~240°–260° Arabian Sea breeze + ~40°–60° winter NE wind).
  - **Monthly seasonality:** AQI peaks in **Dec (~116)** when wind speed hits its lowest (~7.3 km/h); temperature peaks in **June (~30.6°C)**; monsoon rain & humidity (~78%) peak in **August**.
  - **Hourly (diurnal) cycle (UTC vs PKT):** `uv_index` peaks at `07:00 UTC` (12 PM PKT solar noon), `temperature_2m` peaks at `09:00 UTC` (2 PM PKT) with humidity as its mirror image, `wind_speed_10m` peaks at `10:00 UTC` (3 PM PKT sea breeze), and `us_aqi` spikes at `14:00 UTC` (7 PM PKT evening rush). Confirms UTC timestamps are aligned correctly.
  - **Correlations & 24h autocorrelation:** Correlation (`-1` to `+1`) measures how strongly two variables move together (positive = move up together, e.g., `us_aqi` vs `pm2_5` `+0.70`; negative = move opposite, e.g., `us_aqi` vs `wind_speed_10m` `-0.42`; `0` = no linear link). `us_aqi` also correlates with OpenWeather gases (`co +0.59`, `o3 +0.58`, `so2 +0.52`), proving multi-source fusion adds real signal. 24h autocorrelation previews naive baseline difficulty: `uv_index` (`0.981`) and `temperature_2m` (`0.966`) are tough naive baselines; `relative_humidity_2m` (`0.825`), `wind_speed_10m` (`0.706`), and `us_aqi` (`0.703`) have clear room for ML; `precipitation` (`0.013`) is the hardest metric.
  - **Notebook & security habits:** Always `sort_values("time").reset_index(drop=True)` after `fg.read()` (Hopsworks returns rows unsorted); never print API keys in notebook outputs; keep all matplotlib lines for a figure inside one Jupyter cell.
- **Next step:**
  - Merge `feat/eda` into `main`, then start **Step 5**: lock in modeling choices (one model per metric vs. multi-output, 3+ model families) and build the **Naive 24h Baseline** with a time-based split.

### 2026-12-20 to 2026-12-26 (Step 5: Time-Based Split, Naive Baseline & 3 Model Families)
- **Did:**
  - Locked in **one model per metric** + **3 model families** (`Prophet`, `Ridge` & `Random Forest`, `PyTorch LSTM`) + `Naive 24h` baseline in `.agents/rules/project-context.md`.
  - Built `src/training/data.py` (Hopsworks loader + chronological 80/20 split), `baseline.py` (Naive 24h + RMSE/MAE/R²), `classical_ml.py` (Ridge + Random Forest), `statistical.py` (Prophet), and `deeplearning.py` (PyTorch 24h-sequence LSTM).
- **Validation Leaderboard (RMSE / MAE / R² on chronological 80/20 split):**

| Target | Naive 24h (RMSE / MAE / R²) | Prophet (RMSE / MAE / R²) | Ridge (RMSE / MAE / R²) | Random Forest (RMSE / MAE / R²) | LSTM (RMSE / MAE / R²) | Winner |
|---|---|---|---|---|---|---|
| `target_aqi` | 18.91 / 13.60 / 0.224 | 19.77 / 16.12 / 0.152 | **13.30 / 10.31 / 0.616** | 15.87 / 12.02 / 0.453 | 40.50 / 34.41 / -2.578 | **Ridge** |
| `target_temp` | 1.26 / 0.95 / 0.904 | **1.18 / 0.89 / 0.916** | 1.53 / 1.19 / 0.858 | 1.53 / 1.08 / 0.858 | 1.83 / 1.33 / 0.798 | **Prophet** |
| `target_humidity` | 15.19 / 10.50 / 0.582 | **14.38 / 11.34 / 0.625** | 15.50 / 11.91 / 0.565 | 16.14 / 12.57 / 0.528 | 20.93 / 18.22 / 0.211 | **Prophet** |
| `target_precipitation` | 0.055 / 0.005 / -0.973 | **0.041 / 0.013 / -0.060** | 0.046 / 0.023 / -0.335 | 0.059 / 0.015 / -1.207 | 0.127 / 0.070 / -9.197 | **Prophet** |
| `target_wind_speed` | 3.11 / 2.35 / 0.117 | 2.66 / 2.04 / 0.353 | **2.65 / 2.07 / 0.356** | 2.97 / 2.34 / 0.192 | 3.33 / 2.64 / -0.048 | **Ridge** |
| `target_wind_dir_sin` | 0.558 / 0.351 / 0.264 | **0.496 / 0.370 / 0.419** | 0.511 / 0.360 / 0.382 | 0.624 / 0.436 / 0.081 | 0.593 / 0.431 / 0.170 | **Prophet** |
| `target_wind_dir_cos` | 0.425 / 0.301 / 0.530 | 0.394 / 0.328 / 0.596 | **0.391 / 0.318 / 0.603** | 0.452 / 0.374 / 0.470 | 0.481 / 0.387 / 0.403 | **Ridge** |
| `target_uv_index` | **0.290 / 0.091 / 0.980** | 0.305 / 0.169 / 0.978 | 0.307 / 0.166 / 0.978 | 0.301 / 0.100 / 0.979 | 0.435 / 0.251 / 0.955 | **Naive** (RF -0.011) |

- **Key concepts learned:**
  - **One model per metric validated:** Prophet won 4 targets, Ridge won 3 targets, and 7 of 8 targets beat the naive 24h baseline cleanly.
  - **What R² actually means:** R² is the % of variance explained compared to always guessing the mean (NOT "% correct" accuracy). On rare-event metrics like `target_precipitation` in dry Oct–Dec validation (almost all `0.0 mm`), blindly guessing `0` is nearly unbeatable, causing negative R² (`-0.060`) even when RMSE (`0.041 mm`) beats naive (`0.055 mm`).
  - **Why unregularized LSTM overfit:** 20 epochs over 88 features × 24h without `weight_decay` or early stopping memorized `Dec–Sep` training and degraded on `Oct–Dec` winter AQI/dry validation.
- **Next step:**
  - Add the binary **rain probability classifier (`target_will_rain`)** in `src/training/classical_ml.py`, then move to **Step 6 (Hopsworks Model Registry + daily `train_pipeline.py`)**.

### 2026-12-26 to 2026-12-28 (Steps 5 & 6 Complete: Rain Classifier, Training Pipeline & Hopsworks Model Registry)
- **Did:**
  - Added `train_and_evaluate_rain_classifier` in `src/training/classical_ml.py` (`LogisticRegression` + `RandomForestClassifier` with `class_weight="balanced"` vs `naive_24h`): `RandomForestClassifier` won (`RMSE = 0.1269` vs naive `0.1658`, Logistic Regression `0.1997`).
  - Updated all 3 trainers (`classical_ml.py`, `statistical.py`, `deeplearning.py`) to return `(results_df, trained_models)` so winning model objects can be saved.
  - Built and ran `src/pipelines/training_pipeline.py` end-to-end: loads Hopsworks data once, trains/evaluates all 5 model types across all 9 targets, exports `reports/models_comparison.csv`, and registers all **9 winning models** (`karachi_target_aqi/1` … `karachi_target_wind_speed/1`) into **Hopsworks Model Registry** with `metadata.json` (`target`, `model_type`, `feature_cols`) via the `register_if_better` promotion gate.
- **Registered v1 Winners in Hopsworks Model Registry:**
  - **Prophet (4):** `target_temp` (`1.1756`), `target_humidity` (`14.3777`), `target_precipitation` (`0.0407`), `target_wind_dir_sin` (`0.4960`)
  - **Ridge (3):** `target_aqi` (`13.2997`), `target_wind_speed` (`2.6534`), `target_wind_dir_cos` (`0.3906`)
  - **Random Forest (2):** `target_will_rain` (`0.1269`), `target_uv_index` (`0.3014`)
- **Key concepts & bugs fixed:**
  - **Model Registry promotion gate (`register_if_better`):** Checks existing versions first (wrapped in `try/except` for first-time `404`s), compares new validation RMSE vs. latest registered RMSE, and only saves a new version if validation improves — preventing silent regressions from noisy daily runs.
  - **Hopsworks Model Registry details:** Lowercase model names (`karachi_target_*`), plain Python `float` metrics (not `np.float64`), `metadata.json` stored alongside `model.joblib`/`model.pt` so the Forecast Agent knows how to load and run the winning model, and `hw_model.save(model_dir)` moves local files after upload by default.
  - **Python/ML bugs caught:** Don't save `model.state_dict()` *before* the PyTorch training loop; don't overwrite the `models` variable across trainers; `Path("reports").mkdir()` returns `None` (separate into 2 lines); `class_weight="balanced"` prevents classifiers from ignoring rare 6.4% rainy hours.
- **Next step:**
  - Merge `feat/modeling` into `main`, then start **Step 7 (SHAP Explainability)** on a new branch `feat/explainability`.

### 2026-12-20 (Step 5 Part 1: Chronological Split, Naive 24h Baseline & Classical ML — Ridge + Random Forest)
- **Did:**
  - Merged `feat/eda` into `main`, created branch `feat/modeling`, installed `scikit-learn` and `joblib`, and locked in **one model per metric** across **4 approaches** (Naive 24h, Prophet, Ridge + Random Forest, PyTorch LSTM) in `.agents/rules/project-context.md`.
  - Built `src/training/data.py` (`load_training_data`, chronological `time_based_split` 80/20 → `6,987` train rows ending `2026-10-02 02:00`, `1,747` val rows starting `2026-10-02 03:00`, `88` feature columns).
  - Built `src/training/baseline.py` (`evaluate_regression` with MAE/RMSE/R² + `evaluate_naive_baseline`) and `src/training/classical_ml.py` (`Ridge` inside `Pipeline(StandardScaler, Ridge)` + `RandomForestRegressor`).
- **Key results & concepts learned:**
  - **RMSE vs. MAE vs. R²:** MAE = average miss in original units; RMSE = penalizes big spikes (when RMSE >> MAE, occasional large errors exist, e.g. `target_aqi` MAE `13.6` vs RMSE `18.9`); R² = `1.0` perfect, `0.0` same as predicting the mean, `< 0` worse than predicting the mean (e.g. `target_precipitation` naive R² = `-0.973`).
  - **Leak-free scaling:** Wrapping `StandardScaler()` inside a `sklearn.pipeline.Pipeline` ensures the scaler fits on `train_df` **only** and never sees validation stats.
  - **Validation benchmark (Naive 24h vs. Ridge vs. Random Forest):**
    - **Ridge beat Naive on 5/8 targets:** `target_aqi` RMSE `18.91 → 13.30` (`R² 0.224 → 0.616`), `target_wind_speed` `3.11 → 2.65` (`R² 0.117 → 0.356`), `target_wind_dir_sin` `0.558 → 0.511`, `target_wind_dir_cos` `0.425 → 0.391`, `target_precipitation` `0.055 → 0.046`.
    - **Naive still edges out Ridge/RF on 3/8 targets:** `target_temp` (`1.26` vs `1.53`), `target_humidity` (`15.19` vs `15.50`), `target_uv_index` (`0.290` vs `0.301`) — because the Oct–Dec validation window is Karachi cooling into winter while summer dominates training.
- **Next step:**
  - **Step 5 Part 2:** Add Statistical model (**Prophet**), Deep Learning model (**PyTorch LSTM**), and Rain Probability classifier (`target_will_rain`).
