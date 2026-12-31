"""Bounded agentic reasoning orchestrator for ASTRA Connect.

Separates:
  1. Context-grounded reasoning (Sarvam 105B with tool calling, or offline semantic planner)
  2. Deterministic multi-robot planning (planner.py / mission.py)
  3. Safety & schema validation (validate_agent_plan)
"""
import re
import unicodedata
from typing import Any, Dict, Tuple

from agent_tools import AgentToolbox
from commands import demo_plan_auto
from mission import ROBOT_IDS, WALLS, ZONES
from planner import (
    build_exchange_plan,
    build_exploration_plan,
    build_undo_plan,
    select_robot_by_battery,
    select_robot_by_distance,
    validate_agent_plan,
)


def _detect_script_lang(text: str, hint: str = "auto") -> str:
    if hint not in (None, "", "auto", "unknown"):
        return hint
    for ch in text:
        cp = ord(ch)
        if 0x0B80 <= cp <= 0x0BFF:
            return "ta-IN"
        if 0x0900 <= cp <= 0x097F:
            return "hi-IN"
        if 0x0C80 <= cp <= 0x0CFF:
            return "kn-IN"
        if 0x0C00 <= cp <= 0x0C7F:
            return "te-IN"
        if 0x0D00 <= cp <= 0x0D7F:
            return "ml-IN"
    low = text.casefold()
    if any(w in low for w in ("ku ", "pakkam", "poi ", "thirumbi", "anuppu", "va ", "vaa ")):
        return "ta-IN"
    if any(w in low for w in ("jao", "jaake", "wapas", "aao", "roko", "bhejo")):
        return "hi-IN"
    return "en-IN"


def _mentions_r1(low: str) -> bool:
    return bool(re.search(r"\b(r1|robot\s*1)\b", low) or "ஆர் 1" in low or "ஆர்1" in low or "रोबोट 1" in low or "आर 1" in low)


def _mentions_r2(low: str) -> bool:
    return bool(re.search(r"\b(r2|robot\s*2)\b", low) or "ஆர் 2" in low or "ஆர்2" in low or "रोबोट 2" in low or "आर 2" in low)


def _detect_zone(low: str) -> str | None:
    if any(k in low for k in ("north", "வடக்கு", "vadakku", "उत्तर", "uttara", "ఉత్తర", "വടക്ക്")):
        return "north"
    if any(k in low for k in ("south", "தெற்கு", "therku", "दक्षिण", "dakshina", "దక్షిణ", "തെക്ക്")):
        return "south"
    if any(k in low for k in ("center", "centre", "மைய", "मध्य", "madhya", "మధ్య", "മധ്യ")):
        return "center"
    return None


