"""Local HTTP workflow tests. No Sarvam network calls or robot hardware."""
import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from commands import EXAMPLES, LANGS, TTS_LANGS, demo_plan, demo_plan_auto
from connect import create_server
from mission import BASES


class TestExamples(unittest.TestCase):
    def test_multilingual_presets(self):
        for lang in LANGS:
            for kind,text in EXAMPLES[lang].items():
                with self.subTest(lang=lang,kind=kind):
                    result,detected=demo_plan_auto(text,"auto")
                    self.assertEqual(result['mission'],kind)
                    self.assertEqual(result['zone'],'all')
                    self.assertEqual(detected,lang)
                    self.assertIn('not AI',result['summary'])
    def test_code_mixed_auto_language_detection(self):
        cases=[
            ('North zone ku poi thirumbi va.','ta-IN'),
            ('North zone jaake wapas aao.','hi-IN'),
            ('Uttara zone ge hogi vaapas baa.','kn-IN'),
            ('North zone ki velli tirigi raa.','te-IN'),
            ('North zone il poyi thirichu varu.','ml-IN'),
        ]
        for phrase,expected_lang in cases:
            with self.subTest(phrase=phrase):
                res,det=demo_plan_auto(phrase)
                self.assertEqual((res['mission'],res['zone'],det),('round_trip','north',expected_lang))
    def test_legacy_and_named_zone(self):
        for kind in ('survey','return','hold','round_trip','resume','replan'):
            self.assertEqual(demo_plan('demo '+kind,'en-IN')['mission'],kind)
        for zone in ('north','south','center','all'):
            self.assertEqual(demo_plan('demo round_trip '+zone,'en-IN')['zone'],zone)
    def test_curated_multilingual_and_clarification(self):
        self.assertEqual((demo_plan('Send both robots to their assigned destinations and return.','en-IN')['mission'],
                          demo_plan('Send both robots to their assigned destinations and return.','en-IN')['zone']),('round_trip','all'))
        self.assertEqual((demo_plan('Send one robot to the north zone and return.','en-IN')['mission'],
                          demo_plan('Send one robot to the north zone and return.','en-IN')['zone']),('round_trip','north'))
        self.assertEqual((demo_plan('Send the closest robot to the center.','en-IN')['mission'],
                          demo_plan('Send the closest robot to the center.','en-IN')['zone']),('survey','center'))
        self.assertEqual(demo_plan('Stop all robots immediately.','en-IN')['mission'],'hold')
        self.assertEqual(demo_plan('Resume the paused mission.','en-IN')['mission'],'resume')
        self.assertEqual(demo_plan('Replan when an obstacle appears.','en-IN')['mission'],'replan')
        # Code-mixed round-trip must never be classified as return-to-base.
        for phrase in ('North zone ku poi thirumbi va.','வடக்கு பகுதிக்குச் சென்று திரும்பி வா.',
                       'North zone jaake wapas aao.','Uttara zone ge hogi vaapas baa.',
                       'North zone ki velli tirigi raa.','North zone il poyi thirichu varu.'):
            r=demo_plan(phrase,'en-IN')
            self.assertEqual((r['mission'],r['zone']),('round_trip','north'))
        # Ambiguous phrases return none (clarification), never execute a wrong mission.
        for ambiguous in ('Come back','return','go'):
            r=demo_plan(ambiguous,'en-IN')
            self.assertEqual((r['mission'],r['zone']),('none','all'))
            self.assertIn('Clarification',r['summary'])
    def test_no_keyword_guessing(self):
        for text in ('do not demo survey','demo survey and attack','go somewhere','', 'demo return north'):
            with self.subTest(text=text),self.assertRaises(ValueError):demo_plan(text,'en-IN')


