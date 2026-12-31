"""Deterministic, simulation-only fleet controller."""
import copy, heapq, threading, time
W,H=12,8
WALLS={(4,0),(4,1),(4,2),(4,4),(4,5),(4,6),(7,1),(7,2),(7,3),(7,5),(7,6)}
BASES=((1,1),(1,6))
ZONES={"north":(10,1),"south":(10,6),"center":(6,4)}
KINDS={"survey","round_trip","return","return_origin","pause","hold","resume","replan","none"}
ZONE_ALL_ONLY={"return","return_origin","pause","hold","resume","replan","none"}
ROBOT_IDS=("R1","R2")
ROBOT_SELECTIONS={"nearest","r1","r2","both","active","none"}
MAX_TRAIL=200
MAX_REPLANS_PER_TASK=5
def _find_yield_cell(pos, other_pos, other_next, blocks):
    forbidden=set(blocks)|{other_pos}
    if other_next is not None: forbidden.add(other_next)
    for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):
        n=(pos[0]+dx,pos[1]+dy)
        if 0<=n[0]<W and 0<=n[1]<H and n not in forbidden:
            return n
    return None
def astar(start, goal, blocks):
    blocked=set(blocks)-{start}
    if goal in blocked: return []
    q=[(0,0,start)]; cost={start:0}; parent={}
    while q:
        _,g,p=heapq.heappop(q)
        if g!=cost[p]: continue
        if p==goal:
            path=[p]
            while p in parent: p=parent[p]; path.append(p)
            return list(reversed(path))
        for dx,dy in ((1,0),(0,1),(-1,0),(0,-1)):
            n=(p[0]+dx,p[1]+dy)
            if not(0<=n[0]<W and 0<=n[1]<H) or n in blocked: continue
            if g+1<cost.get(n,10**9):
                cost[n]=g+1; parent[n]=p
                heapq.heappush(q,(g+1+abs(goal[0]-n[0])+abs(goal[1]-n[1]),g+1,n))
    return []

def _default_robot_fields(kind, zone):
    if kind == "none":
        return 0, "none", False
    if kind in {"pause", "resume", "replan"}:
        return 0, "active", False
    if kind == "return_origin":
        return 0, "active", True
    if kind in {"return", "hold"}:
        return 2, "both", False
    if zone == "all":
        return 2, "both", kind == "round_trip"
    return 1, "nearest", kind == "round_trip"