def offline_reason_mission(
    request: str,
    world_summary: Dict[str, Any],
    memory_context: Dict[str, Any],
    memory_snapshot: Dict[str, Any],
    lang: str = "auto",
    preset_fn=None,
) -> Tuple[Dict[str, Any], str]:
    """Generalizable offline semantic reasoning fallback (used only in --demo / offline mode)."""
    norm = " ".join(unicodedata.normalize("NFC", request).strip().split())
    low = norm.casefold()
    det = _detect_script_lang(norm, lang)
    toolbox = AgentToolbox(world_summary, memory_context, memory_snapshot)

    has_r1 = _mentions_r1(low)
    has_r2 = _mentions_r2(low)
    zone = _detect_zone(low)

    # 0. Return to mission-start/original positions (before generic exchange/nearest)
    if any(k in low for k in (
        "where they originally started", "where they started", "original starting",
        "originally started", "original positions", "starting positions",
    )) and not any(k in low for k in ("pause", "resume", "swap", "exchange")):
        res = toolbox._tool_plan_mission({
            "mission_type": "return_origin",
            "zone": "all",
            "robot_selection": "both",
            "objective": "Return both robots to where they originally started",
            "summary": "Return both robots to their original starting positions.",
            "explanation": "Each robot returns to its captured mission-start origin without visiting another destination.",
        })
        return validate_agent_plan(res["plan"]), det

    # 1. Destination exchange / swap
    swap_terms = ("swap", "exchange", "interchange", "டெஸ்டினேஷன்", "பரிமாற", "बदल", "अदला")
    mutual_dest_ref = (
        (any(t in low for t in swap_terms) and any(k in low for k in ("destination", "destinations", "goal", "goals", "target", "targets", "டெஸ்டினேஷன்")))
        or (has_r1 and has_r2 and (
            any(t in low for t in swap_terms)
            or ("destination" in low and ("r1" in low or "r2" in low))
            or ("ஆர் 1" in low and "ஆர் 2" in low and "போக" in low)
        ))
    )
    if mutual_dest_ref:
        sequential = any(k in low for k in ("first", "finish", "before", "sequential", "after that"))
        plan = build_exchange_plan(
            world_summary,
            memory_context,
            summary="R1 and R2 will exchange their snapshotted destinations.",
            objective="Exchange destinations between R1 and R2",
        )
        if sequential and plan.get("mission") != "none":
            first = "R1"
            if (_mentions_r2(low) and re.search(r"(r2|robot\s*2|ஆர்\s*2)[^.\n]*(finish|first|before)", low)) or (
                "r2" in low and "r2 finish" in low
            ):
                first = "R2"
            elif (_mentions_r2(low) and not _mentions_r1(low)) or "second robot" in low:
                first = "R2"
            second = "R2" if first == "R1" else "R1"
            tasks = list(plan.get("tasks", []))
            first_task = next((t for t in tasks if t.get("robot_id") == first), None)
            second_task = next((t for t in tasks if t.get("robot_id") == second), None)
            if first_task and second_task:
                second_task = dict(second_task, depends_on=[first_task["task_id"]])
                plan = dict(plan)
                plan["tasks"] = [first_task, second_task]
                plan["mission_type"] = "sequential"
                plan["summary"] = f"Sequential destination exchange: {first} moves first, then {second} moves to {first}'s prior destination."
                plan["objective"] = f"Exchange destinations with {first} completing first"
                plan["explanation"] = f"{first} navigates to {second}'s destination first; {second} is dispatched only after {first} arrives."
        return validate_agent_plan(plan), det

    # 2b. Nearest robot to a zone while the other remains stationary
    if (any(k in low for k in ("nearest", "closest", "closer", "அருகிலுள்ள", "அருகில்"))
            and any(k in low for k in ("stationary", "keep the other", "other one stationary", "other robot stationary", "hold the other", "remain still"))
            and zone):
        rid, rationale = select_robot_by_distance(zone, world_summary, toolbox.blocks)
        if rid is None:
            return validate_agent_plan(toolbox._tool_request_clarification({"reason": rationale, "summary": rationale})["plan"]), det
        other = "R2" if rid == "R1" else "R1"
        other_pos = world_summary.get("robots", {}).get(other, {}).get("position") or [1, 1]
        res = toolbox._tool_assign_goals({
            "mission_type": "custom_goals",
            "objective": f"Send the robot closer to {zone} and keep the other stationary",
            "summary": f"{rid} is closer to {zone} and will navigate there while {other} remains stationary.",
            "explanation": rationale,
            "tasks": [
                {"task_id": "task_1", "robot_id": rid, "action": "navigate", "target": list(ZONES[zone]),
                 "target_label": zone, "depends_on": [], "condition": None, "return_after": False},
                {"task_id": "task_2", "robot_id": other, "action": "hold",
                 "target": [float(other_pos[0]), float(other_pos[1])], "target_label": "stationary",
                 "depends_on": [], "condition": None, "return_after": False},
            ],
        })
        return res["plan"], det

    # 2c. Conditional failover: if the first robot cannot reach its goal, other takes over
    if (("if the first robot" in low or "cannot reach" in low or "can't reach" in low
         or "unable to reach" in low or "if r1" in low or "if robot 1" in low)
            and any(k in low for k in ("remaining task", "other robot", "take over", "assign", "failover", "conditional"))):
        first = "R2" if _mentions_r2(low) and not _mentions_r1(low) else "R1"
        other = "R2" if first == "R1" else "R1"
        wr = world_summary.get("robots", {}).get(first, {})
        mr = memory_context.get("robots", {}).get(first, {})
        dest = (wr.get("current_destination") or mr.get("current_destination")
                or wr.get("previous_destination") or mr.get("previous_destination"))
        if dest is None:
            return validate_agent_plan(toolbox._tool_request_clarification({
                "reason": f"{first} has no active destination task to fail over.",
                "summary": f"Clarification needed: {first} has no destination task to reassign.",
            })["plan"]), det
        target = [float(dest["x"]), float(dest["y"])]
        condition = "if_r1_blocked" if first == "R1" else "on_robot_failure"
        res = toolbox._tool_assign_goals({
            "mission_type": "conditional",
            "objective": f"{first} attempts its task; {other} takes over if {first} cannot reach the goal",
            "summary": f"Assign {first} to {target}, with {other} automatically taking over the task if {first} fails or is blocked.",
            "explanation": f"Conditional failover: {first} navigates first; if blocked/failed, {other} is assigned the same target.",
            "tasks": [
                {"task_id": "task_primary", "robot_id": first, "action": "navigate", "target": target,
                 "target_label": dest.get("label") or "assigned_goal", "depends_on": [], "condition": None, "return_after": False},
                {"task_id": "task_failover", "robot_id": other, "action": "navigate", "target": target,
                 "target_label": "failover_target", "depends_on": [], "condition": condition, "return_after": False},
            ],
        })
        return res["plan"], det

    # 2. Battery-aware selection
    if any(k in low for k in ("battery", "charge", "பேட்டரி", "बैटरी")):
        rid, rationale = select_robot_by_battery(world_summary)
        if rid is None:
            return validate_agent_plan(toolbox._tool_request_clarification({
                "reason": rationale,
                "summary": rationale,
            })["plan"]), det
        target_zone = zone or "north"
        res = toolbox._tool_plan_mission({
            "mission_type": "survey",
            "zone": target_zone,
            "robot_selection": rid.lower(),
            "objective": f"Send {rid} (higher battery) to {target_zone}",
            "summary": f"{rid} selected for {target_zone}: {rationale}",
            "explanation": rationale,
        })
        return res["plan"], det

    # 3. Cooperative area exploration
    if any(k in low for k in ("divide", "split", "explor", "area", "பிரி", "विभाज", "खोज")):
        plan = build_exploration_plan(world_summary, toolbox.blocks, "Dividing exploration area between R1 and R2.")
        return validate_agent_plan(plan), det

    # 4. Conditional assist if R1 blocked
    if ("block" in low or "stuck" in low or "தடை" in low) and ("assist" in low or "help" in low or "r2" in low or "உதவி" in low):
        r1_dest = (world_summary.get("robots", {}).get("R1", {}).get("current_destination")
                   or memory_context.get("robots", {}).get("R1", {}).get("current_destination"))
        target = [r1_dest["x"], r1_dest["y"]] if r1_dest else list(ZONES["center"])
        res = toolbox._tool_assign_goals({
            "mission_type": "conditional",
            "objective": "Monitor R1 and dispatch R2 to assist if R1 becomes blocked",
            "explanation": "Conditional assist task: R2 activates when R1 reports blocked/stalled.",
            "tasks": [{
                "task_id": "assist_r2_on_r1_blocked",
                "robot_id": "R2",
                "action": "assist",
                "target": target,
                "target_label": "assist_R1",
                "depends_on": [],
                "condition": "if_r1_blocked",
                "return_after": False,
            }],
            "summary": "Configured conditional assist: R2 will assist if R1 becomes blocked.",
        })
        return res["plan"], det

    # 5. Failure redistribution
    if any(k in low for k in ("fail", "fails", "failed", "redistribute", "take over", "பழுது", "विफल")):
        res = toolbox._tool_assign_goals({
            "mission_type": "conditional",
            "objective": "Redistribute unfinished tasks if a robot fails",
            "explanation": "Watchdog monitors robot health and reassigns unfinished tasks to healthy robot.",
            "tasks": [{
                "task_id": "redistribute_on_failure",
                "robot_id": "R2",
                "action": "assist",
                "target": list(ZONES["north"]),
                "target_label": "failover_target",
                "depends_on": [],
                "condition": "on_robot_failure",
                "return_after": False,
            }],
            "summary": "Enabled automatic task redistribution on robot failure.",
        })
        return res["plan"], det

    # 6. Undo previous destination assignment
    if any(k in low for k in ("undo", "revert", "மீளப்பெறு", "पूर्ववत")):
        plan = build_undo_plan(memory_snapshot, "Undoing previous destination assignment via safe compensating mission.")
        return validate_agent_plan(plan), det

    # 7. Pause specific robot while other continues
    if any(k in low for k in ("pause", "இடைநிறுத்து", "रोको", "विराम")):
        pause_r1 = bool(re.search(r"(pause|இடைநிறுத்து|रोको|विराम)\s+(r1|robot\s*1|ஆர்\s*1)|(r1|robot\s*1|ஆர்\s*1)\s*(pause|இடைநிறுத்து|रोको|विराम)", low))
        pause_r2 = bool(re.search(r"(pause|இடைநிறுத்து|रोको|विराम)\s+(r2|robot\s*2|ஆர்\s*2)|(r2|robot\s*2|ஆர்\s*2)\s*(pause|இடைநிறுத்து|रोको|विराम)", low))
        if pause_r1 ^ pause_r2:
            rid = "R1" if pause_r1 else "R2"
            res = toolbox._tool_pause_mission({"robot_id": rid, "summary": f"Pausing {rid} while other robot continues."})
            return res["plan"], det
        if has_r1 ^ has_r2:
            rid = "R1" if has_r1 else "R2"
            res = toolbox._tool_pause_mission({"robot_id": rid, "summary": f"Pausing {rid} while other robot continues."})
            return res["plan"], det

    # 8. Nearest available robot to a zone
    if any(k in low for k in ("nearest", "closest", "அருகிலுள்ள", "निकटतम", "pass", "அருகில்")) and zone:
        rid, rationale = select_robot_by_distance(zone, world_summary, toolbox.blocks)
        if rid is None:
            return validate_agent_plan(toolbox._tool_request_clarification({"reason": rationale, "summary": rationale})["plan"]), det
        res = toolbox._tool_plan_mission({
            "mission_type": "round_trip" if any(k in low for k in ("return", "come back", "திரும்ப")) else "survey",
            "zone": zone,
            "robot_selection": "nearest",
            "objective": f"Send nearest available robot ({rid}) to {zone}",
            "summary": f"{rid} (nearest) assigned to {zone}.",
            "explanation": rationale,
        })
        return res["plan"], det

    # 9. Fallback to existing curated offline demo presets
    fn = preset_fn or demo_plan_auto
    base_plan, preset_det = fn(request, lang)
    enriched = dict(base_plan)
    enriched.setdefault("mission_type", base_plan["mission"])
    enriched.setdefault("objective", base_plan["summary"])
    enriched.setdefault("explanation", "Compiled from offline preset.")
    enriched.setdefault("selection_rationale", f"Policy: {base_plan['robot_selection']}")
    enriched.setdefault("resolved_references", {})
    enriched.setdefault("tasks", [])
    return validate_agent_plan(enriched), preset_det
