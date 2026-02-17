-- ============================================================================
-- Open-Meteo Weather & Air Quality Data Model
-- ============================================================================
-- This schema supports incremental, idempotent data ingestion with watermark
-- tracking for multiple cities.
--
-- TIMESTAMP STRATEGY:
-- - All timestamps stored as TIMESTAMP (without timezone metadata)
-- - All timestamps are in UTC (indicated by column name ts_utc)
-- - Timezone conversion happens at query time in views
-- - Source: Open-Meteo API returns ISO 8601 timestamps in UTC
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. DIMENSION TABLE: Location (City Master Data)
-- ----------------------------------------------------------------------------
-- Stores static information about each city/location
-- place_id is the primary for a city

CREATE TABLE IF NOT EXISTS dim_location (
    place_id VARCHAR PRIMARY KEY,           -- Unique identifier (e.g., "dubai", "london")
    name VARCHAR NOT NULL,                  -- City name
    country VARCHAR,                        -- Country code (e.g., "AE", "GB")
    latitude DOUBLE NOT NULL,               -- Latitude
    longitude DOUBLE NOT NULL,              -- Longitude
    timezone VARCHAR,                       -- Timezone (e.g., "Asia/Dubai")
    elevation_m DOUBLE                      -- Elevation in meters
);

-- ----------------------------------------------------------------------------
-- 2. FACT TABLE: Weather (Hourly Weather Data)
-- ----------------------------------------------------------------------------
-- Stores hourly weather observations for each location
-- Primary key ensures no duplicate records for same place and time

CREATE TABLE IF NOT EXISTS fct_weather (
    place_id VARCHAR NOT NULL,              -- Foreign key to dim_location
    ts_utc TIMESTAMP NOT NULL,              -- Timestamp in UTC
    temp_2m DOUBLE,                          -- Temperature (2m)
    rh_2m DOUBLE,                          -- Relative humidity (2m)
    wind_10m DOUBLE,                         -- Wind speed (10m)
    PRIMARY KEY (place_id, ts_utc),         -- Composite key prevents duplicates
    FOREIGN KEY (place_id) REFERENCES dim_location(place_id)
);

-- ----------------------------------------------------------------------------
-- 3. FACT TABLE: Air Quality (Hourly Air Quality Data)
-- ----------------------------------------------------------------------------
-- Stores hourly air quality measurements for each location

CREATE TABLE IF NOT EXISTS fct_air (
    place_id VARCHAR NOT NULL,              -- Foreign key to dim_location
    ts_utc TIMESTAMP NOT NULL,              -- Timestamp in UTC
    pm10 DOUBLE,                            -- Particulate matter 10 (μg/m³)
    pm2_5 DOUBLE,                           -- Particulate matter 2.5 (μg/m³)
    ozone DOUBLE,                           -- Ozone (μg/m³)
    uv_index DOUBLE,                        -- UV index
    PRIMARY KEY (place_id, ts_utc),         -- Composite key prevents duplicates
    FOREIGN KEY (place_id) REFERENCES dim_location(place_id)
);

-- ----------------------------------------------------------------------------
-- 4. WATERMARK TABLE: Incremental Load Tracking
-- ----------------------------------------------------------------------------
-- Tracks the last successfully loaded timestamp for each endpoint and city
-- This enables incremental loading (only fetch new data)

CREATE TABLE IF NOT EXISTS watermarks (
    place_id VARCHAR NOT NULL,              -- Which city
    endpoint VARCHAR NOT NULL,              -- Which API endpoint (e.g., "weather", "air_quality")
    last_ts_utc TIMESTAMP NOT NULL,         -- Last timestamp successfully loaded
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- When this watermark was updated
    PRIMARY KEY (place_id, endpoint)        -- One watermark per city per endpoint
);

-- ----------------------------------------------------------------------------
-- 5. CALENDAR TABLE: Hourly table for Gap Handling
-- ----------------------------------------------------------------------------
-- Pre-generated hourly calendar to handle missing hours
-- This table should be populated with a reasonable date range (e.g., 1 year)
-- Can be extended as needed

CREATE TABLE IF NOT EXISTS dim_hour_calendar (
    ts_utc TIMESTAMP PRIMARY KEY            -- Hourly timestamp in UTC
);

-- Note: This table will be populated by the pipeline on first run
-- Example: INSERT INTO dim_hour_calendar 
--          SELECT unnest(generate_series('2024-01-01'::TIMESTAMP, '2025-12-31'::TIMESTAMP, INTERVAL '1 hour'));

-- ----------------------------------------------------------------------------
-- 6. BASE VIEW: Simple Inner Join (Requirement: INNER JOIN on place_id, ts_utc)
-- ----------------------------------------------------------------------------
-- This view shows only hours where BOTH weather AND air quality data exist
-- Demonstrates clean data modeling with inner joins