def validate(plan):
    if not isinstance(plan,dict): raise ValueError("Invalid mission structure.")
    allowed_keys={"mission","zone","summary","robot_count","robot_selection","return_to_origin","selected_robots"}
    if not {"mission","zone","summary"}.issubset(plan) or not set(plan).issubset(allowed_keys):
        raise ValueError("Invalid mission structure.")
    kind=plan["mission"]; zone=plan["zone"]; summary=plan["summary"]
    if not isinstance(kind,str) or kind not in KINDS: raise ValueError("Unsupported mission.")
    if not isinstance(zone,str) or zone not in {"all",*ZONES}: raise ValueError("Unsupported zone.")
    if kind in ZONE_ALL_ONLY and zone!="all": raise ValueError("This mission requires zone all.")
    if not isinstance(summary,str) or not summary.strip() or len(summary)>1000: raise ValueError("Invalid mission summary.")

    def_count, def_sel, def_rto = _default_robot_fields(kind, zone)
    robot_count = plan["robot_count"] if "robot_count" in plan else def_count
    robot_selection = plan["robot_selection"] if "robot_selection" in plan else def_sel
    return_to_origin = plan["return_to_origin"] if "return_to_origin" in plan else def_rto

    if isinstance(robot_count,bool) or not isinstance(robot_count,int) or robot_count not in {0,1,2}:
        raise ValueError("Invalid robot_count.")
    if not isinstance(robot_selection,str) or robot_selection not in ROBOT_SELECTIONS:
        raise ValueError("Invalid robot_selection.")
    if not isinstance(return_to_origin,bool):
        raise ValueError("Invalid return_to_origin flag.")

    # Cross-field safety invariants (language-independent).
    if kind == "none":
        if robot_count != 0 or robot_selection != "none" or return_to_origin:
            raise ValueError("Clarification mission requires robot_count=0, robot_selection=none, return_to_origin=false.")
    else:
        if robot_selection == "none":
            raise ValueError("Executable mission cannot use robot_selection=none.")
        if kind in {"round_trip", "return_origin"} and not return_to_origin:
            raise ValueError("Round-trip and return-to-origin missions require return_to_origin=true.")
        if kind not in {"round_trip", "return_origin"} and return_to_origin:
            raise ValueError("Only round_trip and return_origin missions allow return_to_origin=true.")
        if robot_selection in {"r1", "r2", "nearest"} and robot_count != 1:
            raise ValueError("Single-robot selection requires robot_count=1.")
        if robot_selection == "both" and robot_count != 2:
            raise ValueError("Both-robot selection requires robot_count=2.")
        if robot_selection == "active":
            if robot_count != 0 or kind not in {"pause", "resume", "replan", "return_origin"}:
                raise ValueError("robot_selection=active requires robot_count=0 and a control/return_origin mission.")
        if kind in {"survey", "round_trip"}:
            if robot_count == 1 and zone == "all":
                raise ValueError("Clarification needed: specify which zone (north, south, or center) the single robot should visit.")
            if robot_count == 2 and zone != "all":
                raise ValueError("Both robots cannot share a single zone; specify one robot or zone 'all'.")
            if robot_count == 0:
                raise ValueError("Destination missions require robot_count 1 or 2.")
        if kind in {"return", "hold"} and robot_selection == "nearest":
            raise ValueError("Specify r1, r2, or both for return/hold missions.")
        if kind in {"pause", "resume", "replan"} and robot_selection not in {"active", "both", "r1", "r2"}:
            raise ValueError("Invalid robot selection for control mission.")

    out = {
        "mission": kind,
        "zone": zone,
        "robot_count": robot_count,
        "robot_selection": robot_selection,
        "return_to_origin": return_to_origin,
        "summary": summary,
    }
    if "selected_robots" in plan:
        sr = plan["selected_robots"]
        if not isinstance(sr, list) or len(sr) != len(set(sr)) or not all(x in ROBOT_IDS for x in sr):
            raise ValueError("Invalid selected_robots list.")
        if robot_selection == "r1" and sr != ["R1"]:
            raise ValueError("selected_robots must be ['R1'] for robot_selection=r1.")
        if robot_selection == "r2" and sr != ["R2"]:
            raise ValueError("selected_robots must be ['R2'] for robot_selection=r2.")
        if robot_selection == "both" and set(sr) != {"R1", "R2"}:
            raise ValueError("selected_robots must be ['R1', 'R2'] for robot_selection=both.")
        if robot_selection == "nearest" and len(sr) != 1:
            raise ValueError("selected_robots must contain exactly 1 robot for robot_selection=nearest.")
        if robot_selection == "none" and sr != []:
            raise ValueError("selected_robots must be empty for robot_selection=none.")
        out["selected_robots"] = list(sr)
    return out

