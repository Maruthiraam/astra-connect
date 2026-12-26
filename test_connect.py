"""Local HTTP workflow tests. No Sarvam network calls or robot hardware."""
import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from commands import EXAMPLES, LANGS, demo_plan
from connect import create_server
from mission import BASES


class TestExamples(unittest.TestCase):
    def test_multilingual_presets(self):
        for lang in LANGS:
            for kind,text in EXAMPLES[lang].items():
                with self.subTest(lang=lang,kind=kind):
                    result=demo_plan(text,lang)
                    self.assertEqual(result['mission'],kind)
                    self.assertEqual(result['zone'],'all')
                    self.assertIn('not AI',result['summary'])
    def test_legacy_and_named_zone(self):
        for kind in ('survey','return','hold','round_trip'):
            self.assertEqual(demo_plan('demo '+kind,'en-IN')['mission'],kind)
        for zone in ('north','south','center','all'):
            self.assertEqual(demo_plan('demo round_trip '+zone,'en-IN')['zone'],zone)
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


if __name__=='__main__':unittest.main()
