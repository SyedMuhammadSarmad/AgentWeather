import pandas as pd
import numpy as np
from src.ingestion.fetch import fetch_and_fuse


def impute_hourly_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["time"] = pd.to_datetime(df["time"], utc=True)

    df = df.sort_values("time").set_index("time").asfreq("h")

    df = df.ffill(limit=6)

    for col in df.columns:
        past_hour_mean = df.groupby(df.index.hour)[col].transform(lambda s: s.expanding().mean().shift(1))

        df[col] = df[col].fillna(past_hour_mean)

    df = df.reset_index()
    return df

def add_time_and_cyclical_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df['hour'] = df['time'].dt.hour
    df['day_of_week'] = df["time"].dt.dayofweek
    df['month'] = df['time'].dt.month

    df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24)
    df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24)

    df['day_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7)
    df['day_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7)

    df['month_sin'] = np.sin(2 * np.pi * (df['month'] - 1) / 12)
    df['month_cos'] = np.cos(2 * np.pi * (df['month'] - 1) / 12)

    df['wind_dir_sin'] = np.sin(np.deg2rad(df['wind_direction_10m']))
    df['wind_dir_cos'] = np.cos(np.deg2rad(df['wind_direction_10m']))

    return df

def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    CORE_COLS = ["us_aqi", "temperature_2m", "relative_humidity_2m", "precipitation", "uv_index", "wind_speed_10m", "pm2_5"]
    df = df.copy().sort_values("time").
    new_cols = {}

    for col in CORE_COLS:
        new_cols[f"{col}_lag1h"] = df[col].shift(1)
        new_cols[f"{col}_lag3h"] = df[col].shift(3)
        new_cols[f"{col}_lag24h"] = df[col].shift(24)

        new_cols[f"{col}_diff_1h"] = df[col].diff(1)
        new_cols[f"{col}_diff_3h"] = df[col].diff(3)
        new_cols[f"{col}_diff_24h"] = df[col].diff(24)

        new_cols[f"{col}_roll_mean_6h"] = df[col].rolling(6).mean()
        new_cols[f"{col}_roll_mean_24h"] = df[col].rolling(24).mean()
        new_cols[f"{col}_roll_std_24h"] = df[col].rolling(24).std()

    df = pd.concat([df, pd.DataFrame(new_cols, index=df.index)], axis=1)
    return df

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = impute_hourly_data(df)
    df = add_time_and_cyclical_features(df)
    df = add_derived_features(df)
    return df

def add_targets(df: pd.DataFrame) -> pd.DataFrame:

if __name__ == "__main__":
    raw_df = fetch_and_fuse("2025-11-29", "2026-11-29")
    cleaned_df = impute_hourly_data(raw_df)
    
    feat_df= add_derived_features(add_time_and_cyclical_features(cleaned_df))

    print(feat_df.isna().sum().max())
    print(feat_df.shape)
    print(feat_df.head(3))
    print(feat_df.tail(3))