def resolve_robot_ids(plan, positions, blocks=WALLS, active_ids=None):
    """Deterministically resolve concrete robot IDs independent of input language.

    Selection policy for robot_selection='nearest':
      1. Choose the robot with the shortest reachable A* path to ZONES[zone].
      2. Fallback to shortest Manhattan distance if no path is currently open.
      3. Tie-break deterministically in favor of R1.
    """
    base_keys={"mission","zone","robot_count","robot_selection","return_to_origin","summary","selected_robots"}
    plan = validate({k:plan[k] for k in base_keys if k in plan}) if isinstance(plan,dict) else validate(plan)
    sel = plan["robot_selection"]
    if sel == "none":
        return []
    if sel == "r1":
        return ["R1"]
    if sel == "r2":
        return ["R2"]
    if sel == "both":
        return ["R1", "R2"]
    if sel == "active":
        active = [rid for rid in ROBOT_IDS if rid in set(active_ids or [])]
        return active
    # sel == "nearest"
    goal = ZONES[plan["zone"]]
    best_id, best_len = None, 10**9
    for rid in ROBOT_IDS:
        pos = positions[rid]
        cell = (max(0, min(W - 1, int(round(pos[0])))), max(0, min(H - 1, int(round(pos[1])))))
        path = astar(cell, goal, blocks)
        if path and len(path) < best_len:
            best_len = len(path)
            best_id = rid
    if best_id is not None:
        return [best_id]
    return [min(ROBOT_IDS, key=lambda rid: abs(positions[rid][0] - goal[0]) + abs(positions[rid][1] - goal[1]))]

