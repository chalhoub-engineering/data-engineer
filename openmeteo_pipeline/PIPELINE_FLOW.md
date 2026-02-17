# Pipeline Flow Documentation

## Overview
This document explains how data flows through the ETL pipeline from API to database.

---

## Pipeline Architecture

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│  extract.py │ ───> │ transform.py │ ───> │   load.py   │
└─────────────┘      └──────────────┘      └─────────────┘
      │                     │                      │
      │                     │                      │
   API Calls          Normalization          DuckDB Storage
```

---

## Step-by-Step Flow

### 1. Extract (extract.py)

**Purpose:** Fetch raw data from Open-Meteo API

**Functions:**
- `geocode(city)` → Get lat/lon, timezone, elevation
- `fetch_weather_forecast(lat, lon)` → Get hourly weather data
- `fetch_air_quality(lat, lon)` → Get hourly air quality data
- `fetch_city_data(city)` → Orchestrate all API calls for a city

**Input:** City name (e.g., "Dubai")

**Output:** Dictionary with raw API responses
```python
{
    "location": {
        "name": "Dubai",
        "country": "AE",
        "latitude": 25.0657,
        "longitude": 55.1713,
        "timezone": "Asia/Dubai",
        "elevation": 5
    },
    "weather": {
        "hourly": {
            "time": ["2026-02-16T00:00", "2026-02-16T01:00", ...],
            "temperature_2m": [22.0, 21.5, ...],
            "relative_humidity_2m": [45.0, 46.0, ...],
            "wind_speed_10m": [5.2, 5.0, ...]
        }
    },
    "air_quality": {
        "hourly": {
            "time": ["2026-02-16T00:00", "2026-02-16T01:00", ...],
            "pm10": [45.0, 44.0, ...],
            "pm2_5": [26.0, 25.5, ...],
            "ozone": [80.0, 79.0, ...],
            "uv_index": [0.0, 0.0, ...]
        }
    }
}
```

**Features:**
- ✅ Retry logic with exponential backoff
- ✅ Error handling and logging
- ✅ Configurable timeouts
- ✅ Multiple API endpoints per city

---

### 2. Transform (transform.py)

**Purpose:** Normalize raw API data to match database schema

**Functions:**
- `create_place_id(city_name)` → Generate consistent ID (e.g., "dubai")
- `normalize_location(location_data)` → Match dim_location schema
- `normalize_weather(place_id, weather_data)` → Match fct_weather schema
- `normalize_air_quality(place_id, air_data)` → Match fct_air schema
- `transform_city_data(raw_data)` → Orchestrate all transformations

**Input:** Raw API response dictionary

**Output:** Tuple of (location_dict, weather_df, air_df)

**Location Dictionary:**
```python
{
    "place_id": "dubai",
    "name": "Dubai",
    "country": "AE",
    "latitude": 25.0657,
    "longitude": 55.1713,
    "timezone": "Asia/Dubai",
    "elevation_m": 5
}
```

**Weather DataFrame:**
```
place_id | ts_utc              | temp_2m | rh_2m | wind_10m
---------|---------------------|---------|-------|----------
dubai    | 2026-02-16 00:00:00 | 22.0    | 45.0  | 5.2
dubai    | 2026-02-16 01:00:00 | 21.5    | 46.0  | 5.0
dubai    | 2026-02-16 02:00:00 | 21.0    | 47.0  | 4.8
```

**Air Quality DataFrame:**
```
place_id | ts_utc              | pm10 | pm2_5 | ozone | uv_index
---------|---------------------|------|-------|-------|----------
dubai    | 2026-02-16 00:00:00 | 45.0 | 26.0  | 80.0  | 0.0
dubai    | 2026-02-16 01:00:00 | 44.0 | 25.5  | 79.0  | 0.0
dubai    | 2026-02-16 02:00:00 | 43.0 | 25.0  | 78.0  | 0.0
```

**Features:**
- ✅ Consistent place_id generation
- ✅ Timestamp parsing (UTC)
- ✅ NULL handling (drop rows with all NULLs)
- ✅ Column name mapping to schema
- ✅ Data validation and logging

---

### 3. Load (load.py)

**Purpose:** Write data to DuckDB with watermark tracking for incrementality

**Functions:**
- `init_database(con, schema_path)` → Execute schema.sql
- `init_calendar_table(con)` → Populate dim_hour_calendar
- `get_watermark(con, place_id, endpoint)` → Check last loaded timestamp
- `update_watermark(con, place_id, endpoint, last_ts)` → Update after load
- `upsert_location(con, location)` → Insert/update dim_location
- `upsert_weather(con, place_id, weather_df)` → Insert/update fct_weather
- `upsert_air_quality(con, place_id, air_df)` → Insert/update fct_air
- `load_city_data(con, location, weather_df, air_df)` → Orchestrate all loads

**Input:** Normalized data (location dict, weather df, air df)

**Output:** Data written to DuckDB tables

**Watermark Logic:**

```
First Run (no watermark):
1. Check watermark for dubai/weather → NULL
2. Load ALL weather data (168 hours)
3. Update watermark: dubai/weather → 2026-02-23 00:00:00

