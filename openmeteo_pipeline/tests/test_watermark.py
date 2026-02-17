import pytest
import duckdb
import tempfile
from pathlib import Path
from datetime import datetime
from src.load import get_watermark, update_watermark


def test_watermark_returns_none_initially():
    """First time checking a watermark should return None"""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.duckdb"
        con = duckdb.connect(str(db_path))
        
        con.execute("""
            CREATE TABLE watermarks (
                place_id VARCHAR NOT NULL,
                endpoint VARCHAR NOT NULL,
                last_ts_utc TIMESTAMP NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (place_id, endpoint)
            )
        """)
        
        result = get_watermark(con, "dubai", "weather")
        assert result is None
        
        con.close()


def test_can_save_and_load_watermark():
    """Should be able to save a watermark and get it back"""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.duckdb"
        con = duckdb.connect(str(db_path))
        
        con.execute("""
            CREATE TABLE watermarks (
                place_id VARCHAR NOT NULL,
                endpoint VARCHAR NOT NULL,
                last_ts_utc TIMESTAMP NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (place_id, endpoint)
            )
        """)
        
        test_time = datetime(2026, 2, 17, 12, 0, 0)
        update_watermark(con, "dubai", "weather", test_time)
        
        result = get_watermark(con, "dubai", "weather")
        assert result == test_time
        
        con.close()


def test_updating_same_watermark_twice_doesnt_duplicate():
    """Re-running should update the watermark, not create duplicates"""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.duckdb"
        con = duckdb.connect(str(db_path))
        
        con.execute("""
            CREATE TABLE watermarks (
                place_id VARCHAR NOT NULL,
                endpoint VARCHAR NOT NULL,
                last_ts_utc TIMESTAMP NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (place_id, endpoint)
            )
        """)
        
        # Run twice with different times
        time1 = datetime(2026, 2, 17, 12, 0, 0)
        update_watermark(con, "dubai", "weather", time1)
        
        time2 = datetime(2026, 2, 17, 18, 0, 0)
        update_watermark(con, "dubai", "weather", time2)
        
        # Should only have one record
        count = con.execute(
            "SELECT COUNT(*) FROM watermarks WHERE place_id='dubai' AND endpoint='weather'"
        ).fetchone()[0]
        assert count == 1
        
        # Should have the latest time
        result = get_watermark(con, "dubai", "weather")
        assert result == time2
        
        con.close()


def test_different_cities_and_endpoints_tracked_separately():
    """Each city and endpoint combo should have its own watermark"""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.duckdb"
        con = duckdb.connect(str(db_path))
        
        con.execute("""
            CREATE TABLE watermarks (
                place_id VARCHAR NOT NULL,
                endpoint VARCHAR NOT NULL,
                last_ts_utc TIMESTAMP NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (place_id, endpoint)
            )
        """)
        
        time1 = datetime(2026, 2, 17, 10, 0, 0)
        time2 = datetime(2026, 2, 17, 12, 0, 0)
        time3 = datetime(2026, 2, 17, 14, 0, 0)
        
        update_watermark(con, "dubai", "weather", time1)
        update_watermark(con, "dubai", "air_quality", time2)
        update_watermark(con, "london", "weather", time3)
        
        assert get_watermark(con, "dubai", "weather") == time1
        assert get_watermark(con, "dubai", "air_quality") == time2
        assert get_watermark(con, "london", "weather") == time3
        assert get_watermark(con, "london", "air_quality") is None
        
        con.close()
