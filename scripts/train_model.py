import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers
import pandas as pd
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense
from sklearn.preprocessing import MinMaxScaler
import joblib

def train_model():
    data_path = helpers.get_data_path('flight_log.csv')
    df = pd.read_csv(data_path)
    X = df[["pos_x", "pos_y", "pos_z", "distance"]].values[:-1]
    y = df[["pos_x", "pos_y", "pos_z"]].values[1:]

    scaler_X = MinMaxScaler()
    scaler_y = MinMaxScaler()
    X_scaled = scaler_X.fit_transform(X)
    y_scaled = scaler_y.fit_transform(y)

    model = Sequential([
        Dense(32, activation='relu', input_shape=(4,)),
        Dense(32, activation='relu'),
        Dense(3)
    ])
    model.compile(optimizer='adam', loss='mse')
    model.fit(X_scaled, y_scaled, epochs=25, batch_size=8, verbose=1)

    model.save(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models', 'obstacle_avoidance.h5'))
    joblib.dump(scaler_X, os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models', 'scaler_X.pkl'))
    joblib.dump(scaler_y, os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models', 'scaler_y.pkl'))
    print("Model and scalers saved in models/ folder.")
