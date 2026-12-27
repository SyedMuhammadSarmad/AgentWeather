from prophet import Prophet
import pandas as pd
from src.training.baseline import TARGET_TO_CURRENT, evaluate_regression
from src.training.data import  load_training_data, time_based_split

def train_and_evaluate_prophet(train_df:pd.DataFrame,val_df:pd.DataFrame) -> pd.DataFrame:
    models = {}
    train_ds = pd.to_datetime(train_df["time"]).dt.tz_localize(None)
    val_ds = pd.to_datetime(val_df["time"]).dt.tz_localize(None)
    results = []
    for target,current_col in TARGET_TO_CURRENT.items():
        p_train = pd.DataFrame({
            "ds":train_ds,
            "y":train_df[target].values,
            "current_val": train_df[current_col].values
        })

        model = Prophet(growth="flat", daily_seasonality=True, yearly_seasonality=3, weekly_seasonality=False)
        model.add_regressor("current_val")
        model.fit(p_train)
        models[(target,"prophet")] = model
        preds = model.predict(pd.DataFrame({"ds":val_ds,"current_val":val_df[current_col].values}))["yhat"].values
        scores = evaluate_regression(val_df[target].values,preds)
        results.append({"target":target,"model":"prophet",**scores})
    return pd.DataFrame(results),models


if __name__ == "__main__":
    df = load_training_data()

    train_df,val_df=time_based_split(df)

    results_df,models= train_and_evaluate_prophet(train_df,val_df)
    print("Classical Prophet Results:")
    print(results_df)