import duckdb
import sys

# Connect to database
con = duckdb.connect('data/weather.duckdb', read_only=True)

# Show all tables
print("=== TABLES ===")
print(con.execute("SHOW TABLES").fetchdf())
print()

# Query cities
print("=== Cities ===")
print(con.execute("SELECT * FROM dim_location").fetchdf())
print()

# Query weather data sample
print("=== WEATHER DATA (first 10 rows) ===")
print(con.execute("SELECT * FROM fct_weather ORDER BY place_id, ts_utc LIMIT 10").fetchdf())
print()

# Query air quality sample
print("=== AIR QUALITY DATA (first 10 rows) ===")
print(con.execute("SELECT * FROM fct_air order by place_id, ts_utc LIMIT 10").fetchdf())
print()

# Semantic Layer View
print("=== COMBINED VIEW (v_env_hourly - first 10 rows) ===")
print(con.execute("SELECT * FROM v_env_hourly ORDER BY place_id, ts_utc LIMIT 10").fetchdf())
print()

# Summary stats
print("=== SUMMARY of Fact and Dim tables===")
print(con.execute("""
    SELECT 
        l.place_id,
        COUNT(w.*) as weather_records,
        COUNT(a.*) as air_quality_records
    FROM dim_location l
    LEFT JOIN fct_weather w ON l.place_id = w.place_id
    LEFT JOIN fct_air a ON l.place_id = a.place_id
    GROUP BY l.place_id
""").fetchdf())

con.close()
