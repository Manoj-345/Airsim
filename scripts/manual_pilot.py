import airsim
from pynput import keyboard
import threading
import time
import os
import subprocess
import sys

# --- Launch AirSim automatically ---
def launch_airsim():
    airsim_exe = r"C:\design project\AirSimNH\WindowsNoEditor\AirSimNH.exe"  # <-- edit path if needed!
    if not os.path.exists(airsim_exe):
        print(f"[ERROR] AirSim executable not found: {airsim_exe}")
        return False
    print("[INFO] Launching AirSim Simulator...")
    subprocess.Popen(airsim_exe)
    time.sleep(10)
    return True

def speak_message(msg):
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.say(msg)
        engine.runAndWait()
    except Exception as e:
        print(f"[VOICE ERROR] {e}")
        print(msg)

class ObstacleAvoider:
    def __init__(self, client, threshold=5.0):
        self.client = client
        self.threshold = threshold
        self.log = []

    def run(self):
        print("Running ObstacleAvoider: distance sensor and collision enabled.")
        while True:
            state = self.client.getMultirotorState()
            pos = state.kinematics_estimated.position
            used = "none"
            dist = None
            try:
                # Try distance sensor, fallback to collision
                sensor = self.client.getDistanceSensorData()
                dist = getattr(sensor, "distance", None)
            except:
                dist = None
            try:
                collision = self.client.simGetCollisionInfo()
                collided = collision.has_collided
            except Exception as e:
                print(f"Collision info error: {e}")
                collided = False

            try:
                # Prefer distance avoidance if available
                if dist is not None and dist > 0 and dist < self.threshold:
                    print(f"\n[AI WARNING] Obstacle detected at {dist:.2f}m! Evasive action activating...")
                    speak_message(f"Obstacle very close. Only {dist:.2f} meters ahead!")
                    self.client.moveByVelocityAsync(-3, 0, 0, 1).join()
                    self.client.moveByVelocityAsync(0, 0, -2, 1).join()
                    self.client.hoverAsync().join()
                    speak_message("AI avoidance complete. Try this maneuver yourself next time.")
                    used = "distance"
                elif collided:
                    print(f"\n[AI COLLISION] Collision detected! Moving backward for safety.")
                    speak_message("Collision detected. AI is moving the drone backward.")
                    self.client.moveByVelocityAsync(-2, 0, 0, 2).join()
                    self.client.hoverAsync().join()
                    used = "collision"
                # Log every step regardless
                self.log.append({
                    "time": time.strftime("%H:%M:%S"),
                    "pos_x": pos.x_val, "pos_y": pos.y_val, "pos_z": pos.z_val,
                    "distance": dist, "collision": collided, "mode": used
                })
            except Exception as e:
                print(f"Obstacle log error: {e}")
            time.sleep(0.2)

def manual_pilot():
    launch_airsim()
    print("Waiting for AirSim to start...")
    # Connect
    client = airsim.MultirotorClient()
    client.confirmConnection()
    client.enableApiControl(True)
    client.armDisarm(True)
    client.takeoffAsync().join()

    print("Manual pilot: WASD=move, Q/E=up/down, H=hover, ESC=land & exit.")
    print("AI obstacle avoidance (distance sensor/collision) and learning tips are enabled. Warnings will be spoken.")
    speak_message("AI obstacle avoidance and learning tips enabled. You are now ready to fly.")

    # Start AI assist thread
    avoider = ObstacleAvoider(client)
    threading.Thread(target=avoider.run, daemon=True).start()

    speed = 2
    step = 2

    def on_press(key):
        try:
            k = key.char.lower()
        except Exception:
            if key == keyboard.Key.esc:
                client.landAsync().join()
                client.armDisarm(False)
                client.enableApiControl(False)
                done_msg = "Landed and exiting manual control."
                print(done_msg)
                speak_message(done_msg)
                return False
            return

        actions = {
            'w': lambda: client.moveByVelocityAsync(speed, 0, 0, step).join(),
            'a': lambda: client.moveByVelocityAsync(0, -speed, 0, step).join(),
            's': lambda: client.moveByVelocityAsync(-speed, 0, 0, step).join(),
            'd': lambda: client.moveByVelocityAsync(0, speed, 0, step).join(),
            'q': lambda: client.moveByVelocityAsync(0, 0, -speed, step).join(),
            'e': lambda: client.moveByVelocityAsync(0, 0, speed, step).join(),
            'h': lambda: client.hoverAsync().join()
        }
        if k in actions:
            try:
                actions[k]()
            except Exception as e:
                print(f"Command error: {e}")

    listener = keyboard.Listener(on_press=on_press)
    listener.start()
    listener.join()

if __name__ == "__main__":
    manual_pilot()
