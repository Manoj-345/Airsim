import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers
import airsim
import time

class ObstacleAvoider:
    def __init__(self, threshold=5.0):
        self.client = airsim.MultirotorClient()
        self.client.confirmConnection()
        self.threshold = threshold
        self.log = []

    def run(self):
        while True:
            state = self.client.getMultirotorState()
            pos = state.kinematics_estimated.position
            try:
                sensors = self.client.getDistanceSensorData(vehicle_name="Drone1")
                dist = sensors.distance
            except:
                dist = 100
            try:
                if dist < self.threshold:
                    print(f"⚠️ Obstacle detected at {dist:.2f} meters! Evasive action.")
                    self.client.moveByVelocityAsync(-2, 0, 0, 2).join()
                self.log.append({
                    "time": time.strftime("%H:%M:%S"),
                    "pos_x": pos.x_val, "pos_y": pos.y_val, "pos_z": pos.z_val,
                    "distance": dist
                })
            except Exception as e:
                print(f"Obstacle log error: {e}")
            time.sleep(0.2)
