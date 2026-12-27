from sklearn.metrics import mean_absolute_error, mean_squared_error,r2_score
import numpy as np
import pandas as pd
from src.training.data import load_training_data, time_based_split  
def evaluate_regression(y_true,y_pred):
    """calculate metrics for regression"""
    mae = mean_absolute_error(y_true,y_pred)
    mse = mean_squared_error(y_true,y_pred)
    rmse = np.sqrt(mse)
    r2 = r2_score(y_true,y_pred)
    return {"mae":mae,"mse":mse,"rmse":rmse,"r2":r2}

TARGET_TO_CURRENT = {
    "target_aqi":"us_aqi",
    "target_temp":"temperature_2m",
    "target_humidity":"relative_humidity_2m",
    "target_precipitation":"precipitation",
    "target_wind_speed":"wind_speed_10m",
    "target_wind_dir_sin":"wind_dir_sin",
    "target_wind_dir_cos":"wind_dir_cos",
    "target_uv_index" :"uv_index"
}

def evaluate_naive_baseline(val_df:pd.DataFrame) ->pd.DataFrame:
    """evaluate naive baseline"""
    result = []
    for key,value in TARGET_TO_CURRENT.items():
        result.append({"target":key,"model":"naive_24h",**evaluate_regression(val_df[key],val_df[value])})
    result_df = pd.DataFrame(result)
    return result_df

if __name__ == "__main__":
    df = load_training_data()
    train_df,val_df=time_based_split(df)
    baseline = evaluate_naive_baseline(val_df)
    print("\nBaseline Evaluation")
    print(baseline)
    
        
        
        