Second Run (watermark exists):
1. Check watermark for dubai/weather → 2026-02-23 00:00:00
2. Filter data: only ts_utc > 2026-02-23 00:00:00
3. Load ONLY new data (e.g., 24 new hours)
4. Update watermark: dubai/weather → 2026-02-24 00:00:00

Third Run (no new data):
1. Check watermark for dubai/weather → 2026-02-24 00:00:00
2. Filter data: only ts_utc > 2026-02-24 00:00:00
3. No new data → skip insert
4. Watermark unchanged
```

**Features:**
- ✅ Incremental loading (watermark-based)
- ✅ Idempotent (INSERT OR REPLACE)
- ✅ Per-endpoint watermarks (weather and air_quality tracked separately)
- ✅ Automatic schema initialization
- ✅ Calendar table population
- ✅ Comprehensive logging

---

## Complete Example: Loading Dubai

### Step 1: Extract
```python
from src.extract import fetch_city_data

raw_data = fetch_city_data("Dubai")
# Returns: {"location": {...}, "weather": {...}, "air_quality": {...}}
```

**API Calls Made:**
1. `GET https://geocoding-api.open-meteo.com/v1/search?name=Dubai`
2. `GET https://api.open-meteo.com/v1/forecast?latitude=25.0657&longitude=55.1713&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m`
3. `GET https://air-quality-api.open-meteo.com/v1/air-quality?latitude=25.0657&longitude=55.1713&hourly=pm10,pm2_5,ozone,uv_index`

### Step 2: Transform
```python
from src.transform import transform_city_data

location, weather_df, air_df = transform_city_data(raw_data)
# Returns: (location_dict, weather_df with 168 rows, air_df with 168 rows)
```

**Transformations:**
- City name "Dubai" → place_id "dubai"
- ISO 8601 timestamps → pandas datetime (UTC)
- API field names → schema column names
- Remove rows with all NULL values

### Step 3: Load
```python
from src.load import load_city_data
import duckdb

con = duckdb.connect("data/weather.duckdb")
load_city_data(con, location, weather_df, air_df)
```

**Database Operations:**
1. `INSERT OR REPLACE INTO dim_location` (1 row)
2. Check watermark for dubai/weather
3. Filter weather_df to new data only
4. `INSERT OR REPLACE INTO fct_weather` (168 rows first run, fewer on subsequent runs)
5. Update watermark for dubai/weather
6. Check watermark for dubai/air_quality
7. Filter air_df to new data only
8. `INSERT OR REPLACE INTO fct_air` (168 rows first run, fewer on subsequent runs)
9. Update watermark for dubai/air_quality

**Result in Database:**
```sql
-- dim_location
SELECT * FROM dim_location WHERE place_id = 'dubai';
-- 1 row

-- fct_weather
SELECT COUNT(*) FROM fct_weather WHERE place_id = 'dubai';
-- 168 rows (7 days × 24 hours)

-- fct_air
SELECT COUNT(*) FROM fct_air WHERE place_id = 'dubai';
-- 168 rows

-- watermarks
SELECT * FROM watermarks WHERE place_id = 'dubai';
-- 2 rows (one for weather, one for air_quality)

-- v_env_hourly (view)
SELECT COUNT(*) FROM v_env_hourly WHERE place_id = 'dubai';
-- 168 rows (joined weather + air quality)
```

---

## Incrementality & Idempotency

### Incrementality (Only Process New Data)

**Mechanism:** Watermark table tracks last processed timestamp per city per endpoint

**Example:**
```
Run 1 (Feb 16, 10:00 AM):
- Fetch 7 days of data (Feb 16-23)
- Load 168 hours
- Watermark: 2026-02-23 00:00:00

Run 2 (Feb 17, 10:00 AM):
- Fetch 7 days of data (Feb 17-24)
- Filter: only hours > 2026-02-23 00:00:00
- Load 24 new hours (Feb 23 01:00 - Feb 24 00:00)
- Watermark: 2026-02-24 00:00:00

Run 3 (Feb 17, 11:00 AM - same day):
- Fetch 7 days of data (Feb 17-24)
- Filter: only hours > 2026-02-24 00:00:00
- No new data → skip insert
- Watermark: unchanged
```

