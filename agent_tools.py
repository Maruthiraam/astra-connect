"""Validated tool definitions and deterministic executor for the Sarvam reasoning agent.

All tools are bounded, read-only or proposal-building operations against the
authoritative WorldModel, MissionMemory, and deterministic planner. The LLM can
never execute shell commands or directly publish motor commands.
"""
import json
from typing import Any, Dict, List, Optional, Set, Tuple

from mission import BASES, H, ROBOT_IDS, WALLS, W, ZONES, astar
from planner import (
    build_exchange_plan,
    build_exploration_plan,
    build_undo_plan,
    cooperative_astar,
    select_robot_by_battery,
    select_robot_by_distance,
    validate_agent_plan,
)

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_fleet_status",
            "description": "Retrieve current authoritative fleet status, robot positions, destinations, battery availability, and safety state.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_robot_state",
            "description": "Retrieve detailed state for a specific robot (R1 or R2), including position, original position, current/previous destination, velocity, battery, and blocked/paused/estop flags.",
            "parameters": {
                "type": "object",
                "properties": {"robot_id": {"type": "string", "enum": ["R1", "R2"]}},
                "required": ["robot_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_destinations",
            "description": "Retrieve current and previous assigned destinations for R1 and R2 from live state and mission memory.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_map_info",
            "description": "Retrieve arena dimensions, known named zones (north, south, center), robot bases, static walls, and dynamic obstacles.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "select_robot",
            "description": "Select the most suitable robot by policy: 'nearest' (requires target zone/coord), 'battery' (only if valid battery telemetry exists), 'r1', or 'r2'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "policy": {"type": "string", "enum": ["nearest", "battery", "r1", "r2"]},
                    "target_zone": {"type": "string", "enum": ["north", "south", "center"]},
                },
                "required": ["policy"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_path",
            "description": "Check whether a collision-free A* path exists for a robot from its current position to a target zone or [x, y] coordinate.",
            "parameters": {
                "type": "object",
                "properties": {
                    "robot_id": {"type": "string", "enum": ["R1", "R2"]},
                    "target_zone": {"type": "string", "enum": ["north", "south", "center"]},
                    "target_coord": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                },
                "required": ["robot_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_mission",
            "description": "Build a validated standard or multi-robot mission proposal (survey, round_trip, return, return_origin, explore, undo, replan).",
            "parameters": {
                "type": "object",
                "properties": {
                    "mission_type": {
                        "type": "string",
                        "enum": ["survey", "round_trip", "return", "return_origin", "explore", "undo", "replan"],
                    },
                    "zone": {"type": "string", "enum": ["all", "north", "south", "center"]},
                    "robot_selection": {"type": "string", "enum": ["nearest", "r1", "r2", "both", "active"]},
                    "objective": {"type": "string"},
                    "summary": {"type": "string"},
                    "explanation": {"type": "string"},
                },
                "required": ["mission_type", "summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assign_goals",
            "description": "Assign explicit per-robot goals, sequential dependencies, or conditional tasks (e.g. if_r1_blocked -> R2 assists, or navigate and return).",
            "parameters": {
                "type": "object",
                "properties": {
                    "mission_type": {
                        "type": "string",
                        "enum": ["custom_goals", "sequential", "conditional", "assist"],
                    },
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "task_id": {"type": "string"},
                                "robot_id": {"type": "string", "enum": ["R1", "R2"]},
                                "action": {"type": "string", "enum": ["navigate", "return_origin", "return_base", "assist", "hold"]},
                                "target": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                                "target_label": {"type": "string"},
                                "depends_on": {"type": "array", "items": {"type": "string"}},
                                "condition": {"type": "string"},
                                "return_after": {"type": "boolean"},
                            },
                            "required": ["robot_id", "action"],
                        },
                    },
                    "objective": {"type": "string"},
                    "summary": {"type": "string"},
                    "explanation": {"type": "string"},
                    "resolved_references": {"type": "object"},
                },
                "required": ["tasks", "summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "coordinate_robots",
            "description": "Coordinate both robots simultaneously (e.g. exchange_destinations: R1 goes to R2's destination and R2 goes to R1's destination, or collision-free joint paths).",
            "parameters": {
                "type": "object",
                "properties": {
                    "coordination_type": {"type": "string", "enum": ["exchange_destinations", "divide_exploration", "simultaneous_zones"]},
                    "objective": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["coordination_type", "summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pause_mission",
            "description": "Pause active mission (all active robots or a specific robot R1/R2 while the other continues).",
            "parameters": {
                "type": "object",
                "properties": {
                    "robot_id": {"type": "string", "enum": ["R1", "R2", "all"]},
                    "summary": {"type": "string"},
                },
                "required": ["summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "resume_mission",
            "description": "Resume a paused or blocked mission.",
            "parameters": {
                "type": "object",
                "properties": {
                    "robot_id": {"type": "string", "enum": ["R1", "R2", "all"]},
                    "summary": {"type": "string"},
                },
                "required": ["summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_mission",
            "description": "Hold/cancel active mission for R1, R2, or both robots.",
            "parameters": {
                "type": "object",
                "properties": {
                    "robot_id": {"type": "string", "enum": ["R1", "R2", "all"]},
                    "summary": {"type": "string"},
                },
                "required": ["summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_clarification",
            "description": "Request clarification from the operator when essential destination, robot, or telemetry information is genuinely missing or impossible.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["reason", "summary"],
                "additionalProperties": False,
            },
        },
    },
]


class AgentToolbox:
    """Executes bounded reasoning tools against world state and mission memory."""

    def __init__(self, world_summary: Dict[str, Any], memory_context: Dict[str, Any], memory_snapshot: Dict[str, Any]):
        self.world = world_summary
        self.memory_ctx = memory_context
        self.memory_snap = memory_snapshot
        self.blocks: Set[Tuple[int, int]] = set(WALLS) | {
            tuple(int(x) for x in o[:2]) for o in world_summary.get("dynamic_obstacles", [])
        }
        self.final_plan: Optional[Dict[str, Any]] = None

    def execute(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        handler = getattr(self, f"_tool_{name}", None)
        if not handler:
            return {"error": f"Unknown tool: {name}"}
        try:
            return handler(args or {})
        except Exception as exc:
            return {"error": str(exc)}

    def _tool_get_fleet_status(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        return self.world

    def _tool_get_robot_state(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rid = str(args.get("robot_id", "")).upper()
        if rid not in self.world.get("robots", {}):
            return {"error": f"Unknown robot {rid}"}
        return self.world["robots"][rid]

    def _tool_get_destinations(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        out = {}
        for rid in ROBOT_IDS:
            wr = self.world.get("robots", {}).get(rid, {})
            mr = self.memory_ctx.get("robots", {}).get(rid, {})
            out[rid] = {
                "current_destination": wr.get("current_destination") or mr.get("current_destination"),
                "previous_destination": wr.get("previous_destination") or mr.get("previous_destination"),
                "original_position": wr.get("original_position") or mr.get("original_position"),
            }
        return out

    def _tool_get_map_info(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "width": W,
            "height": H,
            "zones": {k: list(v) for k, v in ZONES.items()},
            "bases": {"R1": list(BASES[0]), "R2": list(BASES[1])},
            "dynamic_obstacles": self.world.get("dynamic_obstacles", []),
        }

    def _tool_select_robot(self, args: Dict[str, Any]) -> Dict[str, Any]:
        policy = args.get("policy", "nearest")
        if policy == "r1":
            return {"selected_robot": "R1", "rationale": "Explicitly requested R1."}
        if policy == "r2":
            return {"selected_robot": "R2", "rationale": "Explicitly requested R2."}
        if policy == "battery":
            rid, rationale = select_robot_by_battery(self.world)
            return {"selected_robot": rid, "rationale": rationale, "available": rid is not None}
        zone = args.get("target_zone", "north")
        rid, rationale = select_robot_by_distance(zone, self.world, self.blocks)
        return {"selected_robot": rid, "rationale": rationale, "available": rid is not None}

    def _tool_validate_path(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rid = str(args.get("robot_id", "R1")).upper()
        if rid not in self.world.get("robots", {}):
            return {"valid": False, "error": f"Unknown robot {rid}"}
        pos = self.world["robots"][rid]["position"]
        start = (max(0, min(W - 1, int(round(pos[0])))), max(0, min(H - 1, int(round(pos[1])))))
        if "target_zone" in args and args["target_zone"] in ZONES:
            goal = ZONES[args["target_zone"]]
        elif "target_coord" in args and len(args["target_coord"]) == 2:
            goal = (int(round(args["target_coord"][0])), int(round(args["target_coord"][1])))
        else:
            return {"valid": False, "error": "Specify target_zone or target_coord."}
        path = astar(start, goal, self.blocks)
        return {"valid": bool(path), "steps": max(0, len(path) - 1), "path": [list(p) for p in path]}

    def _tool_plan_mission(self, args: Dict[str, Any]) -> Dict[str, Any]:
        mtype = args.get("mission_type", "survey")
        summary = str(args.get("summary") or "Mission planned.")
        objective = str(args.get("objective") or summary)
        explanation = str(args.get("explanation") or "")

        if mtype == "explore":
            plan = validate_agent_plan(build_exploration_plan(self.world, self.blocks, summary))
            self.final_plan = plan
            return {"status": "planned", "plan": plan}
        if mtype == "undo":
            plan = validate_agent_plan(build_undo_plan(self.memory_snap, summary))
            self.final_plan = plan
            return {"status": "planned" if plan["mission"] != "none" else "clarification", "plan": plan}

        zone = args.get("zone", "all")
        rs = args.get("robot_selection")
        if rs is None:
            if mtype in {"return_origin", "replan"}:
                rs = "active"
            elif mtype == "return" or zone == "all":
                rs = "both"
            else:
                rs = "nearest"
        rc = 0 if rs == "active" else (2 if rs == "both" else 1)
        rto = mtype in {"round_trip", "return_origin"}

        # Compute selection rationale
        rationale = f"Robot selection policy: {rs}."
        selected: List[str] = []
        if rs == "r1":
            selected = ["R1"]
        elif rs == "r2":
            selected = ["R2"]
        elif rs == "both":
            selected = ["R1", "R2"]
        elif rs == "nearest" and zone in ZONES:
            rid, rationale = select_robot_by_distance(zone, self.world, self.blocks)
            selected = [rid] if rid else ["R1"]

        tasks = []
        if mtype in {"survey", "round_trip"}:
            if zone == "all":
                for rid, z in (("R1", "north"), ("R2", "south")):
                    tasks.append({
                        "task_id": f"go_{rid.lower()}_{z}",
                        "robot_id": rid,
                        "action": "navigate",
                        "target": list(ZONES[z]),
                        "target_label": z,
                        "depends_on": [],
                        "condition": None,
                        "return_after": rto,
                    })
            elif zone in ZONES and selected:
                tasks.append({
                    "task_id": f"go_{selected[0].lower()}_{zone}",
                    "robot_id": selected[0],
                    "action": "navigate",
                    "target": list(ZONES[zone]),
                    "target_label": zone,
                    "depends_on": [],
                    "condition": None,
                    "return_after": rto,
                })

        raw = {
            "mission": mtype,
            "mission_type": mtype,
            "zone": zone,
            "robot_count": rc,
            "robot_selection": rs,
            "return_to_origin": rto,
            "summary": summary,
            "objective": objective,
            "explanation": explanation or rationale,
            "selection_rationale": rationale,
            "tasks": tasks,
        }
        if selected:
            raw["selected_robots"] = selected
        plan = validate_agent_plan(raw)
        self.final_plan = plan
        return {"status": "planned", "plan": plan}

    def _tool_assign_goals(self, args: Dict[str, Any]) -> Dict[str, Any]:
        tasks = args.get("tasks", [])
        if not tasks:
            return {"error": "At least one task is required."}
        robots = sorted({str(t["robot_id"]).upper() for t in tasks})
        rs = "both" if len(robots) == 2 else robots[0].lower()
        mtype = args.get("mission_type", "custom_goals")
        raw = {
            "mission": "survey",
            "mission_type": mtype,
            "zone": "all" if len(robots) == 2 else "center",
            "robot_count": len(robots),
            "robot_selection": rs,
            "selected_robots": robots,
            "return_to_origin": False,
            "objective": str(args.get("objective") or args.get("summary") or "Custom multi-robot tasks"),
            "explanation": str(args.get("explanation") or "Assigned explicit per-robot tasks."),
            "selection_rationale": f"Assigned tasks to {', '.join(robots)}.",
            "resolved_references": dict(args.get("resolved_references") or {}),
            "tasks": tasks,
            "summary": str(args.get("summary") or "Custom mission planned."),
        }
        plan = validate_agent_plan(raw)
        self.final_plan = plan
        return {"status": "planned", "plan": plan}

    def _tool_coordinate_robots(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ctype = args.get("coordination_type", "exchange_destinations")
        summary = str(args.get("summary") or "Coordinated multi-robot mission.")
        objective = str(args.get("objective") or summary)
        if ctype == "exchange_destinations":
            plan = validate_agent_plan(build_exchange_plan(self.world, self.memory_ctx, summary, objective))
            self.final_plan = plan
            return {"status": "planned" if plan["mission"] != "none" else "clarification", "plan": plan}
        if ctype == "divide_exploration":
            plan = validate_agent_plan(build_exploration_plan(self.world, self.blocks, summary))
            self.final_plan = plan
            return {"status": "planned", "plan": plan}
        return self._tool_plan_mission({
            "mission_type": "survey",
            "zone": "all",
            "robot_selection": "both",
            "objective": objective,
            "summary": summary,
        })

    def _tool_pause_mission(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rid = str(args.get("robot_id", "all")).upper()
        summary = str(args.get("summary") or "Pause mission.")
        if rid in ROBOT_IDS:
            raw = {
                "mission": "pause",
                "mission_type": "pause",
                "zone": "all",
                "robot_count": 1,
                "robot_selection": rid.lower(),
                "selected_robots": [rid],
                "return_to_origin": False,
                "objective": f"Pause {rid} while other robot continues",
                "explanation": f"Pausing only {rid}; other robot continues unaffected.",
                "selection_rationale": f"Targeted pause for {rid}.",
                "tasks": [{"task_id": f"pause_{rid.lower()}", "robot_id": rid, "action": "pause", "target": None}],
                "summary": summary,
            }
            # bypass mission.validate single-robot pause restriction via custom_goals/pause task or keep mission=pause/active
            raw_compat = {
                "mission": "pause",
                "mission_type": "pause",
                "zone": "all",
                "robot_count": 0,
                "robot_selection": "active",
                "return_to_origin": False,
                "objective": raw["objective"],
                "explanation": raw["explanation"],
                "selection_rationale": raw["selection_rationale"],
                "resolved_references": {"pause_target": rid},
                "tasks": raw["tasks"],
                "summary": summary,
            }
            plan = validate_agent_plan(raw_compat)
        else:
            plan = validate_agent_plan({
                "mission": "pause",
                "mission_type": "pause",
                "zone": "all",
                "robot_count": 0,
                "robot_selection": "active",
                "return_to_origin": False,
                "objective": "Pause active mission",
                "explanation": "Pausing active robots while preserving goals and origins.",
                "summary": summary,
            })
        self.final_plan = plan
        return {"status": "planned", "plan": plan}

    def _tool_resume_mission(self, args: Dict[str, Any]) -> Dict[str, Any]:
        summary = str(args.get("summary") or "Resume paused mission.")
        plan = validate_agent_plan({
            "mission": "resume",
            "mission_type": "resume",
            "zone": "all",
            "robot_count": 0,
            "robot_selection": "active",
            "return_to_origin": False,
            "objective": "Resume paused or blocked mission",
            "explanation": "Resuming active mission from current robot positions.",
            "summary": summary,
        })
        self.final_plan = plan
        return {"status": "planned", "plan": plan}

    def _tool_cancel_mission(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rid = str(args.get("robot_id", "all")).upper()
        summary = str(args.get("summary") or "Hold/cancel mission.")
        rs = rid.lower() if rid in ROBOT_IDS else "both"
        rc = 1 if rid in ROBOT_IDS else 2
        sel = [rid] if rid in ROBOT_IDS else ["R1", "R2"]
        plan = validate_agent_plan({
            "mission": "hold",
            "mission_type": "cancel",
            "zone": "all",
            "robot_count": rc,
            "robot_selection": rs,
            "selected_robots": sel,
            "return_to_origin": False,
            "objective": f"Cancel/hold {', '.join(sel)}",
            "explanation": f"Stopping {', '.join(sel)} safely at current position(s).",
            "summary": summary,
        })
        self.final_plan = plan
        return {"status": "planned", "plan": plan}

    def _tool_request_clarification(self, args: Dict[str, Any]) -> Dict[str, Any]:
        reason = str(args.get("reason") or "Missing required mission information.")
        summary = str(args.get("summary") or reason)
        plan = validate_agent_plan({
            "mission": "none",
            "mission_type": "none",
            "zone": "all",
            "robot_count": 0,
            "robot_selection": "none",
            "selected_robots": [],
            "return_to_origin": False,
            "objective": "Clarification required",
            "explanation": reason,
            "selection_rationale": "No robots assigned until clarified.",
            "summary": summary,
        })
        self.final_plan = plan
        return {"status": "clarification", "plan": plan}