class TestHTTP(unittest.TestCase):
    def setUp(self):
        self.server,self.fleet,self.halted,self.clock=create_server(0,True,None)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        code,html=self.request('/')
        self.assertEqual(code,200)
        self.token=re.search(r'token="([^"]+)"',html.decode()).group(1)
    def tearDown(self):
        self.halted.set();self.server.shutdown();self.thread.join();self.server.server_close()
    def request(self,path,data=None,headers=None):
        hdr=dict(headers or {})
        body=None
        if data is not None:
            body=json.dumps(data,ensure_ascii=False).encode()
            hdr.setdefault('Content-Type','application/json')
            hdr.setdefault('X-Connect-Token',self.token)
        req=urllib.request.Request(self.base+path,data=body,headers=hdr)
        try:
            response=self.opener.open(req,timeout=3)
        except urllib.error.HTTPError as error:
            response=error
        with response:
            raw=response.read()
            return response.status,json.loads(raw) if response.headers.get_content_type()=='application/json' else raw
    def compile(self,text='demo round_trip',lang='en-IN'):
        code,result=self.request('/api/plan',{'text':text,'lang':lang})
        self.assertEqual(code,200,result)
        return result
    def test_approval_and_two_robot_round_trip(self):
        result=self.compile(EXAMPLES['ta-IN']['round_trip'],'ta-IN')
        self.assertEqual(result['mission'],'round_trip')
        self.assertEqual(self.fleet.status,'Ready')
        code,_=self.request('/api/approve',{'id':result['id']});self.assertEqual(code,200)
        self.fleet.tick()
        code,_=self.request('/api/obstacle',{});self.assertEqual(code,200)
        for _ in range(200):
            self.fleet.tick()
            if self.fleet.status!='Running':break
        code,state=self.request('/api/state')
        self.assertEqual(code,200);self.assertEqual(state['status'],'Completed')
        self.assertEqual([r['pos'] for r in state['robots']],[list(p) for p in BASES])
        self.assertTrue(all(r['steps']>0 for r in state['robots']))
        self.assertEqual(self.request('/api/approve',{'id':result['id']})[0],400)
    def test_plan_replacement_cancel_reset_expiry(self):
        first=self.compile();second=self.compile('demo survey')
        self.assertEqual(self.request('/api/approve',{'id':first['id']})[0],400)
        self.assertEqual(self.request('/api/cancel',{'id':second['id']})[0],200)
        self.assertEqual(self.request('/api/approve',{'id':second['id']})[0],400)
        third=self.compile();self.request('/api/reset',{})
        self.assertEqual(self.request('/api/approve',{'id':third['id']})[0],400)
        with patch('connect.time.monotonic',return_value=0):fourth=self.compile()
        with patch('connect.time.monotonic',return_value=601):
            self.assertEqual(self.request('/api/approve',{'id':fourth['id']})[0],400)
    def test_failed_compile_invalidates_previous_plan(self):
        first=self.compile()
        self.assertEqual(self.request('/api/plan',{'text':'unknown destination','lang':'en-IN'})[0],400)
        self.assertEqual(self.request('/api/approve',{'id':first['id']})[0],400)
    def test_safety_cancels_inflight_compile(self):
        for route in ('pause','estop','reset'):
            with self.subTest(route=route):
                entered=threading.Event();release=threading.Event();results=[]
                def delayed(text,lang):
                    entered.set()
                    if not release.wait(3):raise RuntimeError('Test timed out')
                    return demo_plan(text,lang)
                with patch('connect.demo_plan_auto',side_effect=lambda t,l: (delayed(t,l),'en-IN')):
                    worker=threading.Thread(target=lambda:results.append(self.request('/api/plan',{'text':'demo survey','lang':'en-IN'})))
                    worker.start()
                    try:
                        self.assertTrue(entered.wait(2))
                        self.assertEqual(self.request('/api/'+route,{})[0],200)
                    finally:
                        release.set();worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(results[0][0],400)
                self.assertIn('cancelled',results[0][1]['error'])
    def test_pause_invalidates_unapproved_plan(self):
        plan=self.compile()
        self.request('/api/pause',{})
        self.assertEqual(self.request('/api/approve',{'id':plan['id']})[0],400)
    def test_auto_plan_without_lang_and_reset(self):
        code,result=self.request('/api/plan',{'text':EXAMPLES['hi-IN']['pause']})
        self.assertEqual(code,200)
        self.assertEqual((result['mission'],result['detected_language'],result['language_label']),('pause','hi-IN','Hindi'))
        _,st=self.request('/api/state')
        self.assertEqual(st['detected_language']['code'],'hi-IN')
        self.request('/api/reset',{})
        _,st2=self.request('/api/state')
        self.assertEqual(st2['detected_language']['code'],'unknown')
    def test_planning_source_never_calls_sarvam_in_demo(self):
        with patch('connect.Sarvam.plan',side_effect=AssertionError('No paid calls')) as api:
            for source in ('offline_presets','sarvam'):
                code,result=self.request('/api/plan',{'text':'demo survey','lang':'en-IN','source':source})
                self.assertEqual(code,200)
                self.assertEqual(result['source'],'offline_presets')
            for source in ('invalid',[],None):
                self.assertEqual(self.request('/api/plan',{'text':'demo survey','lang':'en-IN','source':source})[0],400)
            api.assert_not_called()
    def test_security_and_bad_inputs(self):
        self.assertEqual(self.request('/api/reset',{}, {'X-Connect-Token':'wrong'})[0],403)
        self.assertEqual(self.request('/api/state',headers={'Host':'untrusted.example'})[0],403)
        self.assertEqual(self.request('/api/reset',{}, {'Host':'untrusted.example'})[0],403)
        for data in ({'text':'demo survey','lang':[]},{'text':None,'lang':'en-IN'},[],{'text':'x','lang':'xx-IN'}):
            self.assertEqual(self.request('/api/plan',data)[0],400)
        self.assertEqual(self.request('/not-found')[0],404)
        self.assertEqual(self.request('/api/obstacle',{})[0],400)
        self.assertEqual(self.fleet.status,'Ready')
    def test_demo_voice_is_explicitly_unavailable(self):
        for endpoint in ('speak','transcribe'):
            code,result=self.request('/api/'+endpoint,{'lang':'en-IN'})
            self.assertEqual(code,400);self.assertIn('live Sarvam',result['error'])
    def test_examples_and_pause_resume(self):
        self.assertEqual(self.request('/api/examples'),(200,EXAMPLES))
        result=self.compile('demo survey');self.request('/api/approve',{'id':result['id']})
        self.request('/api/pause',{});old=self.fleet.snapshot();self.fleet.tick()
        self.assertEqual(old,self.fleet.snapshot())
        self.request('/api/resume',{});self.assertEqual(self.fleet.status,'Running')
        self.fleet.tick();self.request('/api/obstacle',{});self.assertEqual(self.request('/api/replan',{})[0],200)
        self.assertEqual(self.fleet.status,'Running')
    def test_estop_favicon_and_ros_status(self):
        self.assertEqual(self.request('/favicon.ico')[0],204)
        _,html=self.request('/')
        self.assertIn(b'<link rel="icon" href="/favicon.ico">',html)
        self.assertNotIn(b'href="data:,"',html)
        _,st=self.request('/api/state')
        self.assertFalse(st['ros']['connected'])
        self.assertEqual(st['ros']['mode'],'standalone')
        plan=self.compile('demo round_trip')
        self.assertIn('assignment',plan)
        self.request('/api/approve',{'id':plan['id']})
        pending=self.compile('demo survey')
        code,st=self.request('/api/estop',{})
        self.assertEqual(code,200);self.assertEqual(st['status'],'Held')
        self.assertEqual(self.request('/api/approve',{'id':pending['id']})[0],400)
    def test_ros_heartbeat_truthful(self):
        code,st=self.request('/api/ros/heartbeat',{'simulator':'gazebo_classic','status':'Running','replans':2,'last_event':'Obstacle at (3,3)','robots':{'R1':{'odom_received':True,'x':1.0,'y':1.0,'yaw':0.0}},'obstacles':[[3,3]]})
        self.assertEqual(code,200)
        self.assertTrue(st['ros']['connected'])
        self.assertEqual(st['ros']['mode'],'ros2_gazebo')
        self.assertEqual(st['ros']['simulator'],'gazebo_classic')
        self.assertEqual(st['authoritative_source'],'ros2_gazebo')
        self.assertEqual(st['status'],'Running')
        self.assertEqual(st['replans'],2)
        self.assertEqual(st['dynamic_obstacles'],[[3,3]])
    def heartbeat(self,status='Ready'):
        return self.request('/api/ros/heartbeat',{
            'simulator':'gazebo_classic','status':status,'replans':0,'active_robots':[],
            'robots':{'R1':{'odom_received':True,'x':2.0,'y':1.0,'yaw':0.0},
                      'R2':{'odom_received':True,'x':1.0,'y':6.0,'yaw':0.0}},'obstacles':[]})
    def drain_commands(self):
        return self.request('/api/ros/commands',headers={'X-Connect-Token':self.token})[1]['commands']
    def test_first_ros_connection_invalidates_standalone_approval(self):
        plan=self.compile()
        self.assertEqual(plan['execution_source'],'standalone')
        self.heartbeat()
        self.assertEqual(self.request('/api/approve',{'id':plan['id']})[0],400)
        self.assertEqual(self.drain_commands(),[])
        self.assertEqual(self.fleet.status,'Ready')
    def test_ros_loss_never_falls_back_or_replays_queued_motion(self):
        with patch('connect.time.monotonic',return_value=100):
            self.heartbeat('Running')
            queued=self.compile()
            self.assertEqual(queued['execution_source'],'ros2_gazebo')
            self.assertEqual(self.request('/api/approve',{'id':queued['id']})[0],200)
            pending=self.compile()
        with patch('connect.time.monotonic',return_value=104):
            _,state=self.request('/api/state')
            self.assertEqual((state['authoritative_source'],state['status']),('ros2_disconnected','Blocked'))
            self.assertFalse(state['ros']['connected'])
            self.assertTrue(state['ros']['safety_latched'])
            self.assertEqual(state['robots'],[])
            self.assertEqual(state['ros']['robots']['R1']['x'],2.0)
            self.assertEqual(self.request('/api/approve',{'id':pending['id']})[0],400)
            for route in ('resume','replan','obstacle','reset'):
                self.assertEqual(self.request('/api/'+route,{})[0],400,route)
            self.assertEqual(self.request('/api/plan',{'text':'demo survey'})[0],400)
            self.assertEqual([c['type'] for c in self.drain_commands()],['estop'])
            self.assertEqual(self.drain_commands(),[])
            before=self.fleet.snapshot()
            with patch.object(self.halted,'wait',side_effect=[False,True]):
                self.clock.run()
            self.assertEqual(self.fleet.snapshot(),before)
    def test_ros_reconnect_requires_reset_and_clears_unobserved_stale_queue(self):
        with patch('connect.time.monotonic',return_value=100):
            self.heartbeat()
            plan=self.compile()
            self.request('/api/approve',{'id':plan['id']})
        # No state poll observes the gap: the reconnect heartbeat must detect it itself.
        with patch('connect.time.monotonic',return_value=104):
            _,state=self.heartbeat('Completed')
            self.assertTrue(state['ros']['connected'])
            self.assertTrue(state['ros']['safety_latched'])
            self.assertEqual(state['status'],'Blocked')
            self.assertEqual([c['type'] for c in self.drain_commands()],['estop'])
            self.assertEqual(self.request('/api/resume',{})[0],400)
            self.assertEqual(self.request('/api/reset',{})[0],200)
            self.assertEqual([c['type'] for c in self.drain_commands()],['reset'])
            replacement=self.compile()
            self.assertEqual(self.request('/api/approve',{'id':replacement['id']})[0],200)
            self.assertEqual([c['type'] for c in self.drain_commands()],['mission'])
            self.assertEqual(self.fleet.status,'Ready')
    def test_delayed_command_delivery_expires_even_with_fresh_telemetry(self):
        with patch('connect.time.monotonic',return_value=100):
            self.heartbeat()
            plan=self.compile()
            self.request('/api/approve',{'id':plan['id']})
        with patch('connect.time.monotonic',return_value=102):
            self.heartbeat()
        with patch('connect.time.monotonic',return_value=104):
            self.assertEqual([c['type'] for c in self.drain_commands()],['estop'])
            _,state=self.request('/api/state')
            self.assertTrue(state['ros']['connected'])
            self.assertTrue(state['ros']['safety_latched'])
            self.assertEqual(state['status'],'Blocked')
    def test_ros_transition_cancels_inflight_standalone_compile(self):
        entered=threading.Event();release=threading.Event();results=[]
        def delayed(text,lang):
            entered.set()
            if not release.wait(3):raise RuntimeError('Test timed out')
            return demo_plan_auto(text,lang)
        with patch('connect.demo_plan_auto',side_effect=delayed):
            worker=threading.Thread(target=lambda:results.append(self.request('/api/plan',{'text':'demo survey'})))
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.heartbeat()
            finally:
                release.set();worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(results[0][0],400)
        self.assertIn('cancelled',results[0][1]['error'])
        self.assertEqual(self.drain_commands(),[])
    def test_standalone_clock_still_ticks_before_any_ros_connection(self):
        plan=self.compile()
        self.request('/api/approve',{'id':plan['id']})
        with patch.object(self.halted,'wait',side_effect=[False,True]),patch.object(self.fleet,'tick',wraps=self.fleet.tick) as tick:
            self.clock.run()
        tick.assert_called_once()
        self.assertEqual(self.request('/api/state')[1]['authoritative_source'],'standalone')
    def test_ros_authoritative_command_queue_and_estop(self):
        # Activate ROS/Gazebo mode with a live heartbeat
        self.request('/api/ros/heartbeat',{'simulator':'gazebo_classic','status':'Ready','replans':0,'robots':{'R1':{'odom_received':True,'x':1.0,'y':1.0,'yaw':0.0},'R2':{'odom_received':True,'x':1.0,'y':6.0,'yaw':0.0}},'obstacles':[]})
        # Queue must require X-Connect-Token
        self.assertEqual(self.request('/api/ros/commands')[0],403)
        # Ambiguous 'none' plan cannot be approved or dispatched
        amb=self.compile('Come back')
        self.assertEqual(amb['mission'],'none')
        self.assertEqual(self.request('/api/approve',{'id':amb['id']})[0],400)
        # Approve mission -> dispatched to ROS queue, NOT standalone grid
        plan=self.compile('demo round_trip')
        self.request('/api/approve',{'id':plan['id']})
        self.assertEqual(self.fleet.status,'Ready')
        self.request('/api/pause',{})
        self.request('/api/resume',{})
        self.request('/api/obstacle',{})
        code,data=self.request('/api/ros/commands',headers={'X-Connect-Token':self.token})
        self.assertEqual(code,200)
        self.assertEqual([c['type'] for c in data['commands']],['mission','pause','pause','obstacle'])
        # Queue drains once
        _,data2=self.request('/api/ros/commands',headers={'X-Connect-Token':self.token})
        self.assertEqual(data2['commands'],[])
        # E-STOP clears queued motion commands and enqueues estop
        p2=self.compile('demo survey')
        self.request('/api/approve',{'id':p2['id']})
        p3=self.compile('demo round_trip north')
        self.request('/api/estop',{})
        self.assertEqual(self.request('/api/approve',{'id':p3['id']})[0],400)
        _,data3=self.request('/api/ros/commands',headers={'X-Connect-Token':self.token})
        self.assertEqual([c['type'] for c in data3['commands']],['estop'])


