import pandas as pd
from src.config import HOPSWORKS_API_KEY, HOPSWORKS_PROJECT,FEATURE_GROUP_NAME, FEATURE_GROUP_VERSION
import hopsworks

from src.features.engineering import add_targets
def load_training_data()->pd.DataFrame:
    project = hopsworks.login(api_key_value=HOPSWORKS_API_KEY, project=HOPSWORKS_PROJECT)
    fs = project.get_feature_store()
    data = fs.get_feature_group(name=FEATURE_GROUP_NAME,version = FEATURE_GROUP_VERSION).read()
    data = data.sort_values("time").reset_index(drop = True)
    data = add_targets(data)
    data = data.dropna(subset = ["target_aqi"]).reset_index(drop = True)
    return data   
    
def time_based_split(df: pd.DataFrame, val_ratio: float = 0.2) -> tuple[pd.DataFrame,pd.DataFrame]:

    split_idx = int(len(df) * (1 - val_ratio))
    
    return df.iloc[:split_idx].copy(),df.iloc[split_idx:].copy()

def get_feature_cols(df: pd.DataFrame)->list[str]:
    exclude = ["time", "city", "timestamp_s"]
    return [col for col in df.columns if col not in exclude and "target" not in col]

if __name__ == "__main__":
    data = load_training_data()
    print(data.head())
    train_df,val_df = time_based_split(data)
    print(train_df.shape)
    print(val_df.shape)
    print(train_df["time"].max())
    print(val_df["time"].min())
    features = get_feature_cols(train_df)
    print(features)
    print(len(features))