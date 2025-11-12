# utils/helpers.py
"""
Helpers for flight logging, evaluation, visualization and report generation.

- FlightLogger: writes CSV rows and returns a pandas DataFrame.
- evaluate_performance: compute simple session metrics + failure points.
- assign_tasks: produce training tasks based on metrics.
- save_tasks/load_tasks: JSON file of assigned tasks.
- make_session_id: build a session id using pilot id + timestamp + short suffix.
- generate_visual_report: create combined single-page figure and individual PNGs.
- generate_html_report: produce a professional HTML report embedding images and metadata.

Usage:
    from utils import helpers
    fl = helpers.FlightLogger(filename=f"flight_log_{session_id}.csv")
    fl.append({ ... })
    df = fl.read_df()
    metrics, fail_points = helpers.evaluate_performance(df)
    saved = helpers.generate_visual_report(csv_filename=os.path.basename(fl.path), session_id=session_id)
    html = helpers.generate_html_report(metrics, tasks, saved, session_id=session_id)
"""

from __future__ import annotations
import os
import math
import csv
import json
from datetime import datetime
import uuid
from typing import Optional, Dict, List, Any, Tuple

import pandas as pd
import numpy as np

# plotting (use Agg backend)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------- filesystem helpers ----------
def project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def data_dir() -> str:
    d = os.path.join(project_root(), "data")
    os.makedirs(d, exist_ok=True)
    return d

def models_dir() -> str:
    d = os.path.join(project_root(), "models")
    os.makedirs(d, exist_ok=True)
    return d

def reports_dir() -> str:
    d = os.path.join(data_dir(), "reports")
    os.makedirs(d, exist_ok=True)
    return d

def plots_dir(subfolder: str = "plots") -> str:
    p = os.path.join(data_dir(), subfolder)
    os.makedirs(p, exist_ok=True)
    return p

def get_data_path(filename: str) -> str:
    return os.path.join(data_dir(), filename)

def get_models_path(filename: str) -> str:
    return os.path.join(models_dir(), filename)

# ---------- Flight logging ----------
class FlightLogger:
    """
    CSV logger for flights. Writes rows with fields:
    timestamp,time,pos_x,pos_y,pos_z,distance,collision,command,mode
    """
    def __init__(self, filename: str = "flight_log.csv"):
        self.path = get_data_path(filename)
        self.fields = ["timestamp", "time", "pos_x", "pos_y", "pos_z",
                       "distance", "collision", "command", "mode"]
        if not os.path.exists(self.path):
            # create CSV with header
            with open(self.path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=self.fields)
                writer.writeheader()

    def append(self, row: dict):
        r = {k: row.get(k, "") for k in self.fields}
        if not r.get("timestamp"):
            r["timestamp"] = datetime.utcnow().isoformat()
        # Ensure booleans become 'True'/'False' for CSV readability
        if isinstance(r.get("collision"), bool):
            r["collision"] = str(r["collision"])
        with open(self.path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.fields)
            writer.writerow(r)

    def read_df(self) -> pd.DataFrame:
        try:
            df = pd.read_csv(self.path)
        except Exception:
            # return empty frame with expected columns
            return pd.DataFrame(columns=self.fields)
        return df

