# Design Notes & Trade-offs

## Overview
This document outlines key design decisions, potential failure points, and trade-offs in the Open-Meteo weather pipeline implementation.

---

## 1. Window Functions - Potential Issues & Edge Cases

### Issue 1: Missing Hours (Data Gaps)

**Problem:**
If the API doesn't return data for certain hours, the 24-hour rolling window will have fewer than 24 data points.

**Example:**
```
Hour:  00  01  02  [MISSING]  04  05  ...  23  00
Temp:  20  19  18     ???     22  23  ...  24  24
```

At hour 00:00, the rolling average is calculated from only 23 hours instead of 24.

**Impact:**
- Rolling averages may be misleading
- No error is thrown - SQL calculates with available rows
- Inconsistent window sizes across different time periods

**Current Implementation:**
- Using `ROWS BETWEEN 23 PRECEDING AND CURRENT ROW` which counts physical rows, not time intervals
- If data is missing, window automatically adjusts to available rows

**Potential Solutions:**
1. **Calendar Table Approach** (mentioned in requirements):
```sql
WITH hour_calendar AS (
    SELECT generate_series(start_date, end_date, INTERVAL '1 hour') AS ts_utc
)
SELECT 
    h.ts_utc,
    COALESCE(w.temp_2m, LAG(w.temp_2m) OVER (ORDER BY h.ts_utc)) AS temp_2m
FROM hour_calendar h
LEFT JOIN fct_weather w ON h.ts_utc = w.ts_utc
```

2. **Forward-fill missing values**:
```sql
COALESCE(w.temp_2m, LAG(w.temp_2m) OVER (PARTITION BY place_id ORDER BY ts_utc))
```

3. **Document and accept the limitation** - For a 4-6 hour project, this is acceptable

**Recommendation for Interview:**
"I'm aware that missing hours will result in incomplete rolling windows. For production, I'd implement a calendar table with forward-fill logic. For this prototype, I've documented the limitation and the window function adapts to available data."

---

### Issue 2: Cold Start (First 23 Hours)

**Problem:**
When you first start collecting data for a city, the first 23 hours don't have a full 24-hour history.

**Example:**
```
Hour 00:00 → Rolling avg of 1 hour
Hour 01:00 → Rolling avg of 2 hours
Hour 02:00 → Rolling avg of 3 hours
...
Hour 23:00 → Rolling avg of 24 hours (first valid)
```

**Impact:**
- Early data points have unreliable rolling averages
- Dashboard might show misleading trends for the first day
- Users might not realize the data is incomplete

**Current Implementation:**
- Window function calculates with whatever data is available
- No indication that the window is incomplete

**Potential Solutions:**
1. **Filter incomplete windows**:
```sql
CASE 
    WHEN COUNT(*) OVER (
        PARTITION BY place_id 
        ORDER BY ts_utc 
        ROWS BETWEEN 23 PRECEDING AND CURRENT ROW
    ) = 24 THEN AVG(temp_2m) OVER (...)
    ELSE NULL
END AS temp_24h_avg
```

2. **Add a flag column**:
```sql
COUNT(*) OVER (...) = 24 AS is_full_window
```

3. **Backfill historical data** - Use Open-Meteo's historical API

**Recommendation for Interview:**
"The first 23 hours of data will have incomplete rolling averages. In production, I'd either backfill historical data or add a flag to indicate incomplete windows. For this prototype, I'd document this as a known limitation."

---

### Issue 3: NULL Temperature Values

**Problem:**
If the API returns NULL for temperature (sensor failure, data quality issues), the window function behavior changes.

**Example:**
```
Hour:  00  01  02  03  04
Temp:  20  19  NULL 18  22
```

**Impact:**
- `AVG()` ignores NULLs by default
- Window has 5 rows but only 4 non-NULL values
- Average is calculated from fewer data points than expected
- Inconsistent with "24-hour average" label

**Current Implementation:**
- SQL's default behavior: NULLs are ignored in AVG()
- No explicit handling

