"""Deterministic, simulation-only fleet controller."""
import heapq, threading, time
W,H=12,8
WALLS={(4,0),(4,1),(4,2),(4,4),(4,5),(4,6),(7,1),(7,2),(7,3),(7,5),(7,6)}
BASES=((1,1),(1,6))
ZONES={"north":(10,1),"south":(10,6),"center":(6,4)}
KINDS={"survey","round_trip","return","hold","none"}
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

def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={"mission","zone","summary"}: raise ValueError("Invalid mission structure.")
    if not isinstance(plan["mission"],str) or plan["mission"] not in KINDS: raise ValueError("Unsupported mission.")
    if not isinstance(plan["zone"],str) or plan["zone"] not in {"all",*ZONES}: raise ValueError("Unsupported zone.")
    if plan["mission"] in {"return","hold","none"} and plan["zone"]!="all": raise ValueError("This mission requires zone all.")
    if not isinstance(plan["summary"],str) or not plan["summary"].strip() or len(plan["summary"])>1000: raise ValueError("Invalid mission summary.")
    return dict(plan)

class Fleet:
    def __init__(self):
        self.lock=threading.RLock()
        self.reset()
    def reset(self):
        with self.lock:
            self.blocks=set(WALLS); self.robots=[{"id":"R1","role":"Scout","pos":BASES[0],"goal":None,"status":"Standby","path":[],"steps":0},{"id":"R2","role":"Support","pos":BASES[1],"goal":None,"status":"Standby","path":[],"steps":0}]
            for r in self.robots: r.update(origin=r["pos"],phase="idle")
            self.events=[]; self.status="Ready"; self.mission=None; self.replans=0; self.seq=0; self.log("Fleet initialized. Simulation only.")
    def log(self,msg):
        self.seq+=1; self.events.append({"id":self.seq,"time":time.time(),"message":msg}); self.events=self.events[-100:]
    def start(self,plan):
        plan=validate(plan)
        with self.lock:
            if plan["mission"]=="none": raise ValueError("No executable mission proposed.")
            self.mission=plan
            for r in self.robots: r.update(goal=None,path=[],status="Standby",origin=r["pos"],phase="idle")
            if plan["mission"]=="hold":
                self.status="Held"; self.log("Both robots holding position."); return
            if plan["mission"]=="return":
                goals=list(BASES)
            else:
                zone=plan["zone"]
                if zone=="all": goals=[ZONES["north"],ZONES["south"]]
                else:
                    goal=ZONES[zone]
                    # Assign closest reachable robot; the other becomes standby.
                    distances=[astar(r["pos"],goal,self.blocks) for r in self.robots]
                    choices=[i for i,d in enumerate(distances) if d]
                    # Keep an assignment even if currently unreachable, so resume can retry.
                    idx=min(choices,key=lambda i: len(distances[i])) if choices else min(range(len(self.robots)),key=lambda i: abs(self.robots[i]["pos"][0]-goal[0])+abs(self.robots[i]["pos"][1]-goal[1]))
                    goals=[None,None]; goals[idx]=goal
            for i,g in enumerate(goals):
                r=self.robots[i]
                if g is not None: r.update(goal=g,status="Assigned",phase="returning" if plan["mission"]=="return" else "outbound")
                self.log(f"{r['id']} assigned {g if g is not None else 'standby'}.")
            self.status="Running"; self.log("Approved mission started.")
    def pause(self):
        with self.lock:
            if self.status=="Running": self.status="Paused"; self.log("Operator paused motion.")
    def resume(self):
        with self.lock:
            if self.status in {"Paused","Blocked"} and any(r["goal"] is not None and r["phase"]!="done" for r in self.robots):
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
                if r["pos"]==r["goal"]: self.arrive(r)
            pending=[r for r in self.robots if r["goal"] is not None and r["phase"]!="done"]
            if not pending:
                self.status="Completed"
                self.log("Round trip completed. All assigned destinations visited and mission origins reached." if self.mission["mission"]=="round_trip" else "Mission completed. All assigned waypoints reached.")
            elif not moved: self.status="Blocked"; self.log("No collision-free movement; fleet stopped.")
    def snapshot(self):
        with self.lock:
            import copy
            return copy.deepcopy({"width":W,"height":H,"walls":sorted(self.blocks),"bases":BASES,"zones":ZONES,"robots":self.robots,"status":self.status,"mission":self.mission,"replans":self.replans,"events":self.events})
