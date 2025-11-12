# scripts/manual_pilot.py
import os
import sys
import time
import subprocess
import threading

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers
from utils.client_proxy import ClientProxy
from scripts.obstacle_detect import ObstacleAvoider
from scripts.train_model import train_model  # keep your train_model signature (we assume train_model() exists)
import airsim
from pynput import keyboard

# Path to AirSim executable (edit if needed)
AIRSIM_EXE = r"C:\design project\AirSimNH\WindowsNoEditor\AirSimNH.exe"

def launch_airsim():
    if not os.path.exists(AIRSIM_EXE):
        print(f"[WARN] AirSim executable not found at: {AIRSIM_EXE}")
        print("[INFO] Please start AirSim manually, then press Enter to continue.")
        input()
        return True
    print("[INFO] Launching AirSim Simulator...")
    subprocess.Popen(AIRSIM_EXE)
    time.sleep(8)
    return True

def speak_message(msg):
    try:
        import pyttsx3
        engine = pyttsx3.init(); engine.say(msg); engine.runAndWait()
    except Exception:
        print(msg)

# Client factory used by ClientProxy - must NOT create client in main thread
def _client_factory():
    import airsim
    return airsim.MultirotorClient()

def manual_pilot():
    pilot_id = input("Enter pilot ID (press Enter to auto-generate): ").strip()
    session_id = helpers.make_session_id(pilot_id if pilot_id else None)
    print(f"[SESSION] Using session id: {session_id}")

    launch_airsim()

    # Create a ClientProxy that will create the raw client inside its worker thread
    proxy = ClientProxy(client_factory=_client_factory)

    # confirm connection (via proxy)
    for i in range(12):
        ok, res = proxy.call("confirmConnection", timeout=4.0)
        if ok:
            print("[INFO] Connected to AirSim server.")
            break
        else:
            print(f"[WARN] Waiting for AirSim connection ({i+1}/12): {res}")
            time.sleep(1.0)
    else:
        print("[ERROR] Could not connect to AirSim. Exiting.")
        proxy.stop(); return

    # flight logger & stop event
    flight_logger = helpers.FlightLogger(filename=f"flight_log_{session_id}.csv")
    stop_event = threading.Event()

    # start obstacle avoider with the same proxy
    avoider = ObstacleAvoider(client=proxy, threshold=5.0, vehicle_name="Drone1", flight_logger=flight_logger, stop_event=stop_event)
    avoider_thread = threading.Thread(target=avoider.run, daemon=True)
    avoider_thread.start()

    # Prepare drone: enable API control, arm, takeoff (via proxy)
    proxy.call("enableApiControl", True)
    proxy.call("armDisarm", True)
    ok, fut = proxy.call("takeoffAsync", timeout=6.0)
    # fut may be a future - no direct action required (airism worker will manage). small sleep to let takeoff finish
    time.sleep(2.0)

    print("Manual pilot: WASD = move, Q/E = up/down, H = hover, ESC = land & exit.")
    speak_message("Manual pilot mode engaged. Use WASD to fly. Press ESC to land and finish session.")

    speed = 2
    step = 1.0

    def log_position(command_str=""):
        ok, state = proxy.call("getMultirotorState", timeout=2.0)
        if ok:
            pos = state.kinematics_estimated.position
            flight_logger.append({
                "time": time.strftime("%H:%M:%S"),
                "pos_x": pos.x_val, "pos_y": pos.y_val, "pos_z": pos.z_val,
                "distance": "", "collision": False, "command": command_str, "mode": ""
            })

    def on_press(key):
        try:
            k = key.char.lower()
        except Exception:
            if key == keyboard.Key.esc:
                print("[INPUT] ESC pressed: landing and finishing session...")
                stop_event.set()
                proxy.call("landAsync", timeout=5.0)
                proxy.call("armDisarm", False)
                proxy.call("enableApiControl", False)
                speak_message("Landed. Evaluating session and assigning tasks.")
                # evaluate
                df = flight_logger.read_df()
                metrics, fail_points = helpers.evaluate_performance(df)
                tasks = helpers.assign_tasks(metrics, fail_points)
                helpers.save_tasks(tasks, filename=f"assigned_tasks_{session_id}.json")
                print("\n=== Session Metrics ===")
                for kk, vv in metrics.items():
                    print(f"{kk}: {vv}")
                print("\n=== Assigned Tasks ===")
                for t in tasks:
                    print(f"- {t['title']}: {t['description']}")
                # generate visual report and HTML
                try:
                    saved_plots = helpers.generate_visual_report(csv_filename=os.path.basename(flight_logger.path),
                                                                 out_dir='plots', session_id=session_id)
                    report_path = helpers.generate_html_report(metrics, tasks, saved_plots, session_id=session_id)
                    print("HTML report saved:", report_path)
                except Exception as e:
                    print("Failed to generate visual report:", e)
                # optionally train
                try:
                    ans = input("Run model training now? (y/N): ").strip().lower()
                except Exception:
                    ans = "n"
                if ans == "y":
                    try:
                        out = train_model(csv_filename=os.path.basename(flight_logger.path), session_id=session_id)
                        print("Training complete. Files:", out)
                    except Exception as e:
                        print("Training failed:", e)
                return False
            return

        actions = {
            'w': lambda: proxy.call("moveByVelocityAsync", speed, 0, 0, step),
            'a': lambda: proxy.call("moveByVelocityAsync", 0, -speed, 0, step),
            's': lambda: proxy.call("moveByVelocityAsync", -speed, 0, 0, step),
            'd': lambda: proxy.call("moveByVelocityAsync", 0, speed, 0, step),
            'q': lambda: proxy.call("moveByVelocityAsync", 0, 0, -speed, step),
            'e': lambda: proxy.call("moveByVelocityAsync", 0, 0, speed, step),
            'h': lambda: proxy.call("hoverAsync")
        }
        if k in actions:
            try:
                ok, fut = actions[k]()
                # we don't need to join futures — worker thread executes them
                log_position(command_str=k)
            except Exception as ex:
                print("[COMMAND ERROR]", ex)

    listener = keyboard.Listener(on_press=on_press)
    listener.start()
    listener.join()

    # stop worker
    proxy.stop()
    print("Manual pilot finished.")

if __name__ == "__main__":
    manual_pilot()
