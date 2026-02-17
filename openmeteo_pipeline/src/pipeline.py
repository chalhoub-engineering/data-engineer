import duckdb, yaml, logging, sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.extract import fetch_city_data
from src.transform import transform_city_data
from src.load import init_database, init_calendar_table, load_city_data

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)


def main():
    logger.info("Starting pipeline")
    
    # Load config
    with open("config.yaml") as f:
        config = yaml.safe_load(f)
    
    cities = config["cities"]
    db_path = config["database"]["path"]
    calendar_start = config["database"].get("calendar_start", "2024-01-01")
    calendar_future_days = config["database"].get("calendar_future_days", 30)
    retries = config["api"]["retry_attempts"]
    timeout = config["api"]["timeout"]
    
    # Setup database
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(db_path)
    init_database(con, "schema.sql")
    init_calendar_table(con, start=calendar_start, future_days=calendar_future_days)
    
    # Process cities
    success, failed = 0, 0
    for city in cities:
        try:
            logger.info(f"Processing {city}")
            raw_data = fetch_city_data(city, retries=retries, timeout=timeout)
            if not raw_data:
                failed += 1
                continue
            
            location, weather_df, air_df = transform_city_data(raw_data)
            load_city_data(con, location, weather_df, air_df)
            success += 1
            
        except Exception as e:
            logger.error(f"Error with {city}: {e}")
            failed += 1
    
    con.close()
    logger.info(f"Done. Success: {success}/{len(cities)}, Failed: {failed}")


if __name__ == "__main__":
    main()
