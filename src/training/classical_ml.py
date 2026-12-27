from sklearn.preprocessing import StandardScaler
import pandas as pd
from src.training.baseline import TARGET_TO_CURRENT, evaluate_regression
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge 
from src.training.data import load_training_data,time_based_split,get_feature_cols
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import brier_score_loss


def train_and_evaluate_classical_ml(train_df:pd.DataFrame,val_df:pd.DataFrame,feature_cols) ->pd.DataFrame:
    results = []
    models = {}
    for target in TARGET_TO_CURRENT.keys():
        model_1 = Pipeline([("scaler",StandardScaler()),("model",Ridge(alpha = 10.0))])
        model_2 = RandomForestRegressor(n_estimators=100, max_depth=15, random_state=42, n_jobs=-1)

        model_1.fit(train_df[feature_cols],train_df[target])
        model_2.fit(train_df[feature_cols],train_df[target])

        val_predictions_1 = model_1.predict(val_df[feature_cols])
        val_predictions_2 = model_2.predict(val_df[feature_cols])

        result_1 = evaluate_regression(val_df[target],val_predictions_1)
        result_2 = evaluate_regression(val_df[target],val_predictions_2)

        models[(target,"ridge")] = model_1
        models[(target,"random_forest")] = model_2
        results.append({
            "target" : target,
            "model": "ridge",
            **result_1
        }
        )

        results.append({
            "target" : target,
            "model": "random_forest",
            **result_2
        })

    return pd.DataFrame(results), models


def train_and_evaluate_rain_classifier(train_df,val_df,feature_cols):
    results = []
    models = {}

    model_1 = Pipeline([("scaler", StandardScaler()), ("model", LogisticRegression(max_iter=1000, class_weight="balanced"))])
    model_2 = RandomForestClassifier(n_estimators=100, max_depth=15, class_weight="balanced", random_state=42, n_jobs=-1)

    model_1.fit(train_df[feature_cols],train_df["target_will_rain"])
    model_2.fit(train_df[feature_cols],train_df["target_will_rain"])

    val_probas_1 = model_1.predict_proba(val_df[feature_cols])[:, 1]
    val_probas_2 = model_2.predict_proba(val_df[feature_cols])[:, 1]

    y_true = val_df["target_will_rain"]
    naive_probs = (val_df["precipitation"]>0).astype(float)

    models[("target_will_rain","logistic_regression")] = model_1
    models[("target_will_rain","random_forest")] = model_2
    
    for name,probs in [("logistic_regression",val_probas_1),("random_forest", val_probas_2),("naive",naive_probs)]:

        scores = evaluate_regression(y_true,probs)

        brier = brier_score_loss(y_true,probs)

        results.append({
            "target" : "target_will_rain",
            "model": name,
            **scores
        })
    
    return pd.DataFrame(results),models
        

if __name__ == "__main__":
    df = load_training_data()

    train_df,val_df=time_based_split(df)

    feature_cols = get_feature_cols(train_df)
    results_df,models = train_and_evaluate_classical_ml(train_df,val_df,feature_cols)
    print("Classical ML Results:")
    print(results_df)
    print("classifier resultss")
    rain_df,_ = train_and_evaluate_rain_classifier(train_df, val_df, feature_cols)
    print(rain_df)
    
    


