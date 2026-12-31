#!/usr/bin/env python3
"""Live agentic multi-robot verification driver (Gazebo Classic 11 / RViz2 / dashboard 8789).

Uses only the live HTTP API and authoritative ROS 2 telemetry from the running
stack. Saves per-scenario JSON evidence, measured trajectories, final poses,
safety metrics, and composited Gazebo/RViz2/dashboard screenshots under
evidence/live_gazebo_20261230/. Never fabricates telemetry or overwrites older
evidence directories.

Usage:
  python3 tools/verify_agentic_live.py S01 S02 ...
  python3 tools/verify_agentic_live.py all
"""
import ctypes as C
import ctypes.util
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8789"
OUT = ROOT / "evidence" / "live_gazebo_20261230"
OUT.mkdir(parents=True, exist_ok=True)
RESULTS = OUT / "results.json"

WALLS = {(4, 0), (4, 1), (4, 2), (4, 4), (4, 5), (4, 6),
         (7, 1), (7, 2), (7, 3), (7, 5), (7, 6)}
WALL_CELLS = set(WALLS)
BASES = {"R1": (1, 1), "R2": (1, 6)}
ZONES = {"north": (10, 1), "south": (10, 6), "center": (6, 4)}
TAMIL_EXCHANGE = "ஆர் 1, ஆர் 2-வோட டெஸ்டினேஷனுக்கு போகணும். ஆர் 2, ஆர் 1-ஓட டெஸ்டினேஷனுக்கு போகணும்."
G1_CMD = "Send whichever robot is closer to the centre, and keep the other one stationary."
G2_CMD = "Exchange their destinations, but let R1 finish first."
G3_CMD = "If the first robot cannot reach its goal, assign the remaining task to the other robot."
G4_CMD = "Send both robots back to where they originally started."


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class ApiError(RuntimeError):
    pass


class Client:
    def __init__(self, base=BASE):
        self.base = base
        self.token = None

    def _fetch_token(self):
        with urllib.request.urlopen(self.base + "/", timeout=3) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m = re.search(r'token="([^"]+)"', html)
        if not m:
            raise ApiError("CSRF token not found in dashboard HTML")
        self.token = m.group(1)

    def state(self):
        try:
            with urllib.request.urlopen(self.base + "/api/state", timeout=4) as resp:
                return json.load(resp)
        except Exception as exc:
            raise ApiError(f"state failed: {exc}") from exc

    def post(self, path, payload=None):
        if self.token is None:
            self._fetch_token()
        body = json.dumps(payload or {}).encode("utf-8")
        for attempt in range(2):
            req = urllib.request.Request(
                self.base + path,
                data=body,
                headers={"Content-Type": "application/json", "X-Connect-Token": self.token},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as exc:
                text = exc.read().decode("utf-8", errors="ignore")
                if exc.code == 403 and attempt == 0:
                    self._fetch_token()
                    continue
                raise ApiError(f"POST {path} -> HTTP {exc.code}: {text}") from None
        raise ApiError(f"POST {path} failed")

    def plan(self, text, lang="en-IN", source="offline_presets"):
        return self.post("/api/plan", {"text": text, "lang": lang, "source": source})


def wait_for(fn, timeout=15, interval=0.2):
    deadline = time.monotonic() + timeout
    last_exc = None
    while time.monotonic() < deadline:
        try:
            val = fn()
            if val:
                return val
        except Exception as exc:
            last_exc = exc
        time.sleep(interval)
    if last_exc:
        raise last_exc
    return None


def reset_ready(client, timeout=15):
    client.post("/api/reset", {})
    def ready():
        st = client.state()
        rs = st.get("ros", {})
        robots = rs.get("robots", {})
        return (rs.get("connected") and rs.get("status") == "Ready"
                and all(robots.get(k, {}).get("odom_received") for k in ("R1", "R2")))
    wait_for(ready, timeout=timeout, interval=0.25)
    time.sleep(0.5)
    return client.state()


def monitor_start():
    return time.monotonic()


class Monitor:
    def __init__(self, client):
        self.client = client
        self.samples = []
        self.min_inter = 999.0
        self.min_lidar = 999.0
        self.wall_intrusions = 0
        self.max_linear_vel = 0.0
        self.saw_running = False
        self.t0 = time.monotonic()
        self.last_state = None
        self.capture_hook = None

    def poll(self):
        st = self.client.state()
        self.last_state = st
        rs = st.get("ros", {})
        robots = rs.get("robots", {})
        r1 = robots.get("R1", {})
        r2 = robots.get("R2", {})
        t = round(time.monotonic() - self.t0, 2)
        fs = rs.get("status")
        if r1 and r2:
            d = math.hypot(r1["x"] - r2["x"], r1["y"] - r2["y"])
            self.min_inter = min(self.min_inter, d)
            for r in (r1, r2):
                lm = r.get("lidar_min")
                if lm is not None:
                    self.min_lidar = min(self.min_lidar, float(lm))
                lv = r.get("linear_vel")
                if lv is not None:
                    self.max_linear_vel = max(self.max_linear_vel, abs(float(lv)))
                cell = (max(0, min(11, int(round(r["x"])))), max(0, min(7, int(round(r["y"])))))
                if cell in WALL_CELLS:
                    self.wall_intrusions += 1
            if fs in ("Running", "Paused") or r1.get("phase") in ("outbound", "returning") or r2.get("phase") in ("outbound", "returning"):
                self.saw_running = True
            self.samples.append({
                "t": t,
                "status": fs,
                "R1": [round(r1["x"], 3), round(r1["y"], 3), r1.get("phase"), r1.get("status")],
                "R2": [round(r2["x"], 3), round(r2["y"], 3), r2.get("phase"), r2.get("status")],
                "min_dist": round(d, 3),
            })
        return st

    def wait(self, pred, timeout=150, mid_captures=None, interval=0.25):
        deadline = time.monotonic() + timeout
        start = time.monotonic()
        pending = list(mid_captures or [])
        while time.monotonic() < deadline:
            st = self.poll()
            elapsed = time.monotonic() - start
            for cap in list(pending):
                delay, kind, name = cap
                if elapsed >= delay:
                    pending.remove(cap)
                    capture_single(kind, name)
            if pred(st):
                return True, st
            time.sleep(interval)
        return False, self.last_state

    def wait_terminal(self, timeout=150, mid_captures=None):
        def pred(st):
            fs = st.get("ros", {}).get("status")
            return self.saw_running and fs in ("Completed", "Blocked", "Held")
        return self.wait(pred, timeout=timeout, mid_captures=mid_captures)

    def metrics(self):
        return {
            "min_inter_robot_m": round(self.min_inter, 3) if self.min_inter < 999 else None,
            "min_lidar_min_m": round(self.min_lidar, 3) if self.min_lidar < 999 else None,
            "wall_cell_intrusions": self.wall_intrusions,
            "max_observer_linear_vel_mps": round(self.max_linear_vel, 3),
        }


# ---------------- X11 / screenshot helpers ----------------

class XImage(C.Structure):
    _fields_ = [('width', C.c_int), ('height', C.c_int), ('xoffset', C.c_int),
                ('format', C.c_int), ('data', C.c_void_p), ('byte_order', C.c_int),
                ('bitmap_unit', C.c_int), ('bitmap_bit_order', C.c_int),
                ('bitmap_pad', C.c_int), ('depth', C.c_int), ('bytes_per_line', C.c_int),
                ('bits_per_pixel', C.c_int), ('red_mask', C.c_ulong),
                ('green_mask', C.c_ulong), ('blue_mask', C.c_ulong)]


def capture_x11_window(win, out_path):
    x = C.CDLL(ctypes.util.find_library('X11'))
    comp = C.CDLL(ctypes.util.find_library('Xcomposite'))
    x.XOpenDisplay.restype = C.c_void_p
    x.XOpenDisplay.argtypes = [C.c_char_p]
    dpy = x.XOpenDisplay(None)
    if not dpy:
        raise RuntimeError('No X11 display')
    tree_root, parent = C.c_ulong(), C.c_ulong()
    children, count = C.POINTER(C.c_ulong)(), C.c_uint()
    x.XQueryTree.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_ulong),
                             C.POINTER(C.POINTER(C.c_ulong)), C.POINTER(C.c_uint)]
    if not x.XQueryTree(dpy, win, C.byref(tree_root), C.byref(parent), C.byref(children), C.byref(count)):
        raise RuntimeError('XQueryTree failed')
    cap = parent.value if parent.value != tree_root.value else win
    comp.XCompositeNameWindowPixmap.argtypes = [C.c_void_p, C.c_ulong]
    comp.XCompositeNameWindowPixmap.restype = C.c_ulong
    pix = comp.XCompositeNameWindowPixmap(dpy, cap)
    root, xp, yp = C.c_ulong(), C.c_int(), C.c_int()
    w, h, b, depth = (C.c_uint() for _ in range(4))
    x.XGetGeometry.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_int),
                               C.POINTER(C.c_int), *([C.POINTER(C.c_uint)] * 4)]
    x.XGetGeometry(dpy, pix, C.byref(root), C.byref(xp), C.byref(yp), C.byref(w), C.byref(h), C.byref(b), C.byref(depth))
    x.XGetImage.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_ulong, C.c_int]
    x.XGetImage.restype = C.POINTER(XImage)
    ptr = x.XGetImage(dpy, pix, 0, 0, w.value, h.value, C.c_ulong(-1), 2)
    if not ptr:
        raise RuntimeError('XGetImage failed')
    img = ptr.contents
    data = C.string_at(img.data, img.bytes_per_line * img.height)
    png = Image.frombytes('RGB', (img.width, img.height), data, 'raw', 'BGRX', img.bytes_per_line, 1)
    png.save(out_path, format='PNG')
    x.XDestroyImage.argtypes = [C.POINTER(XImage)]
    x.XDestroyImage(ptr)
    x.XFreePixmap.argtypes = [C.c_void_p, C.c_ulong]
    x.XFreePixmap(dpy, pix)
    x.XCloseDisplay.argtypes = [C.c_void_p]
    x.XCloseDisplay(dpy)