**Potential Solutions:**
1. **Filter out NULLs in the view**:
```sql
WHERE w.temp_2m IS NOT NULL AND a.pm2_5 IS NOT NULL
```

2. **Forward-fill from previous hour**:
```sql
AVG(COALESCE(
    w.temp_2m, 
    LAG(w.temp_2m) OVER (PARTITION BY place_id ORDER BY ts_utc)
)) OVER (...)
```

3. **Use zero or a default value** (not recommended for temperature)

**Recommendation for Interview:**
"I'm using SQL's default behavior where AVG() ignores NULLs. This means a 24-hour window might average fewer than 24 values. For production, I'd implement forward-fill logic or filter out incomplete data."

---

### Issue 4: Timezone Handling

**Problem:**
Data is stored in UTC, but cities are in different timezones. A "24-hour rolling average" at 00:00 UTC doesn't align with local midnight.

**Example:**
- Dubai: UTC+4 → 00:00 UTC is 04:00 local time
- London: UTC+0 → 00:00 UTC is 00:00 local time
- Riyadh: UTC+3 → 00:00 UTC is 03:00 local time

**Impact:**
- Dashboard users expect local time
- "Daily" aggregations don't align with calendar days
- Confusing for business users

**Current Implementation:**
- All timestamps stored in UTC
- Timezone stored in dim_location but not used in calculations

**Potential Solutions:**
1. **Convert to local time in the view**:
```sql
w.ts_utc AT TIME ZONE l.timezone AS ts_local
```

2. **Provide both UTC and local time**:
```sql
w.ts_utc,
w.ts_utc AT TIME ZONE l.timezone AS ts_local
```

3. **Convert in the dashboard layer** (Streamlit/Python)

**Recommendation for Interview:**
"I'm storing all data in UTC for consistency, which is best practice. The timezone is stored in dim_location. For the dashboard, I'd convert to local time in the presentation layer. This keeps the data layer clean and timezone-agnostic."

---

### Issue 5: New City Added Mid-Stream

**Problem:**
When you add a new city to the pipeline, it starts with zero history.

**Example:**
```
Day 1-10: Dubai, London (24h rolling avg working)
Day 11: Add Riyadh → Riyadh has 0 hours of history
```

**Impact:**
- New city has incomplete rolling averages for first 23 hours
- Dashboard shows different data quality for different cities
- Might confuse users

**Current Implementation:**
- No special handling
- New cities start from scratch

**Potential Solutions:**
1. **Backfill historical data** when adding a city:
```python
if is_new_city:
    backfill_last_7_days(city)
```

2. **Document the behavior** in the dashboard

3. **Hide incomplete data** until 24 hours of history exists

**Recommendation for Interview:**
"When adding a new city, I'd backfill at least 24 hours of historical data using Open-Meteo's historical API. This ensures all cities have complete rolling averages from day one."

---

## 2. Data Model Trade-offs

### INNER JOIN vs LEFT JOIN

**Current Implementation:**
```sql
FROM dim_location l
INNER JOIN fct_weather w ON l.place_id = w.place_id
INNER JOIN fct_air a ON l.place_id = a.place_id AND w.ts_utc = a.ts_utc
```

**Trade-off:**
- **INNER JOIN**: Only shows hours where BOTH weather AND air quality data exist
  - ✅ Ensures data completeness
  - ✅ Cleaner for analytics (no NULLs to handle)
  - ❌ Might drop hours if one API fails
  - ❌ Reduces data availability

- **LEFT JOIN**: Shows all weather data, even if air quality is missing
  - ✅ More data availability
  - ✅ Resilient to partial API failures
  - ❌ Need to handle NULLs in calculations
  - ❌ Might show incomplete records

**Recommendation for Interview:**
"I chose INNER JOIN to ensure data quality - I only show hours where both weather and air quality data are available. This makes the analytics cleaner. The trade-off is that if one API fails, that hour is dropped. For production, I'd monitor API availability and potentially switch to LEFT JOIN with NULL handling if one API is less reliable."

---

### Composite Primary Keys

**Current Implementation:**
```sql
PRIMARY KEY (place_id, ts_utc)
```

