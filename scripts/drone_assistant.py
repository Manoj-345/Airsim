import sys
import os
import subprocess
import threading
import time
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from scripts.obstacle_detect import ObstacleAvoider
from scripts.keyboard_control import manual_pilot
try:
    from scripts.voice_control import voice_pilot
    voice_control_available = True
except ImportError:
    voice_control_available = False
from scripts.train_model import train_model
from utils import helpers

def launch_airsim():
    airsim_exe = r"C:\design project\AirSimNH\WindowsNoEditor\AirSimNH.exe"
    if not os.path.exists(airsim_exe):
        print(f"Airsim executable not found at: {airsim_exe}")
        return
    print("Launching AirSim Simulator...")
    subprocess.Popen(airsim_exe)
    time.sleep(10)

def main():
    # Launch AirSim
    launch_airsim()

    # Start Obstacle Avoidance
    avoider = ObstacleAvoider()
    threading.Thread(target=avoider.run, daemon=True).start()

    # Keyboard control always enabled
    manual_thread = threading.Thread(target=manual_pilot)
    manual_thread.start()

    # Voice control only if available
    if voice_control_available:
        voice_thread = threading.Thread(target=voice_pilot)
        voice_thread.start()
        voice_thread.join()

    manual_thread.join()

    # Save log only if there are results
    if avoider.log:
        pd.DataFrame(avoider.log).to_csv(helpers.get_data_path('flight_log.csv'), index=False)
        train_model()
    else:
        print("No flight log data collected. Model not trained.")

if __name__ == '__main__':
    main()