class Fleet:
    def __init__(self):
        self.lock=threading.RLock()
        self.reset()
    def reset(self):
        with self.lock:
            self.blocks=set(WALLS); self.robots=[{"id":"R1","role":"Scout","pos":BASES[0],"goal":None,"status":"Standby","path":[],"steps":0},{"id":"R2","role":"Support","pos":BASES[1],"goal":None,"status":"Standby","path":[],"steps":0}]
            for r in self.robots: r.update(origin=r["pos"],phase="idle",trail=[r["pos"]],paused=False,active_task_id=None,return_after=False,replan_attempts=0,stall_ticks=0)
            self.events=[]; self.status="Ready"; self.mission=None; self.has_origin=False; self.active_robots=set(); self.origin_robots=set(); self.mission_seq=0; self.replans=0; self.seq=0
            self.pending_tasks=[]; self.conditional_tasks=[]; self.completed_task_ids=set(); self.execution_stage="Idle"
            self.log("Fleet initialized. Simulation only.")
    def log(self,msg):
        self.seq+=1; self.events.append({"id":self.seq,"time":time.time(),"message":msg}); self.events=self.events[-100:]
    def _positions(self):
        return {r["id"]: r["pos"] for r in self.robots}
    def _choose_closest(self,goal):
        # Kept as helper; delegates to the unified deterministic policy (tie-break: R1).
        zone_name=next((k for k,v in ZONES.items() if v==goal),None)
        if zone_name is not None:
            rid=resolve_robot_ids({"mission":"survey","zone":zone_name,"robot_count":1,"robot_selection":"nearest","return_to_origin":False,"summary":"select"},self._positions(),self.blocks)[0]
            return 0 if rid=="R1" else 1
        distances=[astar(r["pos"],goal,self.blocks) for r in self.robots]
        choices=[i for i,d in enumerate(distances) if d]
        if choices:
            return min(choices,key=lambda i: len(distances[i]))
        return min(range(len(self.robots)),key=lambda i: abs(self.robots[i]["pos"][0]-goal[0])+abs(self.robots[i]["pos"][1]-goal[1]))
    def preview_assignments(self,plan,positions=None,blocks=None,active_ids=None):
        base_keys={"mission","zone","robot_count","robot_selection","return_to_origin","summary","selected_robots"}
        plan=validate({k:plan[k] for k in base_keys if k in plan}) if isinstance(plan,dict) else validate(plan)
        with self.lock:
            kind,zone=plan["mission"],plan["zone"]
            pos=positions if positions is not None else self._positions()
            blks=blocks if blocks is not None else self.blocks
            act=active_ids if active_ids is not None else ([r["id"] for r in self.robots if r["goal"] is not None and r["phase"]!="done"] or sorted(self.active_robots))
            selected=plan.get("selected_robots") or resolve_robot_ids(plan,pos,blks,act)
            if kind=="none": return "No executable mission. Clarify the request before trying again."
            if kind=="hold":
                if selected==["R1","R2"]:
                    return "Both robots stop immediately at their current positions; active assignments are cleared."
                other="R2" if selected==["R1"] else "R1"
                return f"{selected[0]} stops immediately at its current position; {other} keeps its current state."
            if kind=="pause": return "Pause active robots without dropping goals or captured origins; resume continues the mission."
            if kind=="return_origin":
                if not selected: return "No previous mission robot/origin is available; start a destination mission first."
                if positions is not None:
                    unselected=[rid for rid in ROBOT_IDS if rid not in selected]
                    extra=f"; {', '.join(unselected)} stays stationary" if unselected else ""
                    return f"{', '.join(selected)} → previously captured mission origin(s) (not fixed bases){extra}."
                if not self.has_origin: return "No previous mission origin is available; start a destination mission first."
                parts=[f"{r['id']} → captured mission origin {r['origin']}" if r["id"] in selected else f"{r['id']} → stays stationary" for r in self.robots]
                return "; ".join(parts)+" (not fixed bases)."
            if kind=="resume":
                pending=[r["id"] for r in self.robots if r["goal"] is not None and r["phase"]!="done"]
                if self.status in {"Paused","Blocked"} and pending:
                    return f"Resume active mission for {', '.join(pending)} from current positions."
                return "No paused or blocked mission is currently available to resume."
            if kind=="replan":
                pending=[r["id"] for r in self.robots if r["goal"] is not None and r["phase"]!="done"]
                if self.status in {"Running","Paused","Blocked"} and pending:
                    return f"Recompute obstacle-aware A* routes for {', '.join(pending)} without dropping goals."
                return "No active mission is currently available to replan."
            if kind=="return":
                parts=[f"{r['id']} → base {BASES[i]}" if r["id"] in selected else f"{r['id']} → stays stationary" for i,r in enumerate(self.robots)]
                return "; ".join(parts)+" (direct return, no outbound visit)."
            if zone=="all":
                parts=[f"R1 → north {ZONES['north']}",f"R2 → south {ZONES['south']}"]
            else:
                rid=selected[0]
                other="R2" if rid=="R1" else "R1"
                policy="nearest" if plan["robot_selection"]=="nearest" else "requested"
                parts=[f"{rid} ({policy}) → {zone} {ZONES[zone]}",f"{other} → standby (stays stationary)"]
            text="; ".join(parts)+"."
            if kind=="round_trip":
                text+=" Then each assigned robot returns to its position captured at approval."
            return text
    def _has_pending(self):
        return any(r["goal"] is not None and r["phase"]!="done" for r in self.robots)
    def replan(self):
        with self.lock:
            if self.status not in {"Running","Paused","Blocked"} or not self._has_pending():
                raise ValueError("No active mission to replan.")
            paused=self.status=="Paused"
            found=False
            for r in self.robots:
                if r["goal"] is None or r["phase"]=="done": continue
                occupied={o["pos"] for o in self.robots if o is not r}
                path=astar(r["pos"],r["goal"],self.blocks|occupied)
                r["path"]=path
                if len(path)>=2 or r["pos"]==r["goal"]:
                    found=True
                    if r["status"]=="Waiting: blocked": r["status"]="Assigned"
                else:
                    r["status"]="Waiting: blocked"
            if found:
                self.status="Paused" if paused else "Running"
                self.log("Operator triggered A* replan around current obstacles.")
            else:
                self.status="Paused" if paused else "Blocked"
                self.log("Replan attempted, but no collision-free route exists right now.")
    def estop(self):
        with self.lock:
            for r in self.robots:
                r.update(goal=None,path=[],phase="idle",status="Emergency stop")
            self.status="Held"
            self.active_robots.clear()
            self.mission={"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":False,"summary":"Emergency stop activated."}
            self.mission_seq+=1
            self.log("EMERGENCY STOP activated. All robots halted and assignments cleared.")
    def start(self,plan):
        raw_tasks=list(plan.get("tasks",[])) if isinstance(plan,dict) else []
        raw_refs=dict(plan.get("resolved_references",{})) if isinstance(plan,dict) else {}
        mtype=plan.get("mission_type") if isinstance(plan,dict) else None
        base_keys={"mission","zone","robot_count","robot_selection","return_to_origin","summary","selected_robots"}
        base_plan=validate({k:plan[k] for k in base_keys if k in plan}) if isinstance(plan,dict) else validate(plan)
        with self.lock:
            kind=base_plan["mission"]
            if kind=="none": raise ValueError("No executable mission proposed.")
            if kind=="pause":
                if self.status not in {"Running","Paused"} or not self._has_pending():
                    raise ValueError("No active mission to pause.")
                pause_target=raw_refs.get("pause_target")
                if pause_target in ROBOT_IDS:
                    for r in self.robots:
                        if r["id"]==pause_target:
                            r["paused"]=True; r["status"]="Paused"
                    self.mission_seq+=1
                    self.log(f"{pause_target} paused while other robot continues.")
                    return
                self.pause(); self.mission_seq+=1; return
            if kind=="return_origin" and not self.has_origin:
                raise ValueError("No captured mission origin; start a destination mission first.")
            if kind=="resume":
                if self.status not in {"Paused","Blocked"} and not any(r.get("paused") for r in self.robots):
                    raise ValueError("No paused or blocked mission to resume.")
                if not self._has_pending():
                    raise ValueError("No paused or blocked mission to resume.")
                for r in self.robots:
                    r["paused"]=False
                self.status="Running"; self.execution_stage="Executing"; self.mission_seq+=1; self.log("Approved resume command executed."); return
            if kind=="replan":
                self.replan(); self.mission_seq+=1; return
            selected=base_plan.get("selected_robots") or resolve_robot_ids(base_plan,self._positions(),self.blocks,sorted(self.origin_robots if kind=="return_origin" else self.active_robots))
            if kind=="hold":
                self.mission_seq+=1
                for r in self.robots:
                    if r["id"] in selected:
                        r.update(goal=None,path=[],phase="idle",status="Standby",paused=False,active_task_id=None,return_after=False)
                        self.active_robots.discard(r["id"])
                if not self._has_pending():
                    self.mission=base_plan
                    self.status="Held"
                    self.execution_stage="Held"
                self.log(f"{', '.join(selected)} holding position.")
                return
            if kind=="return_origin" and not selected:
                raise ValueError("No captured robot origin available; start a destination mission first.")
            self.mission=dict(base_plan,selected_robots=list(selected))
            if mtype: self.mission["mission_type"]=mtype
            self.mission_seq+=1
            for r in self.robots:
                origin=r["origin"] if kind=="return_origin" else r["pos"]
                r.update(goal=None,path=[],status="Standby",origin=origin,phase="idle",trail=[r["pos"]],paused=False,active_task_id=None,return_after=False,replan_attempts=0,stall_ticks=0)
            self.has_origin=True
            self.active_robots=set(selected)
            if kind!="return_origin":
                self.origin_robots=set(selected)
            self.pending_tasks=[]; self.conditional_tasks=[]; self.completed_task_ids=set()
            if raw_tasks:
                for t in raw_tasks:
                    tcopy=copy.deepcopy(t)
                    if tcopy.get("condition"):
                        self.conditional_tasks.append(tcopy)
                    else:
                        self.pending_tasks.append(tcopy)
                self._dispatch_ready_tasks()
                if not self._has_pending() and self.conditional_tasks:
                    self.execution_stage="Monitoring"
                    self.status="Running"
                else:
                    self.execution_stage="Executing"
                    self.status="Running"
                self.log(f"Approved mission started for {', '.join(selected)}.")
                return
            if kind=="return_origin":
                goals=[r["origin"] if r["id"] in selected else None for r in self.robots]
            elif kind=="return":
                goals=[BASES[i] if r["id"] in selected else None for i,r in enumerate(self.robots)]
            else:
                zone=base_plan["zone"]
                if zone=="all":
                    goals=[ZONES["north"],ZONES["south"]]
                else:
                    goals=[ZONES[zone] if r["id"] in selected else None for r in self.robots]
            for i,g in enumerate(goals):
                r=self.robots[i]
                if g is not None: r.update(goal=g,status="Assigned",phase="returning" if kind in {"return","return_origin"} else "outbound")
                self.log(f"{r['id']} assigned {g if g is not None else 'standby'}.")
            self.execution_stage="Executing"
            self.status="Running"; self.log(f"Approved mission started for {', '.join(selected)}.")
    def _dispatch_ready_tasks(self):
        remaining=[]
        for t in self.pending_tasks:
            deps=set(t.get("depends_on",[]))
            if not deps.issubset(self.completed_task_ids):
                remaining.append(t); continue
            rid=t.get("robot_id")
            r=next((x for x in self.robots if x["id"]==rid),None)
            if t.get("action")=="hold":
                if t.get("task_id"): self.completed_task_ids.add(t["task_id"])
                if r:
                    r.update(goal=None,path=[],phase="idle",status="Standby")
                    self.active_robots.discard(rid)
                continue
            if r and r["goal"] is None and t.get("target") is not None:
                tgt=(max(0,min(W-1,int(round(t["target"][0])))),max(0,min(H-1,int(round(t["target"][1])))))
                r.update(goal=tgt,status="Assigned",phase="outbound",active_task_id=t.get("task_id"),return_after=bool(t.get("return_after",False)),replan_attempts=0,stall_ticks=0)
                self.active_robots.add(rid)
                self.log(f"{rid} assigned task {t.get('task_id')} -> {tgt}.")
            else:
                remaining.append(t)
        self.pending_tasks=remaining
    def pause(self):
        with self.lock:
            if self.status=="Running": self.status="Paused"; self.log("Operator paused motion.")
    def resume(self):
        with self.lock:
            if self.status in {"Paused","Blocked"} and self._has_pending():
                self.status="Running"; self.log("Operator resumed mission.")
    def block_ahead(self):
        with self.lock:
            if self.status!="Running": raise ValueError("Start a mission before injecting an obstacle.")
            protected=set(BASES)|set(ZONES.values())|{r["pos"] for r in self.robots}|{r["goal"] for r in self.robots}|{r["origin"] for r in self.robots}
            for r in self.robots:
                if r["goal"] is None or r["goal"]==r["pos"]: continue
                path=astar(r["pos"],r["goal"],self.blocks|{x["pos"] for x in self.robots if x is not r})
                for p in path[1:-1]:
                    if p not in protected and p not in self.blocks:
                        self.blocks.add(p); self.replans+=1
                        for robot in self.robots: robot["path"]=[]
                        self.log(f"Simulated obstacle detected at {p} (operator injected); A* replans on next tick."); return
            raise ValueError("No safe cell available for obstacle injection.")
    def arrive(self,r):
        r["path"]=[]
        self.log(f"{r['id']} reached {r['goal']} (simulated waypoint).")
        if ((self.mission and self.mission.get("mission")=="round_trip") or r.get("return_after")) and r["phase"]=="outbound":
            r.update(goal=r["origin"],phase="returning",status="Returning to origin")
            self.log(f"{r['id']} destination visited; returning to mission origin {r['origin']}.")
        else:
            tid=r.get("active_task_id")
            if tid:
                self.completed_task_ids.add(tid)
                r["active_task_id"]=None
            r.update(goal=None,phase="done",status="Arrived",return_after=False)
            self._dispatch_ready_tasks()
    def tick(self):
        with self.lock:
            if self.status!="Running": return
            moved=False
            planned_next={}
            for r in self.robots:
                if r["goal"] is None or r.get("paused"):
                    if r.get("paused"): r["status"]="Paused"
                    elif r["phase"]!="done": r["status"]="Standby"
                    continue
                if r["goal"]==r["pos"]:
                    if r["phase"]!="done": self.arrive(r); moved=True
                    continue
                occupied={o["pos"] for o in self.robots if o is not r}
                path=astar(r["pos"],r["goal"],self.blocks|occupied)
                if len(path)<2:
                    # Try planning ignoring other robot to check if other robot is the only blocker
                    raw_path=astar(r["pos"],r["goal"],self.blocks)
                    if len(raw_path)>=2:
                        planned_next[r["id"]]=raw_path[1]
                        r["path"]=raw_path
                    else:
                        r["path"]=[]
                        if r.get("replan_attempts",0)<MAX_REPLANS_PER_TASK:
                            r["replan_attempts"]=r.get("replan_attempts",0)+1
                        r["status"]="Waiting: blocked"
                        r["stall_ticks"]=r.get("stall_ticks",0)+1
                else:
                    r["path"]=path
                    planned_next[r["id"]]=path[1]

            # Collision & head-on edge-swap resolution
            r1,r2=self.robots[0],self.robots[1]
            n1,n2=planned_next.get("R1"),planned_next.get("R2")
            if n1 and n2 and ((n1==r2["pos"] and n2==r1["pos"]) or n1==n2):
                # R2 yields to free neighbor or waits while R1 proceeds
                ycell=_find_yield_cell(r2["pos"],r1["pos"],n1,self.blocks)
                if ycell is not None and n1==r2["pos"]:
                    planned_next["R2"]=ycell
                    self.log(f"Collision avoidance: R2 yielding to {ycell} for R1.")
                else:
                    planned_next.pop("R2",None)
                    r2["status"]="Yielding"

            for r in self.robots:
                nxt=planned_next.get(r["id"])
                if not nxt or r.get("paused"): continue
                occupied={o["pos"] for o in self.robots if o is not r}
                if nxt in occupied:
                    r["stall_ticks"]=r.get("stall_ticks",0)+1
                    continue
                r["pos"]=nxt
                if r["path"] and len(r["path"])>=2 and r["path"][1]==nxt:
                    r["path"]=r["path"][1:]
                r["steps"]+=1; r["stall_ticks"]=0; moved=True; r["status"]="Moving"
                r["trail"].append(r["pos"]); r["trail"]=r["trail"][-MAX_TRAIL:]
                if r["pos"]==r["goal"]: self.arrive(r)

            # Evaluate conditional assist/failover tasks if R1 is blocked
            if self.conditional_tasks and r1["status"]=="Waiting: blocked":
                activated=[]
                for ct in self.conditional_tasks:
                    if ct.get("condition") in ("if_r1_blocked","on_robot_failure"):
                        ct_ready=dict(ct,condition=None)
                        self.pending_tasks.append(ct_ready)
                        activated.append(ct)
                        self.log(f"Conditional recovery triggered: {ct.get('task_id')} for {ct.get('robot_id')}.")
                for ct in activated:
                    self.conditional_tasks.remove(ct)
                if activated:
                    self._dispatch_ready_tasks()

            pending=[r for r in self.robots if r["goal"] is not None and r["phase"]!="done"]
            if not pending and not self.pending_tasks:
                self.status="Completed"
                self.execution_stage="Completed"
                self.log("Round trip completed. All assigned destinations visited and mission origins reached." if (self.mission and self.mission.get("mission")=="round_trip") else "Mission completed. All assigned waypoints reached.")
            elif not moved and not any(r.get("paused") for r in self.robots) and not self.conditional_tasks:
                self.status="Blocked"
                self.execution_stage="Blocked"
                self.log("No collision-free movement; fleet stopped.")
    def snapshot(self):
        with self.lock:
            return copy.deepcopy({"width":W,"height":H,"walls":sorted(self.blocks),"static_walls":sorted(WALLS),"dynamic_obstacles":sorted(self.blocks-WALLS),"bases":BASES,"zones":ZONES,"robots":self.robots,"status":self.status,"execution_stage":self.execution_stage,"mission":self.mission,"mission_seq":self.mission_seq,"replans":self.replans,"events":self.events})
