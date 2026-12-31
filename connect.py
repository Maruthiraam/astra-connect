import argparse,hmac,json,os,secrets,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from mission import Fleet, ZONES, WALLS, resolve_robot_ids
from commands import LANGS,TTS_LANGS,EXAMPLES,demo_plan,demo_plan_auto,lang_label
from sarvam_client import Sarvam, STT_LANGUAGES, text_value
from world_model import WorldModel
from mission_memory import MissionMemory
from agent_planner import offline_reason_mission
ROOT=Path(__file__).resolve().parent
STATUS_TEXT={
    "en-IN":{"Ready":"Fleet ready","Running":"Mission in progress","Paused":"Mission paused","Held":"Robots holding position","Completed":"All assigned waypoints reached","Blocked":"Mission blocked; robots stopped"},
    "ta-IN":{"Ready":"ரோபோக்கள் தயார்","Running":"பணி நடைபெறுகிறது","Paused":"பணி இடைநிறுத்தப்பட்டது","Held":"ரோபோக்கள் நிறுத்தப்பட்டுள்ளன","Completed":"ஒதுக்கப்பட்ட அனைத்து இடங்களும் அடையப்பட்டன","Blocked":"பாதை தடைப்பட்டுள்ளது. ரோபோக்கள் நிறுத்தப்பட்டன"},
    "hi-IN":{"Ready":"रोबोट तैयार हैं","Running":"मिशन जारी है","Paused":"मिशन रुका हुआ है","Held":"रोबोट रुके हुए हैं","Completed":"सभी निर्धारित स्थानों तक पहुँच गए","Blocked":"रास्ता बंद है। रोबोट रुक गए"},
    "kn-IN":{"Ready":"ರೋಬೋಟ್‌ಗಳು ಸಿದ್ಧವಾಗಿವೆ","Running":"ಕಾರ್ಯಾಚರಣೆ ನಡೆಯುತ್ತಿದೆ","Paused":"ಕಾರ್ಯಾಚರಣೆ ವಿರಾಮದಲ್ಲಿದೆ","Held":"ರೋಬೋಟ್‌ಗಳು ನಿಂತಿವೆ","Completed":"ನಿಗದಿತ ಸ್ಥಳಗಳನ್ನು ತಲುಪಲಾಗಿದೆ","Blocked":"ದಾರಿ ಮುಚ್ಚಿದೆ. ರೋಬೋಟ್‌ಗಳು ನಿಂತಿವೆ"},
    "te-IN":{"Ready":"రోబోలు సిద్ధంగా ఉన్నాయి","Running":"మిషన్ కొనసాగుతోంది","Paused":"మిషన్ నిలిపివేయబడింది","Held":"రోబోలు నిలిచాయి","Completed":"నిర్దేశిత ప్రదేశాలకు చేరుకున్నాయి","Blocked":"దారి మూసుకుంది. రోబోలు నిలిచాయి"},
    "ml-IN":{"Ready":"റോബോട്ടുകൾ തയ്യാറാണ്","Running":"ദൗത്യം പുരോഗമിക്കുന്നു","Paused":"ദൗത്യം താൽക്കാലികമായി നിർത്തി","Held":"റോബോട്ടുകൾ നിർത്തിയിരിക്കുന്നു","Completed":"നിശ്ചയിച്ച സ്ഥലങ്ങളിൽ എത്തി","Blocked":"പാത തടസ്സപ്പെട്ടു. റോബോട്ടുകൾ നിർത്തി"},
    "bn-IN":{"Ready":"রোবট প্রস্তুত","Running":"মিশন চলছে","Paused":"মিশন বিরতিতে আছে","Held":"রোবট থেমে আছে","Completed":"সব নির্ধারিত স্থানে পৌঁছেছে","Blocked":"পথ অবরুদ্ধ; রোবট থেমেছে"},
    "mr-IN":{"Ready":"रोबोट तयार आहेत","Running":"मोहीम सुरू आहे","Paused":"मोहीम थांबवली आहे","Held":"रोबोट जागीच थांबले आहेत","Completed":"सर्व ठरलेल्या ठिकाणी पोहोचले","Blocked":"मार्ग बंद आहे; रोबोट थांबले"},
    "gu-IN":{"Ready":"રોબોટ તૈયાર છે","Running":"મિશન ચાલુ છે","Paused":"મિશન વિરામ પર છે","Held":"રોબોટ સ્થિર છે","Completed":"બધા નિર્ધારિત સ્થાનોએ પહોંચ્યા","Blocked":"માર્ગ અવરોધિત છે; રોબોટ રોકાયા"},
    "pa-IN":{"Ready":"ਰੋਬੋਟ ਤਿਆਰ ਹਨ","Running":"ਮਿਸ਼ਨ ਜਾਰੀ ਹੈ","Paused":"ਮਿਸ਼ਨ ਰੁਕਿਆ ਹੋਇਆ ਹੈ","Held":"ਰੋਬੋਟ ਰੁਕੇ ਹੋਏ ਹਨ","Completed":"ਸਾਰੇ ਨਿਰਧਾਰਤ ਸਥਾਨਾਂ 'ਤੇ ਪਹੁੰਚ ਗਏ","Blocked":"ਰਸਤਾ ਬੰਦ ਹੈ; ਰੋਬੋਟ ਰੁਕੇ ਹਨ"},
    "od-IN":{"Ready":"ରୋବୋଟ୍ ପ୍ରସ୍ତୁତ ଅଛି","Running":"ମିସନ୍ ଚାଲିଛି","Paused":"ମିସନ୍ ବିରାମରେ ଅଛି","Held":"ରୋବୋଟ୍ ଅଟକି ରହିଛି","Completed":"ସମସ୍ତ ନିର୍ଦ୍ଧାରିତ ସ୍ଥାନରେ ପହଞ୍ଚିଛି","Blocked":"ରାସ୍ତା ଅବରୋଧ ହୋଇଛି; ରୋବୋଟ୍ ଅଟକିଛି"},
}
def create_server(port,demo,key,memory_path=None,sarvam_max_calls=None):
    fleet=Fleet(); api=Sarvam(key,max_calls=sarvam_max_calls); csrf=secrets.token_urlsafe(32); pending={}; lock=threading.RLock()
    world=WorldModel(); memory=MissionMemory(storage_path=memory_path)
    halted=threading.Event()
    ros_state={"connected":False,"mode":"standalone","simulator":"none","status":"Ready","replans":0,"last_event":"","last_logged_event":"","last_seen":0.0,"robots":{},"obstacles":[],"active_robots":[]}
    ros_cmd_queue=[]; ros_cmd_seq=0; plan_generation=0; execution_generation=0
    ros_state.update(ever_connected=False,safety_latched=False,awaiting_ros_start_at=0.0)
    detected_lang={"code":"unknown","label":"Auto","source":"default","probability":None}
    def refresh_connection():
        nonlocal plan_generation,execution_generation
        with lock:
            now=time.monotonic()
            alive=ros_state["connected"] and (now-ros_state["last_seen"]<3.0)
            expired=any(cmd["type"]!="estop" and now-cmd["queued_at"]>=3.0 for cmd in ros_cmd_queue)
            if (ros_state["connected"] and not alive) or expired:
                ros_state.update(connected=alive,safety_latched=True)
                plan_generation+=1; execution_generation+=1
                pending.clear(); ros_cmd_queue.clear()
                enqueue_ros({"type":"estop"})
                fleet.estop()
                fleet.log("ROS telemetry lost or command delivery expired: execution blocked; reconnect and Reset before a new mission.")
            return alive
    def ros_alive():
        return refresh_connection()
    def execution_source():
        refresh_connection()
        with lock:
            return "ros2_gazebo" if ros_state["ever_connected"] else "standalone"
    def require_execution_ready():
        with lock:
            alive=refresh_connection()
            if ros_state["ever_connected"] and (not alive or ros_state["safety_latched"]):
                raise ValueError("ROS connection lost or safety stop latched. Restore telemetry and Reset before a new mission.")
    def enqueue_ros(cmd):
        nonlocal ros_cmd_seq
        with lock:
            ros_cmd_seq+=1
            ros_cmd_queue.append({"id":ros_cmd_seq,"queued_at":time.monotonic(),**cmd})
            if len(ros_cmd_queue)>64: del ros_cmd_queue[:-64]
    def ros_status():
        with lock:
            alive=refresh_connection()
            used_ros=ros_state["ever_connected"]
            return {
                "connected":alive,
                "ever_connected":used_ros,
                "safety_latched":ros_state["safety_latched"],
                "mode":"ros2_gazebo" if alive else "ros2_disconnected" if used_ros else "standalone",
                "simulator":ros_state["simulator"] if alive else "none",
                "status":ros_state["status"] if alive else None,
                "replans":ros_state["replans"] if alive else 0,
                "last_event":ros_state["last_event"] if alive else "",
                "robots":dict(ros_state["robots"]) if used_ros else {},
                "obstacles":list(ros_state["obstacles"]) if used_ros else [],
                "active_robots":list(ros_state["active_robots"]) if used_ros else [],
                "age_s":round(time.monotonic()-ros_state["last_seen"],2) if ros_state["last_seen"]>0 else None,
            }
    def effective_status():
        rs=ros_status()
        if rs["ever_connected"] and (not rs["connected"] or rs["safety_latched"]):
            raise ValueError("ROS telemetry is unavailable or safety-latched; mission outcome cannot be confirmed.")
        if rs["connected"] and rs["status"] in {"Ready","Running","Paused","Held","Completed","Blocked"}:
            return rs["status"]
        return fleet.snapshot()["status"]
    def state_payload():
        snap=fleet.snapshot()
        rs=ros_status()
        if rs["connected"]:
            # In Gazebo mode, Gazebo telemetry is the authoritative source of truth.
            if rs["status"] in {"Ready","Running","Paused","Held","Completed","Blocked"}:
                snap["status"]=rs["status"]
            snap["replans"]=rs["replans"]
            snap["dynamic_obstacles"]=rs["obstacles"]
            snap["authoritative_source"]="ros2_gazebo"
        elif rs["ever_connected"]:
            # Never substitute the standalone simulation for lost robot telemetry.
            snap.update(authoritative_source="ros2_disconnected",robots=[],status="Blocked")
        else:
            snap["authoritative_source"]="standalone"
        if rs["safety_latched"]:
            snap["status"]="Blocked"
        world.update_from_state(snap, rs, memory.snapshot())
        mem_ctx=memory.context_for_llm()
        active_mid=mem_ctx.get("active_mission_id")
        awaiting_start=(time.monotonic()-ros_state.get("awaiting_ros_start_at",0.0))<2.5 if ros_state.get("awaiting_ros_start_at",0.0)>0 else False
        if active_mid and not awaiting_start:
            if snap["status"]=="Completed":
                memory.mark_status(active_mid,"completed","All assigned waypoints reached.")
            elif snap["status"]=="Blocked":
                memory.mark_status(active_mid,"failed","Mission blocked or stopped.")
            elif snap["status"]=="Held":
                memory.mark_status(active_mid,"cancelled","Mission held or emergency stopped.")
        with lock:
            dlang=dict(detected_lang)
        return {**snap,"demo":demo,"ros":rs,"detected_language":dlang,"world_model":world.to_dict(),"mission_memory":memory.context_for_llm(),"mission_history":memory.snapshot()["mission_history"][-12:]}
    def clock():
        while not halted.wait(.48):
            with lock:
                if execution_source()=="standalone":
                    fleet.tick()
    clock_thread=threading.Thread(target=clock,daemon=True)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def safe(self): return self.headers.get("Host") in {f"127.0.0.1:{server.server_port}",f"localhost:{server.server_port}"}
        def reply(self,code,data,kind="application/json",extra_headers=None):
            if kind=="application/json": data=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'")
            if extra_headers:
                for hk,hv in extra_headers.items():
                    self.send_header(hk,hv)
            self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if not self.safe():return self.reply(403,{"error":"Invalid host."})
            if self.path=="/":return self.reply(200,(ROOT/"index.html").read_text().replace("__CSRF__",csrf).encode(),"text/html; charset=utf-8")
            if self.path=="/favicon.ico":
                self.send_response(204); self.send_header("Cache-Control","no-store"); self.end_headers(); return
            if self.path=="/api/state":return self.reply(200,state_payload())
            if self.path=="/api/examples":return self.reply(200,EXAMPLES)
            if self.path=="/api/ros/commands":
                if not hmac.compare_digest(self.headers.get("X-Connect-Token",""),csrf):
                    return self.reply(403,{"error":"Invalid request."})
                with lock:
                    refresh_connection()
                    cmds=[{k:v for k,v in cmd.items() if k!="queued_at"} for cmd in ros_cmd_queue]; ros_cmd_queue.clear()
                return self.reply(200,{"commands":cmds})
            self.reply(404,{"error":"Not found."})
        def do_POST(self):
            nonlocal plan_generation,execution_generation
            if not self.safe():return self.reply(403,{"error":"Invalid request."})
            if not hmac.compare_digest(self.headers.get("X-Connect-Token",""),csrf):return self.reply(403,{"error":"Invalid request."})
            try:
                n=int(self.headers.get("Content-Length",0))
                if not 0<n<=8*1024*1024:raise ValueError("Request too large or empty.")
                raw=self.rfile.read(n)
                if self.path=="/api/transcribe":
                    if demo:raise ValueError("Voice input needs live Sarvam mode.")
                    lang_hdr=self.headers.get("X-Language","unknown")
                    if not isinstance(lang_hdr,str):raise ValueError("Unsupported language.")
                    lang_norm="unknown" if lang_hdr in ("","auto","unknown") else lang_hdr
                    if lang_norm not in STT_LANGUAGES:raise ValueError("Unsupported language.")
                    res=api.transcribe_auto(raw,self.headers.get("Content-Type",""),lang_norm)
                    det=res["detected_language"]
                    with lock:
                        detected_lang.update(code=det,label=lang_label(det),source="saaras",probability=res["language_probability"])
                    return self.reply(200,{"text":res["text"],"detected_language":det,"language_label":lang_label(det),"language_probability":res["language_probability"]})
                data=json.loads(raw)
                if not isinstance(data,dict):raise ValueError("Invalid request.")
                refresh_connection()
                if self.path=="/api/plan":
                    request=text_value(data.get("text"),4000)
                    raw_lang=data.get("lang","auto")
                    if raw_lang is None or raw_lang in ("","auto","unknown"):
                        lang="auto"
                    elif isinstance(raw_lang,str) and raw_lang in STT_LANGUAGES:
                        lang=raw_lang
                    else:
                        raise ValueError("Unsupported language.")
                    # Superseded/in-flight plans must not survive a safety action.
                    with lock:
                        require_execution_ready()
                        pending.clear()
                        plan_generation+=1
                        generation=plan_generation
                        target_source=execution_source(); target_generation=execution_generation
                    source=data.get("source","offline_presets" if demo else "sarvam")
                    if source not in {"offline_presets","sarvam"}:raise ValueError("Unsupported planning source.")
                    offline=demo or source=="offline_presets"
                    rs=ros_status()
                    world.update_from_state(fleet.snapshot(), rs, memory.snapshot())
                    wsum=world.summary_for_llm()
                    mctx=memory.context_for_llm()
                    msnap=memory.snapshot()
                    if offline:
                        plan,det=offline_reason_mission(request,wsum,mctx,msnap,lang,preset_fn=demo_plan_auto)
                    elif getattr(api.plan_auto,"__func__",None) is not Sarvam.plan_auto:
                        plan,det=api.plan_auto(request,lang)
                    else:
                        plan,det=api.reason_mission(request,wsum,mctx,msnap,lang)
                    if rs["connected"]:
                        rpos={rid:(rr["x"],rr["y"]) for rid,rr in rs["robots"].items() if rid in {"R1","R2"}}
                        if set(rpos)=={"R1","R2"}:
                            blks=set(WALLS)|{tuple(o) for o in rs["obstacles"]}
                            act=rs["active_robots"] or [rid for rid,rr in rs["robots"].items() if rr.get("goal") is not None and rr.get("phase")!="done"]
                            selected=plan.get("selected_robots") or resolve_robot_ids(plan,rpos,blks,act)
                            plan=dict(plan,selected_robots=selected)
                            assignment=plan.get("explanation") or fleet.preview_assignments(plan,positions=rpos,blocks=blks,active_ids=act)
                        else:
                            selected=plan.get("selected_robots") or resolve_robot_ids(plan,{r["id"]:r["pos"] for r in fleet.robots},fleet.blocks,sorted(fleet.active_robots))
                            plan=dict(plan,selected_robots=selected)
                            assignment=plan.get("explanation") or fleet.preview_assignments(plan)
                        if plan["mission"]=="return_origin":
                            assignment="Selected robot(s) return directly to previously captured Gazebo mission origin(s) (not fixed bases). Rejected by the navigator if no mission origin exists after reset."
                        elif plan["mission"] in {"resume","replan"}:
                            assignment="Continue the paused or blocked Gazebo mission from current poses." if plan["mission"]=="resume" else "Recompute active Gazebo routes without dropping goals or releasing pause."
                            assignment+=" No motion is allowed after E-STOP without a new destination mission or reset."
                    else:
                        selected=plan.get("selected_robots") or resolve_robot_ids(plan,{r["id"]:r["pos"] for r in fleet.robots},fleet.blocks,sorted(fleet.active_robots))
                        plan=dict(plan,selected_robots=selected)
                        if plan.get("tasks"):
                            task_desc="; ".join(f"{t['robot_id']} → {t.get('target_label') or t.get('target')}" for t in plan["tasks"])
                            assignment=f"{plan.get('explanation') or ''} ({task_desc})".strip()
                        else:
                            assignment=fleet.preview_assignments(plan)
                    mission_id=memory.record_proposal(request,det,plan)
                    plan=dict(plan,mission_id=mission_id)
                    with lock:
                        refresh_connection()
                        if generation!=plan_generation or target_generation!=execution_generation:raise ValueError("Mission compilation cancelled by a newer request, execution-source change or safety action.")
                        require_execution_ready()
                        pending.clear()
                        token=secrets.token_urlsafe(24);pending[token]=(time.monotonic(),plan,target_source,target_generation)
                        detected_lang.update(code=det,label=lang_label(det),source="offline_preset" if offline else "sarvam-105b",probability=None)
                    return self.reply(200,{"id":token,"assignment":assignment,"source":"offline_presets" if offline else "sarvam","execution_source":target_source,"detected_language":det,"language_label":lang_label(det),**plan})
                if self.path=="/api/approve":
                    with lock:
                        entry=pending.pop(text_value(data.get("id"),100),None)
                        if not entry or time.monotonic()-entry[0]>600:raise ValueError("Mission plan expired or already handled.")
                        plan=entry[1]
                        require_execution_ready()
                        if entry[2]!=execution_source() or entry[3]!=execution_generation:
                            raise ValueError("Execution source changed; compile and review a new mission.")
                        if plan["mission"]=="none":raise ValueError("No executable mission proposed.")
                        rs_now=ros_status()
                        world.update_from_state(fleet.snapshot(), rs_now, memory.snapshot())
                        wsum_approve=world.summary_for_llm()["robots"]
                        pre_dests={rid: wsum_approve[rid]["current_destination"] for rid in ("R1","R2")}
                        pre_positions={rid: wsum_approve[rid]["position"] for rid in ("R1","R2")}
                        memory.mark_approved(plan.get("mission_id"), plan, pre_dests, pre_positions)
                        if ros_state["ever_connected"]:
                            if plan["mission"] in {"survey","round_trip","return","return_origin"}:
                                ros_state["awaiting_ros_start_at"]=time.monotonic()
                            enqueue_ros({"type":"mission","mission":plan})
                            fleet.log(f"[ROS 2 / Gazebo] Dispatched approved mission: {plan.get('mission_type') or plan['mission']} ({plan['zone']}).")
                        else:
                            fleet.start(plan)
                    return self.reply(200,state_payload())
                if self.path=="/api/cancel":
                    with lock:
                        cancelled=pending.pop(text_value(data.get("id"),100),None)
                        if cancelled:
                            memory.mark_status(cancelled[1].get("mission_id"),"cancelled","Rejected by operator.")
                elif self.path=="/api/pause":
                    with lock:
                        plan_generation+=1
                        pending.clear()
                        if ros_alive():
                            enqueue_ros({"type":"pause","value":True})
                            fleet.log("[ROS 2 / Gazebo] Dispatched pause command.")
                        elif not ros_state["ever_connected"]:fleet.pause()
                elif self.path=="/api/resume":
                    with lock:
                        require_execution_ready()
                        if ros_state["ever_connected"]:
                            enqueue_ros({"type":"pause","value":False})
                            fleet.log("[ROS 2 / Gazebo] Dispatched resume command.")
                        else:fleet.resume()
                elif self.path=="/api/replan":
                    with lock:
                        require_execution_ready()
                        if ros_state["ever_connected"]:
                            enqueue_ros({"type":"mission","mission":{"mission":"replan","zone":"all","summary":"Operator triggered replan."}})
                            fleet.log("[ROS 2 / Gazebo] Dispatched replan command.")
                        else:fleet.replan()
                elif self.path=="/api/estop":
                    with lock:
                        plan_generation+=1
                        pending.clear()
                        ros_cmd_queue.clear()
                        if ros_state["ever_connected"]:
                            enqueue_ros({"type":"estop"})
                        fleet.estop()
                        memory.mark_status(None,"cancelled","Emergency stop activated.")
                elif self.path=="/api/reset":
                    with lock:
                        if ros_state["ever_connected"] and not ros_alive():
                            raise ValueError("Cannot Reset while ROS is disconnected; restore telemetry first.")
                        plan_generation+=1; execution_generation+=1
                        ros_state["safety_latched"]=False
                        pending.clear()
                        ros_cmd_queue.clear()
                        detected_lang.update(code="unknown",label="Auto",source="default",probability=None)
                        if ros_alive():
                            enqueue_ros({"type":"reset"})
                        fleet.reset()
                        memory.reset(clear_history=False)
                elif self.path=="/api/obstacle":
                    with lock:
                        require_execution_ready()
                        if ros_state["ever_connected"]:
                            cmd={"type":"obstacle"}
                            if "cell" in data:
                                cell=data["cell"]
                                if (not isinstance(cell,list) or len(cell)!=2
                                        or any(isinstance(v,bool) or not isinstance(v,int) for v in cell)
                                        or not (0<=cell[0]<12 and 0<=cell[1]<8)):
                                    raise ValueError("Invalid obstacle cell.")
                                cmd["cell"]=cell
                            enqueue_ros(cmd)
                            fleet.log("[ROS 2 / Gazebo] Dispatched dynamic obstacle spawn request.")
                        else:fleet.block_ahead()
                elif self.path=="/api/ros/heartbeat":
                    sim=str(data.get("simulator","ros2"))[:40]
                    st_val=str(data.get("status","Ready"))[:40]
                    robots=data.get("robots",{})
                    obstacles=data.get("obstacles",[])
                    active_robots=data.get("active_robots",[])
                    replans=int(data.get("replans",0)) if isinstance(data.get("replans",0),int) else 0
                    last_ev=str(data.get("last_event",""))[:240]
                    if not isinstance(robots,dict) or not isinstance(obstacles,list):
                        raise ValueError("Invalid ROS telemetry payload.")
                    if not isinstance(active_robots,list):
                        active_robots=[]
                    should_log=None
                    with lock:
                        if not ros_state["ever_connected"]:
                            plan_generation+=1; execution_generation+=1
                            pending.clear(); ros_cmd_queue.clear()
                            fleet.pause()
                        if last_ev and last_ev!=ros_state["last_logged_event"]:
                            ros_state["last_logged_event"]=last_ev
                            should_log=last_ev
                        first_ros=not ros_state["ever_connected"]
                        if st_val=="Running":
                            ros_state["awaiting_ros_start_at"]=0.0
                        ros_state.update(connected=True,ever_connected=True,simulator=sim,status=st_val,replans=max(0,replans),last_event=last_ev,last_seen=time.monotonic(),robots=robots,obstacles=obstacles[:100],active_robots=[str(x) for x in active_robots if x in {"R1","R2"}])
                        if first_ros:
                            memory.reconcile_with_live(ros_status())
                    if should_log:
                        fleet.log(f"[Gazebo] {should_log}")
                elif self.path=="/api/speak":
                    if demo:raise ValueError("Voice output needs live Sarvam mode.")
                    raw_lang=data.get("lang")
                    if raw_lang is None or raw_lang in ("","auto","unknown"):
                        with lock:
                            requested_lang=detected_lang["code"]
                    elif isinstance(raw_lang,str) and raw_lang in STT_LANGUAGES:
                        requested_lang=raw_lang
                    else:
                        raise ValueError("Unsupported language.")
                    fallback=requested_lang not in TTS_LANGS
                    spoken_lang="en-IN" if fallback else requested_lang
                    # The spoken text comes from the active authoritative snapshot, never a guessed outcome.
                    with lock:
                        status_key=effective_status()
                        speech_generation=execution_generation
                    t=STATUS_TEXT[spoken_lang][status_key]
                    audio=api.speak(t,spoken_lang)
                    with lock:
                        if effective_status()!=status_key or speech_generation!=execution_generation:
                            raise ValueError("Fleet state changed during speech generation; request current status again.")
                    hdrs={"X-Spoken-Language":spoken_lang,"X-Language-Fallback":"true" if fallback else "false"}
                    return self.reply(200,audio,"audio/wav",hdrs)
                else:return self.reply(404,{"error":"Not found."})
                return self.reply(200,state_payload())
            except (ValueError,TypeError,KeyError) as e:return self.reply(400,{"error":str(e)})
            except Exception:return self.reply(500,{"error":"Operation failed; check local server."})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return server,fleet,halted,clock_thread

def serve(port,demo,key,sarvam_max_calls=None):
    server,fleet,halted,clock_thread=create_server(port,demo,key,memory_path=ROOT/".astra_memory.json",sarvam_max_calls=sarvam_max_calls)
    clock_thread.start()
    print(f"Astra Connect {'OFFLINE DEMO' if demo else 'LIVE SARVAM'} · SIMULATION: http://127.0.0.1:{server.server_port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:halted.set();clock_thread.join();server.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--demo",action="store_true");p.add_argument("--port",type=int,default=8770)
    p.add_argument("--sarvam-max-calls",type=int,default=os.getenv("SARVAM_MAX_CALLS"),help="Hard per-process provider request limit, including failures; defaults to SARVAM_MAX_CALLS or unlimited.")
    o=p.parse_args()
    if o.sarvam_max_calls is not None and o.sarvam_max_calls<0:p.error("Sarvam call limit must be nonnegative.")
    key=os.getenv("SARVAM_API_KEY")
    if not key and not o.demo:p.error("Enter SARVAM_API_KEY first or use --demo.")
    serve(o.port,o.demo,key,o.sarvam_max_calls)