# ---------- Evaluation & task assignment ----------
def evaluate_performance(df: pd.DataFrame) -> Tuple[Dict[str, Any], List[str]]:
    """
    Compute simple metrics and failure points from a flight log DataFrame.
    Returns (metrics dict, list of human-readable fail points).
    """
    metrics: Dict[str, Any] = {}
    if df.empty:
        metrics["error"] = "no data"
        return metrics, ["No data collected in this session."]

    # normalize distance column (coerce to numeric). absent -> NaN
    if "distance" not in df.columns:
        df["distance"] = np.nan
    else:
        df["distance"] = pd.to_numeric(df["distance"], errors="coerce")

    # collision column: try to interpret strings / bools / numbers
    if "collision" in df.columns:
        try:
            df["collision_bool"] = df["collision"].apply(lambda v: bool(v) if isinstance(v, bool) else str(v).lower() in ["true", "1", "yes"])
        except Exception:
            df["collision_bool"] = False
    else:
        df["collision_bool"] = False

    collisions = int(df["collision_bool"].sum())

    # near misses: consider distance < 3.0m
    near_misses = int((df["distance"] < 3.0).sum())

    # average distance (ignore NaN)
    avg_distance = None
    if df["distance"].dropna().size > 0:
        avg_distance = float(round(float(df["distance"].dropna().mean()), 3))

    # positions -> numeric and forward-fill for gaps (use .ffill() to avoid future warning)
    for c in ["pos_x", "pos_y", "pos_z"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").ffill().fillna(0.0)
        else:
            df[c] = 0.0

    # compute simple variance of movements (jerkiness)
    diffs = df[["pos_x", "pos_y", "pos_z"]].diff().dropna()
    pos_variance = float(diffs.stack().var()) if not diffs.empty else 0.0

    # commands count
    commands_count = int(df["command"].replace("", pd.NA).dropna().shape[0]) if "command" in df.columns else 0

    metrics.update({
        "collisions": collisions,
        "near_misses": near_misses,
        "avg_distance": avg_distance if avg_distance is not None else None,
        "pos_variance": float(round(pos_variance, 6)),
        "commands_count": commands_count,
        "rows": int(df.shape[0]),
        "distance_missing": int(df["distance"].isna().sum())
    })

    fail_points: List[str] = []
    if metrics["collisions"] > 0:
        fail_points.append(f"{metrics['collisions']} collision(s) detected during the session.")
    if metrics["near_misses"] > 5:
        fail_points.append(f"Many near-misses ({metrics['near_misses']}) — pilot got too close to obstacles repeatedly.")
    elif metrics["near_misses"] > 0:
        fail_points.append(f"{metrics['near_misses']} near-miss(es) — pilot needs better obstacle awareness.")
    if metrics["avg_distance"] is not None and metrics["avg_distance"] < 5.0:
        fail_points.append(f"Average obstacle distance small ({metrics['avg_distance']}m) — keep safer distance.")
    if metrics["pos_variance"] > 1.0:
        fail_points.append("High control variance — movements were jerky; practice smooth inputs.")
    if metrics["commands_count"] < 5 and metrics["rows"] > 50:
        fail_points.append("Few active commands logged — pilot may not be actively controlling or logging commands.")
    if metrics["distance_missing"] > 0:
        fail_points.append(f"Distance sensor readings missing for {metrics['distance_missing']} samples. Verify sensor setup.")
    if not fail_points:
        fail_points.append("Performance looks stable — no major failures detected.")

    return metrics, fail_points

def assign_tasks(metrics: Dict[str, Any], fail_points: List[str]) -> List[Dict[str, Any]]:
    """
    Map metrics -> list of suggested training tasks.
    """
    tasks: List[Dict[str, Any]] = []
    t_id = 1

    if metrics.get("collisions", 0) > 0:
        tasks.append({
            "id": t_id,
            "title": "Emergency Maneuver Drills",
            "description": "Practice immediate backward + ascend maneuver on obstacle detection. Start slow. Repeat 10x.",
            "difficulty": "hard"
        })
        t_id += 1

    if metrics.get("near_misses", 0) > 0:
        tasks.append({
            "id": t_id,
            "title": "Controlled Obstacle Approach",
            "description": "Approach a stationary obstacle and stop at 3m distance. Repeat at speeds 1 m/s and 2 m/s.",
            "difficulty": "medium"
        })
        t_id += 1

    avg_d = metrics.get("avg_distance", None)
    if avg_d is not None and avg_d < 5.0:
        tasks.append({
            "id": t_id,
            "title": "Keep Safe Distance Exercise",
            "description": "During a 2-minute flight, maintain at least 6 m buffer from obstacles. Use gentle corrections.",
            "difficulty": "easy"
        })
        t_id += 1

    if metrics.get("pos_variance", 0) > 1.0:
        tasks.append({
            "id": t_id,
            "title": "Smooth Control & Throttle Management",
            "description": "Practice smooth velocity changes: straight-line holds for 10s with controlled acceleration.",
            "difficulty": "easy"
        })
        t_id += 1

    if metrics.get("distance_missing", 0) > 0:
        tasks.append({
            "id": t_id,
            "title": "Sensor Verification & Logging",
            "description": "Check distance sensor connectivity and enable logging. Re-run short flights to confirm readings.",
            "difficulty": "easy"
        })
        t_id += 1

    if not tasks:
        tasks.append({
            "id": t_id,
            "title": "Precision Hover & Navigation",
            "description": "Practice hover for 60s within ±0.5m, then slow directional moves.",
            "difficulty": "easy"
        })

    return tasks

def save_tasks(tasks: List[dict], filename: str = "assigned_tasks.json") -> str:
    path = get_data_path(filename)
    payload = {"generated_at": datetime.utcnow().isoformat(), "tasks": tasks}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path

def load_tasks(filename: str = "assigned_tasks.json") -> dict:
    path = get_data_path(filename)
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

# ---------- session id utility ----------
def make_session_id(pilot_id: Optional[str] = None) -> str:
    """
    Build a session id: <pilot>_YYYYMMDDTHHMMSSZ_<6hex>
    """
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    short = uuid.uuid4().hex[:6]
    pid = str(pilot_id).strip() if pilot_id and str(pilot_id).strip() else "pilot"
    return f"{pid}_{ts}_{short}"

# ---------- Visualization & report generation ----------
def _build_filename(session_id: Optional[str], base: str, ext: str = "png", subfolder: str = "plots") -> str:
    if session_id:
        fname = f"{session_id}_{base}.{ext}"
    else:
        ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        fname = f"{base}_{ts}.{ext}"
    return os.path.join(plots_dir(), fname)

def generate_visual_report(csv_filename: str = "flight_log.csv",
                           out_dir: str = "plots",
                           session_id: Optional[str] = None,
                           combined_name: Optional[str] = None) -> Dict[str, str]:
    """
    Read the flight CSV and produce:
      - combined single-page PNG with 4 subplots (path, altitude, distance vs time, histogram)
      - individual PNGs (path_xy, altitude_time, distance_time, distance_hist)
    Returns dict of saved file paths (keys: combined, path_xy, altitude_time, distance_time, distance_hist)
    """
    data_path = get_data_path(csv_filename)
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"{data_path} not found. Run a session to generate flight_log.")

    df = pd.read_csv(data_path)

    # ensure numeric columns exist
    for col in ["pos_x", "pos_y", "pos_z", "distance"]:
        if col not in df.columns:
            df[col] = np.nan
        else:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # forward-fill position data to reduce NaN spikes
    for p in ["pos_x", "pos_y", "pos_z"]:
        df[p] = df[p].ffill().fillna(0.0)

    # replace sentinel 999 or large values with NaN for distance (common in prior code)
    df["distance"] = df["distance"].replace(999.0, np.nan)

    saved: Dict[str, str] = {}
    plots_folder = os.path.join(data_dir(), out_dir)
    os.makedirs(plots_folder, exist_ok=True)

    # file-naming helper
    def fname(base):
        if session_id:
            return os.path.join(plots_folder, f"{session_id}_{base}.png")
        else:
            ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
            return os.path.join(plots_folder, f"{base}_{ts}.png")

    # 1) Path X vs Y
    try:
        p1 = fname("path_xy")
        plt.figure(figsize=(6,6))
        plt.plot(df["pos_x"], df["pos_y"], marker='.', linewidth=0.8, markersize=3)
        plt.xlabel("pos_x")
        plt.ylabel("pos_y")
        plt.title("Drone Path (X vs Y)")
        plt.grid(True, linestyle="--", alpha=0.4)
        plt.gca().set_aspect("equal", adjustable="box")
        plt.tight_layout()
        plt.savefig(p1, dpi=150, bbox_inches="tight")
        plt.close()
        saved["path_xy"] = p1
    except Exception as e:
        saved["path_xy_error"] = str(e)

    # 2) Altitude vs time (index)
    try:
        p2 = fname("altitude_time")
        plt.figure(figsize=(10,3.5))
        plt.plot(df.index, df["pos_z"], linewidth=1)
        plt.xlabel("Sample Index")
        plt.ylabel("pos_z (altitude)")
        plt.title("Altitude vs Time (sample index)")
        plt.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        plt.savefig(p2, dpi=150, bbox_inches="tight")
        plt.close()
        saved["altitude_time"] = p2
    except Exception as e:
        saved["altitude_time_error"] = str(e)

    # 3) Distance vs time (index)
    try:
        p3 = fname("distance_time")
        plt.figure(figsize=(10,3.5))
        plt.plot(df.index, df["distance"], linewidth=1)
        plt.xlabel("Sample Index")
        plt.ylabel("Distance to Obstacle (m)")
        plt.title("Distance to Obstacle vs Time")
        plt.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        plt.savefig(p3, dpi=150, bbox_inches="tight")
        plt.close()
        saved["distance_time"] = p3
    except Exception as e:
        saved["distance_time_error"] = str(e)

    # 4) Distance histogram
    try:
        p4 = fname("distance_hist")
        plt.figure(figsize=(6,3.5))
        d = df["distance"].dropna()
        if d.empty:
            plt.text(0.5, 0.5, "No distance data", ha="center", va="center", fontsize=12)
            plt.gca().set_xticks([])
            plt.gca().set_yticks([])
        else:
            plt.hist(d, bins=20)
            plt.xlabel("Distance (m)")
            plt.ylabel("Count")
        plt.title("Histogram of Distance Readings")
        plt.grid(False)
        plt.tight_layout()
        plt.savefig(p4, dpi=150, bbox_inches="tight")
        plt.close()
        saved["distance_hist"] = p4
    except Exception as e:
        saved["distance_hist_error"] = str(e)

    # 5) Combined single page figure (2x2)
    try:
        p_comb = fname("combined_report")
        fig, axes = plt.subplots(2, 2, figsize=(12, 9))
        # top-left: path
        axes[0,0].plot(df["pos_x"], df["pos_y"], marker='.', linewidth=0.8, markersize=3)
        axes[0,0].set_title("Drone Path (X vs Y)")
        axes[0,0].set_xlabel("pos_x"); axes[0,0].set_ylabel("pos_y")
        axes[0,0].grid(True, linestyle="--", alpha=0.4)
        axes[0,0].set_aspect("equal", adjustable="box")

        # top-right: altitude
        axes[0,1].plot(df.index, df["pos_z"], linewidth=1)
        axes[0,1].set_title("Altitude vs Time")
        axes[0,1].set_xlabel("Sample Index"); axes[0,1].set_ylabel("pos_z")
        axes[0,1].grid(True, linestyle="--", alpha=0.4)

        # bottom-left: distance vs time
        axes[1,0].plot(df.index, df["distance"], linewidth=1)
        axes[1,0].set_title("Distance to Obstacle vs Time")
        axes[1,0].set_xlabel("Sample Index"); axes[1,0].set_ylabel("Distance (m)")
        axes[1,0].grid(True, linestyle="--", alpha=0.4)
        # if no distance data, annotate
        if df["distance"].dropna().empty:
            axes[1,0].text(0.5, 0.5, "No distance data", transform=axes[1,0].transAxes, ha="center", va="center", fontsize=12, color="gray")

        # bottom-right: histogram / message
        d = df["distance"].dropna()
        if d.empty:
            axes[1,1].text(0.5, 0.5, "No distance data", ha="center", va="center", fontsize=14)
            axes[1,1].set_xticks([]); axes[1,1].set_yticks([])
            axes[1,1].set_title("Histogram of Distance Readings")
        else:
            axes[1,1].hist(d, bins=20)
            axes[1,1].set_title("Histogram of Distance Readings")
            axes[1,1].set_xlabel("Distance (m)"); axes[1,1].set_ylabel("Count")
        plt.tight_layout()
        fig.savefig(p_comb, dpi=160, bbox_inches="tight")
        plt.close(fig)
        saved["combined"] = p_comb
    except Exception as e:
        saved["combined_error"] = str(e)

    return saved