**Benefits:**
- Prevents duplicate records for the same city and hour
- Enables idempotent loads (INSERT OR REPLACE)
- Natural key for time-series data

**Trade-offs:**
- Slightly slower joins compared to surrogate keys
- Larger index size (two columns vs one)
- But: For this data volume, performance impact is negligible

**Recommendation for Interview:**
"I used composite primary keys (place_id, ts_utc) because they naturally prevent duplicates and enable idempotent loading. For this data volume, the performance trade-off is negligible. In a high-scale system, I might consider surrogate keys with unique constraints."

---

## 3. Watermark Strategy

### Per-Endpoint Watermarks

**Current Implementation:**
```sql
PRIMARY KEY (place_id, endpoint)
```

One watermark per city per API endpoint (e.g., "dubai" + "weather", "dubai" + "air_quality").

**Benefits:**
- Independent tracking for each API
- If one API fails, others continue
- Can handle different data availability windows

**Trade-offs:**
- More complex than a single watermark per city
- Need to manage multiple watermarks

**Alternative Approach:**
Single watermark per city (track minimum of all endpoints):
```sql
PRIMARY KEY (place_id)
last_ts_utc = MIN(weather_ts, air_quality_ts)
```

**Recommendation for Interview:**
"I track watermarks per endpoint per city because the weather and air quality APIs might have different data availability. This makes the pipeline more resilient - if one API is delayed, the other can continue. The trade-off is slightly more complexity, but it's worth it for robustness."

---

### Watermark Update Timing

**Potential Issue:**
What if the pipeline crashes after loading data but before updating the watermark?

**Scenario:**
```
1. Load weather data for hours 00:00-05:00
2. [CRASH]
3. Watermark still shows 23:00 (previous day)
4. Next run: Re-loads hours 00:00-05:00 (duplicate attempt)
```

**Current Implementation:**
- Update watermark after successful load
- Use `INSERT OR REPLACE` to handle duplicates

**Impact:**
- Duplicate load attempts are safe (idempotent)
- Slightly inefficient (re-fetching data)
- No data corruption

**Alternative Approach:**
Transaction-based:
```python
with con.begin():
    load_data(df)
    update_watermark(last_ts)
```

**Recommendation for Interview:**
"I update the watermark after successful data load. If the pipeline crashes before updating the watermark, the next run will re-fetch the same data. This is safe because I use INSERT OR REPLACE, making the load idempotent. The trade-off is potential duplicate API calls, but it ensures data integrity."

---

## 4. Performance Considerations

### DuckDB vs Other Databases

**Why DuckDB:**
- ✅ Zero setup (file-based)
- ✅ Excellent for analytics (columnar storage)
- ✅ Fast window functions
- ✅ Portable (single file)
- ✅ Perfect for local development

**Trade-offs:**
- ❌ Single-user (no concurrent writes)
- ❌ Not suitable for production multi-user systems
- ❌ Limited to single machine

**When to Switch:**
- Production deployment → PostgreSQL, BigQuery, Snowflake
- Multiple users → Client-server database
- Large scale → Cloud data warehouse

**Recommendation for Interview:**
"I chose DuckDB for this prototype because it's perfect for local analytics workloads - zero setup, fast window functions, and portable. For production, I'd migrate to PostgreSQL for multi-user support or BigQuery for cloud-scale analytics."

---

### Index Strategy

**Current Implementation:**
```sql
CREATE INDEX idx_weather_ts ON fct_weather(ts_utc);
CREATE INDEX idx_air_ts ON fct_air(ts_utc);
```

**Benefits:**
- Faster date range queries in dashboard
- Faster window function execution (ORDER BY ts_utc)

**Trade-offs:**
- Slower inserts (need to update index)
- Additional storage space
- But: For this data volume, impact is minimal

**Additional Indexes to Consider:**
```sql
-- Composite index for common query pattern
CREATE INDEX idx_weather_place_ts ON fct_weather(place_id, ts_utc);
```

**Recommendation for Interview:**
"I added indexes on timestamp columns to speed up date range queries and window functions. For this data volume, the insert overhead is negligible. In production, I'd monitor query patterns and add composite indexes as needed."

