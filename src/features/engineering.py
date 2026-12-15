import pandas as pd
import numpy as np
from src.ingestion.fetch import fetch_and_fuse


def impute_hourly_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["time"] = pd.to_datetime(df["time"], utc=True)

    df = df.sort_values("time").set_index("time").asfreq("h") #1-hour UTC grid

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
    df = df.copy().sort_values("time")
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
    df = df.dropna().reset_index(drop=True)
    return df

def add_targets(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df = df.sort_values("time")
    df['target_aqi'] = df['us_aqi'].shift(-24)
    df['target_temp'] = df['temperature_2m'].shift(-24)
    df['target_humidity'] = df['relative_humidity_2m'].shift(-24)
    df['target_precipitation'] = df['precipitation'].shift(-24)
    df['target_uv_index'] = df['uv_index'].shift(-24)
    df['target_wind_speed'] = df['wind_speed_10m'].shift(-24)
    df['target_wind_direction'] = df['wind_direction_10m'].shift(-24)
    df['target_wind_dir_sin'] = df['wind_dir_sin'].shift(-24)
    df['target_wind_dir_cos'] = df['wind_dir_cos'].shift(-24)
    future_percip = df['target_precipitation']
    df["target_will_rain"] = np.where(
        future_percip.isna(),
        np.nan,
        (future_percip>0).astype(float)
    )

    return df

if __name__ == "__main__":
    raw_df = fetch_and_fuse("2025-11-29", "2026-11-29")
    
    feat_df = build_features(raw_df)
    full_df = add_targets(feat_df)
    print(feat_df.isna().sum().max())
    print(feat_df.shape)

    # print(feat_df.head(3))
    # print(feat_df.tail(3))
    print(full_df[[c for c in full_df.columns if c.startswith("target_")]].isna().sum())