def generate_html_report(metrics: dict,
                         tasks: List[dict],
                         saved_plots: dict,
                         session_id: Optional[str] = None,
                         out_filename: Optional[str] = None) -> str:
    """
    Create a professional HTML report that embeds the combined image and
    smaller thumbnails. Returns the path to the generated HTML file.
    """
    rdir = reports_dir()
    if not out_filename:
        if session_id:
            out_filename = os.path.join(rdir, f"report_{session_id}.html")
        else:
            out_filename = os.path.join(rdir, f"report_{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}.html")

    # copy images into reports dir so they are co-located with the HTML
    import shutil
    local_images: Dict[str, str] = {}
    for key, p in saved_plots.items():
        if not isinstance(p, str):
            continue
        if os.path.exists(p):
            dest = os.path.join(rdir, os.path.basename(p))
            try:
                shutil.copyfile(p, dest)
                local_images[key] = os.path.basename(dest)
            except Exception:
                local_images[key] = p  # fallback to original path
        else:
            local_images[key] = None

    # Build HTML
    html = []
    html.append("<!doctype html>")
    html.append("<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    html.append("<title>Flight Session Report</title>")
    html.append("<style>")
    html.append("""
    body{font-family:Inter,Arial,Helvetica,sans-serif;margin:28px;color:#111;background:#fbfbfb}
    .container{max-width:1100px;margin:0 auto;background:#fff;padding:20px;border-radius:8px;box-shadow:0 6px 22px rgba(20,20,20,0.06)}
    h1{margin:0 0 6px 0;font-size:26px}
    .meta{color:#555;font-size:14px;margin-bottom:12px}
    .row{display:flex;gap:16px;flex-wrap:wrap}
    .col{flex:1 1 300px}
    .metrics{background:#f7f9fb;border-left:4px solid #2b7cff;padding:12px;border-radius:6px}
    table.metrics-table{width:100%;border-collapse:collapse}
    table.metrics-table td{padding:6px 8px;border-bottom:1px solid #efefef}
    .tasks{background:#fff8f0;border-left:4px solid #f2a900;padding:12px;border-radius:6px}
    .plots{margin-top:14px;display:grid;grid-template-columns:1fr;gap:12px}
    .thumbs{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-top:8px}
    .thumb{border:1px solid #e6e6e6;padding:8px;border-radius:6px;background:#fff}
    .thumb img{width:100%;height:auto;border-radius:4px;display:block}
    .cta{display:inline-block;padding:8px 12px;background:#0b63d6;color:#fff;border-radius:6px;text-decoration:none;margin-top:8px}
    .small{font-size:13px;color:#666}
    @media(max-width:900px){ .row{flex-direction:column} .thumbs{grid-template-columns:1fr} }
    """)
    html.append("</style></head><body>")
    html.append("<div class='container'>")
    html.append("<h1>Flight Session Report</h1>")
    if session_id:
        html.append(f"<div class='meta'><strong>Session:</strong> {session_id} &nbsp; <strong>Generated:</strong> {datetime.utcnow().isoformat()} UTC</div>")
    else:
        html.append(f"<div class='meta'><strong>Generated:</strong> {datetime.utcnow().isoformat()} UTC</div>")

    # Metrics
    html.append("<div class='row'>")
    html.append("<div class='col metrics'>")
    html.append("<h3 style='margin-top:0'>Session Metrics</h3>")
    html.append("<table class='metrics-table'>")
    for k, v in metrics.items():
        html.append(f"<tr><td style='width:55%'><strong>{k}</strong></td><td style='text-align:right'>{v}</td></tr>")
    html.append("</table>")
    html.append("</div>")

    # Tasks
    html.append("<div class='col tasks'>")
    html.append("<h3 style='margin-top:0'>Assigned Tasks</h3>")
    if tasks:
        for t in tasks:
            html.append(f"<div style='margin-bottom:10px'><strong>{t.get('title')}</strong><div class='small'>{t.get('description')}</div><div class='small'><em>Difficulty:</em> {t.get('difficulty')}</div></div>")
    else:
        html.append("<div class='small'>No tasks assigned.</div>")
    html.append("</div></div>")  # close row

    # Plots - combined big one, then thumbnails
    html.append("<h3 style='margin-top:18px'>Visualizations</h3>")
    if local_images.get("combined"):
        html.append(f"<div style='text-align:center'><a href='{local_images.get('combined')}' target='_blank'><img src='{local_images.get('combined')}' alt='Combined' style='max-width:100%;border:1px solid #e8e8e8;border-radius:6px'></a></div>")
    else:
        html.append("<div class='small'>Combined visualization not available.</div>")

    # thumbnails
    html.append("<div class='thumbs'>")
    thumb_keys = [("path_xy","Path (X vs Y)"), ("altitude_time","Altitude vs Time"),
                  ("distance_time","Distance vs Time"), ("distance_hist","Distance Histogram")]
    for key, title in thumb_keys:
        img = local_images.get(key)
        html.append("<div class='thumb'>")
        html.append(f"<div style='font-weight:600;margin-bottom:6px'>{title}</div>")
        if img:
            html.append(f"<a href='{img}' target='_blank'><img src='{img}' alt='{title}'></a>")
            html.append(f"<div style='margin-top:8px'><a class='cta' href='{img}' target='_blank'>Open full image</a></div>")
        else:
            html.append(f"<div class='small'>Plot not available.</div>")
        html.append("</div>")
    html.append("</div>")  # end thumbs

    # Data links and footer
    html.append("<div style='margin-top:14px'>")
    html.append("<div class='small'>")
    html.append(f"<strong>Files generated:</strong><br>")
    for k,v in local_images.items():
        if v:
            html.append(f"- {k}: <a href='{v}' target='_blank'>{v}</a><br>")
        else:
            html.append(f"- {k}: not available<br>")
    # link to CSV if exists
    csv_name = None
    # try to find last flight_log in data dir that matches session id
    for f in os.listdir(data_dir()):
        if f.startswith("flight_log") and (session_id is None or session_id in f):
            csv_name = f
            break
    if csv_name:
        html.append(f"<br>- <a href='../data/{csv_name}' download>Download raw CSV ({csv_name})</a>")
    html.append("</div></div>")

    html.append("<div style='margin-top:18px;font-size:12px;color:#888'>Generated by AI pilot training tool • export this page to PDF for project reports.</div>")
    html.append("</div></body></html>")

    with open(out_filename, "w", encoding="utf-8") as fh:
        fh.write("\n".join(html))

    return out_filename
