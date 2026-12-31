"""Deterministic multi-robot mission planner & cooperative pathfinding.

Handles destination exchange (with atomic pre-modification snapshotting),
cooperative space-time A* collision avoidance, deadlock recovery,
battery-aware selection (when real/simulated battery exists), cooperative
exploration, conditional/assist tasks, and safe compensating undo.
"""
import heapq
from typing import Any, Dict, List, Optional, Set, Tuple

from mission import BASES, H, ROBOT_IDS, WALLS, W, ZONES, astar, validate

VALID_MISSION_TYPES = {
    "survey",
    "round_trip",
    "return",
    "return_origin",
    "exchange_destinations",
    "custom_goals",
    "sequential",
    "conditional",
    "explore",
    "assist",
    "undo",
    "pause",
    "hold",
    "resume",
    "replan",
    "cancel",
    "none",
}


def _to_cell(pos: Any) -> Tuple[int, int]:
    return (
        max(0, min(W - 1, int(round(float(pos[0]))))),
        max(0, min(H - 1, int(round(float(pos[1]))))),
    )


def cooperative_astar(
    positions: Dict[str, Tuple[int, int]],
    goals: Dict[str, Tuple[int, int]],
    blocks: Set[Tuple[int, int]],
    priority_order: Tuple[str, ...] = ("R1", "R2"),
    max_time: int = 45,
) -> Dict[str, List[Tuple[int, int]]]:
    """Plan vertex- and edge-swap-collision-free paths using prioritized space-time A*.

    Falls back to independent A* if a joint space-time solution exceeds max_time.
    """
    reservations_v: Set[Tuple[int, int, int]] = set()  # (x, y, t)
    reservations_e: Set[Tuple[Tuple[int, int], Tuple[int, int], int]] = set()  # (from, to, t)
    paths: Dict[str, List[Tuple[int, int]]] = {}
    static_blocks = set(blocks)

    for rid in priority_order:
        if rid not in goals or goals[rid] is None:
            pos = _to_cell(positions[rid])
            paths[rid] = [pos]
            for t in range(max_time + 1):
                reservations_v.add((pos[0], pos[1], t))
            continue

        start = _to_cell(positions[rid])
        goal = _to_cell(goals[rid])
        if goal in static_blocks:
            paths[rid] = []
            continue

        path = _spacetime_astar(start, goal, static_blocks - {start}, reservations_v, reservations_e, max_time)
        if not path:
            # Fallback to spatial A* if space-time search cannot resolve within horizon
            path = astar(start, goal, static_blocks)
        paths[rid] = path
        if path:
            for t, cell in enumerate(path):
                reservations_v.add((cell[0], cell[1], t))
                if t > 0:
                    reservations_e.add((path[t - 1], cell, t))
            last = path[-1]
            for t in range(len(path), max_time + 1):
                reservations_v.add((last[0], last[1], t))

    return paths


def _spacetime_astar(
    start: Tuple[int, int],
    goal: Tuple[int, int],
    blocks: Set[Tuple[int, int]],
    res_v: Set[Tuple[int, int, int]],
    res_e: Set[Tuple[Tuple[int, int], Tuple[int, int], int]],
    max_time: int,
) -> List[Tuple[int, int]]:
    q: List[Tuple[int, int, int, Tuple[int, int]]] = [(abs(goal[0] - start[0]) + abs(goal[1] - start[1]), 0, 0, start)]
    cost: Dict[Tuple[int, int, int], int] = {(start[0], start[1], 0): 0}
    parent: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
    moves = ((1, 0), (0, 1), (-1, 0), (0, -1), (0, 0))  # include wait

    while q:
        _, g, t, p = heapq.heappop(q)
        if p == goal:
            out = [p]
            cur = (p[0], p[1], t)
            while cur in parent:
                cur = parent[cur]
                out.append((cur[0], cur[1]))
            out.reverse()
            return out
        if t >= max_time:
            continue
        nt = t + 1
        for dx, dy in moves:
            n = (p[0] + dx, p[1] + dy)
            if not (0 <= n[0] < W and 0 <= n[1] < H):
                continue
            if n != start and n in blocks:
                continue
            if (n[0], n[1], nt) in res_v:
                continue
            if (n, p, nt) in res_e:  # edge-swap collision
                continue
            state = (n[0], n[1], nt)
            ng = g + 1
            if ng < cost.get(state, 10**9):
                cost[state] = ng
                parent[state] = (p[0], p[1], t)
                h = abs(goal[0] - n[0]) + abs(goal[1] - n[1])
                heapq.heappush(q, (ng + h, ng, nt, n))
    return []