class TestLiveServerOfflineSource(unittest.TestCase):
    request=TestHTTP.request
    tearDown=TestHTTP.tearDown
    def setUp(self):
        self.server,self.fleet,self.halted,self.clock=create_server(0,False,'mock-not-a-real-key')
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        _,html=self.request('/')
        self.token=re.search(r'token="([^"]+)"',html.decode()).group(1)
    def test_offline_source_on_live_server(self):
        with patch('connect.Sarvam.plan_auto',side_effect=AssertionError('No paid calls')) as api:
            code,result=self.request('/api/plan',{'text':'Pause the mission.','source':'offline_presets'})
            self.assertEqual(code,200)
            self.assertEqual((result['mission'],result['source'],result['detected_language']),('pause','offline_presets','en-IN'))
            api.assert_not_called()
    def test_auto_transcribe_and_speak_fallback_on_live_server(self):
        with patch('connect.Sarvam.transcribe_auto',return_value={'text':'হ্যালো','detected_language':'bn-IN','language_probability':0.92}) as tr:
            req=urllib.request.Request(self.base+'/api/transcribe',data=b'RIFFtest',headers={'Content-Type':'audio/wav','X-Connect-Token':self.token})
            with self.opener.open(req,timeout=3) as resp:
                data=json.load(resp)
            self.assertEqual((data['detected_language'],data['language_label'],data['language_probability']),('bn-IN','Bengali',0.92))
            self.assertEqual(tr.call_args[0][2],'unknown')
        with patch('connect.Sarvam.speak',return_value=b'RIFFwav') as sp:
            req=urllib.request.Request(self.base+'/api/speak',data=b'{}',headers={'Content-Type':'application/json','X-Connect-Token':self.token})
            with self.opener.open(req,timeout=3) as resp:
                self.assertEqual(resp.headers.get('X-Spoken-Language'),'bn-IN')
                self.assertEqual(resp.headers.get('X-Language-Fallback'),'false')
                self.assertEqual(resp.read(),b'RIFFwav')
            self.assertEqual(sp.call_args[0][1],'bn-IN')
        with patch('connect.Sarvam.speak',return_value=b'RIFFwav') as sp:
            req=urllib.request.Request(self.base+'/api/speak',data=json.dumps({'lang':'as-IN'}).encode(),headers={'Content-Type':'application/json','X-Connect-Token':self.token})
            with self.opener.open(req,timeout=3) as resp:
                self.assertEqual(resp.headers.get('X-Spoken-Language'),'en-IN')
                self.assertEqual(resp.headers.get('X-Language-Fallback'),'true')
            self.assertEqual(sp.call_args[0][1],'en-IN')
    def test_disconnected_or_latched_ros_never_speaks_completed_status(self):
        with patch('connect.time.monotonic',return_value=100):
            self.request('/api/ros/heartbeat',{'status':'Completed','robots':{},'obstacles':[]})
            with patch('connect.Sarvam.speak',return_value=b'RIFFwav') as speak:
                self.assertEqual(self.request('/api/speak',{'lang':'en-IN'})[0],200)
                self.assertEqual(speak.call_args.args[0],'All assigned waypoints reached')
        with patch('connect.time.monotonic',return_value=104),patch('connect.Sarvam.speak') as speak:
            code,result=self.request('/api/speak',{'lang':'en-IN'})
            self.assertEqual(code,400)
            self.assertIn('cannot be confirmed',result['error'])
            self.request('/api/ros/heartbeat',{'status':'Completed','robots':{},'obstacles':[]})
            self.assertEqual(self.request('/api/speak',{'lang':'en-IN'})[0],400)
            speak.assert_not_called()
    def test_speech_is_discarded_if_ros_disconnects_during_generation(self):
        with patch('connect.time.monotonic',return_value=100) as now:
            self.request('/api/ros/heartbeat',{'status':'Completed','robots':{},'obstacles':[]})
            def expire(text,lang):
                now.return_value=104
                return b'RIFFwav'
            with patch('connect.Sarvam.speak',side_effect=expire) as speak:
                code,result=self.request('/api/speak',{'lang':'en-IN'})
            self.assertEqual(code,400)
            self.assertIn('cannot be confirmed',result['error'])
            speak.assert_called_once()
    def test_ros_nearest_selection_pinned_to_preview_and_dispatch(self):
        # Place R2 right next to north (10,1) while R1 is far at (1,1).
        self.request('/api/ros/heartbeat',{
            'simulator':'gazebo_classic','status':'Ready','replans':0,'active_robots':[],
            'robots':{
                'R1':{'odom_received':True,'x':1.0,'y':1.0,'yaw':0.0},
                'R2':{'odom_received':True,'x':9.0,'y':1.0,'yaw':0.0},
            },'obstacles':[]})
        mocked={'mission':'round_trip','zone':'north','robot_count':1,'robot_selection':'nearest','return_to_origin':True,'summary':'Tamil one robot'}
        with patch('connect.Sarvam.plan_auto',return_value=(mocked,'ta-IN')):
            code,plan=self.request('/api/plan',{'text':'ஒரு ரோபோவை வடக்குக்கு அனுப்பி திரும்பி வா.'})
        self.assertEqual(code,200)
        self.assertEqual(plan['selected_robots'],['R2'])
        self.assertEqual(plan['robot_count'],1)
        self.assertEqual(plan['return_to_origin'],True)
        self.assertIn('R2 (nearest)',plan['assignment'])
        self.assertIn('R1 → standby',plan['assignment'])
        self.request('/api/approve',{'id':plan['id']})
        _,cmds=self.request('/api/ros/commands',headers={'X-Connect-Token':self.token})
        dispatched=cmds['commands'][0]['mission']
        self.assertEqual(dispatched['selected_robots'],['R2'])
        self.assertEqual(dispatched['robot_count'],1)
        self.assertEqual(dispatched['robot_selection'],'nearest')

if __name__=='__main__':unittest.main()
