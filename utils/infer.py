# utils/infer.py
import os
import joblib
import numpy as np
from tensorflow.keras.models import load_model

from utils import helpers

def find_latest_model(models_dir):
    if not os.path.exists(models_dir):
        return None, None, None
    files = os.listdir(models_dir)
    cand = [f for f in files if f.startswith("obstacle_avoidance_") and (f.endswith(".h5") or f.endswith(".keras"))]
    if not cand:
        return None, None, None
    cand_paths = [os.path.join(models_dir, f) for f in cand]
    latest = max(cand_paths, key=os.path.getmtime)
    name = os.path.splitext(os.path.basename(latest))[0]
    suffix = name.replace("obstacle_avoidance_", "")
    scaler_X = os.path.join(models_dir, f"scaler_X_{suffix}.pkl")
    scaler_y = os.path.join(models_dir, f"scaler_y_{suffix}.pkl")
    return latest, (scaler_X if os.path.exists(scaler_X) else None), (scaler_y if os.path.exists(scaler_y) else None)

def load_model_and_scalers(model_path, scaler_X_path=None, scaler_y_path=None):
    if not model_path or not os.path.exists(model_path):
        raise FileNotFoundError("Model file not found.")
    model = load_model(model_path)
    scaler_X = joblib.load(scaler_X_path) if scaler_X_path and os.path.exists(scaler_X_path) else None
    scaler_y = joblib.load(scaler_y_path) if scaler_y_path and os.path.exists(scaler_y_path) else None
    return model, scaler_X, scaler_y

def predict_next_pos(model, scaler_X, scaler_y, state_array):
    try:
        x = np.array(state_array, dtype=float).reshape(1, -1)
        if scaler_X is not None:
            x_scaled = scaler_X.transform(x)
        else:
            x_scaled = x
        pred_scaled = model.predict(x_scaled, verbose=0)
        if scaler_y is not None:
            pred = scaler_y.inverse_transform(pred_scaled)
        else:
            pred = pred_scaled
        return float(pred[0,0]), float(pred[0,1]), float(pred[0,2])
    except Exception:
        return None
