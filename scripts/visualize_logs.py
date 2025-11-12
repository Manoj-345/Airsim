# scripts/visualize_logs.py
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils import helpers

def main():
    try:
        saved = helpers.generate_visual_report()
        print("Saved plots:")
        for k,v in saved.items():
            print(f"{k}: {v}")
    except Exception as e:
        print("Visualization error:", e)

if __name__ == "__main__":
    main()