**Benefits:**
- Saves API calls (though we fetch full range, we only process new data)
- Faster pipeline execution
- Reduces database writes

### Idempotency (Safe to Re-run)

**Mechanism:** `INSERT OR REPLACE` with composite primary key `(place_id, ts_utc)`

**Example:**
```
First run:
INSERT OR REPLACE INTO fct_weather VALUES ('dubai', '2026-02-16 00:00:00', 22.0, 45.0, 5.2);
-- Inserts new row

Second run (same data):
INSERT OR REPLACE INTO fct_weather VALUES ('dubai', '2026-02-16 00:00:00', 22.0, 45.0, 5.2);
-- Replaces existing row (no duplicate created)

Third run (updated data):
INSERT OR REPLACE INTO fct_weather VALUES ('dubai', '2026-02-16 00:00:00', 22.5, 46.0, 5.3);
-- Replaces with new values
```

**Benefits:**
- Pipeline can be re-run safely
- No duplicate data
- Handles late-arriving updates
- Crash recovery (if pipeline fails mid-run, next run will fix it)

---

## Error Handling

### Extract Layer
- **Network errors:** Retry with exponential backoff (3 attempts)
- **API errors:** Log and return None
- **Timeout:** Configurable timeout (default 10s)
- **No results:** Log warning and skip city

### Transform Layer
- **Missing data:** Return empty DataFrame
- **NULL values:** Drop rows with all NULLs
- **Invalid timestamps:** pandas handles parsing errors

### Load Layer
- **Empty DataFrame:** Log warning and skip insert
- **Database errors:** Propagate exception (fail fast)
- **Watermark missing:** Treat as first run (load all data)

---

## Logging

All modules use Python's logging module with INFO level:

```
2026-02-16 10:00:00 - INFO - Starting data fetch for Dubai
2026-02-16 10:00:01 - INFO - Geocoding Dubai (attempt 1/3)
2026-02-16 10:00:02 - INFO - Successfully geocoded Dubai: Dubai, AE
2026-02-16 10:00:02 - INFO - Fetching weather forecast for (25.0657, 55.1713) (attempt 1/3)
2026-02-16 10:00:03 - INFO - Successfully fetched weather data: 168 hours
2026-02-16 10:00:03 - INFO - Fetching air quality for (25.0657, 55.1713) (attempt 1/3)
2026-02-16 10:00:04 - INFO - Successfully fetched air quality data: 168 hours
2026-02-16 10:00:04 - INFO - Transforming data for dubai
2026-02-16 10:00:04 - INFO - Normalized 168 weather records for dubai
2026-02-16 10:00:04 - INFO - Normalized 168 air quality records for dubai
2026-02-16 10:00:04 - INFO - Loading data for dubai
2026-02-16 10:00:04 - INFO - Upserting location: dubai
2026-02-16 10:00:04 - INFO - No watermark found for dubai/weather
2026-02-16 10:00:05 - INFO - Inserted 168 weather records for dubai
2026-02-16 10:00:05 - INFO - Updating watermark for dubai/weather to 2026-02-23 00:00:00
2026-02-16 10:00:05 - INFO - No watermark found for dubai/air_quality
2026-02-16 10:00:06 - INFO - Inserted 168 air quality records for dubai
2026-02-16 10:00:06 - INFO - Updating watermark for dubai/air_quality to 2026-02-23 00:00:00
2026-02-16 10:00:06 - INFO - Successfully loaded all data for dubai
```

---

## Summary

**Extract → Transform → Load**

1. **Extract:** Fetch raw JSON from 3 API endpoints per city
2. **Transform:** Normalize to match database schema (place_id, timestamps, column names)
3. **Load:** Write to DuckDB with watermark-based incrementality and idempotent upserts

**Key Features:**
- ✅ Incremental (watermarks)
- ✅ Idempotent (INSERT OR REPLACE)
- ✅ Resilient (retries, error handling)
- ✅ Observable (comprehensive logging)
- ✅ Config-driven (cities, retry attempts, timeouts)
- ✅ Modular (separate extract/transform/load)

**Result:** Production-ready ETL pipeline that safely ingests hourly weather and air quality data for multiple cities.
