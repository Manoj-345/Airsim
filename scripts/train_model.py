# scripts/train_model.py
import os
import sys
import argparse
import json
from datetime import datetime

import numpy as np
import pandas as pd
import joblib

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers

try:
    import tensorflow as tf
    from tensorflow.keras.models import Sequential
    from tensorflow.keras.layers import Dense, Input
except Exception as e:
    raise ImportError(f"TensorFlow import failed: {e}. Install tensorflow first.") from e

from sklearn.preprocessing import MinMaxScaler

def load_data(csv_filename):
    logger = helpers.FlightLogger(filename=csv_filename)
    df = logger.read_df()
    if df.empty or df.shape[0] < 3:
        raise ValueError("Not enough flight data to train (need at least 3 rows).")
    for col in ['pos_x','pos_y','pos_z','distance']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        else:
            df[col] = np.nan
    df = df.dropna(subset=['pos_x','pos_y','pos_z'], how='all').reset_index(drop=True)
    if df.shape[0] < 3:
        raise ValueError("Not enough valid numeric samples after cleaning.")
    return df

def prepare_xy(df):
    arr = df[['pos_x','pos_y','pos_z','distance']].fillna(0).values
    if len(arr) < 2:
        raise ValueError("Not enough samples for training.")
    X = arr[:-1]
    y = arr[1:,:3]
    return X, y

def build_model(input_dim):
    model = Sequential([Input(shape=(input_dim,)), Dense(64, activation='relu'), Dense(64, activation='relu'), Dense(3)])
    model.compile(optimizer='adam', loss='mse')
    return model

def train(csv_filename='flight_log.csv', epochs=25, batch_size=8, session_id=None, out_dir=None, verbose=1):
    print(f"[TRAIN] Loading data from data/{csv_filename} ...")
    df = load_data(csv_filename)
    X, y = prepare_xy(df)
    scaler_X = MinMaxScaler(); scaler_y = MinMaxScaler()
    Xs = scaler_X.fit_transform(X); ys = scaler_y.fit_transform(y)
    model = build_model(Xs.shape[1])
    print(f"[TRAIN] Training on {Xs.shape[0]} samples, epochs={epochs}, batch_size={batch_size}")
    history = model.fit(Xs, ys, epochs=epochs, batch_size=batch_size, verbose=verbose)
    models_dir = os.path.join(helpers.project_root(), 'models') if out_dir is None else out_dir
    os.makedirs(models_dir, exist_ok=True)
    if session_id is None:
        session_id = helpers.make_session_id()
    model_path = os.path.join(models_dir, f"obstacle_avoidance_{session_id}.h5")
    scaler_X_path = os.path.join(models_dir, f"scaler_X_{session_id}.pkl")
    scaler_y_path = os.path.join(models_dir, f"scaler_y_{session_id}.pkl")
    history_path = os.path.join(models_dir, f"history_{session_id}.json")
    model.save(model_path)
    joblib.dump(scaler_X, scaler_X_path)
    joblib.dump(scaler_y, scaler_y_path)
    try:
        hist = {'loss': [float(x) for x in history.history.get('loss', [])]}
        with open(history_path, 'w', encoding='utf-8') as f:
            json.dump(hist, f, indent=2)
    except Exception:
        pass
    print("[TRAIN] Saved model and scalers to:", models_dir)
    return {"model": model_path, "scaler_X": scaler_X_path, "scaler_y": scaler_y_path, "history": history_path, "session_id": session_id}

# compatibility wrapper for manual_pilot import
def train_model(csv_filename='flight_log.csv', epochs=25, batch_size=8, session_id=None, out_dir=None):
    return train(csv_filename=csv_filename, epochs=epochs, batch_size=batch_size, session_id=session_id, out_dir=out_dir, verbose=1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train obstacle avoidance model from flight_log.csv")
    parser.add_argument("--csv", default="flight_log.csv", help="CSV file name in data/ (default flight_log.csv)")
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--session", default=None, help="Optional session id to include in saved filenames")
    args = parser.parse_args()
    try:
        out = train(csv_filename=args.csv, epochs=args.epochs, batch_size=args.batch, session_id=args.session)
        print("Training complete. Files:", out)
    except Exception as e:
        print("Training failed:", e)
        raise
