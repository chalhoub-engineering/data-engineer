import requests, logging, time, json
from pathlib import Path
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Disable SSL warnings
import urllib3
urllib3.disable_warnings()

BASE_URLS = {
    "geocode": "https://geocoding-api.open-meteo.com/v1/search",
    "weather": "https://api.open-meteo.com/v1/forecast",
    "air": "https://air-quality-api.open-meteo.com/v1/air-quality"
}

# Create session with SSL disabled
session = requests.Session()
session.verify = False


def _api_call(url, params=None, retries=3, timeout=10):
    """Generic API call with retry and exponential backoff"""
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"API error (attempt {attempt+1}): {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    return None


def geocode(city, retries=3, timeout=10):
    """City name -> location data (lat, lon, timezone, etc.)"""
    data = _api_call(BASE_URLS["geocode"], {"name": city, "count": 1}, retries, timeout)
    if not data or not data.get("results"):
        logger.warning(f"No geocode results for {city}")
        return None

    r = data["results"][0]
    return {
        "name": r.get("name"),
        "country": r.get("country_code"),
        "latitude": r.get("latitude"),
        "longitude": r.get("longitude"),
        "timezone": r.get("timezone"),
        "elevation": r.get("elevation", 0)
    }


def fetch_weather(lat, lon, retries=3, timeout=10):
    """Fetch 7-day hourly weather forecast"""
    params = {
        "latitude": lat, "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m",
        "forecast_days": 7
    }
    return _api_call(BASE_URLS["weather"], params, retries, timeout)


def fetch_air_quality(lat, lon, retries=3, timeout=10):
    """Fetch 7-day hourly air quality data"""
    params = {
        "latitude": lat, "longitude": lon,
        "hourly": "pm10,pm2_5,ozone,uv_index",
        "forecast_days": 7
    }
    return _api_call(BASE_URLS["air"], params, retries, timeout)


def fetch_city_data(city, retries=3, timeout=10, save_raw=True, raw_dir="data/raw"):
    """Fetch all data for a city (geocode + weather + air quality)"""
    location = geocode(city, retries, timeout)
    if not location:
        return None

    lat, lon = location["latitude"], location["longitude"]
    weather = fetch_weather(lat, lon, retries, timeout)
    if not weather:
        return None

    air = fetch_air_quality(lat, lon, retries, timeout)

    result = {"location": location, "weather": weather, "air_quality": air}

    if save_raw:
        save_raw_json(city, result, raw_dir)

    return result


def save_raw_json(city, data, raw_dir="data/raw"):
    """Save raw API response to JSON file for replay/debug"""
    # Organize by date, one file per city per day
    date_str = datetime.now().strftime("%Y-%m-%d")
    path = Path(raw_dir) / date_str
    path.mkdir(parents=True, exist_ok=True)
    
    filepath = path / f"{city.lower().replace(' ', '_')}.json"
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)
    logger.info(f"Saved raw JSON: {filepath}")


def load_raw_json(filepath):
    """Load saved JSON for replay/debug"""
    with open(filepath, 'r') as f:
        return json.load(f)
