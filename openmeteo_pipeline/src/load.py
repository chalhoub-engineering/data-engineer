import duckdb, pandas as pd, logging
from pathlib import Path

logger = logging.getLogger(__name__)


def init_database(con, schema_path="schema.sql"):
    """Execute schema.sql to create tables and views"""
    if not Path(schema_path).exists():
        raise FileNotFoundError(f"Schema not found: {schema_path}")
    
    with open(schema_path) as f:
        con.execute(f.read())
    logger.info("Database initialized")


def init_calendar_table(con, start='2024-01-01', future_days=30):
    """Populate/extend hour calendar from start to future_days ahead"""
    from datetime import datetime, timedelta
    
    # End date is today + future_days (to cover forecast data)
    end = (datetime.now() + timedelta(days=future_days)).strftime('%Y-%m-%d')
    
    # Get current max date in calendar
    result = con.execute("SELECT MAX(ts_utc) FROM dim_hour_calendar").fetchone()
    current_max = result[0] if result[0] else None
    
    if current_max is None:
        # First time: populate from start to end
        con.execute(f"""
            INSERT INTO dim_hour_calendar 
            SELECT unnest(generate_series('{start}'::TIMESTAMP, '{end}'::TIMESTAMP, INTERVAL '1 hour'))
        """)
        logger.info(f"Calendar created ({start} to {end})")
    elif current_max.strftime('%Y-%m-%d') < end:
        # Extend: add hours from current_max to end
        next_hour = (current_max + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
        con.execute(f"""
            INSERT INTO dim_hour_calendar 
            SELECT unnest(generate_series('{next_hour}'::TIMESTAMP, '{end}'::TIMESTAMP, INTERVAL '1 hour'))
        """)
        logger.info(f"Calendar extended to {end}")


def upsert_location(con, loc):
    """Save location to dim_location"""
    con.execute("""
        INSERT OR REPLACE INTO dim_location 
        (place_id, name, country, latitude, longitude, timezone, elevation_m)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, [loc["place_id"], loc["name"], loc["country"], loc["latitude"], 
          loc["longitude"], loc["timezone"], loc["elevation_m"]])


def get_watermark(con, place_id, endpoint):
    """Get last loaded timestamp"""
    result = con.execute(
        "SELECT last_ts_utc FROM watermarks WHERE place_id=? AND endpoint=?",
        [place_id, endpoint]
    ).fetchone()
    return result[0] if result else None


def update_watermark(con, place_id, endpoint, last_ts):
    """Update watermark after load"""
    con.execute("""
        INSERT OR REPLACE INTO watermarks (place_id, endpoint, last_ts_utc, updated_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
    """, [place_id, endpoint, last_ts])


def _upsert_data(con, place_id, df, table, endpoint):
    """Generic upsert with watermark filtering"""
    if df.empty:
        logger.warning(f"No {endpoint} data for {place_id}")
        return
    
    watermark = get_watermark(con, place_id, endpoint)
    if watermark:
        df = df[df['ts_utc'] > watermark]
    
    if df.empty:
        logger.info(f"No new {endpoint} data for {place_id}")
        return
    
    con.register("temp_df", df)
    inserted = con.execute(f"INSERT OR REPLACE INTO {table} SELECT * FROM temp_df").fetchone()[0]
    con.unregister("temp_df")
    
    logger.info(f"Inserted {inserted} {endpoint} records for {place_id}")
    update_watermark(con, place_id, endpoint, df['ts_utc'].max())


def upsert_weather(con, place_id, df):
    """Save weather data with watermark"""
    _upsert_data(con, place_id, df, "fct_weather", "weather")


def upsert_air_quality(con, place_id, df):
    """Save air quality data with watermark"""
    _upsert_data(con, place_id, df, "fct_air", "air_quality")


def load_city_data(con, location, weather_df, air_df):
    """Load all data for a city"""
    place_id = location["place_id"]
    upsert_location(con, location)
    upsert_weather(con, place_id, weather_df)
    upsert_air_quality(con, place_id, air_df)
    logger.info(f"Loaded {place_id}")
