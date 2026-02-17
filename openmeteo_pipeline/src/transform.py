import pandas as pd
import logging

logger = logging.getLogger(__name__)


def create_place_id(city_name):
    """Convert city name to place_id (e.g., 'New York' -> 'new_york')"""
    return city_name.lower().replace(" ", "_")


def normalize_location(location_data):
    """Convert location data to match dim_location schema"""
    place_id = create_place_id(location_data["name"])
    
    return {
        "place_id": place_id,
        "name": location_data["name"],
        "country": location_data.get("country"),
        "latitude": location_data["latitude"],
        "longitude": location_data["longitude"],
        "timezone": location_data.get("timezone"),
        "elevation_m": location_data.get("elevation", 0)
    }


def normalize_weather(place_id, weather_data):
    """Convert weather API response to DataFrame matching fct_weather schema"""
    if not weather_data or "hourly" not in weather_data:
        logger.warning(f"No weather data for {place_id}")
        return pd.DataFrame()
    
    hourly = weather_data["hourly"]
    
    df = pd.DataFrame({
        "place_id": place_id,
        "ts_utc": pd.to_datetime(hourly["time"]),
        "temp_2m": hourly.get("temperature_2m"),
        "rh_2m": hourly.get("relative_humidity_2m"),
        "wind_10m": hourly.get("wind_speed_10m")
    })
    
    df = df.dropna(subset=["temp_2m", "rh_2m", "wind_10m"], how="all")
    logger.info(f"Normalized {len(df)} weather records for {place_id}")
    return df


def normalize_air_quality(place_id, air_data):
    """Convert air quality API response to DataFrame matching fct_air schema"""
    if not air_data or "hourly" not in air_data:
        logger.warning(f"No air quality data for {place_id}")
        return pd.DataFrame()
    
    hourly = air_data["hourly"]
    
    df = pd.DataFrame({
        "place_id": place_id,
        "ts_utc": pd.to_datetime(hourly["time"]),
        "pm10": hourly.get("pm10"),
        "pm2_5": hourly.get("pm2_5"),
        "ozone": hourly.get("ozone"),
        "uv_index": hourly.get("uv_index")
    })
    
    df = df.dropna(subset=["pm10", "pm2_5", "ozone", "uv_index"], how="all")
    logger.info(f"Normalized {len(df)} air quality records for {place_id}")
    return df


def transform_city_data(raw_data):
    """Transform all raw API data for a city"""
    location = normalize_location(raw_data["location"])
    place_id = location["place_id"]
    
    logger.info(f"Transforming data for {place_id}")
    
    weather_df = normalize_weather(place_id, raw_data.get("weather"))
    air_df = normalize_air_quality(place_id, raw_data.get("air_quality"))
    
    return location, weather_df, air_df
