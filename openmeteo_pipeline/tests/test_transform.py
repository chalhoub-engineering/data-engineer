import pytest
import pandas as pd
from datetime import datetime
from src.transform import (
    create_place_id,
    normalize_location,
    normalize_weather,
    normalize_air_quality,
    transform_city_data
)


def test_place_id_from_city_name():
    """City names should become lowercase with underscores"""
    assert create_place_id("Dubai") == "dubai"
    assert create_place_id("New York") == "new_york"
    assert create_place_id("São Paulo") == "são_paulo"
    assert create_place_id("LONDON") == "london"


def test_location_data_conversion():
    """API location response should map to our schema"""
    api_response = {
        "name": "Dubai",
        "country": "AE",
        "latitude": 25.0773,
        "longitude": 55.3093,
        "timezone": "Asia/Dubai",
        "elevation": 24
    }
    
    result = normalize_location(api_response)
    
    assert result["place_id"] == "dubai"
    assert result["name"] == "Dubai"
    assert result["country"] == "AE"
    assert result["latitude"] == 25.0773
    assert result["longitude"] == 55.3093
    assert result["timezone"] == "Asia/Dubai"
    assert result["elevation_m"] == 24


def test_missing_elevation_defaults_to_zero():
    """If API doesn't return elevation, use 0"""
    api_response = {
        "name": "TestCity",
        "latitude": 0.0,
        "longitude": 0.0
    }
    
    result = normalize_location(api_response)
    
    assert result["elevation_m"] == 0
    assert result["place_id"] == "testcity"


def test_weather_api_to_dataframe():
    """Weather API response should become a DataFrame"""
    api_response = {
        "hourly": {
            "time": ["2026-02-17T00:00", "2026-02-17T01:00", "2026-02-17T02:00"],
            "temperature_2m": [19.3, 18.6, 18.8],
            "relative_humidity_2m": [87.0, 89.0, 84.0],
            "wind_speed_10m": [4.6, 5.6, 5.6]
        }
    }
    
    df = normalize_weather("dubai", api_response)
    
    assert len(df) == 3
    assert list(df.columns) == ["place_id", "ts_utc", "temp_2m", "rh_2m", "wind_10m"]
    assert df["place_id"].iloc[0] == "dubai"
    assert df["temp_2m"].iloc[0] == 19.3
    assert df["rh_2m"].iloc[1] == 89.0
    assert df["wind_10m"].iloc[2] == 5.6
    assert isinstance(df["ts_utc"].iloc[0], pd.Timestamp)


def test_empty_weather_returns_empty_dataframe():
    """Missing weather data shouldn't crash"""
    assert normalize_weather("dubai", None).empty
    assert normalize_weather("dubai", {}).empty


def test_air_quality_api_to_dataframe():
    """Air quality API response should become a DataFrame"""
    api_response = {
        "hourly": {
            "time": ["2026-02-17T00:00", "2026-02-17T01:00"],
            "pm10": [81.5, 79.4],
            "pm2_5": [43.2, 45.9],
            "ozone": [90.0, 72.0],
            "uv_index": [0.0, 0.0]
        }
    }
    
    df = normalize_air_quality("dubai", api_response)
    
    assert len(df) == 2
    assert list(df.columns) == ["place_id", "ts_utc", "pm10", "pm2_5", "ozone", "uv_index"]
    assert df["place_id"].iloc[0] == "dubai"
    assert df["pm10"].iloc[0] == 81.5
    assert df["pm2_5"].iloc[1] == 45.9
    assert df["ozone"].iloc[0] == 90.0


def test_empty_air_quality_returns_empty_dataframe():
    """Missing air quality data shouldn't crash"""
    assert normalize_air_quality("dubai", None).empty
    assert normalize_air_quality("dubai", {}).empty


def test_full_city_transformation():
    """Complete API response should transform into location + 2 DataFrames"""
    api_response = {
        "location": {
            "name": "Dubai",
            "country": "AE",
            "latitude": 25.0773,
            "longitude": 55.3093,
            "timezone": "Asia/Dubai",
            "elevation": 24
        },
        "weather": {
            "hourly": {
                "time": ["2026-02-17T00:00"],
                "temperature_2m": [19.3],
                "relative_humidity_2m": [87.0],
                "wind_speed_10m": [4.6]
            }
        },
        "air_quality": {
            "hourly": {
                "time": ["2026-02-17T00:00"],
                "pm10": [81.5],
                "pm2_5": [43.2],
                "ozone": [90.0],
                "uv_index": [0.0]
            }
        }
    }
    
    location, weather_df, air_df = transform_city_data(api_response)
    
    assert location["place_id"] == "dubai"
    assert location["name"] == "Dubai"
    
    assert len(weather_df) == 1
    assert weather_df["place_id"].iloc[0] == "dubai"
    assert weather_df["temp_2m"].iloc[0] == 19.3
    
    assert len(air_df) == 1
    assert air_df["place_id"].iloc[0] == "dubai"
    assert air_df["pm2_5"].iloc[0] == 43.2


def test_rows_with_some_nulls_are_kept():
    """If a row has at least one value, keep it"""
    api_response = {
        "hourly": {
            "time": ["2026-02-17T00:00", "2026-02-17T01:00"],
            "temperature_2m": [19.3, None],
            "relative_humidity_2m": [87.0, 89.0],
            "wind_speed_10m": [None, 5.6]
        }
    }
    
    df = normalize_weather("dubai", api_response)
    
    # Both rows have at least one non-null value
    assert len(df) == 2
