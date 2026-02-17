# Raw JSON Storage - Usage Guide

## Purpose

Store raw API responses as JSON files for:
- **Debugging:** Inspect exact API responses
- **Replay:** Re-run pipeline without calling API
- **Testing:** Use saved data for unit tests
- **Audit:** Track what data was fetched and when

---

## How It Works

### Automatic Saving

Every time you fetch data, it's automatically saved:

```python
from src.extract import fetch_city_data

# Fetch data (automatically saves JSON)
raw_data = fetch_city_data("Dubai")
```

**Creates file:**
```
data/raw/dubai_20260216_143052.json
```

**Filename format:** `{city}_{timestamp}.json`

---

## File Structure

```
openmeteo_pipeline/
├── data/
│   ├── raw/                          ← Raw JSON files
│   │   ├── dubai_20260216_143052.json
│   │   ├── london_20260216_143105.json
│   │   └── riyadh_20260216_143118.json
│   └── weather.duckdb                ← Database
```

---

## JSON File Contents

```json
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

---

## Usage Examples

### 1. Normal Pipeline Run (Auto-save)

```python
from src.extract import fetch_city_data
from src.transform import transform_city_data
from src.load import load_city_data
import duckdb

# Fetch data (saves JSON automatically)
raw_data = fetch_city_data("Dubai")

# Transform and load
location, weather_df, air_df = transform_city_data(raw_data)
con = duckdb.connect("data/weather.duckdb")
load_city_data(con, location, weather_df, air_df)
```

**Result:** Data loaded to database + JSON saved to `data/raw/`

---

### 2. Replay from Saved JSON (No API calls)

```python
from src.extract import load_raw_json
from src.transform import transform_city_data
from src.load import load_city_data
import duckdb

# Load from saved JSON (no API call)
raw_data = load_raw_json("data/raw/dubai_20260216_143052.json")

# Transform and load (same as normal)
location, weather_df, air_df = transform_city_data(raw_data)
con = duckdb.connect("data/weather.duckdb")
load_city_data(con, location, weather_df, air_df)
```

**Use case:** Testing, debugging, or re-processing without hitting API

---

### 3. Disable Auto-save (Optional)

```python
# Don't save JSON
raw_data = fetch_city_data("Dubai", save_raw=False)
```

---

### 4. Custom Save Location

```python
# Save to different directory
raw_data = fetch_city_data("Dubai", raw_data_dir="backups/json")
```

---

## Benefits

### Debugging
```bash
# API returned unexpected data?
# Check the raw JSON:
cat data/raw/dubai_20260216_143052.json | jq '.weather.hourly.time[0]'
```

### Testing
```python
# Use saved JSON for unit tests
def test_transform():
    raw_data = load_raw_json("data/raw/dubai_20260216_143052.json")
    location, weather_df, air_df = transform_city_data(raw_data)
    assert len(weather_df) == 168
```

### Replay
```bash
# Re-run pipeline on old data without API calls
python replay_pipeline.py --json data/raw/dubai_20260216_143052.json
```

### Audit Trail
```bash
# What data did we fetch on Feb 16?
ls -lh data/raw/*20260216*
```

---

## File Management

### Keep Recent Files
```bash
# Keep last 7 days, delete older
find data/raw -name "*.json" -mtime +7 -delete
```

### Archive Old Files
```bash
# Compress old files
tar -czf archive_202602.tar.gz data/raw/*202602*.json
rm data/raw/*202602*.json
```

### Disk Space
```bash
# Check size
du -sh data/raw/

# Typical size: ~50KB per city per run
# 3 cities × 1 run/day × 30 days = ~4.5MB/month
```

---

## In Your Interview

**If they ask: "How do you handle debugging?"**

"I save raw API responses as JSON files with timestamps. This lets me replay the pipeline without calling the API, inspect exact responses for debugging, and maintain an audit trail of what data was fetched. The files are stored in `data/raw/` and excluded from git."

**If they ask: "What if the API changes?"**

"I can compare old and new JSON files to see exactly what changed. The saved JSON also lets me test the pipeline against historical data to ensure backward compatibility."

---

## Summary

- ✅ **Auto-saves** raw JSON on every fetch
- ✅ **Timestamped** filenames for tracking
- ✅ **Replay** pipeline without API calls
- ✅ **Debug** by inspecting raw responses
- ✅ **Test** using saved data
- ✅ **Audit** trail of fetched data

**Location:** `data/raw/{city}_{timestamp}.json`
