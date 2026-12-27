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
    plan = validate(plan)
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
            for r in self.robots: r.update(origin=r["pos"],phase="idle",trail=[r["pos"]])
            self.events=[]; self.status="Ready"; self.mission=None; self.has_origin=False; self.active_robots=set(); self.origin_robots=set(); self.mission_seq=0; self.replans=0; self.seq=0; self.log("Fleet initialized. Simulation only.")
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
        plan=validate(plan)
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
        plan=validate(plan)
        with self.lock:
            kind=plan["mission"]
            if kind=="none": raise ValueError("No executable mission proposed.")
            if kind=="pause":
                if self.status not in {"Running","Paused"} or not self._has_pending():
                    raise ValueError("No active mission to pause.")
                self.pause(); self.mission_seq+=1; return
            if kind=="return_origin" and not self.has_origin:
                raise ValueError("No captured mission origin; start a destination mission first.")
            if kind=="resume":
                if self.status not in {"Paused","Blocked"} or not self._has_pending():
                    raise ValueError("No paused or blocked mission to resume.")
                self.status="Running"; self.mission_seq+=1; self.log("Approved resume command executed."); return
            if kind=="replan":
                self.replan(); self.mission_seq+=1; return
            selected=plan.get("selected_robots") or resolve_robot_ids(plan,self._positions(),self.blocks,sorted(self.origin_robots if kind=="return_origin" else self.active_robots))
            if kind=="hold":
                self.mission_seq+=1
                for r in self.robots:
                    if r["id"] in selected:
                        r.update(goal=None,path=[],phase="idle",status="Standby")
                        self.active_robots.discard(r["id"])
                if not self._has_pending():
                    self.mission=plan
                    self.status="Held"
                self.log(f"{', '.join(selected)} holding position.")
                return
            if kind=="return_origin" and not selected:
                raise ValueError("No captured robot origin available; start a destination mission first.")
            self.mission=dict(plan,selected_robots=list(selected)); self.mission_seq+=1
            for r in self.robots:
                origin=r["origin"] if kind=="return_origin" else r["pos"]
                r.update(goal=None,path=[],status="Standby",origin=origin,phase="idle",trail=[r["pos"]])
            self.has_origin=True
            self.active_robots=set(selected)
            if kind!="return_origin":
                self.origin_robots=set(selected)
            if kind=="return_origin":
                goals=[r["origin"] if r["id"] in selected else None for r in self.robots]
            elif kind=="return":
                goals=[BASES[i] if r["id"] in selected else None for i,r in enumerate(self.robots)]
            else:
                zone=plan["zone"]
                if zone=="all":
                    goals=[ZONES["north"],ZONES["south"]]
                else:
                    goals=[ZONES[zone] if r["id"] in selected else None for r in self.robots]
            for i,g in enumerate(goals):
                r=self.robots[i]
                if g is not None: r.update(goal=g,status="Assigned",phase="returning" if kind in {"return","return_origin"} else "outbound")
                self.log(f"{r['id']} assigned {g if g is not None else 'standby'}.")
            self.status="Running"; self.log(f"Approved mission started for {', '.join(selected)}.")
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
        if self.mission["mission"]=="round_trip" and r["phase"]=="outbound":
            r.update(goal=r["origin"],phase="returning",status="Returning to origin")
            self.log(f"{r['id']} destination visited; returning to mission origin {r['origin']}.")
        else:
            r.update(phase="done",status="Arrived")
    def tick(self):
        with self.lock:
            if self.status!="Running": return
            moved=False
            for r in self.robots:
                if r["goal"] is None: r["status"]="Standby"; continue
                if r["goal"]==r["pos"]:
                    if r["phase"]!="done": self.arrive(r); moved=True
                    continue
                occupied={o["pos"] for o in self.robots if o is not r}
                path=astar(r["pos"],r["goal"],self.blocks|occupied)
                r["path"]=path
                if len(path)<2: r["status"]="Waiting: blocked"; continue
                r["pos"]=path[1]; r["path"]=path[1:]; r["steps"]+=1; moved=True; r["status"]="Moving"
                r["trail"].append(r["pos"]); r["trail"]=r["trail"][-MAX_TRAIL:]
                if r["pos"]==r["goal"]: self.arrive(r)
            pending=[r for r in self.robots if r["goal"] is not None and r["phase"]!="done"]
            if not pending:
                self.status="Completed"
                self.log("Round trip completed. All assigned destinations visited and mission origins reached." if self.mission["mission"]=="round_trip" else "Mission completed. All assigned waypoints reached.")
            elif not moved: self.status="Blocked"; self.log("No collision-free movement; fleet stopped.")
    def snapshot(self):
        with self.lock:
            return copy.deepcopy({"width":W,"height":H,"walls":sorted(self.blocks),"static_walls":sorted(WALLS),"dynamic_obstacles":sorted(self.blocks-WALLS),"bases":BASES,"zones":ZONES,"robots":self.robots,"status":self.status,"mission":self.mission,"mission_seq":self.mission_seq,"replans":self.replans,"events":self.events})
