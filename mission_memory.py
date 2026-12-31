"""Persistent contextual mission memory for ASTRA Connect.

Survives consecutive commands and server restarts, tracks per-robot current and
previous destinations, supports safe compensating undo, and reconciles stored
state with live ROS 2 telemetry without inventing coordinates.
"""
import copy
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from mission import BASES, ROBOT_IDS, ZONES

VALID_MISSION_STATUSES = ("proposed", "approved", "executing", "completed", "failed", "cancelled")


def _norm_dest(dest: Optional[Any]) -> Optional[Dict[str, Any]]:
    if dest is None:
        return None
    if isinstance(dest, dict) and "x" in dest and "y" in dest:
        return {
            "x": round(float(dest["x"]), 3),
            "y": round(float(dest["y"]), 3),
            "label": dest.get("label"),
        }
    if isinstance(dest, (list, tuple)) and len(dest) >= 2:
        return {"x": round(float(dest[0]), 3), "y": round(float(dest[1]), 3), "label": None}
    return None


class MissionMemory:
    """Thread-safe structured mission memory with optional JSON persistence."""

    def __init__(self, storage_path: Optional[Path] = None, max_history: int = 50):
        self._lock = threading.RLock()
        self._storage_path = Path(storage_path) if storage_path else None
        self._max_history = max_history
        self._data: Dict[str, Any] = self._empty_state()
        if self._storage_path and self._storage_path.exists():
            self._load()

    def _empty_state(self) -> Dict[str, Any]:
        return {
            "active_mission_id": None,
            "last_instruction": None,
            "robots": {
                rid: {
                    "current_destination": None,
                    "previous_destination": None,
                    "original_position": None,
                    "completed_missions": [],
                }
                for rid in ROBOT_IDS
            },
            "mission_history": [],
            "conversation_history": [],
            "undo_stack": [],
        }

    def _load(self) -> None:
        try:
            raw = self._storage_path.read_text(encoding="utf-8")
            loaded = json.loads(raw)
            if isinstance(loaded, dict) and isinstance(loaded.get("robots"), dict):
                base = self._empty_state()
                for rid in ROBOT_IDS:
                    if rid in loaded["robots"] and isinstance(loaded["robots"][rid], dict):
                        rr = loaded["robots"][rid]
                        base["robots"][rid] = {
                            "current_destination": _norm_dest(rr.get("current_destination")),
                            "previous_destination": _norm_dest(rr.get("previous_destination")),
                            "original_position": _norm_dest(rr.get("original_position")),
                            "completed_missions": list(rr.get("completed_missions", []))[-20:],
                        }
                base["active_mission_id"] = loaded.get("active_mission_id")
                base["last_instruction"] = loaded.get("last_instruction")
                base["mission_history"] = list(loaded.get("mission_history", []))[-self._max_history :]
                base["conversation_history"] = list(loaded.get("conversation_history", []))[-20:]
                base["undo_stack"] = list(loaded.get("undo_stack", []))[-20:]
                self._data = base
        except (OSError, ValueError, TypeError):
            self._data = self._empty_state()

    def _save(self) -> None:
        if not self._storage_path:
            return
        try:
            tmp = self._storage_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._storage_path)
        except OSError:
            pass

    def reset(self, clear_history: bool = False) -> None:
        with self._lock:
            if clear_history:
                self._data = self._empty_state()
            else:
                self._data["active_mission_id"] = None
                for rid in ROBOT_IDS:
                    r = self._data["robots"][rid]
                    if r["current_destination"] is not None:
                        r["previous_destination"] = r["current_destination"]
                    r["current_destination"] = None
                    r["original_position"] = None
            self._save()

    def record_proposal(
        self,
        request: str,
        detected_language: str,
        plan: Dict[str, Any],
    ) -> str:
        """Record a proposed mission before operator approval."""
        with self._lock:
            mission_id = f"m_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
            entry = {
                "id": mission_id,
                "timestamp": time.time(),
                "request": request,
                "detected_language": detected_language,
                "objective": plan.get("objective") or plan.get("summary", ""),
                "mission_type": plan.get("mission_type") or plan.get("mission", "none"),
                "selected_robots": list(plan.get("selected_robots", [])),
                "resolved_references": copy.deepcopy(plan.get("resolved_references", {})),
                "tasks": copy.deepcopy(plan.get("tasks", [])),
                "status": "proposed",
                "outcome": None,
                "replan_count": 0,
            }
            self._data["mission_history"].append(entry)
            self._data["mission_history"] = self._data["mission_history"][-self._max_history :]
            self._data["last_instruction"] = {
                "request": request,
                "detected_language": detected_language,
                "mission_id": mission_id,
                "timestamp": entry["timestamp"],
            }
            self._data["conversation_history"].append({
                "request": request,
                "detected_language": detected_language,
                "objective": entry["objective"],
                "mission_id": mission_id,
                "status": "proposed",
            })
            self._data["conversation_history"] = self._data["conversation_history"][-20:]
            self._save()
            return mission_id

    def mark_approved(
        self,
        mission_id: Optional[str],
        plan: Dict[str, Any],
        pre_destinations: Dict[str, Any],
        pre_positions: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Mark mission approved/executing and push an undo snapshot of prior destinations."""
        with self._lock:
            mtype = plan.get("mission_type") or plan.get("mission") or ""
            # Snapshot prior destinations before modifying either robot's mission
            undo_entry = {
                "mission_id": mission_id,
                "timestamp": time.time(),
                "previous_destinations": {
                    rid: copy.deepcopy(
                        _norm_dest(pre_destinations.get(rid))
                        or self._data["robots"][rid]["current_destination"]
                        or self._data["robots"][rid]["previous_destination"]
                    )
                    for rid in ROBOT_IDS
                },
            }
            self._data["undo_stack"].append(undo_entry)
            self._data["undo_stack"] = self._data["undo_stack"][-20:]

            if mission_id:
                self._data["active_mission_id"] = mission_id
                self._update_entry(mission_id, status="executing")

            # Capture mission-start original positions for fresh destination missions
            fresh_destination = mtype in {
                "survey", "round_trip", "return", "exchange_destinations",
                "custom_goals", "sequential", "conditional", "explore",
                "assist", "undo",
            }
            if fresh_destination and pre_positions:
                for rid in ROBOT_IDS:
                    pos = _norm_dest(pre_positions.get(rid))
                    if pos is not None:
                        self._data["robots"][rid]["original_position"] = pos

            # Update per-robot destinations from explicit tasks, or derive them for
            # base survey/round_trip/return plans that carry no task list.
            targets: Dict[str, Dict[str, Any]] = {}
            for task in plan.get("tasks", []):
                if not isinstance(task, dict):
                    continue
                rid = task.get("robot_id")
                tgt = task.get("target")
                action = task.get("action") or "navigate"
                if rid not in ROBOT_IDS or tgt is None or task.get("condition"):
                    continue
                if action in {"hold", "pause"}:
                    continue
                targets[rid] = _norm_dest(tgt)

            if not targets:
                zone = plan.get("zone")
                selected = [rid for rid in plan.get("selected_robots", []) if rid in ROBOT_IDS]
                if mtype in {"survey", "round_trip"}:
                    if zone == "all":
                        targets = {
                            "R1": _norm_dest(ZONES["north"]),
                            "R2": _norm_dest(ZONES["south"]),
                        }
                    elif zone in ZONES and selected:
                        targets = {selected[0]: _norm_dest(ZONES[zone])}
                elif mtype == "return":
                    for rid in selected:
                        targets[rid] = _norm_dest(BASES[0 if rid == "R1" else 1])

            for rid, new_dest in targets.items():
                if new_dest is None:
                    continue
                r = self._data["robots"][rid]
                if r["current_destination"] is not None and r["current_destination"] != new_dest:
                    r["previous_destination"] = r["current_destination"]
                r["current_destination"] = new_dest
            self._save()

    def update_robot_destination(
        self,
        robot_id: str,
        destination: Optional[Any],
        origin: Optional[Any] = None,
    ) -> None:
        with self._lock:
            rid = robot_id.upper()
            if rid not in self._data["robots"]:
                return
            r = self._data["robots"][rid]
            new_dest = _norm_dest(destination)
            if new_dest is not None:
                if r["current_destination"] is not None and r["current_destination"] != new_dest:
                    r["previous_destination"] = r["current_destination"]
                r["current_destination"] = new_dest
            if origin is not None:
                r["original_position"] = _norm_dest(origin)
            self._save()

    def mark_status(self, mission_id: Optional[str], status: str, outcome: Optional[str] = None) -> None:
        if status not in VALID_MISSION_STATUSES:
            raise ValueError(f"Invalid mission status: {status}")
        with self._lock:
            target_id = mission_id or self._data.get("active_mission_id")
            if target_id:
                self._update_entry(target_id, status=status, outcome=outcome)
                if status in ("completed", "failed", "cancelled"):
                    if self._data.get("active_mission_id") == target_id:
                        self._data["active_mission_id"] = None
                    if status == "completed":
                        entry = self._find_entry(target_id)
                        if entry:
                            for rid in entry.get("selected_robots", []):
                                if rid in self._data["robots"]:
                                    comp = self._data["robots"][rid]["completed_missions"]
                                    if target_id not in comp:
                                        comp.append(target_id)
                                        self._data["robots"][rid]["completed_missions"] = comp[-20:]
            self._save()

    def record_replan(self, mission_id: Optional[str] = None) -> None:
        with self._lock:
            target_id = mission_id or self._data.get("active_mission_id")
            entry = self._find_entry(target_id) if target_id else None
            if entry is not None:
                entry["replan_count"] = int(entry.get("replan_count", 0)) + 1
                self._save()

    def get_undo_snapshot(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._data["undo_stack"]:
                return None
            return copy.deepcopy(self._data["undo_stack"][-1])

    def pop_undo_snapshot(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._data["undo_stack"]:
                return None
            snap = self._data["undo_stack"].pop()
            self._save()
            return snap

    def get_destination_for_robot(self, robot_id: str) -> Optional[Dict[str, Any]]:
        """Return current_destination if set, else previous_destination."""
        with self._lock:
            r = self._data["robots"].get(robot_id.upper())
            if not r:
                return None
            return copy.deepcopy(r["current_destination"] or r["previous_destination"])

    def reconcile_with_live(self, ros_status: Dict[str, Any]) -> None:
        """Reconcile persisted memory with live ROS 2 state after restart."""
        with self._lock:
            if not ros_status or not ros_status.get("connected"):
                return
            ros_robots = ros_status.get("robots", {})
            for rid in ROBOT_IDS:
                if rid not in ros_robots:
                    continue
                rr = ros_robots[rid]
                live_goal = _norm_dest(rr.get("goal"))
                live_origin = _norm_dest(rr.get("origin"))
                mem_r = self._data["robots"][rid]
                if live_goal is not None:
                    if mem_r["current_destination"] and mem_r["current_destination"] != live_goal:
                        mem_r["previous_destination"] = mem_r["current_destination"]
                    mem_r["current_destination"] = live_goal
                if live_origin is not None:
                    mem_r["original_position"] = live_origin
            # If ROS says Ready/Completed/Held, active_mission_id should not stay executing
            live_st = ros_status.get("status")
            if live_st in ("Ready", "Completed", "Held") and self._data.get("active_mission_id"):
                mapped = "completed" if live_st == "Completed" else "cancelled"
                self._update_entry(self._data["active_mission_id"], status=mapped, outcome=f"Reconciled with ROS state: {live_st}")
                self._data["active_mission_id"] = None
            self._save()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def context_for_llm(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy({
                "active_mission_id": self._data["active_mission_id"],
                "last_instruction": self._data["last_instruction"],
                "robots": self._data["robots"],
                "recent_missions": [
                    {
                        "id": m["id"],
                        "request": m["request"],
                        "objective": m["objective"],
                        "mission_type": m["mission_type"],
                        "selected_robots": m["selected_robots"],
                        "status": m["status"],
                        "outcome": m["outcome"],
                    }
                    for m in self._data["mission_history"][-5:]
                ],
                "has_undo_snapshot": bool(self._data["undo_stack"]),
            })

    def _find_entry(self, mission_id: str) -> Optional[Dict[str, Any]]:
        for entry in reversed(self._data["mission_history"]):
            if entry["id"] == mission_id:
                return entry
        return None

    def _update_entry(self, mission_id: str, **updates: Any) -> None:
        entry = self._find_entry(mission_id)
        if entry is not None:
            entry.update(updates)
