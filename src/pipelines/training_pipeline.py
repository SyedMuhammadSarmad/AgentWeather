from src.training.baseline import evaluate_naive_baseline
from src.training.classical_ml import train_and_evaluate_classical_ml, train_and_evaluate_rain_classifier
from src.training.data import load_training_data,time_based_split,get_feature_cols
from src.training.deeplearning import train_and_evaluate_lstm
from src.training.statistical import train_and_evaluate_prophet
from src.config import HOPSWORKS_API_KEY,HOPSWORKS_PROJECT
import pandas as pd
import hopsworks
import json, joblib, torch

from pathlib import Path

def register_if_better(mr, model_name:str, model_dir:str, metrics:dict) -> bool:
    try:
      existing = mr.get_models(name = model_name)

    except Exception:
        existing = []


    try:
        if existing:
            latest = max(existing,key = lambda m:m.version)
            old_rmse = latest.training_metrics.get("rmse",float("inf"))
            
            if metrics["rmse"] >= old_rmse:
                print("the old model stays")
                return False
            
        #here we register the model
        clean_metrics = {k: float(v) for k, v in metrics.items()}
        hw_model = mr.python.create_model(name = model_name,metrics= clean_metrics)
        hw_model.save(model_dir)
        print("New model registered successfully")
        return True 
    except Exception as e:
        print("Error registering model:", e)
        return False

            
def run_training_pipeline():
    df = load_training_data()
    train_df,val_df= time_based_split(df)
    feature_cols = get_feature_cols(train_df)

    baseline_results = evaluate_naive_baseline(val_df)

    classical_results_df,ml_models = train_and_evaluate_classical_ml(train_df,val_df,feature_cols)

    rain_results_df,rain_models = train_and_evaluate_rain_classifier(train_df,val_df,feature_cols)

    prophet_results_df,prophet_models = train_and_evaluate_prophet(train_df,val_df)

    lstm_results_df, lstm_models = train_and_evaluate_lstm(train_df, val_df, feature_cols)

    all_results = pd.concat([baseline_results,classical_results_df,rain_results_df,prophet_results_df,lstm_results_df],ignore_index=True)

    all_models = {**ml_models, **rain_models, **prophet_models, **lstm_models}

    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)

    all_results.to_csv(reports_dir / "models_comparison.csv",index=False)
    print("Saved training pipeline results to results/models_comparison.csv")

    project = hopsworks.login(api_key_value = HOPSWORKS_API_KEY,project=HOPSWORKS_PROJECT)
    mr = project.get_model_registry()

    ml_only = all_results[~all_results["model"].isin(["naive_24h","naive"])]

    for target,group in ml_only.groupby("target"):
        best_row = group.loc[group["rmse"].idxmin()]
        best_model_name = best_row["model"]
        model_obj = all_models[(target,best_model_name)]

        model_dir = Path("models_temp") / target
        model_dir.mkdir(parents=True,exist_ok=True)

        if best_model_name == "lstm":
            torch.save(model_obj,model_dir/"model.pt")

        else: 
            joblib.dump(model_obj,model_dir/"model.joblib")

        with open(model_dir/"metadata.json","w") as f:
            json.dump({
                "target":target,
                "model_type":best_model_name,
                "feature_cols":feature_cols
            },f,)

        print(f"checking {target} | winner: {best_model_name} (RMSE = {best_row['rmse']:.4f})")


        register_if_better(mr, 
        model_name = f"karachi_{target}",
        model_dir = str(model_dir),
        metrics = {"rmse": best_row["rmse"],  "mae":best_row["mae"], "r2":best_row["r2"]},
        )



if __name__ == "__main__":
    run_training_pipeline()




   
    

    