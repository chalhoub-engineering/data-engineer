# Transform.py vs Schema.sql

## Quick Answer

**transform.py** = Convert API JSON to database tables
**schema.sql** = Convert database tables to analytical views

---

## Detailed Breakdown

### transform.py (Python - Before Database)

**Input:** Raw API JSON
```json
{
  "hourly": {
    "time": ["2026-02-16T00:00", "2026-02-16T01:00"],
    "temperature_2m": [22.0, 21.5],
    "relative_humidity_2m": [45.0, 46.0]
  }
}
```

**Output:** pandas DataFrame
```
place_id | ts_utc              | temp_2m | rh_2m | wind_10m
---------|---------------------|---------|-------|----------
dubai    | 2026-02-16 00:00:00 | 22.0    | 45.0  | 5.2
dubai    | 2026-02-16 01:00:00 | 21.5    | 46.0  | 5.0
```

**What it does:**
- Rename fields: `temperature_2m` → `temp_2m`
- Parse timestamps: `"2026-02-16T00:00"` → datetime object
- Add place_id: `"Dubai"` → `"dubai"`
- Remove NULLs
- Create DataFrames that match table schemas

---

### schema.sql (SQL - After Database)

**Input:** Database tables (fct_weather, fct_air, dim_location)

**Output:** Analytical view (v_env_hourly)
```
place_id | city  | ts_utc | temp_2m | pm2_5 | temp_24h_avg | is_hot_hazy
---------|-------|--------|---------|-------|--------------|-------------
dubai    | Dubai | ...    | 36.0    | 26.0  | 29.5         | 1
```

**What it does:**
- Join tables: weather + air quality + location
- Add rolling averages: `AVG(...) OVER (...)`
- Add conditional KPIs: `CASE WHEN temp > 35 AND pm2_5 > 25`
- Handle missing hours: calendar table + LEFT JOIN + COALESCE
- Convert timezones: `ts_utc AT TIME ZONE timezone`

---

## Visual Flow

```
┌─────────────────┐
│   API JSON      │
│  (Open-Meteo)   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  transform.py   │  ← Normalize JSON to DataFrames
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Database Tables │
│ - dim_location  │
│ - fct_weather   │
│ - fct_air       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   schema.sql    │  ← Create analytical views
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  v_env_hourly   │  ← Ready for dashboard
└─────────────────┘
```

---

## Why Two Steps?

### Step 1: transform.py (Data Ingestion)
- **Goal:** Get data into database quickly
- **Focus:** Data quality, schema matching
- **Runs:** Every time pipeline runs (hourly/daily)

### Step 2: schema.sql (Analytics)
- **Goal:** Make data easy to query
- **Focus:** Business logic, KPIs, aggregations
- **Runs:** Once (creates views), then views auto-update

---

## Example

### transform.py transforms THIS:
```json
{
  "hourly": {
    "time": ["2026-02-16T00:00"],
    "temperature_2m": [22.0]
  }
}
```

### Into THIS (DataFrame → Database):
```sql
INSERT INTO fct_weather VALUES ('dubai', '2026-02-16 00:00:00', 22.0, 45.0, 5.2);
```

### schema.sql transforms THIS (Database):
```sql
SELECT * FROM fct_weather WHERE place_id = 'dubai';
-- Returns: dubai | 2026-02-16 00:00:00 | 22.0 | 45.0 | 5.2
```

### Into THIS (Analytical View):
```sql
SELECT * FROM v_env_hourly WHERE place_id = 'dubai';
-- Returns: dubai | Dubai | 2026-02-16 00:00:00 | 22.0 | 26.0 | 29.5 | 1 | Poor
--          (with joins, rolling averages, KPIs, etc.)
```

---

## Summary

| Aspect | transform.py | schema.sql |
|--------|--------------|------------|
| **Language** | Python | SQL |
| **Input** | API JSON | Database tables |
| **Output** | DataFrames → Tables | Views |
| **Purpose** | Data ingestion | Analytics |
| **Runs** | Every pipeline run | Once (view definition) |
| **Examples** | Parse JSON, rename columns | JOIN, window functions, KPIs |

**Bottom line:** transform.py gets data IN, schema.sql makes it useful.