def find_yield_cell(
    pos: Tuple[int, int],
    other_pos: Tuple[int, int],
    other_next: Optional[Tuple[int, int]],
    blocks: Set[Tuple[int, int]],
) -> Optional[Tuple[int, int]]:
    """Find an adjacent free cell to resolve head-on deadlock."""
    forbidden = set(blocks) | {other_pos}
    if other_next is not None:
        forbidden.add(other_next)
    candidates = []
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        n = (pos[0] + dx, pos[1] + dy)
        if 0 <= n[0] < W and 0 <= n[1] < H and n not in forbidden:
            candidates.append(n)
    return candidates[0] if candidates else None


def select_robot_by_distance(
    zone_or_coord: Any,
    world_state: Dict[str, Any],
    blocks: Set[Tuple[int, int]],
    available_only: bool = True,
) -> Tuple[Optional[str], str]:
    """Select nearest reachable robot deterministically."""
    goal = tuple(ZONES[zone_or_coord]) if isinstance(zone_or_coord, str) and zone_or_coord in ZONES else _to_cell(zone_or_coord)
    robots = world_state.get("robots", {})
    candidates = []
    for rid in ROBOT_IDS:
        r = robots.get(rid, {})
        st = r.get("states", {})
        if available_only and (st.get("emergency_stop") or r.get("connection_status") == "disconnected"):
            continue
        pos = _to_cell(r.get("position", BASES[0 if rid == "R1" else 1]))
        path = astar(pos, goal, blocks)
        dist = len(path) - 1 if path else 10**6 + abs(pos[0] - goal[0]) + abs(pos[1] - goal[1])
        candidates.append((dist, rid, bool(path), pos))
    if not candidates:
        return None, "No available robot can execute the mission."
    candidates.sort(key=lambda item: (item[0], item[1]))
    best_dist, best_id, has_path, best_pos = candidates[0]
    if has_path:
        return best_id, f"Selected {best_id} at {best_pos} (shortest reachable A* distance: {best_dist} steps to {goal})."
    return best_id, f"Selected {best_id} at {best_pos} (nearest Manhattan fallback; direct path currently blocked)."


def select_robot_by_battery(world_state: Dict[str, Any]) -> Tuple[Optional[str], str]:
    """Select robot with highest valid battery level; refuse if battery telemetry is unavailable."""
    robots = world_state.get("robots", {})
    valid = []
    for rid in ROBOT_IDS:
        r = robots.get(rid, {})
        bat = r.get("battery_percent")
        prov = r.get("battery_provenance", "unavailable")
        if bat is None or prov == "unavailable":
            return None, f"Battery telemetry is unavailable for {rid}; cannot select by battery without real data."
        valid.append((float(bat), rid))
    valid.sort(key=lambda item: (-item[0], item[1]))
    best_bat, best_id = valid[0]
    return best_id, f"Selected {best_id} with higher measured battery ({best_bat:.1f}%)."


def build_exchange_plan(
    world_state: Dict[str, Any],
    memory_context: Dict[str, Any],
    summary: str,
    objective: str = "Exchange destinations between R1 and R2",
) -> Dict[str, Any]:
    """Snapshot both robots' destinations before creating an atomic swap plan."""
    mem_robots = memory_context.get("robots", {})
    world_robots = world_state.get("robots", {})

    def _resolve_dest(rid: str) -> Optional[Dict[str, Any]]:
        wr = world_robots.get(rid, {})
        mr = mem_robots.get(rid, {})
        return (
            wr.get("current_destination")
            or mr.get("current_destination")
            or wr.get("previous_destination")
            or mr.get("previous_destination")
        )

    d1 = _resolve_dest("R1")
    d2 = _resolve_dest("R2")
    missing = []
    if d1 is None:
        missing.append("R1")
    if d2 is None:
        missing.append("R2")
    if missing:
        who = " and ".join(missing)
        return {
            "mission": "none",
            "mission_type": "none",
            "zone": "all",
            "robot_count": 0,
            "robot_selection": "none",
            "return_to_origin": False,
            "selected_robots": [],
            "objective": objective,
            "explanation": f"Cannot swap destinations because {who} has no current or previous destination.",
            "selection_rationale": "Clarification required before assigning coordinates.",
            "resolved_references": {"R1_destination": d1, "R2_destination": d2},
            "tasks": [],
            "summary": f"Clarification needed: {who} does not have an assigned or previous destination to swap.",
        }

    # Snapshot before modifying either robot
    t1_target = [d2["x"], d2["y"]]
    t2_target = [d1["x"], d1["y"]]
    return {
        "mission": "survey",
        "mission_type": "exchange_destinations",
        "zone": "all",
        "robot_count": 2,
        "robot_selection": "both",
        "return_to_origin": False,
        "selected_robots": ["R1", "R2"],
        "objective": objective,
        "explanation": "Snapshotted R1 and R2 destinations before swapping to prevent overwrite.",
        "selection_rationale": "Both R1 and R2 are required to exchange their snapshotted destinations.",
        "resolved_references": {
            "R1_new_target_from_R2": d2,
            "R2_new_target_from_R1": d1,
        },
        "tasks": [
            {
                "task_id": "swap_r1",
                "robot_id": "R1",
                "action": "navigate",
                "target": t1_target,
                "target_label": d2.get("label") or f"({t1_target[0]}, {t1_target[1]})",
                "depends_on": [],
                "condition": None,
                "return_after": False,
            },
            {
                "task_id": "swap_r2",
                "robot_id": "R2",
                "action": "navigate",
                "target": t2_target,
                "target_label": d1.get("label") or f"({t2_target[0]}, {t2_target[1]})",
                "depends_on": [],
                "condition": None,
                "return_after": False,
            },
        ],
        "summary": summary,
    }