---

## 5. Error Handling & Resilience

### API Failures

**Potential Issues:**
- Network timeout
- API rate limiting
- Invalid response (500 error)
- Malformed JSON

**Current Implementation:**
- Basic error handling in extract.py
- Retry logic (3 attempts from config)

**Improvements for Production:**
1. **Exponential backoff**:
```python
for attempt in range(max_retries):
    try:
        response = requests.get(url, timeout=timeout)
        return response.json()
    except Exception as e:
        wait_time = 2 ** attempt
        time.sleep(wait_time)
```

2. **Circuit breaker pattern** - Stop calling failing API temporarily

3. **Fallback to cached data** - Use last known good value

**Recommendation for Interview:**
"I implemented basic retry logic with configurable attempts. For production, I'd add exponential backoff and circuit breaker patterns to handle API failures gracefully."

---

### Data Quality Issues

**Potential Issues:**
- Temperature = 999°C (sensor error)
- Negative PM2.5 values
- Future timestamps
- Duplicate timestamps

**Current Implementation:**
- Minimal validation
- Rely on API data quality

**Improvements for Production:**
1. **Data validation**:
```python
def validate_temperature(temp):
    if temp < -50 or temp > 60:
        raise ValueError(f"Invalid temperature: {temp}")
```

2. **Outlier detection**:
```sql
WHERE temp_2m BETWEEN -50 AND 60
  AND pm2_5 >= 0
  AND ts_utc <= CURRENT_TIMESTAMP
```

3. **Data quality metrics** - Track % of valid records

**Recommendation for Interview:**
"For this prototype, I'm trusting the API data quality. In production, I'd add validation rules for reasonable ranges (e.g., temperature between -50°C and 60°C) and track data quality metrics."

---

## 6. Known Limitations

### 1. No Historical Backfill
- Pipeline only fetches forward-looking data
- First 23 hours have incomplete rolling averages
- New cities start with zero history

### 2. No Data Quality Validation
- Trusting API data without validation
- No outlier detection
- No handling of sensor errors

### 3. Single-Threaded Execution
- Cities processed sequentially
- Could be parallelized for faster execution

### 4. No Monitoring/Alerting
- No alerts if pipeline fails
- No metrics on data freshness
- No API availability tracking

### 5. Limited Error Recovery
- If pipeline crashes mid-run, partial data might be loaded
- No transaction rollback for multi-table loads

---

## 7. Future Enhancements

### Short-term (Next Sprint)
1. Implement calendar table for gap handling
2. Add data validation rules
3. Backfill historical data for new cities
4. Add logging for all operations

### Medium-term (Next Quarter)
1. Parallel processing for multiple cities
2. Monitoring and alerting
3. Data quality dashboard
4. Automated testing for edge cases

### Long-term (Production)
1. Migrate to cloud database (BigQuery/Snowflake)
2. Orchestration with Airflow/Prefect
3. Real-time streaming ingestion
4. Machine learning for anomaly detection

---

## 8. Interview Talking Points

### What Went Well
- Clean separation of concerns (extract/transform/load)
- Idempotent design with watermarks
- Proper data modeling (star schema)
- Window functions for analytics
- Config-driven approach

### What I'd Improve
- Add calendar table for gap handling
- Implement data validation
- Add comprehensive error handling
- Parallel processing for scalability
- More robust testing

### Design Decisions I'm Proud Of
- Per-endpoint watermarks for resilience
- Composite primary keys for natural idempotency
- Window functions for rolling averages
- View-based analytics layer

### Questions I'd Ask the Interviewer
- What's the expected data volume in production?
- What's the SLA for data freshness?
- Are there specific data quality requirements?
- What's the preferred cloud platform?
- How many cities do we expect to track?

---

## Summary

This implementation demonstrates:
- ✅ Solid data engineering fundamentals
- ✅ Awareness of edge cases and trade-offs
- ✅ Production-minded thinking
- ✅ Clear documentation

The design is appropriate for a 4-6 hour prototype while showing understanding of production considerations.
