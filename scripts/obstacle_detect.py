# scripts/obstacle_detect.py
import os
import sys
import time

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers
from utils.client_proxy import ClientProxy

# delay import of airsim to avoid creating client in main thread
def _make_client():
    import airsim
    return airsim.MultirotorClient()

try:
    import pyttsx3
    _voice_engine = pyttsx3.init()
except Exception:
    _voice_engine = None

class ObstacleAvoider:
    def __init__(self, client=None, threshold=5.0, vehicle_name="Drone1", flight_logger=None, stop_event=None):
        """
        client: either a ClientProxy instance or None. If None, we create a ClientProxy that makes the client inside the worker.
        """
        if client is None:
            self.proxy = ClientProxy(client_factory=_make_client)
        elif isinstance(client, ClientProxy):
            self.proxy = client
        else:
            # If user passed raw client, wrap by creating a ClientProxy that will create its own client.
            self.proxy = ClientProxy(client_factory=_make_client)

        self.threshold = threshold
        self.vehicle_name = vehicle_name
        self.logger = flight_logger if flight_logger is not None else helpers.FlightLogger()
        self.stop_event = stop_event
        self._start = time.time()
        self._near = 0
        self._collisions = 0
        self._last_warn = 0.0

    def _speak(self, text):
        print(text)
        try:
            if _voice_engine:
                _voice_engine.say(text); _voice_engine.runAndWait()
        except Exception:
            pass

    def run(self):
        print("ObstacleAvoider started (with guidance & logging).")
        while True:
            if self.stop_event is not None and self.stop_event.is_set():
                print("ObstacleAvoider stopping (stop_event set).")
                break

            ok, state = self.proxy.call("getMultirotorState", timeout=2.0)
            if not ok:
                # rate-limit output
                if time.time() - self._last_warn > 2.0:
                    print("Error reading state:", state)
                    self._last_warn = time.time()
                time.sleep(0.12)
                continue

            pos = state.kinematics_estimated.position

            ok, sensors = self.proxy.call("getDistanceSensorData", self.vehicle_name, timeout=1.0)
            if not ok:
                ok2, sensors = self.proxy.call("getDistanceSensorData", timeout=1.0)
                if ok2:
                    sensors = sensors
                else:
                    sensors = None

            dist = None
            if sensors is not None:
                try:
                    dist = float(getattr(sensors, "distance", 999.0))
                except Exception:
                    dist = 999.0
            else:
                dist = 999.0

            ok, collision = self.proxy.call("simGetCollisionInfo", timeout=1.0)
            collided = False
            if ok:
                try:
                    collided = bool(getattr(collision, "has_collided", False))
                except Exception:
                    collided = False

            mode_used = ""
            try:
                if dist is not None and dist < self.threshold:
                    self._near += 1
                    mode_used = "distance_avoid"
                    if time.time() - self._last_warn > 1.5:
                        self._speak(f"Warning: obstacle at {dist:.2f} m — moving back.")
                        self._last_warn = time.time()
                    # move back and up gently via proxy
                    self.proxy.call("moveByVelocityAsync", -1.5, 0, 0, 1.0, timeout=2.0)
                    time.sleep(0.06)
                    self.proxy.call("moveByVelocityAsync", 0, 0, -0.6, 1.0, timeout=2.0)
                    self.proxy.call("hoverAsync", timeout=1.0)

                if collided:
                    self._collisions += 1
                    mode_used = "collision_recovery"
                    self._speak("Collision detected — performing recovery.")
                    self.proxy.call("moveByVelocityAsync", -2.0, 0, 0, 2.0, timeout=3.0)
                    self.proxy.call("hoverAsync", timeout=1.0)

                # log
                row = {
                    "time": time.strftime("%H:%M:%S"),
                    "pos_x": pos.x_val, "pos_y": pos.y_val, "pos_z": pos.z_val,
                    "distance": float(dist) if dist is not None else "",
                    "collision": bool(collided),
                    "command": "",
                    "mode": mode_used
                }
                self.logger.append(row)
            except Exception as e:
                if time.time() - self._last_warn > 1.5:
                    print("Obstacle log error:", e)
                    self._last_warn = time.time()

            # optional periodic task generation
            elapsed = time.time() - self._start
            if elapsed > 8 and (self._near > 10 or self._collisions > 0):
                try:
                    df = self.logger.read_df()
                    metrics, fail_points = helpers.evaluate_performance(df)
                    tasks = helpers.assign_tasks(metrics, fail_points)
                    helpers.save_tasks(tasks)
                    self._speak("Training tasks generated based on your recent flight. Check data/assigned_tasks.json")
                    for t in tasks:
                        self._speak(f"Task: {t['title']}. {t['description']}")
                except Exception as exc:
                    print("Task gen error:", exc)
                # reset counters
                self._near = 0; self._collisions = 0; self._start = time.time()

            time.sleep(0.10)