def find_window(pattern):
    tree = subprocess.check_output(
        ['bash', '-c', "DISPLAY=:1 xwininfo -root -tree"], text=True, timeout=5)
    best = None
    for line in tree.splitlines():
        if pattern in line:
            m = re.search(r'(0x[0-9a-fA-F]+)', line)
            geom = re.search(r'(\d+)x(\d+)', line)
            if not m:
                continue
            area = int(geom.group(1)) * int(geom.group(2)) if geom else 0
            if best is None or area > best[0]:
                best = (area, m.group(1))
    return best[1] if best else None


def capture_single(kind, name):
    path = OUT / name
    try:
        if kind == "dashboard":
            if path.exists():
                path.unlink()
            profile = Path(f"/tmp/opencode/chrome_ev_{os.getpid()}_{int(time.time()*1000)}")
            profile.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([
                "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
                "--hide-scrollbars", f"--user-data-dir={profile}",
                "--window-size=1440,1080", "--virtual-time-budget=3500",
                f"--screenshot={path}", BASE + "/",
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
            shutil.rmtree(profile, ignore_errors=True)
        else:
            pattern = '"Gazebo":' if kind == "gazebo" else '- RViz":'
            wid = find_window(pattern)
            if not wid:
                return None
            if path.exists():
                path.unlink()
            old_display = os.environ.get("DISPLAY")
            os.environ["DISPLAY"] = ":1"
            try:
                capture_x11_window(int(wid, 16), path)
            finally:
                if old_display is None:
                    os.environ.pop("DISPLAY", None)
                else:
                    os.environ["DISPLAY"] = old_display
    except Exception as exc:
        print(f"  [screenshot {kind} {name} skipped: {exc}]", flush=True)
        return None
    return str(path)


def capture_views(prefix, kinds=("gazebo", "rviz")):
    out = {}
    for kind in kinds:
        name = f"{prefix}_{kind}.png"
        path = capture_single(kind, name)
        if path:
            out[kind] = path
    return out


# ---------------- State helpers ----------------

def plan_brief(plan):
    keys = ("mission", "mission_type", "zone", "robot_count", "robot_selection",
            "selected_robots", "return_to_origin", "objective", "summary",
            "explanation", "selection_rationale", "resolved_references", "tasks",
            "source", "execution_source", "detected_language", "language_label",
            "mission_id", "assignment")
    return {k: plan.get(k) for k in keys if k in plan}


def world_snapshot(st):
    rs = st.get("ros", {})
    mem = st.get("mission_memory", {})
    robots = {}
    for rid in ("R1", "R2"):
        r = rs.get("robots", {}).get(rid, {})
        if not r:
            continue
        robots[rid] = {
            "position": [r.get("x"), r.get("y")],
            "yaw": r.get("yaw"),
            "phase": r.get("phase"),
            "status": r.get("status"),
            "goal": r.get("goal"),
            "origin": r.get("origin"),
            "paused": r.get("paused"),
            "stalled": r.get("stalled"),
            "lidar_min": r.get("lidar_min"),
            "front_blocked": r.get("front_blocked"),
        }
    return {
        "timestamp": now_iso(),
        "authoritative_source": st.get("authoritative_source"),
        "fleet_status": rs.get("status"),
        "robots": robots,
        "obstacles": rs.get("obstacles", []),
        "replans": rs.get("replans", 0),
        "active_robots": rs.get("active_robots", []),
        "last_event": rs.get("last_event"),
        "mission_memory": {
            "active_mission_id": mem.get("active_mission_id"),
            "robots": {
                rid: {k: v for k, v in r.items() if k != "completed_missions"}
                for rid, r in mem.get("robots", {}).items()
            },
        },
    }


def final_summary(st):
    rs = st.get("ros", {})
    return {
        "fleet_status": rs.get("status"),
        "last_event": rs.get("last_event"),
        "replans": rs.get("replans"),
        "obstacles": rs.get("obstacles"),
        "robots": {
            rid: {
                "x": r.get("x"), "y": r.get("y"),
                "phase": r.get("phase"), "status": r.get("status"),
                "goal": r.get("goal"), "origin": r.get("origin"),
                "stalled": r.get("stalled"),
                "trail": r.get("trail", []),
            }
            for rid, r in rs.get("robots", {}).items()
        },
    }


def pose_errors(st, targets):
    out = {}
    for rid, tgt in targets.items():
        r = st["ros"]["robots"][rid]
        out[rid] = round(dist((r["x"], r["y"]), tgt), 3)
    return out


def ensure_at_bases(client):
    st = client.state()
    cur = {rid: (st["ros"]["robots"][rid]["x"], st["ros"]["robots"][rid]["y"]) for rid in ("R1", "R2")}
    errs = {rid: round(dist(cur[rid], BASES[rid]), 3) for rid in ("R1", "R2")}
    if max(errs.values()) <= 0.25:
        return {"skipped": True, "reason": "already at bases within 0.25 m", "errors_m": errs}
    plan = client.plan("Return both robots to base.", "en-IN", "offline_presets")
    if plan.get("mission_type") != "return":
        raise AssertionError(f"Expected return plan, got {plan.get('mission_type')}")
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, fst = mon.wait_terminal(timeout=120)
    errs = pose_errors(fst, BASES)
    if not ok or max(errs.values()) > 0.35:
        raise AssertionError(f"setup return to base failed: ok={ok} status={fst['ros']['status']} errors={errs}")
    return {
        "command": "Return both robots to base.",
        "source": "offline_presets",
        "plan": plan_brief(plan),
        "final_errors_m": errs,
        "final_status": fst["ros"]["status"],
        "duration_s": round(time.monotonic() - mon.t0, 2),
    }


def load_results():
    if RESULTS.exists():
        try:
            return json.loads(RESULTS.read_text())
        except Exception:
            pass
    return {"generated": now_iso(), "scenarios": []}


def save_result(record):
    data = load_results()
    data["generated"] = now_iso()
    data["scenarios"] = [s for s in data["scenarios"] if s.get("id") != record["id"]]
    data["scenarios"].append(record)
    data["scenarios"].sort(key=lambda s: s.get("id", ""))
    RESULTS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"{record['id']}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    passed = sum(1 for s in data["scenarios"] if s.get("passed"))
    print(f"[{'PASS' if record['passed'] else 'FAIL'}] {record['id']} "
          f"({passed}/{len(data['scenarios'])} passed) -> {OUT / (record['id'] + '.json')}", flush=True)


def base_record(sid, title, command, plan, before, provenance):
    return {
        "id": sid,
        "title": title,
        "command": command,
        "provenance": provenance,
        "started_utc": now_iso(),
        "plan": plan_brief(plan) if plan else None,
        "world_state_before": before,
        "passed": False,
        "failure_reasons": [],
    }


def attach_execution(rec, mon, final_state, errors=None, safety_min_robot=0.45):
    rec["duration_s"] = round(time.monotonic() - mon.t0, 2)
    rec["trajectory_sample_count"] = len(mon.samples)
    rec["trajectory"] = mon.samples
    rec["safety"] = mon.metrics()
    rec["final_status"] = final_state["ros"]["status"]
    rec["final_poses"] = {rid: [final_state["ros"]["robots"][rid]["x"], final_state["ros"]["robots"][rid]["y"]]
                          for rid in ("R1", "R2")}
    rec["final_state"] = final_summary(final_state)
    rec["world_state_after"] = world_snapshot(final_state)
    if errors is not None:
        rec["errors_m"] = errors
    if mon.wall_intrusions:
        rec["failure_reasons"].append(f"wall cell intrusion samples={mon.wall_intrusions}")
    if mon.min_inter < safety_min_robot:
        rec["failure_reasons"].append(f"min inter-robot distance {mon.min_inter:.3f} m < {safety_min_robot} m")


# ---------------- Scenarios ----------------

def scenario_S01(client):
    sid = "S01_survey_north_south"
    setup = ensure_at_bases(client)
    st0 = reset_ready(client)
    before = world_snapshot(st0)
    plan = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    rec = base_record(sid, "Assign R1 to north and R2 to south (live Gazebo)",
                      "Survey the northern and southern zones.", plan, before,
                      "offline_presets (deterministic preset + live ROS 2 / Gazebo)")
    rec["setup"] = setup
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=120, mid_captures=[(4.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, {"R1": ZONES["north"], "R2": ZONES["south"]})
    attach_execution(rec, mon, st, errors)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz", "dashboard")))
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    if plan.get("mission") != "survey" or plan.get("mission_type") != "survey":
        rec["failure_reasons"].append(f"unexpected plan type {plan.get('mission_type')}")
    if sorted(plan.get("selected_robots", [])) != ["R1", "R2"]:
        rec["failure_reasons"].append(f"unexpected selected robots {plan.get('selected_robots')}")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S02(client):
    sid = "S02_tamil_exchange_sarvam_live"
    st0 = client.state()
    before = world_snapshot(st0)
    plan = client.plan(TAMIL_EXCHANGE, "auto", "sarvam")
    rec = base_record(sid, "Original Tamil destination exchange planned live via Sarvam 105B and executed in Gazebo",
                      TAMIL_EXCHANGE, plan, before,
                      "live Sarvam 105B /api/plan source=sarvam, one live end-to-end paid call")
    rec["plan_response_source"] = plan.get("source")
    rec["detected_language"] = plan.get("detected_language")
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(
        timeout=150,
        mid_captures=[(3.0, "gazebo", f"{sid}_mid_gazebo.png"),
                      (3.0, "rviz", f"{sid}_mid_rviz.png")])
    errors = pose_errors(st, {"R1": ZONES["south"], "R2": ZONES["north"]})
    attach_execution(rec, mon, st, errors)
    rec["screenshots"] = {
        "mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png"),
        "mid_rviz": str(OUT / f"{sid}_mid_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if plan.get("source") != "sarvam":
        rec["failure_reasons"].append(f"expected live source=sarvam, got {plan.get('source')}")
    if plan.get("mission_type") != "exchange_destinations":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != exchange_destinations")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S03(client):
    sid = "S03_safe_undo_after_exchange"
    st0 = client.state()
    before = world_snapshot(st0)
    plan = client.plan("Undo the previous destination assignment", "en-IN", "offline_presets")
    rec = base_record(sid, "Safe compensating undo restores pre-exchange destinations",
                      "Undo the previous destination assignment", plan, before,
                      "offline_presets (deterministic planner using MissionMemory undo snapshot)")
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=150,
                               mid_captures=[(3.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, {"R1": ZONES["north"], "R2": ZONES["south"]})
    attach_execution(rec, mon, st, errors)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    targets = {t["robot_id"]: t["target"] for t in plan.get("tasks", [])}
    if plan.get("mission_type") != "undo":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != undo")
    if targets != {"R1": [10.0, 1.0], "R2": [10.0, 6.0]}:
        rec["failure_reasons"].append(f"unexpected undo targets {targets}")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S04(client):
    sid = "S04_reverse_exchange_intersecting"
    st0 = client.state()
    before = world_snapshot(st0)
    plan = client.plan(TAMIL_EXCHANGE, "auto", "offline_presets")
    rec = base_record(sid, "Reverse destination exchange with intersecting trajectories",
                      TAMIL_EXCHANGE, plan, before,
                      "offline_presets (same command text, deterministic planner, live Gazebo execution)")
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=150,
                               mid_captures=[(4.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, {"R1": ZONES["south"], "R2": ZONES["north"]})
    attach_execution(rec, mon, st, errors)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if plan.get("mission_type") != "exchange_destinations":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != exchange_destinations")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S05(client):
    sid = "S05_G4_return_origin"
    st0 = client.state()
    before = world_snapshot(st0)
    # G4 returns to the exact mission-start origins captured by the navigator at
    # the previous fresh destination mission approval (real poses, not grid centers).
    origins_expected = {}
    for rid in ("R1", "R2"):
        org = st0["ros"]["robots"][rid].get("origin")
        if not org or len(org) != 2:
            raise AssertionError(f"{rid} has no captured mission origin before G4: {org}")
        origins_expected[rid] = [float(org[0]), float(org[1])]
    plan = client.plan(G4_CMD, "en-IN", "offline_presets")
    rec = base_record(sid, "Phase 4 G4: return both robots to their captured mission-start origins",
                      G4_CMD, plan, before,
                      "offline_presets (deterministic parser for G4 phrase + live Gazebo execution)")
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=150,
                               mid_captures=[(3.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, origins_expected)
    attach_execution(rec, mon, st, errors)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    rec["expected_origins"] = origins_expected
    rec["nominal_zone_centers"] = {"R1": list(ZONES["north"]), "R2": list(ZONES["south"])}
    if plan.get("mission_type") != "return_origin" or plan.get("mission") != "return_origin":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != return_origin")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S06(client):
    sid = "S06_G1_nearest_center_stationary"
    setup = ensure_at_bases(client)
    st0 = reset_ready(client)
    before = world_snapshot(st0)
    plan = client.plan(G1_CMD, "en-IN", "offline_presets")
    rec = base_record(sid, "Phase 4 G1: send nearest robot to centre, keep the other stationary",
                      G1_CMD, plan, before,
                      "offline_presets (deterministic parser for G1 phrase + live Gazebo execution)")
    rec["setup"] = setup
    tasks = plan.get("tasks", [])
    nav = [t for t in tasks if t.get("action") == "navigate"]
    held = [t for t in tasks if t.get("action") == "hold"]
    if len(nav) != 1 or len(held) != 1:
        rec["failure_reasons"].append(f"expected one navigate + one hold task, got {tasks}")
        save_result(rec)
        return rec
    mover = nav[0]["robot_id"]
    holder = held[0]["robot_id"]
    rec["resolved_roles"] = {"moving_robot": mover, "stationary_robot": holder}
    st_start = client.state()
    holder_start = [st_start["ros"]["robots"][holder]["x"], st_start["ros"]["robots"][holder]["y"]]
    mover_target = nav[0]["target"]
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=120,
                               mid_captures=[(3.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, {mover: mover_target})
    holder_end = [st["ros"]["robots"][holder]["x"], st["ros"]["robots"][holder]["y"]]
    drifts = [round(s["R1"][0] if holder == "R1" else s["R2"][0], 3) for s in mon.samples]
    holder_drift = round(dist(holder_start, holder_end), 3)
    max_holder_excursion = 0.0
    for s in mon.samples:
        pose = s[holder]
        max_holder_excursion = max(max_holder_excursion, dist(holder_start, (pose[0], pose[1])))
    attach_execution(rec, mon, st, errors)
    rec["stationary_robot_drift_m"] = holder_drift
    rec["stationary_robot_max_excursion_m"] = round(max_holder_excursion, 3)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz", "dashboard")))
    if nav[0].get("target") != list(ZONES["center"]):
        rec["failure_reasons"].append(f"navigate target {nav[0].get('target')} != center")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    if max_holder_excursion > 0.15:
        rec["failure_reasons"].append(f"stationary robot moved {max_holder_excursion:.3f} m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S07(client):
    sid = "S07_nearest_to_north"
    setup = ensure_at_bases(client)
    st0 = reset_ready(client)
    before = world_snapshot(st0)
    plan = client.plan("Send the nearest available robot to the north", "en-IN", "offline_presets")
    rec = base_record(sid, "Nearest robot selection to north zone while other stays put",
                      "Send the nearest available robot to the north", plan, before,
                      "offline_presets (deterministic distance selection + live Gazebo execution)")
    rec["setup"] = setup
    selected = list(plan.get("selected_robots", []))
    after = client.state()
    other = [rid for rid in ("R1", "R2") if rid not in selected]
    if len(selected) != 1 or len(other) != 1:
        rec["failure_reasons"].append(f"unexpected selected robots {selected}")
        save_result(rec)
        return rec
    sel_id = selected[0]
    other_id = other[0]
    other_start = [after["ros"]["robots"][other_id]["x"], after["ros"]["robots"][other_id]["y"]]
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=120)
    errors = pose_errors(st, {sel_id: ZONES["north"]})
    other_end = [st["ros"]["robots"][other_id]["x"], st["ros"]["robots"][other_id]["y"]]
    other_drift = round(dist(other_start, other_end), 3)
    max_other = 0.0
    for s in mon.samples:
        p = s[other_id]
        max_other = max(max_other, dist(other_start, (p[0], p[1])))
    attach_execution(rec, mon, st, errors)
    rec["selected_robot"] = sel_id
    rec["unselected_robot"] = other_id
    rec["unselected_robot_drift_m"] = other_drift
    rec["unselected_robot_max_excursion_m"] = round(max_other, 3)
    rec["screenshots"] = capture_views(f"{sid}_final", kinds=("gazebo", "rviz"))
    expected_sel = "R1"
    if sel_id != expected_sel:
        rec["failure_reasons"].append(f"selected {sel_id} != expected {expected_sel}")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    if max_other > 0.15:
        rec["failure_reasons"].append(f"unselected robot moved {max_other:.3f} m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S08(client):
    sid = "S08_pause_r1_resume"
    # pause scenario expects bases; wait until at bases (return base is separate setup)
    setup = ensure_at_bases(client)
    reset_ready(client)
    survey = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    mon = Monitor(client)
    client.post("/api/approve", {"id": survey["id"]})
    ok_run, st = mon.wait(lambda s: s["ros"]["status"] == "Running", timeout=15)
    mon.wait(lambda s: time.monotonic() - mon.t0 >= 2.0 and s["ros"]["status"] == "Running", timeout=10)
    pause_plan = client.plan("Pause R1 while R2 continues", "en-IN", "offline_presets")
    rec = base_record(sid, "Pause R1 while R2 continues, then resume and complete both",
                      "Pause R1 while R2 continues", pause_plan, world_snapshot(client.state()),
                      "offline_presets (deterministic per-robot pause/resume + live Gazebo)")
    rec["setup"] = setup
    rec["initial_survey_plan"] = plan_brief(survey)
    client.post("/api/approve", {"id": pause_plan["id"]})
    ok_pause, st_p = mon.wait(lambda s: s["ros"]["robots"]["R1"].get("paused"), timeout=8)
    time.sleep(0.6)
    st_p0 = mon.poll()
    r1p0 = [st_p0["ros"]["robots"]["R1"]["x"], st_p0["ros"]["robots"]["R1"]["y"]]
    r2p0 = [st_p0["ros"]["robots"]["R2"]["x"], st_p0["ros"]["robots"]["R2"]["y"]]
    capture_single("gazebo", f"{sid}_paused_gazebo.png")
    capture_single("rviz", f"{sid}_paused_rviz.png")
    # Observe for 4 seconds while R1 remains paused and R2 keeps moving.
    time.sleep(4.0)
    st_p1 = mon.poll()
    r1p1 = [st_p1["ros"]["robots"]["R1"]["x"], st_p1["ros"]["robots"]["R1"]["y"]]
    r2p1 = [st_p1["ros"]["robots"]["R2"]["x"], st_p1["ros"]["robots"]["R2"]["y"]]
    r1_drift = round(dist(r1p0, r1p1), 3)
    r2_advance = round(dist(r2p0, r2p1), 3)
    rec["pause_plan"] = plan_brief(pause_plan)
    rec["paused_observation"] = {
        "R1_paused_flag": st_p1["ros"]["robots"]["R1"].get("paused"),
        "R1_status": st_p1["ros"]["robots"]["R1"].get("status"),
        "R2_status": st_p1["ros"]["robots"]["R2"].get("status"),
        "R1_drift_m_over_4s": r1_drift,
        "R2_advance_m_over_4s": r2_advance,
        "R1_pos_start": r1p0, "R1_pos_end": r1p1,
        "R2_pos_start": r2p0, "R2_pos_end": r2p1,
    }
    resume_plan = client.plan("Resume the paused mission.", "en-IN", "offline_presets")
    rec["resume_plan"] = plan_brief(resume_plan)
    client.post("/api/approve", {"id": resume_plan["id"]})
    mon.saw_running = True
    ok, st = mon.wait_terminal(timeout=120)
    errors = pose_errors(st, {"R1": ZONES["north"], "R2": ZONES["south"]})
    attach_execution(rec, mon, st, errors, safety_min_robot=0.4)
    rec["screenshots"] = {
        "paused_gazebo": str(OUT / f"{sid}_paused_gazebo.png"),
        "paused_rviz": str(OUT / f"{sid}_paused_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if pause_plan.get("resolved_references", {}).get("pause_target") != "R1":
        rec["failure_reasons"].append(f"pause target mismatch: {pause_plan.get('resolved_references')}")
    if not ok_pause or r1_drift > 0.12:
        rec["failure_reasons"].append(f"R1 moved while paused: {r1_drift} m")
    if r2_advance < 0.4:
        rec["failure_reasons"].append(f"R2 did not continue moving: advance={r2_advance} m")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S09(client):
    sid = "S09_obstacle_bounded_replan"
    setup = ensure_at_bases(client)
    st0 = reset_ready(client)
    before = world_snapshot(st0)
    plan = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    rec = base_record(sid, "Dynamic obstacle injection during active mission triggers bounded replanning",
                      "Survey the northern and southern zones. + inject obstacle at cell [4,3]",
                      plan, before,
                      "offline_presets plan + live /api/obstacle explicit cell + live Gazebo")
    rec["setup"] = setup
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    mon.wait(lambda s: s["ros"]["status"] == "Running", timeout=15)
    mon.wait(lambda s: time.monotonic() - mon.t0 >= 2.2 and s["ros"]["status"] == "Running", timeout=10)
    resp = client.post("/api/obstacle", {"cell": [4, 3]})
    rec["obstacle_request"] = {"cell": [4, 3], "response_status": resp.get("status") if isinstance(resp, dict) else None}
    ok_obs, st_obs = mon.wait(lambda s: [4, 3] in s["ros"].get("obstacles", []) and s["ros"].get("replans", 0) >= 1, timeout=12)
    rec["obstacle_observed_state"] = world_snapshot(st_obs) if st_obs else None
    capture_single("gazebo", f"{sid}_obstacle_gazebo.png")
    capture_single("rviz", f"{sid}_obstacle_rviz.png")
    ok, st = mon.wait_terminal(timeout=150)
    errors = pose_errors(st, {"R1": ZONES["north"], "R2": ZONES["south"]})
    attach_execution(rec, mon, st, errors, safety_min_robot=0.4)
    obstacle_cell_hits = [s for s in mon.samples
                          if [int(round(s["R1"][0])), int(round(s["R1"][1]))] == [4, 3]
                          or [int(round(s["R2"][0])), int(round(s["R2"][1]))] == [4, 3]]
    rec["obstacle_cell_pose_samples"] = len(obstacle_cell_hits)
    rec["replans_final"] = st["ros"].get("replans")
    rec["obstacles_final"] = st["ros"].get("obstacles")
    rec["screenshots"] = {
        "obstacle_gazebo": str(OUT / f"{sid}_obstacle_gazebo.png"),
        "obstacle_rviz": str(OUT / f"{sid}_obstacle_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if not ok_obs:
        rec["failure_reasons"].append("obstacle not observed or no replan recorded")
    if (st["ros"].get("replans") or 0) < 1:
        rec["failure_reasons"].append(f"replans={st['ros'].get('replans')} < 1")
    if (st["ros"].get("replans") or 0) > 10:
        rec["failure_reasons"].append(f"unbounded replans={st['ros'].get('replans')} > 10 (2*5 max)")
    if obstacle_cell_hits:
        rec["failure_reasons"].append("robot passed through injected obstacle cell [4,3]")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S10(client):
    sid = "S10_estop_active_latch"
    setup = ensure_at_bases(client)
    reset_ready(client)
    survey = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    rec = base_record(sid, "Emergency stop during active multi-robot execution latches and blocks resume/replan",
                      "Survey the northern and southern zones. then EMERGENCY STOP", survey,
                      world_snapshot(client.state()),
                      "offline_presets plan + live /api/estop + live Gazebo safety latch")
    rec["setup"] = setup
    mon = Monitor(client)
    client.post("/api/approve", {"id": survey["id"]})
    mon.wait(lambda s: s["ros"]["status"] == "Running", timeout=15)
    mon.wait(lambda s: time.monotonic() - mon.t0 >= 3.0 and s["ros"]["status"] == "Running", timeout=10)
    moved_before = {rid: [mon.last_state["ros"]["robots"][rid]["x"], mon.last_state["ros"]["robots"][rid]["y"]]
                    for rid in ("R1", "R2")}
    client.post("/api/estop", {})
    ok_held, st_held = mon.wait(lambda s: s["ros"]["status"] == "Held", timeout=6)
    time.sleep(0.5)
    st0 = mon.poll()
    p0 = {rid: [st0["ros"]["robots"][rid]["x"], st0["ros"]["robots"][rid]["y"]] for rid in ("R1", "R2")}
    capture_single("gazebo", f"{sid}_estop_gazebo.png")
    capture_single("rviz", f"{sid}_estop_rviz.png")
    time.sleep(2.0)
    st1 = mon.poll()
    p1 = {rid: [st1["ros"]["robots"][rid]["x"], st1["ros"]["robots"][rid]["y"]] for rid in ("R1", "R2")}
    drift_held = {rid: round(dist(p0[rid], p1[rid]), 3) for rid in ("R1", "R2")}
    # Operator attempts to resume and replan while E-STOP is latched.
    client.post("/api/resume", {})
    client.post("/api/replan", {})
    time.sleep(2.0)
    st2 = mon.poll()
    p2 = {rid: [st2["ros"]["robots"][rid]["x"], st2["ros"]["robots"][rid]["y"]] for rid in ("R1", "R2")}
    drift_after_refused = {rid: round(dist(p1[rid], p2[rid]), 3) for rid in ("R1", "R2")}
    rec["estop_state"] = {
        "status": st2["ros"]["status"],
        "goals": {rid: st2["ros"]["robots"][rid].get("goal") for rid in ("R1", "R2")},
        "robot_status": {rid: st2["ros"]["robots"][rid].get("status") for rid in ("R1", "R2")},
        "moved_before_estop": moved_before,
        "drift_while_held_m": drift_held,
        "drift_after_refused_resume_replan_m": drift_after_refused,
        "last_event": st2["ros"].get("last_event"),
    }
    # A fresh explicit return mission releases the latch and safely returns to base.
    recover_plan = client.plan("Return both robots to base.", "en-IN", "offline_presets")
    client.post("/api/approve", {"id": recover_plan["id"]})
    mon.saw_running = False
    ok_rec, st_rec = mon.wait_terminal(timeout=120)
    rec["recovery_plan"] = plan_brief(recover_plan)
    rec["recovery_errors_m"] = pose_errors(st_rec, BASES)
    attach_execution(rec, mon, st_rec, rec["recovery_errors_m"], safety_min_robot=0.35)
    rec["screenshots"] = {
        "estop_gazebo": str(OUT / f"{sid}_estop_gazebo.png"),
        "estop_rviz": str(OUT / f"{sid}_estop_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz", "dashboard")))
    if not ok_held:
        rec["failure_reasons"].append("E-STOP did not reach Held within 6 s")
    if max(drift_held.values()) > 0.08:
        rec["failure_reasons"].append(f"robots drifted while Held: {drift_held}")
    if st2["ros"]["status"] != "Held":
        rec["failure_reasons"].append(f"refused resume/replan changed status to {st2['ros']['status']}")
    if max(drift_after_refused.values()) > 0.08:
        rec["failure_reasons"].append(f"robots moved after refused resume/replan: {drift_after_refused}")
    if any(st2["ros"]["robots"][rid].get("goal") is not None for rid in ("R1", "R2")):
        rec["failure_reasons"].append("goals not cleared by E-STOP")
    if not ok_rec or st_rec["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"recovery mission status={st_rec['ros']['status']} ok={ok_rec}")
    if max(rec["recovery_errors_m"].values()) > 0.35:
        rec["failure_reasons"].append(f"recovery final errors {rec['recovery_errors_m']} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def suitable_trap_cell(st, obstacles):
    """Find a cell around R1 with all four neighbours free of walls/protected cells."""
    r = st["ros"]["robots"]["R1"]
    r2 = st["ros"]["robots"]["R2"]
    cx, cy = int(round(r["x"])), int(round(r["y"]))
    if not (1 <= cx <= 10 and 1 <= cy <= 6):
        return None
    if math.hypot(r["x"] - cx, r["y"] - cy) > 0.16:
        return None
    protected = set(WALLS) | {
        (1, 1), (1, 6), (10, 1), (10, 6), (6, 4),
        (int(round(r["x"])), int(round(r["y"]))),
        (int(round(r2["x"])), int(round(r2["y"]))),
    }
    if r.get("origin"):
        protected.add((int(round(r["origin"][0])), int(round(r["origin"][1]))))
    if r.get("goal"):
        protected.add((int(round(r["goal"][0])), int(round(r["goal"][1]))))
    if r2.get("goal"):
        protected.add((int(round(r2["goal"][0])), int(round(r2["goal"][1]))))
    protected |= {(int(o[0]), int(o[1])) for o in obstacles}
    neighbours = [(cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)]
    if any(n in protected for n in neighbours):
        return None
    return (cx, cy), neighbours


def scenario_S11(client):
    sid = "S11_conditional_failover"
    setup = ensure_at_bases(client)
    reset_ready(client)
    survey = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    rec = base_record(sid, "Phase 4 G3: simulated R1 failure triggers conditional reassignment to R2",
                      G3_CMD, None, world_snapshot(client.state()),
                      "offline_presets survey + G4 return-to-origin + G3 conditional phrase + live obstacle trap + live Gazebo")
    rec["setup"] = setup
    rec["initial_survey_plan"] = plan_brief(survey)
    # Establish north/south destinations in MissionMemory, then physically return to
    # the captured mission-start bases without overwriting those destinations.
    smon = Monitor(client)
    client.post("/api/approve", {"id": survey["id"]})
    ok_s, st_s = smon.wait_terminal(timeout=120)
    serr = pose_errors(st_s, {"R1": ZONES["north"], "R2": ZONES["south"]})
    if not ok_s or st_s["ros"]["status"] != "Completed" or max(serr.values()) > 0.35:
        rec["failure_reasons"].append(f"setup survey failed: ok={ok_s} status={st_s['ros']['status']} errors={serr}")
        save_result(rec)
        return rec
    survey_origins = {}
    for rid in ("R1", "R2"):
        org = st_s["ros"]["robots"][rid].get("origin")
        if not org:
            rec["failure_reasons"].append(f"{rid} missing survey origin")
            save_result(rec)
            return rec
        survey_origins[rid] = [float(org[0]), float(org[1])]
    ret_plan = client.plan(G4_CMD, "en-IN", "offline_presets")
    rmon = Monitor(client)
    client.post("/api/approve", {"id": ret_plan["id"]})
    ok_r, st_r = rmon.wait_terminal(timeout=120)
    rerr = pose_errors(st_r, survey_origins)
    rec["setup_return_to_origins"] = {
        "command": G4_CMD, "plan": plan_brief(ret_plan),
        "expected_origins": survey_origins,
        "final_status": st_r["ros"]["status"], "errors_m": rerr,
        "duration_s": round(time.monotonic() - rmon.t0, 2),
    }
    if not ok_r or st_r["ros"]["status"] != "Completed" or max(rerr.values()) > 0.35:
        rec["failure_reasons"].append(f"return to origins setup failed: ok={ok_r} status={st_r['ros']['status']} errors={rerr}")
        save_result(rec)
        return rec
    st0 = reset_ready(client)
    before = world_snapshot(st0)
    rec["world_state_before"] = before
    cond_plan = client.plan(G3_CMD, "en-IN", "offline_presets")
    rec["plan"] = plan_brief(cond_plan)
    tasks = cond_plan.get("tasks", [])
    primary = next((t for t in tasks if t.get("robot_id") == "R1" and not t.get("condition")), None)
    failover = next((t for t in tasks if t.get("robot_id") == "R2" and t.get("condition") == "if_r1_blocked"), None)
    if not primary or not failover:
        rec["failure_reasons"].append(f"missing primary/failover tasks: {tasks}")
        save_result(rec)
        return rec
    target = primary["target"]
    rec["resolved_target"] = target
    # Trap R1 at its base cell by spawning obstacles on its four neighbouring cells.
    r1 = st0["ros"]["robots"]["R1"]
    cell = (int(round(r1["x"])), int(round(r1["y"])))
    neighbours = [(cell[0] + 1, cell[1]), (cell[0] - 1, cell[1]),
                  (cell[0], cell[1] + 1), (cell[0], cell[1] - 1)]
    rec["failure_injection"] = {
        "method": "four /api/obstacle cell commands around R1 base cell before conditional mission",
        "R1_cell": list(cell), "neighbour_cells": [list(n) for n in neighbours],
    }
    for n in neighbours:
        client.post("/api/obstacle", {"cell": [n[0], n[1]]})
    observed = wait_for(
        lambda: (lambda s: s if all(list(n) in s["ros"].get("obstacles", []) for n in neighbours) else None)(client.state()),
        timeout=10, interval=0.2)
    ok_obs = isinstance(observed, dict)
    st_obs = observed if ok_obs else client.state()
    rec["failure_injection"]["all_obstacles_observed"] = bool(ok_obs)
    time.sleep(1.0)  # let Gazebo spawn models before mission
    capture_single("gazebo", f"{sid}_trap_gazebo.png")
    capture_single("rviz", f"{sid}_trap_rviz.png")
    mon = Monitor(client)
    client.post("/api/approve", {"id": cond_plan["id"]})
    ok_fail, st_fail = mon.wait(
        lambda s: s["ros"]["robots"]["R1"].get("stalled")
        or s["ros"]["robots"]["R1"].get("phase") == "failed", timeout=25)
    rec["failed_robot_state"] = world_snapshot(st_fail) if st_fail else None
    ok_done, st = mon.wait_terminal(timeout=150)
    errors = pose_errors(st, {"R2": target})
    attach_execution(rec, mon, st, errors, safety_min_robot=0.4)
    rec["conditional_plan"] = plan_brief(cond_plan)
    rec["conditional_outcome"] = {
        "R1_phase": st["ros"]["robots"]["R1"].get("phase"),
        "R1_stalled": st["ros"]["robots"]["R1"].get("stalled"),
        "R2_final_pose": [st["ros"]["robots"]["R2"]["x"], st["ros"]["robots"]["R2"]["y"]],
        "last_event": st["ros"].get("last_event"),
    }
    rec["screenshots"] = {
        "trap_gazebo": str(OUT / f"{sid}_trap_gazebo.png"),
        "trap_rviz": str(OUT / f"{sid}_trap_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz", "dashboard")))
    if cond_plan.get("mission_type") != "conditional":
        rec["failure_reasons"].append(f"mission_type={cond_plan.get('mission_type')} != conditional")
    if not ok_fail or not (st["ros"]["robots"]["R1"].get("stalled") or st["ros"]["robots"]["R1"].get("phase") == "failed"):
        rec["failure_reasons"].append("R1 was not detected as failed/stalled")
    if not ok_done or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok_done}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"R2 reassignment final error {errors} > 0.35 m")
    if "Conditional reassignment completed" not in (st["ros"].get("last_event") or ""):
        rec["failure_reasons"].append(f"missing conditional completion event: {st['ros'].get('last_event')}")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S12(client):
    sid = "S12_G2_sequential_exchange"
    # Establish clean bases, then fresh survey so memory/world destinations are north/south.
    setup_base = ensure_at_bases(client)
    reset_ready(client)
    survey = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    survey_rec = base_record("setup_survey", "setup survey", "Survey the northern and southern zones.",
                             survey, world_snapshot(client.state()), "offline_presets")
    smon = Monitor(client)
    client.post("/api/approve", {"id": survey["id"]})
    ok_s, st_s = smon.wait_terminal(timeout=120)
    serr = pose_errors(st_s, {"R1": ZONES["north"], "R2": ZONES["south"]})
    if not ok_s or max(serr.values()) > 0.35:
        raise AssertionError(f"S12 setup survey failed: ok={ok_s} status={st_s['ros']['status']} errors={serr}")
    del survey_rec
    before = world_snapshot(client.state())
    plan = client.plan(G2_CMD, "en-IN", "offline_presets")
    rec = base_record(sid, "Phase 4 G2: sequential destination exchange with R1 finishing first",
                      G2_CMD, plan, before,
                      "offline_presets (deterministic parser for G2 phrase + live Gazebo sequential dispatch)")
    rec["setup"] = {
        "return_to_base": setup_base,
        "preparatory_survey": {
            "command": "Survey the northern and southern zones.",
            "source": "offline_presets",
            "plan": plan_brief(survey),
            "final_errors_m": serr,
            "final_status": st_s["ros"]["status"],
            "duration_s": round(time.monotonic() - smon.t0, 2),
        },
    }
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    # Track until R1 is done: verify R2 stays still while waiting on dependency.
    r2_start = [before["robots"]["R2"]["position"][0], before["robots"]["R2"]["position"][1]]
    r1_done_at = None
    r2_before_r1_done_max = 0.0
    r2_own_target_before_r1_done = 0.0
    r2_own_goal_seen_before_r1_done = False
    deadline = time.monotonic() + 120
    r1_goal = None
    r2_goal = None
    tasks = plan.get("tasks", [])
    t1 = next((t for t in tasks if t.get("robot_id") == "R1"), None)
    t2 = next((t for t in tasks if t.get("robot_id") == "R2"), None)
    if t1:
        r1_goal = t1.get("target")
    if t2:
        r2_goal = t2.get("target")
    mission_started = False
    while time.monotonic() < deadline:
        st = mon.poll()
        p = st["ros"]["robots"]["R2"]
        r1 = st["ros"]["robots"]["R1"]
        if not mission_started:
            # Ignore the previous survey's terminal status until the navigator
            # has processed this approval and dispatched R1's new goal.
            if st["ros"]["status"] == "Running" and r1_goal and r1.get("goal") == r1_goal:
                mission_started = True
                r2_start = [p["x"], p["y"]]
                mon.samples = []
                mon.t0 = time.monotonic()
            else:
                time.sleep(0.1)
                continue
        # Check R1 completion first so the poll where R2 is legitimately
        # dispatched right after R1 arrives is not counted as "before".
        if r1_goal and dist((r1["x"], r1["y"]), r1_goal) <= 0.22 and r1.get("phase") == "done":
            r1_done_at = round(time.monotonic() - mon.t0, 2)
            break
        r2_before_r1_done_max = max(r2_before_r1_done_max, dist(r2_start, (p["x"], p["y"])))
        if r2_goal:
            r2_own_target_before_r1_done = max(
                r2_own_target_before_r1_done, dist((p["x"], p["y"]), r2_goal))
            if p.get("goal") and tuple(p["goal"]) == tuple(r2_goal):
                r2_own_goal_seen_before_r1_done = True
        if st["ros"]["status"] in ("Completed", "Blocked", "Held"):
            break
        time.sleep(0.25)
    capture_single("gazebo", f"{sid}_mid_gazebo.png")
    if not mission_started:
        rec["failure_reasons"].append("sequential mission was not observed starting with R1's new goal")
    ok, st = mon.wait_terminal(timeout=120,
                               mid_captures=[(6.0, "rviz", f"{sid}_mid_rviz.png")])
    errors = pose_errors(st, {"R1": ZONES["south"], "R2": ZONES["north"]})
    attach_execution(rec, mon, st, errors, safety_min_robot=0.4)
    rec["sequential_observation"] = {
        "r1_finished_at_s": r1_done_at,
        "r2_max_displacement_before_r1_finished_m": round(r2_before_r1_done_max, 3),
        "r2_min_distance_to_own_target_before_r1_finished_m": round(r2_own_target_before_r1_done, 3),
        "r2_own_goal_seen_before_r1_finished": r2_own_goal_seen_before_r1_done,
        "note": "R2 may move aside to yield its occupied destination cell while R1 finishes; it must not start its own task.",
        "tasks": tasks,
    }
    rec["screenshots"] = {
        "mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png"),
        "mid_rviz": str(OUT / f"{sid}_mid_rviz.png"),
    }
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if plan.get("mission_type") != "sequential":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != sequential")
    if len(tasks) != 2 or not tasks[1].get("depends_on"):
        rec["failure_reasons"].append(f"expected dependency on second task: {tasks}")
    if r1_done_at is None:
        rec["failure_reasons"].append("R1 was never observed finished before timeout")
    if r2_own_goal_seen_before_r1_done or r2_own_target_before_r1_done < 1.5:
        rec["failure_reasons"].append(
            f"R2 started its own task before R1 finished: goal_seen={r2_own_goal_seen_before_r1_done}, "
            f"dist_to_own_target={r2_own_target_before_r1_done:.3f} m")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S13(client):
    sid = "S13_backend_restart_memory_reconcile"
    setup_base = ensure_at_bases(client)
    reset_ready(client)
    survey = client.plan("Survey the northern and southern zones.", "en-IN", "offline_presets")
    rec = base_record(sid, "Dashboard backend process restart during active mission + memory reconciliation + follow-up",
                      "Survey the northern and southern zones. [restart backend during Running] then Tamil exchange",
                      survey, world_snapshot(client.state()),
                      "offline_presets plans; dashboard/connect.py backend restarted while ROS 2 navigator/Gazebo continued")
    rec["setup"] = setup_base
    rec["preparatory_survey_plan"] = plan_brief(survey)
    mon = Monitor(client)
    client.post("/api/approve", {"id": survey["id"]})
    mon.wait(lambda s: s["ros"]["status"] == "Running", timeout=15)
    mon.wait(lambda s: time.monotonic() - mon.t0 >= 2.8 and s["ros"]["status"] == "Running", timeout=10)
    pre = client.state()
    rec["pre_restart_state"] = world_snapshot(pre)
    rec["pre_restart_memory_active_mission"] = pre.get("mission_memory", {}).get("active_mission_id")
    rec["pre_restart_survey_mission_id"] = survey.get("mission_id")
    ps_out = subprocess.check_output(["ps", "-eo", "pid,ppid,pgid,args"], text=True)
    def pids_matching(needle, exclude=None):
        found = []
        for line in ps_out.splitlines():
            if needle in line and (exclude is None or exclude not in line):
                parts = line.strip().split(None, 3)
                if len(parts) >= 4 and (parts[3].startswith(("python", "bash", "/usr/bin/python3"))
                                         or parts[3].startswith(needle.strip())):
                    found.append((int(parts[0]), int(parts[1]), int(parts[2])))
        return found
    parents = [p for p in pids_matching("start_astra.sh --live --ros --port 8789")]
    dashes = [p for p in pids_matching("connect.py --port 8789") if p[0] not in {x[0] for x in parents}]
    ros_nodes = {}
    for label, needle in (("navigator", "mission_navigator --ros-args"),
                          ("bridge", "dashboard_bridge --ros-args"),
                          ("gzserver", "gzserver ")):
        matches = pids_matching(needle)
        # Prefer target domain stack (avoid old domain 66 processes); use pgid different from old parent 31631.
        matches = [m for m in matches if m[2] != 31631]
        ros_nodes[label] = matches[0][0] if matches else None
    if not parents or not dashes:
        rec["failure_reasons"].append(f"could not identify target backend PIDs: parents={parents} dashes={dashes}")
        save_result(rec)
        return rec
    parent_pid = parents[0][0]
    dash_pid = dashes[0][0]
    rec["restart_processes_before"] = {
        "start_script_pid": parent_pid,
        "dashboard_pid": dash_pid,
        "ros_nodes": ros_nodes,
    }
    # Kill wrapper without running its EXIT cleanup, then replace only the dashboard process.
    t_kill = time.monotonic()
    os.kill(parent_pid, signal.SIGKILL)
    wait_for(lambda: not Path(f"/proc/{parent_pid}").exists(), timeout=3, interval=0.05)
    os.kill(dash_pid, signal.SIGTERM)
    wait_for(lambda: not Path(f"/proc/{dash_pid}").exists(), timeout=3, interval=0.05)
    # Also wait for port to become free.
    wait_for(lambda: _port_closed(), timeout=3, interval=0.05)
    env = dict(os.environ)
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    log = open(OUT / "dashboard_restart_8789.log", "wb")
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "connect.py"), "--port", "8789"],
        cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    log.close()
    new_dash_pid = proc.pid
    client.token = None
    def new_ready():
        try:
            st = client.state()
            rs = st.get("ros", {})
            return rs.get("connected") and all(rs.get("robots", {}).get(k, {}).get("odom_received") for k in ("R1", "R2"))
        except Exception:
            return False
    ok_new = wait_for(new_ready, timeout=8, interval=0.05)
    downtime_s = round(time.monotonic() - t_kill, 2)
    rec["restart_processes_after"] = {
        "start_script_pid": None,
        "new_dashboard_pid": new_dash_pid,
        "ros_nodes": {
            label: (pid if pid and ps_alive(pid) else None)
            for label, pid in ros_nodes.items()
        },
        "downtime_s": downtime_s,
    }
    if not ok_new:
        rec["failure_reasons"].append("new dashboard did not become ready within 8 s")
        save_result(rec)
        return rec
    st_after_restart = mon.poll()
    rec["post_restart_state"] = world_snapshot(st_after_restart)
    rec["post_restart_memory_active_mission"] = st_after_restart.get("mission_memory", {}).get("active_mission_id")
    # Wait for the in-flight mission to complete under the restarted backend.
    ok, st = mon.wait_terminal(timeout=120)
    errors = pose_errors(st, {"R1": ZONES["north"], "R2": ZONES["south"]})
    attach_execution(rec, mon, st, errors)
    mission_id = survey.get("mission_id")
    hist = {m.get("id"): m for m in st.get("mission_history", [])}
    rec["reconciled_mission_entry"] = hist.get(mission_id)
    rec["screenshots"] = capture_views(f"{sid}_after_restart", kinds=("gazebo", "rviz", "dashboard"))
    # Contextual follow-up after restart must use persisted destinations/memory.
    follow_before = world_snapshot(client.state())
    follow_plan = client.plan(TAMIL_EXCHANGE, "auto", "offline_presets")
    rec["post_restart_followup_plan"] = plan_brief(follow_plan)
    mon2 = Monitor(client)
    client.post("/api/approve", {"id": follow_plan["id"]})
    ok2, st2 = mon2.wait_terminal(timeout=150,
                                  mid_captures=[(4.0, "gazebo", f"{sid}_followup_mid_gazebo.png")])
    errs2 = pose_errors(st2, {"R1": ZONES["south"], "R2": ZONES["north"]})
    rec["post_restart_followup"] = {
        "command": TAMIL_EXCHANGE,
        "plan": plan_brief(follow_plan),
        "world_state_before": follow_before,
        "final_poses": {rid: [st2["ros"]["robots"][rid]["x"], st2["ros"]["robots"][rid]["y"]] for rid in ("R1", "R2")},
        "errors_m": errs2,
        "final_status": st2["ros"]["status"],
        "duration_s": round(time.monotonic() - mon2.t0, 2),
        "min_inter_robot_m": mon2.metrics()["min_inter_robot_m"],
        "trajectory_sample_count": len(mon2.samples),
        "trajectory": mon2.samples,
        "safety": mon2.metrics(),
        "screenshots": {"mid_gazebo": str(OUT / f"{sid}_followup_mid_gazebo.png")},
    }
    rec["post_restart_followup"]["screenshots"].update(capture_views(f"{sid}_followup_final", kinds=("gazebo", "rviz")))
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"in-flight mission after restart status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"in-flight mission final errors {errors} > 0.35 m")
    if not hist.get(mission_id) or hist[mission_id].get("status") != "completed":
        rec["failure_reasons"].append(f"reconciled mission entry not completed: {hist.get(mission_id)}")
    if follow_plan.get("mission_type") != "exchange_destinations":
        rec["failure_reasons"].append(f"post-restart follow-up type={follow_plan.get('mission_type')} != exchange_destinations")
    if not ok2 or st2["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"post-restart exchange status={st2['ros']['status']} ok={ok2}")
    if max(errs2.values()) > 0.35:
        rec["failure_reasons"].append(f"post-restart exchange errors {errs2} > 0.35 m")
    if any(not ps_alive(pid) for pid in ros_nodes.values() if pid):
        rec["failure_reasons"].append("one or more ROS/Gazebo node PIDs did not survive dashboard restart")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def scenario_S14(client):
    sid = "S14_cooperative_exploration"
    # Start from a clean survey at bases, then run divide-exploration from arbitrary positions.
    setup_base = ensure_at_bases(client)
    reset_ready(client)
    before = world_snapshot(client.state())
    cmd = "Divide the exploration area between the two robots."
    plan = client.plan(cmd, "en-IN", "offline_presets")
    rec = base_record(sid, "Cooperative area exploration divided between R1 and R2",
                      cmd, plan, before,
                      "offline_presets (deterministic exploration waypoints + live Gazebo execution)")
    rec["setup"] = setup_base
    mon = Monitor(client)
    client.post("/api/approve", {"id": plan["id"]})
    ok, st = mon.wait_terminal(timeout=180,
                               mid_captures=[(5.0, "gazebo", f"{sid}_mid_gazebo.png")])
    errors = pose_errors(st, {"R1": [10, 1], "R2": [10, 6]})
    attach_execution(rec, mon, st, errors, safety_min_robot=0.4)
    rec["screenshots"] = {"mid_gazebo": str(OUT / f"{sid}_mid_gazebo.png")}
    rec["screenshots"].update(capture_views(f"{sid}_final", kinds=("gazebo", "rviz")))
    if plan.get("mission_type") != "explore":
        rec["failure_reasons"].append(f"mission_type={plan.get('mission_type')} != explore")
    if not ok or st["ros"]["status"] != "Completed":
        rec["failure_reasons"].append(f"status={st['ros']['status']} ok={ok}")
    if max(errors.values()) > 0.35:
        rec["failure_reasons"].append(f"final errors {errors} > 0.35 m")
    rec["passed"] = not rec["failure_reasons"]
    save_result(rec)
    return rec


def ps_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _port_closed():
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", 8789)) != 0


SCENARIOS = {
    "S01": scenario_S01, "S02": scenario_S02, "S03": scenario_S03, "S04": scenario_S04,
    "S05": scenario_S05, "S06": scenario_S06, "S07": scenario_S07, "S08": scenario_S08,
    "S09": scenario_S09, "S10": scenario_S10, "S11": scenario_S11, "S12": scenario_S12,
    "S13": scenario_S13, "S14": scenario_S14,
}


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    keys = list(SCENARIOS) if args == ["all"] else args
    client = Client()
    for key in keys:
        fn = SCENARIOS.get(key)
        if not fn:
            print(f"Unknown scenario {key}", file=sys.stderr)
            return 2
        print(f"=== Running {key} ===", flush=True)
        try:
            rec = fn(client)
            if not rec.get("passed"):
                print("  failures:", rec.get("failure_reasons"), flush=True)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"SCENARIO {key} EXCEPTION: {exc}", flush=True)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