def build_exploration_plan(
    world_state: Dict[str, Any],
    blocks: Set[Tuple[int, int]],
    summary: str,
) -> Dict[str, Any]:
    """Divide the arena into West/North (R1) and East/South (R2) exploration waypoints."""
    r1_waypoints = [[2, 1], [6, 1], [10, 1]]
    r2_waypoints = [[2, 6], [6, 4], [10, 6]]
    r1_valid = [wp for wp in r1_waypoints if tuple(wp) not in blocks]
    r2_valid = [wp for wp in r2_waypoints if tuple(wp) not in blocks]
    tasks = []
    prev_r1 = None
    for idx, wp in enumerate(r1_valid):
        tid = f"exp_r1_{idx+1}"
        tasks.append({
            "task_id": tid,
            "robot_id": "R1",
            "action": "explore",
            "target": wp,
            "target_label": f"sector_north_{idx+1}",
            "depends_on": [prev_r1] if prev_r1 else [],
            "condition": None,
            "return_after": False,
        })
        prev_r1 = tid
    prev_r2 = None
    for idx, wp in enumerate(r2_valid):
        tid = f"exp_r2_{idx+1}"
        tasks.append({
            "task_id": tid,
            "robot_id": "R2",
            "action": "explore",
            "target": wp,
            "target_label": f"sector_south_{idx+1}",
            "depends_on": [prev_r2] if prev_r2 else [],
            "condition": None,
            "return_after": False,
        })
        prev_r2 = tid

    return {
        "mission": "survey",
        "mission_type": "explore",
        "zone": "all",
        "robot_count": 2,
        "robot_selection": "both",
        "return_to_origin": False,
        "selected_robots": ["R1", "R2"],
        "objective": "Cooperative area exploration divided between R1 and R2",
        "explanation": "Partitioned arena into north/west corridor (R1) and center/south corridor (R2).",
        "selection_rationale": "R1 covers northern sector and R2 covers southern/central sector in parallel.",
        "resolved_references": {"R1_sector": r1_valid, "R2_sector": r2_valid},
        "tasks": tasks,
        "summary": summary,
    }


def build_undo_plan(memory_snapshot: Dict[str, Any], summary: str) -> Dict[str, Any]:
    """Build a safe compensating mission from the latest undo snapshot."""
    stack = memory_snapshot.get("undo_stack", [])
    if not stack:
        return {
            "mission": "none",
            "mission_type": "none",
            "zone": "all",
            "robot_count": 0,
            "robot_selection": "none",
            "return_to_origin": False,
            "selected_robots": [],
            "objective": "Undo previous destination assignment",
            "explanation": "No previous destination snapshot is available in mission memory.",
            "selection_rationale": "Cannot undo without a recorded prior assignment.",
            "resolved_references": {},
            "tasks": [],
            "summary": "No previous destination assignment is available to undo.",
        }
    snap = stack[-1]
    prev = snap.get("previous_destinations", {})
    tasks = []
    selected = []
    for rid in ROBOT_IDS:
        dest = prev.get(rid)
        if dest is not None:
            selected.append(rid)
            tasks.append({
                "task_id": f"undo_{rid.lower()}",
                "robot_id": rid,
                "action": "navigate",
                "target": [dest["x"], dest["y"]],
                "target_label": dest.get("label") or f"prior_({dest['x']},{dest['y']})",
                "depends_on": [],
                "condition": None,
                "return_after": False,
            })
    if not tasks:
        return {
            "mission": "hold",
            "mission_type": "undo",
            "zone": "all",
            "robot_count": 2,
            "robot_selection": "both",
            "return_to_origin": False,
            "selected_robots": ["R1", "R2"],
            "objective": "Undo previous destination by safely halting robots",
            "explanation": "Prior state had no active destination; issuing safe hold.",
            "selection_rationale": "Both robots return to standby.",
            "resolved_references": {"previous_destinations": prev},
            "tasks": [],
            "summary": summary,
        }
    rs = "both" if len(selected) == 2 else selected[0].lower()
    return {
        "mission": "survey",
        "mission_type": "undo",
        "zone": "all" if len(selected) == 2 else "center",
        "robot_count": len(selected),
        "robot_selection": rs,
        "return_to_origin": False,
        "selected_robots": selected,
        "objective": "Undo previous destination assignment via safe compensating mission",
        "explanation": "Restoring robots to their previously recorded destinations.",
        "selection_rationale": f"Compensating mission targets {', '.join(selected)}.",
        "resolved_references": {"previous_destinations": prev},
        "tasks": tasks,
        "summary": summary,
    }