CREATE OR REPLACE VIEW v_env_hourly_base AS
SELECT 
    l.place_id,
    l.name AS city,
    l.country,
    l.timezone,
    w.ts_utc,
    
    -- Weather metrics
    w.temp_2m,
    w.rh_2m,
    w.wind_10m,
    
    -- Air quality metrics
    a.pm10,
    a.pm2_5,
    a.ozone,
    a.uv_index

FROM dim_location l
INNER JOIN fct_weather w ON l.place_id = w.place_id
INNER JOIN fct_air a ON l.place_id = a.place_id AND w.ts_utc = a.ts_utc;

-- ----------------------------------------------------------------------------
-- 7. MAIN VIEW: Gap-Filled with Analytics (Requirement: Calendar + LEFT JOIN + COALESCE)
-- ----------------------------------------------------------------------------
-- This view uses the calendar table to handle missing hours
-- Includes window functions and conditional KPIs

CREATE OR REPLACE VIEW v_env_hourly AS
WITH 
-- Step 1: Create a complete hour spine for each city
-- Cross join cities with calendar to get all possible city-hour combinations
city_hours AS (
    SELECT 
        l.place_id,
        l.name,
        l.country,
        l.timezone,
        c.ts_utc
    FROM dim_location l
    CROSS JOIN dim_hour_calendar c
),

-- Step 2: Left join to actual data and use COALESCE for missing values
filled_data AS (
    SELECT 
        ch.place_id,
        ch.name AS city,
        ch.country,
        ch.timezone,
        ch.ts_utc,
        
        -- Weather data (COALESCE with 0 or NULL for missing values)
        COALESCE(w.temp_2m, 0) AS temp_2m,
        COALESCE(w.rh_2m, 0) AS rh_2m,
        COALESCE(w.wind_10m, 0) AS wind_10m,
        
        -- Air quality data (COALESCE with 0 for missing values)
        COALESCE(a.pm10, 0) AS pm10,
        COALESCE(a.pm2_5, 0) AS pm2_5,
        COALESCE(a.ozone, 0) AS ozone,
        COALESCE(a.uv_index, 0) AS uv_index,
        
        -- Data quality flags
        CASE WHEN w.ts_utc IS NOT NULL THEN 1 ELSE 0 END AS has_weather_data,
        CASE WHEN a.ts_utc IS NOT NULL THEN 1 ELSE 0 END AS has_air_data
        
    FROM city_hours ch
    LEFT JOIN fct_weather w ON ch.place_id = w.place_id AND ch.ts_utc = w.ts_utc
    LEFT JOIN fct_air a ON ch.place_id = a.place_id AND ch.ts_utc = a.ts_utc
)

-- Step 3: Add analytics (window functions and conditional KPIs)
SELECT 
    place_id,
    city,
    country,
    timezone,
    ts_utc,
    
    -- Convert to local time (bonus: timezone handling)
    (ts_utc AT TIME ZONE 'UTC') AT TIME ZONE timezone AS ts_local,
    
    -- Weather metrics
    temp_2m,
    rh_2m,
    wind_10m,
    
    -- Air quality metrics
    pm10,
    pm2_5,
    ozone,
    uv_index,
    
    -- Data quality flags
    has_weather_data,
    has_air_data,
    
    -- WINDOW FUNCTION: 24-hour rolling average temperature
    AVG(temp_2m) OVER (
        PARTITION BY place_id 
        ORDER BY ts_utc 
        ROWS BETWEEN 23 PRECEDING AND CURRENT ROW
    ) AS temp_24h_avg,
    
    -- WINDOW FUNCTION: 24-hour rolling average PM2.5
    AVG(pm2_5) OVER (
        PARTITION BY place_id 
        ORDER BY ts_utc 
        ROWS BETWEEN 23 PRECEDING AND CURRENT ROW
    ) AS pm2_5_24h_avg,
    
    -- CONDITIONAL KPI: Hot & Hazy Hour
    -- Flags hours where it's both hot (>35°C) and poor air quality (PM2.5 >25)
    CASE 
        WHEN temp_2m > 35 AND pm2_5 > 25 THEN 1 
        ELSE 0 
    END AS is_hot_hazy,
    
    -- CONDITIONAL KPI: Air Quality Category
    -- WHO guideline: PM2.5 should be below 15 μg/m³
    CASE 
        WHEN pm2_5 > 25 THEN 'Poor'
        WHEN pm2_5 > 15 THEN 'Moderate'
        ELSE 'Good'
    END AS air_quality_category

FROM filled_data
WHERE has_weather_data = 1 OR has_air_data = 1  -- Only show hours with at least some data
ORDER BY place_id, ts_utc;

-- ============================================================================
-- END OF SCHEMA
-- ============================================================================
