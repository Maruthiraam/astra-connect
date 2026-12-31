"""Unit, integration, and regression tests for ASTRA Connect's agentic upgrade."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_planner import offline_reason_mission
from agent_tools import AgentToolbox
from connect import create_server
from mission import BASES, WALLS, ZONES, Fleet
from mission_memory import MissionMemory
from planner import (
    build_exchange_plan,
    build_undo_plan,
    cooperative_astar,
    select_robot_by_battery,
    select_robot_by_distance,
    validate_agent_plan,
)
from sarvam_client import Sarvam
from world_model import WorldModel


class TestWorldModelAndMemory(unittest.TestCase):
    def test_provenance_distinguishes_measured_simulated_and_unavailable(self):
        wm = WorldModel()
        fleet = Fleet()
        wm.update_from_state(fleet.snapshot(), None, None)
        d = wm.to_dict()
        self.assertEqual(d["authoritative_source"], "standalone")
        self.assertEqual(d["robots"]["R1"]["position"]["provenance"], "simulated")
        self.assertEqual(d["robots"]["R1"]["battery_level"]["provenance"], "unavailable")
        self.assertIsNone(d["robots"]["R1"]["battery_level"]["value"])

        # ROS 2 Gazebo measured telemetry
        ros = {
            "connected": True,
            "ever_connected": True,
            "safety_latched": False,
            "status": "Running",
            "obstacles": [],
            "robots": {
                "R1": {
                    "odom_received": True,
                    "x": 2.5,
                    "y": 1.0,
                    "yaw": 0.1,
                    "linear_vel": 0.42,
                    "angular_vel": 0.0,
                    "lidar_min": 1.8,
                    "goal": [10.0, 1.0],
                    "origin": [1.0, 1.0],
                    "phase": "outbound",
                    "status": "Moving",
                },
                "R2": {
                    "odom_received": True,
                    "x": 1.0,
                    "y": 6.0,
                    "yaw": 0.0,
                    "lidar_min": 2.2,
                    "goal": None,
                    "origin": [1.0, 6.0],
                    "phase": "idle",
                    "status": "Standby",
                },
            },
        }
        wm.update_from_state(fleet.snapshot(), ros, None)
        d2 = wm.to_dict()
        self.assertEqual(d2["authoritative_source"], "ros2_gazebo")
        self.assertEqual(d2["robots"]["R1"]["position"]["provenance"], "measured")
        self.assertEqual(d2["robots"]["R1"]["velocity"]["provenance"], "measured")
        self.assertEqual(d2["robots"]["R1"]["sensor_availability"]["lidar"], "measured")
        self.assertEqual(d2["robots"]["R1"]["battery_level"]["provenance"], "unavailable")

    def test_memory_persistence_and_ros_reconciliation(self):
        with tempfile.TemporaryDirectory() as td:
            mem_path = Path(td) / "mem.json"
            m1 = MissionMemory(storage_path=mem_path)
            mid = m1.record_proposal("Go north", "en-IN", {
                "objective": "Survey north",
                "mission_type": "survey",
                "selected_robots": ["R1"],
                "tasks": [{"task_id": "t1", "robot_id": "R1", "action": "navigate", "target": [10, 1]}],
            })
            m1.mark_approved(mid, {"tasks": [{"robot_id": "R1", "target": [10, 1]}]}, {"R1": None, "R2": None})
            m1.update_robot_destination("R2", [10, 6])

            # Simulate restart
            m2 = MissionMemory(storage_path=mem_path)
            self.assertEqual(m2.get_destination_for_robot("R1")["x"], 10.0)
            self.assertEqual(m2.get_destination_for_robot("R2")["y"], 6.0)
            m2.reconcile_with_live({"connected": True, "status": "Completed", "robots": {}})
            self.assertIsNone(m2.context_for_llm()["active_mission_id"])


class TestMultiRobotReasoningScenarios(unittest.TestCase):
    def _world_and_mem(self, r1_dest=(10, 1), r2_dest=(10, 6), bat1=None, bat2=None):
        wm = WorldModel()
        fleet = Fleet()
        mem = MissionMemory()
        if r1_dest:
            mem.update_robot_destination("R1", r1_dest)
        if r2_dest:
            mem.update_robot_destination("R2", r2_dest)
        wm.update_from_state(fleet.snapshot(), None, mem.snapshot())
        wsum = wm.summary_for_llm()
        if bat1 is not None:
            wsum["robots"]["R1"]["battery_percent"] = bat1
            wsum["robots"]["R1"]["battery_provenance"] = "measured"
        if bat2 is not None:
            wsum["robots"]["R2"]["battery_percent"] = bat2
            wsum["robots"]["R2"]["battery_provenance"] = "measured"
        return wsum, mem.context_for_llm(), mem.snapshot()

    def test_scenario_1_and_15_tamil_destination_exchange(self):
        """Original failing Tamil command must resolve R1->R2_dest and R2->R1_dest."""
        wsum, mctx, msnap = self._world_and_mem(r1_dest=(10, 1), r2_dest=(10, 6))
        tamil_cmd = "ஆர் 1, ஆர் 2-வோட டெஸ்டினேஷனுக்கு போகணும். ஆர் 2, ஆர் 1-ஓட டெஸ்டினேஷனுக்கு போகணும்."
        plan, det = offline_reason_mission(tamil_cmd, wsum, mctx, msnap, "auto")
        self.assertEqual(det, "ta-IN")
        self.assertEqual(plan["mission_type"], "exchange_destinations")
        self.assertEqual(plan["selected_robots"], ["R1", "R2"])
        targets = {t["robot_id"]: t["target"] for t in plan["tasks"]}
        self.assertEqual(targets["R1"], [10.0, 6.0])
        self.assertEqual(targets["R2"], [10.0, 1.0])

    def test_scenario_14_missing_destination_no_hallucination(self):
        wsum, mctx, msnap = self._world_and_mem(r1_dest=(10, 1), r2_dest=None)
        plan, _ = offline_reason_mission("Swap R1 and R2 destinations", wsum, mctx, msnap, "auto")
        self.assertEqual(plan["mission"], "none")
        self.assertEqual(plan["selected_robots"], [])

    def test_scenario_2_nearest_available_robot_to_north(self):
        wsum, mctx, msnap = self._world_and_mem()
        wsum["robots"]["R2"]["position"] = [9.0, 1.0]
        plan, _ = offline_reason_mission("Send the nearest available robot to the north", wsum, mctx, msnap, "auto")
        self.assertEqual(plan["selected_robots"], ["R2"])

    def test_scenario_3_battery_aware_and_unavailable_refusal(self):
        wsum, mctx, msnap = self._world_and_mem(bat1=None, bat2=None)
        plan_unavail, _ = offline_reason_mission("Send the robot with more battery to north", wsum, mctx, msnap, "auto")
        self.assertEqual(plan_unavail["mission"], "none")

        wsum2, mctx2, msnap2 = self._world_and_mem(bat1=42.0, bat2=88.0)
        plan_ok, _ = offline_reason_mission("Send the robot with more battery to north", wsum2, mctx2, msnap2, "auto")
        self.assertEqual(plan_ok["selected_robots"], ["R2"])

    def test_scenario_4_and_6_conditional_assist_and_failure_redistribution(self):
        wsum, mctx, msnap = self._world_and_mem()
        plan_assist, _ = offline_reason_mission("If R1 becomes blocked, send R2 to assist", wsum, mctx, msnap, "auto")
        self.assertEqual(plan_assist["tasks"][0]["condition"], "if_r1_blocked")
        plan_fail, _ = offline_reason_mission("If one robot fails, redistribute its unfinished tasks", wsum, mctx, msnap, "auto")
        self.assertEqual(plan_fail["tasks"][0]["condition"], "on_robot_failure")

    def test_scenario_5_cooperative_exploration(self):
        wsum, mctx, msnap = self._world_and_mem()
        plan, _ = offline_reason_mission("Divide the exploration area between both robots", wsum, mctx, msnap, "auto")
        self.assertEqual(plan["mission_type"], "explore")
        rids = {t["robot_id"] for t in plan["tasks"]}
        self.assertEqual(rids, {"R1", "R2"})

    def test_scenario_8_and_9_pause_r1_while_r2_continues_and_resume(self):
        fleet = Fleet()
        fleet.start({
            "mission": "survey",
            "zone": "all",
            "robot_count": 2,
            "robot_selection": "both",
            "return_to_origin": False,
            "summary": "Survey all",
        })
        fleet.tick()
        r2_pos_before = fleet.robots[1]["pos"]
        wsum, mctx, msnap = self._world_and_mem()
        pause_plan, _ = offline_reason_mission("Pause R1 while R2 continues", wsum, mctx, msnap, "auto")
        fleet.start(pause_plan)
        r1_pos_paused = fleet.robots[0]["pos"]
        fleet.tick()
        self.assertEqual(fleet.robots[0]["pos"], r1_pos_paused)
        self.assertNotEqual(fleet.robots[1]["pos"], r2_pos_before)
        fleet.start({"mission": "resume", "zone": "all", "robot_count": 0, "robot_selection": "active", "return_to_origin": False, "summary": "Resume"})
        fleet.tick()
        self.assertNotEqual(fleet.robots[0]["pos"], r1_pos_paused)

    def test_scenario_10_undo_previous_destination(self):
        mem = MissionMemory()
        mid = mem.record_proposal("Go north", "en-IN", {"objective": "Go north", "mission_type": "survey", "selected_robots": ["R1"], "tasks": []})
        mem.mark_approved(mid, {"tasks": [{"robot_id": "R1", "target": [10, 1]}]}, {"R1": {"x": 6, "y": 4, "label": "center"}, "R2": None})
        undo_plan = build_undo_plan(mem.snapshot(), "Undo")
        self.assertEqual(undo_plan["mission_type"], "undo")
        self.assertEqual(undo_plan["tasks"][0]["target"], [6.0, 4.0])

    def test_scenario_12_cooperative_astar_avoids_head_on_swap_collision(self):
        """Two robots swapping across a narrow corridor never occupy the same cell or swap edges."""
        positions = {"R1": (2, 3), "R2": (6, 3)}
        goals = {"R1": (6, 3), "R2": (2, 3)}
        paths = cooperative_astar(positions, goals, set(WALLS))
        p1, p2 = paths["R1"], paths["R2"]
        self.assertEqual(p1[-1], (6, 3))
        self.assertEqual(p2[-1], (2, 3))
        max_len = max(len(p1), len(p2))
        for t in range(max_len):
            c1 = p1[min(t, len(p1) - 1)]
            c2 = p2[min(t, len(p2) - 1)]
            self.assertNotEqual(c1, c2)
            if t > 0:
                prev1 = p1[min(t - 1, len(p1) - 1)]
                prev2 = p2[min(t - 1, len(p2) - 1)]
                self.assertFalse(c1 == prev2 and c2 == prev1)


class TestTaskSelectionSafety(unittest.TestCase):
    def test_moving_task_cannot_expand_single_robot_selection(self):
        plan = {'mission': 'survey', 'zone': 'north', 'robot_count': 1,
                'robot_selection': 'r1', 'return_to_origin': False, 'summary': 'R1 only',
                'tasks': [{'robot_id': 'R2', 'action': 'navigate', 'target': [10, 6]}]}
        for selected in (None, ['R1']):
            with self.subTest(selected=selected):
                candidate = dict(plan)
                if selected is not None:
                    candidate['selected_robots'] = selected
                with self.assertRaisesRegex(ValueError, 'approved selection'):
                    validate_agent_plan(candidate)
        plan['tasks'][0]['robot_id'] = 'R1'
        self.assertEqual(validate_agent_plan(plan)['tasks'][0]['robot_id'], 'R1')
        # Explicitly keeping the other robot still is not expanded motion.
        plan['tasks'].append({'robot_id': 'R2', 'action': 'hold', 'target': None})
        fleet = Fleet()
        fleet.start(validate_agent_plan(plan))
        self.assertEqual(fleet.active_robots, {'R1'})
        self.assertIsNone(fleet.robots[1]['goal'])


class TestSarvamToolCalling(unittest.TestCase):
    def test_bounded_tool_calling_resolves_tamil_exchange(self):
        wm = WorldModel()
        fleet = Fleet()
        mem = MissionMemory()
        mem.update_robot_destination("R1", [10, 1], [1, 1])
        mem.update_robot_destination("R2", [10, 6], [1, 6])
        wm.update_from_state(fleet.snapshot(), None, mem.snapshot())

        api = Sarvam("test-key")
        responses = [
            {
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "tool_calls": [{
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "coordinate_robots",
                                "arguments": json.dumps({
                                    "coordination_type": "exchange_destinations",
                                    "objective": "Swap R1 and R2 destinations",
                                    "summary": "ஆர் 1 மற்றும் ஆர் 2 இலக்குகள் மாற்றப்படும்.",
                                }),
                            },
                        }],
                    },
                }],
            },
            {
                "choices": [{
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "detected_language": "ta-IN",
                            "summary": "ஆர் 1 மற்றும் ஆர் 2 இலக்குகள் மாற்றப்படும்.",
                            "objective": "Exchange destinations between R1 and R2",
                            "explanation": "Snapshotted both destinations before swapping.",
                        }),
                    },
                }],
            },
        ]
        with patch.object(api, "call", side_effect=responses):
            plan, det = api.reason_mission(
                "ஆர் 1, ஆர் 2-வோட டெஸ்டினேஷனுக்கு போகணும். ஆர் 2, ஆர் 1-ஓட டெஸ்டினேஷனுக்கு போகணும்.",
                wm.summary_for_llm(),
                mem.context_for_llm(),
                mem.snapshot(),
                "auto",
            )
        self.assertEqual(det, "ta-IN")
        self.assertEqual(plan["mission_type"], "exchange_destinations")
        targets = {t["robot_id"]: t["target"] for t in plan["tasks"]}
        self.assertEqual(targets["R1"], [10.0, 6.0])
        self.assertEqual(targets["R2"], [10.0, 1.0])


if __name__ == "__main__":
    unittest.main()