def validate_agent_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Validate an agentic mission plan while preserving core safety invariants."""
    if not isinstance(plan, dict):
        raise ValueError("Invalid plan structure.")
    mtype = plan.get("mission_type") or plan.get("mission", "none")
    if mtype not in VALID_MISSION_TYPES:
        raise ValueError(f"Unsupported mission_type: {mtype}")

    # Validate the base mission fields through mission.validate()
    base_keys = {"mission", "zone", "robot_count", "robot_selection", "return_to_origin", "summary", "selected_robots"}
    base_part = {k: plan[k] for k in base_keys if k in plan}
    # For multi-robot custom tasks (exchange, custom_goals, explore, undo, assist, conditional),
    # ensure base_part satisfies mission.validate() invariants.
    if mtype in {"exchange_destinations", "custom_goals", "sequential", "conditional", "explore", "assist", "undo"}:
        if base_part.get("mission") not in {"survey", "round_trip", "hold"}:
            base_part["mission"] = "survey"
        if base_part.get("robot_count") == 2:
            base_part["zone"] = "all"
            base_part["robot_selection"] = "both"
    elif mtype == "cancel":
        base_part["mission"] = "hold"
        base_part["zone"] = "all"

    validated = validate(base_part)
    tasks = plan.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("tasks must be a list.")
    validated_tasks = []
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict):
            raise ValueError("Each task must be an object.")
        rid = str(t.get("robot_id", "")).upper()
        if rid not in ROBOT_IDS:
            raise ValueError(f"Invalid task robot_id: {rid}")
        selected = validated.get("selected_robots")
        if not selected:
            policy = validated["robot_selection"]
            selected = list(ROBOT_IDS) if policy == "both" else [policy.upper()] if policy in {"r1", "r2"} else []
        stationary_task = t.get("action") == "hold" or (validated["mission"] == "pause" and t.get("action") == "pause")
        if not stationary_task and rid not in selected:
            raise ValueError("Task robot is not in the resolved approved selection.")
        tgt = t.get("target")
        if tgt is not None:
            if not isinstance(tgt, (list, tuple)) or len(tgt) != 2:
                raise ValueError("Task target must be [x, y].")
            tx, ty = float(tgt[0]), float(tgt[1])
            if not (0 <= tx <= W - 1 and 0 <= ty <= H - 1):
                raise ValueError(f"Task target out of arena bounds: {tgt}")
            if _to_cell((tx, ty)) in WALLS:
                raise ValueError(f"Task target collides with static wall: {tgt}")
            tgt = [round(tx, 3), round(ty, 3)]
        validated_tasks.append({
            "task_id": str(t.get("task_id") or f"task_{idx+1}"),
            "robot_id": rid,
            "action": str(t.get("action") or "navigate"),
            "target": tgt,
            "target_label": t.get("target_label"),
            "depends_on": list(t.get("depends_on", [])),
            "condition": t.get("condition"),
            "return_after": bool(t.get("return_after", False)),
        })

    validated["mission_type"] = mtype
    validated["objective"] = str(plan.get("objective") or validated["summary"])[:300]
    validated["explanation"] = str(plan.get("explanation") or "")[:400]
    validated["selection_rationale"] = str(plan.get("selection_rationale") or "")[:300]
    validated["resolved_references"] = dict(plan.get("resolved_references") or {})
    validated["tasks"] = validated_tasks
    return validated
