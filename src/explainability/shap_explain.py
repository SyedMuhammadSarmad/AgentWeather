from src.training.data import time_based_split, get_feature_cols, load_training_data
import shap
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge 
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
# from sklearn.model_selection import train_test_split
# import pandas as pd
# from sklearn.compose import ColumnTransformer

def generate_shap_explanations():
    SHAP_TARGETS = {
    "target_aqi": "ridge",
    "target_wind_speed": "ridge",
    "target_temp": "rf_reg",
    "target_humidity": "rf_reg",
    "target_uv_index": "rf_reg",
    "target_will_rain": "rf_clf",
    }


    train_df, val_df = time_based_split(load_training_data())

    feature_cols = get_feature_cols(train_df)

    val_sample = val_df[feature_cols].iloc[:300]

    out_dir = Path("reports/shap")

    out_dir.mkdir(parents=True, exist_ok=True)

    for target, model_kind in SHAP_TARGETS.items():
        if model_kind == "ridge":
            pipe = Pipeline([("scaler",StandardScaler()),("model",Ridge(alpha=10.0))])
            pipe.fit(train_df[feature_cols], train_df[target])
            X_tr_s = pipe.named_steps["scaler"].transform(train_df[feature_cols])
            X_va_s = pipe.named_steps["scaler"].transform(val_sample)
            explainer = shap.LinearExplainer(pipe.named_steps["model"], X_tr_s)
            shap_values = explainer.shap_values(X_va_s)
            plot_data = X_va_s

        elif model_kind == "rf_reg":
            model = RandomForestRegressor(n_estimators = 100,max_depth = 15,random_state=42,n_jobs=-1)
            model.fit(train_df[feature_cols], train_df[target])
            shap_values = shap.TreeExplainer(model).shap_values(val_sample)
            plot_data = val_sample

        else:
            model = RandomForestClassifier(class_weight="balanced",n_estimators = 100,max_depth = 15,random_state=42,n_jobs=-1)
            model.fit(train_df[feature_cols], train_df[target])
            shap_values = shap.TreeExplainer(model).shap_values(val_sample)
            if shap_values.ndim == 3:
                shap_values = shap_values[:, :, 1]
            plot_data = val_sample

        plt.figure(figsize = (9,5))
        shap.summary_plot(shap_values,plot_data,feature_names = feature_cols,max_display=10,show=False)
        plt.title(f"SHAP Summary - {target}")
        plt.tight_layout()
        plt.savefig(out_dir / f"{target}_shap.png",dpi = 150, bbox_inches = "tight")
        plt.close()
        print(f"Saved {target}_shap.png")

if __name__ == "__main__": 
    generate_shap_explanations()