from src.features.engineering import build_features
from src.ingestion.fetch import fetch_and_fuse
import hopsworks
import argparse
from src.config import HOPSWORKS_API_KEY, HOPSWORKS_PROJECT, FEATURE_GROUP_NAME, FEATURE_GROUP_VERSION
import pandas as pd

if not HOPSWORKS_API_KEY:
    raise ValueError("Please set the HOPSWORKS_API_KEY environment variable")



def run_feature_pipeline(start:str, end:str):
    df = fetch_and_fuse(start, end)
    df = build_features(df)

    df["ow_aqi"] = df["ow_aqi"].round().astype("int64")
    df["city"] = "Karachi"

    df["timestamp_s"] = (df["time"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")
    

    project = hopsworks.login(api_key_value=HOPSWORKS_API_KEY, project=HOPSWORKS_PROJECT)

    fs = project.get_feature_store()

    fg = fs.get_or_create_feature_group(name = FEATURE_GROUP_NAME, version = FEATURE_GROUP_VERSION, primary_key=["city", "timestamp_s"], event_time="time", description="Hourly fused Karachi weather and AQI features")

    fg.insert(df, wait=True)

    print(f"Inserted {len(df)} rows ({df['time'].min()} -> {df['time'].max()})")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description = "Run AgentWeather feature pipeline")
    parser.add_argument("--mode", choices = ["hourly" , "backfill"], default = "hourly")
    parser.add_argument("--days", type=int, default=365)
    args = parser.parse_args()
    days = 2 if args.mode == "hourly" else args.days
    now_utc = pd.Timestamp.now(tz="UTC")
    end_date = now_utc.strftime("%Y-%m-%d")
    start_date = (now_utc - pd.Timedelta(days=days)).strftime("%Y-%m-%d")

    run_feature_pipeline(start_date, end_date)