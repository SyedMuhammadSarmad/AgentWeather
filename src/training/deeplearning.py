import torch
import numpy as np
import pandas as pd
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset
from src.training.baseline import TARGET_TO_CURRENT, evaluate_regression
from src.training.data import load_training_data, time_based_split, get_feature_cols

def make_sequences(x:np.ndarray, y:np.ndarray, seq_len:int =24):
    X_seq = []
    y_seq = []
    for i in range(seq_len,len(x)+1):
        X_seq.append(x[i-seq_len:i])
        y_seq.append(y[i-1])

    return np.array(X_seq,dtype=np.float32),np.array(y_seq,dtype=np.float32)

class WeatherLSTM(nn.Module):
    def __init__(self,input_size:int,hidden_size:int = 32):
        super().__init__()
        self.lstm = nn.LSTM(input_size,hidden_size,batch_first=True)
        self.fc = nn.Linear(hidden_size,1)

    def forward(self,x):
        out,_ = self.lstm(x)
        out=self.fc(out[:,-1,:]).squeeze(-1)
        return out
    
def train_and_evaluate_lstm(train_df,val_df,feature_cols,):
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(train_df[feature_cols])
    X_val_s = scaler.transform(val_df[feature_cols])
    models = {}
    results = []
    for target in TARGET_TO_CURRENT.keys():
        X_tr, y_tr = make_sequences(X_train_s, train_df[target].values)
        X_va, y_va = make_sequences(X_val_s, val_df[target].values)
        y_mean, y_std = y_tr.mean(), y_tr.std() + 1e-8
        y_tr_scaled = (y_tr - y_mean) / y_std
        dataloader = DataLoader(TensorDataset(torch.tensor(X_tr), torch.tensor(y_tr_scaled)), batch_size=64, shuffle=True)
        model = WeatherLSTM(input_size=len(feature_cols))
        
        optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
        loss_fn = nn.MSELoss()
        epochs = 20
        model.train()
        for epoch in range(epochs):
            for xb, yb in dataloader:
                optimizer.zero_grad()
                loss = loss_fn(model(xb), yb)
                loss.backward()
                optimizer.step()
        model.eval()
        models[(target,"lstm")] = {"state_dict":model.state_dict(),"scaler":scaler,"y_mean":float(y_mean),"y_std":float(y_std),"input_size":len(feature_cols)}
        with torch.no_grad():
            preds = model(torch.tensor(X_va)).numpy()
            preds = preds * y_std + y_mean
            scores = evaluate_regression(y_va, preds)

            results.append({"target": target, "model": "lstm", **scores})
            print(f"Done: {target}")
    return pd.DataFrame(results),models


if __name__ == "__main__":
    df = load_training_data()

    train_df,val_df=time_based_split(df)

    feature_cols = get_feature_cols(train_df)
    results,models = train_and_evaluate_lstm(train_df,val_df,feature_cols)
    print(results)









    