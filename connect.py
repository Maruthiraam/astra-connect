import argparse,hmac,json,os,secrets,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from mission import Fleet
from commands import LANGS,EXAMPLES,demo_plan
from sarvam_client import Sarvam, text_value
ROOT=Path(__file__).resolve().parent
def create_server(port,demo,key):
    fleet=Fleet(); api=Sarvam(key); csrf=secrets.token_urlsafe(32); pending={}; lock=threading.RLock()
    halted=threading.Event()
    def clock():
        while not halted.wait(.48): fleet.tick()
    clock_thread=threading.Thread(target=clock,daemon=True)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def safe(self): return self.headers.get("Host") in {f"127.0.0.1:{server.server_port}",f"localhost:{server.server_port}"}
        def reply(self,code,data,kind="application/json"):
            if kind=="application/json": data=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'")
            self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if not self.safe():return self.reply(403,{"error":"Invalid host."})
            if self.path=="/":return self.reply(200,(ROOT/"index.html").read_text().replace("__CSRF__",csrf).encode(),"text/html; charset=utf-8")
            if self.path=="/api/state":return self.reply(200,{**fleet.snapshot(),"demo":demo})
            if self.path=="/api/examples":return self.reply(200,EXAMPLES)
            self.reply(404,{"error":"Not found."})
        def do_POST(self):
            if not self.safe() or not hmac.compare_digest(self.headers.get("X-Connect-Token",""),csrf):return self.reply(403,{"error":"Invalid request."})
            try:
                n=int(self.headers.get("Content-Length",0))
                if not 0<n<=8*1024*1024:raise ValueError("Request too large or empty.")
                raw=self.rfile.read(n)
                if self.path=="/api/transcribe":
                    if demo:raise ValueError("Voice input needs live Sarvam mode.")
                    lang=self.headers.get("X-Language","en-IN")
                    if not isinstance(lang,str) or lang not in LANGS:raise ValueError("Unsupported language.")
                    return self.reply(200,{"text":api.transcribe(raw,self.headers.get("Content-Type",""),lang)})
                data=json.loads(raw)
                if not isinstance(data,dict):raise ValueError("Invalid request.")
                if self.path=="/api/plan":
                    request=text_value(data.get("text"),4000);lang=data.get("lang")
                    if not isinstance(lang,str) or lang not in LANGS:raise ValueError("Unsupported language.")
                    # A failed recompile must not leave an old approval token usable.
                    with lock:pending.clear()
                    plan=demo_plan(request,lang) if demo else api.plan(request,lang)
                    with lock:
                        pending.clear()
                        token=secrets.token_urlsafe(24);pending[token]=(time.monotonic(),plan)
                    return self.reply(200,{"id":token,**plan})
                if self.path=="/api/approve":
                    with lock:entry=pending.pop(text_value(data.get("id"),100),None)
                    if not entry or time.monotonic()-entry[0]>600:raise ValueError("Mission plan expired or already handled.")
                    fleet.start(entry[1]);return self.reply(200,fleet.snapshot())
                if self.path=="/api/cancel":
                    with lock:pending.pop(text_value(data.get("id"),100),None)
                elif self.path=="/api/pause":fleet.pause()
                elif self.path=="/api/resume":fleet.resume()
                elif self.path=="/api/reset":
                    with lock:pending.clear()
                    fleet.reset()
                elif self.path=="/api/obstacle":fleet.block_ahead()
                elif self.path=="/api/speak":
                    if demo:raise ValueError("Voice output needs live Sarvam mode.")
                    lang=data.get("lang")
                    if not isinstance(lang,str) or lang not in LANGS:raise ValueError("Unsupported language.")
                    # The spoken text comes from a checked fleet snapshot, not a guessed mission outcome.
                    st=fleet.snapshot()
                    translations={
                        "en-IN":{"Ready":"Fleet ready","Running":"Mission in progress","Paused":"Mission paused","Held":"Robots holding position","Completed":"All assigned waypoints reached","Blocked":"Mission blocked; robots stopped"},
                        "ta-IN":{"Ready":"ரோபோக்கள் தயார்","Running":"பணி நடைபெறுகிறது","Paused":"பணி இடைநிறுத்தப்பட்டது","Held":"ரோபோக்கள் நிறுத்தப்பட்டுள்ளன","Completed":"ஒதுக்கப்பட்ட அனைத்து இடங்களும் அடையப்பட்டன","Blocked":"பாதை தடைப்பட்டுள்ளது. ரோபோக்கள் நிறுத்தப்பட்டன"},
                        "hi-IN":{"Ready":"रोबोट तैयार हैं","Running":"मिशन जारी है","Paused":"मिशन रुका हुआ है","Held":"रोबोट रुके हुए हैं","Completed":"सभी निर्धारित स्थानों तक पहुँच गए","Blocked":"रास्ता बंद है। रोबोट रुक गए"},
                        "kn-IN":{"Ready":"ರೋಬೋಟ್‌ಗಳು ಸಿದ್ಧವಾಗಿವೆ","Running":"ಕಾರ್ಯಾಚರಣೆ ನಡೆಯುತ್ತಿದೆ","Paused":"ಕಾರ್ಯಾಚರಣೆ ವಿರಾಮದಲ್ಲಿದೆ","Held":"ರೋಬೋಟ್‌ಗಳು ನಿಂತಿವೆ","Completed":"ನಿಗದಿತ ಸ್ಥಳಗಳನ್ನು ತಲುಪಲಾಗಿದೆ","Blocked":"ದಾರಿ ಮುಚ್ಚಿದೆ. ರೋಬೋಟ್‌ಗಳು ನಿಂತಿವೆ"},
                        "te-IN":{"Ready":"రోబోలు సిద్ధంగా ఉన్నాయి","Running":"మిషన్ కొనసాగుతోంది","Paused":"మిషన్ నిలిపివేయబడింది","Held":"రోబోలు నిలిచాయి","Completed":"నిర్దేశిత ప్రదేశాలకు చేరుకున్నాయి","Blocked":"దారి మూసుకుంది. రోబోలు నిలిచాయి"},
                        "ml-IN":{"Ready":"റോബോട്ടുകൾ തയ്യാറാണ്","Running":"ദൗത്യം പുരോഗമിക്കുന്നു","Paused":"ദൗത്യം താൽക്കാലികമായി നിർത്തി","Held":"റോബോട്ടുകൾ നിർത്തിയിരിക്കുന്നു","Completed":"നിശ്ചയിച്ച സ്ഥലങ്ങളിൽ എത്തി","Blocked":"പാത തടസ്സപ്പെട്ടു. റോബോട്ടുകൾ നിർത്തി"}}
                    t=translations[lang][st["status"]]
                    return self.reply(200,api.speak(t,lang),"audio/wav")
                else:return self.reply(404,{"error":"Not found."})
                return self.reply(200,fleet.snapshot())
            except (ValueError,TypeError,KeyError) as e:return self.reply(400,{"error":str(e)})
            except Exception:return self.reply(500,{"error":"Operation failed; check local server."})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return server,fleet,halted,clock_thread

def serve(port,demo,key):
    server,fleet,halted,clock_thread=create_server(port,demo,key)
    clock_thread.start()
    print(f"Astra Connect {'OFFLINE DEMO' if demo else 'LIVE SARVAM'} · SIMULATION: http://127.0.0.1:{server.server_port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:halted.set();clock_thread.join();server.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--demo",action="store_true");p.add_argument("--port",type=int,default=8770);o=p.parse_args()
    key=os.getenv("SARVAM_API_KEY")
    if not key and not o.demo:p.error("Enter SARVAM_API_KEY first or use --demo.")
    serve(o.port,o.demo,key)
