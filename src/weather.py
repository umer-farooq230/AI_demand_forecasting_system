"""
Weather Data Integration — Open-Meteo Historical Archive API
Free API, no key required. Falls back to Walmart CSV temperature on failure.
"""

import requests
import pandas as pd
import time
import os

# ── Store region mapping (45 Walmart stores across 5 US regions) ─────────────
STORE_REGIONS = {
    "South_Central": {
        "stores": list(range(1, 10)),   # Stores 1–9
        "city":   "Bentonville, AR",
        "lat":    36.37,
        "lon":   -94.21,
    },
    "Great_Plains": {
        "stores": list(range(10, 19)),  # Stores 10–18
        "city":   "Oklahoma City, OK",
        "lat":    35.47,
        "lon":   -97.52,
    },
    "Mid_South": {
        "stores": list(range(19, 28)),  # Stores 19–27
        "city":   "Memphis, TN",
        "lat":    35.15,
        "lon":   -90.05,
    },
    "Southeast": {
        "stores": list(range(28, 37)),  # Stores 28–36
        "city":   "Atlanta, GA",
        "lat":    33.75,
        "lon":   -84.39,
    },
    "South": {
        "stores": list(range(37, 46)),  # Stores 37–45
        "city":   "Dallas, TX",
        "lat":    32.78,
        "lon":   -96.80,
    },
}

OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"


def get_store_region(store_id: int) -> dict:
    """Return region info for a given store ID."""
    for region_name, info in STORE_REGIONS.items():
        if store_id in info["stores"]:
            return {**info, "region_name": region_name}
    return {
        "region_name": "Unknown",
        "city": "Chicago, IL",
        "lat": 41.88,
        "lon": -87.63,
    }


def fetch_region_weather(lat: float, lon: float, start_date: str, end_date: str) -> pd.DataFrame | None:
    """
    Fetch daily weather from Open-Meteo historical archive.
    Returns DataFrame with columns: date, temperature_f, precipitation_mm
    """
    params = {
        "latitude":         lat,
        "longitude":        lon,
        "start_date":       start_date,
        "end_date":         end_date,
        "daily":            "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "temperature_unit": "fahrenheit",
        "timezone":         "America/Chicago",
    }
    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        daily = data.get("daily", {})
        if not daily:
            return None

        df = pd.DataFrame({
            "date":            daily.get("time", []),
            "temp_max_f":      daily.get("temperature_2m_max", []),
            "temp_min_f":      daily.get("temperature_2m_min", []),
            "precipitation_mm": daily.get("precipitation_sum", []),
        })
        df["date"] = pd.to_datetime(df["date"])
        df["temperature_f"] = (df["temp_max_f"] + df["temp_min_f"]) / 2
        df.drop(columns=["temp_max_f", "temp_min_f"], inplace=True)
        return df

    except Exception as e:
        print(f"  [Weather API] Failed for ({lat},{lon}): {e}")
        return None


def fetch_all_region_weather(start_date: str = "2010-02-01",
                              end_date:   str = "2012-10-31") -> dict[str, pd.DataFrame]:
    """
    Fetch weather for all 5 regions. Returns dict: region_name → daily DataFrame.
    Makes 5 API calls total (one per region).
    """
    results = {}
    print("[Weather] Fetching historical weather from Open-Meteo API...")
    for region_name, info in STORE_REGIONS.items():
        print(f"  → {region_name} ({info['city']})...", end=" ", flush=True)
        df = fetch_region_weather(info["lat"], info["lon"], start_date, end_date)
        if df is not None:
            results[region_name] = df
            print(f"OK ({len(df)} days)")
        else:
            print("FAILED (will use Walmart temperature fallback)")
        time.sleep(0.5)   # polite delay
    return results


def build_weekly_weather(
    walmart_df: pd.DataFrame,
    api_weather: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    """
    Build a weekly weather DataFrame aligned with Walmart store-date pairs.
    Priority: Open-Meteo API data > Walmart CSV temperature column.

    Returns DataFrame with columns:
        store_id, date, temperature_f, temperature_c, precipitation_mm, data_source
    """
    records = []
    walmart_df = walmart_df.copy()
    walmart_df["Date"] = pd.to_datetime(walmart_df["Date"], format="%d-%m-%Y")

    for _, row in walmart_df.iterrows():
        store_id = int(row["Store"])
        sale_date = row["Date"]
        region_info = get_store_region(store_id)
        region_name = region_info["region_name"]

        # Try API weather first (average the 7 days of that week)
        if region_name in api_weather:
            week_df = api_weather[region_name]
            week_start = sale_date - pd.Timedelta(days=6)
            mask = (week_df["date"] >= week_start) & (week_df["date"] <= sale_date)
            week_slice = week_df[mask]
            if not week_slice.empty:
                temp_f = week_slice["temperature_f"].mean()
                precip = week_slice["precipitation_mm"].sum()
                source = "Open-Meteo API"
            else:
                temp_f = row["Temperature"]
                precip = 0.0
                source = "Walmart CSV (fallback)"
        else:
            temp_f = row["Temperature"]
            precip = 0.0
            source = "Walmart CSV (fallback)"

        records.append({
            "store_id":         store_id,
            "date":             sale_date,
            "temperature_f":    round(temp_f, 2),
            "temperature_c":    round((temp_f - 32) * 5 / 9, 2),
            "precipitation_mm": round(precip, 2),
            "data_source":      source,
        })

    return pd.DataFrame(records)


def categorize_temperature(temp_f: float) -> str:
    if temp_f < 32:  return "Freezing"
    if temp_f < 50:  return "Cold"
    if temp_f < 65:  return "Cool"
    if temp_f < 80:  return "Warm"
    return "Hot"


def categorize_fuel(price: float) -> str:
    if price < 3.0:  return "Low"
    if price < 3.5:  return "Moderate"
    if price < 4.0:  return "High"
    return "Very High"
