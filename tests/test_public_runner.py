import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import catalog
import bench as runner
from inference import Endpoint,apply_policy

class PublicRunner(unittest.TestCase):
    def config(self):return {'schema':1,'profile':{'name':'standard'},'environment':{},'models':[{'id':'m','label':'Model','backend':'endpoint','deployment':'local','url':'http://127.0.0.1:9000','model':'test'}]}
    def test_required_offline_wins_over_profile_and_cli(self):
        cfg=self.config();cfg['profile']={'name':'custom','overrides':{'internet':'on'}}
        for row in catalog.select(groups=['abi-response']):self.assertEqual(runner.effective(row,cfg,'on',2)['internet'],'off')
    def test_video_overrides_output_and_thinking(self):
        p=runner.effective(catalog.select(['001'])[0],self.config(),'on',1)
        self.assertEqual((p['max_output_tokens'],p['thinking_tokens']),(32768,None))
    def test_policy_does_not_silently_keep_agent_effort(self):
        data={'max_tokens':70000,'thinking':{'type':'adaptive'},'output_config':{'effort':'low'}}
        before=copy.deepcopy(data)
        p=runner.effective(catalog.select(['101'])[0],self.config(),'on',1)
        out=apply_policy(data,p)
        self.assertEqual(out['max_tokens'],65536);self.assertNotIn('output_config',out)
        self.assertEqual(out['thinking'],{'type':'enabled','budget_tokens':32768});self.assertEqual(data,before)
    def test_remote_endpoints_require_https_and_no_embedded_credentials(self):
        for url in ('http://example.com','https://key@example.com','https://example.com?key=secret'):
            with self.assertRaises(ValueError):Endpoint(url,'m','secret',allow_remote=True)
        e=Endpoint('https://example.com/api','m','secret',allow_remote=True,auth='x-api-key')
        self.assertEqual(e.headers(),{'x-api-key':'secret'});self.assertEqual(e.prefix,'/api');self.assertEqual(e.port,443)
    def test_standard_rejects_unverified_or_modified_controls(self):
        for field,value in [('overrides',{'thinking_tokens':100}),('unverified_controls',['thinking_tokens'])]:
            cfg=self.config();cfg['profile'][field]=value
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'config.json';p.write_text(json.dumps(cfg))
                with self.assertRaises(ValueError):runner.load_config(p)
    def test_managed_backend_defers_to_an_installed_app(self):
        cfg=self.config();cfg['models']=[{'id':'m','label':'M','backend':'omlx','deployment':'local','checkpoint':'/nonexistent','executable':'/nonexistent'}]
        with tempfile.TemporaryDirectory() as d,patch.object(runner,'INSTALLED_APP',d):
            with self.assertRaisesRegex(ValueError,'use the installed backend'):runner.validate(cfg,[])
            cfg['models'][0]['separate_process']=True
            with self.assertRaises(ValueError) as caught:runner.validate(cfg,[])
            self.assertNotIn('installed backend',str(caught.exception))

    def test_fixtures_that_need_extra_tools_use_the_plain_base(self):
        cfg={'environment':{'linux_base':'plain-linux','darwin_base':'plain-darwin'},'profile':{'name':'standard'}}
        tools=catalog.select(['419'])[0];plain=catalog.select(['004'])[0]
        self.assertEqual(runner.effective(tools,cfg,'on',1)['linux_base'],'plain-linux')
        self.assertEqual(runner.effective(plain,cfg,'on',1)['linux_base'],'plain-linux')

    def test_default_profile_requires_endpoint_qualification(self):
        with self.assertRaisesRegex(ValueError,'qualification'):runner.validate(self.config(),catalog.select(['101']))
    def test_response_request_and_grade_with_local_endpoint(self):
        cfg=self.config();row=catalog.select(['101'])[0];pol=runner.effective(row,cfg,'on',1)
        text='K1: 1\nK2: -1\nK3: 88\nK4: 128\nK5: 136\nK6: 144'
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return json.dumps({'content':[{'type':'text','text':text}],'stop_reason':'end_turn'}).encode()
        with tempfile.TemporaryDirectory() as d,patch.object(runner,'urlopen',return_value=Response()) as call:
            result=runner.response(row,pol,Endpoint('http://localhost:1','test','private'),Path(d))
            self.assertTrue(result['passed']);self.assertTrue(result['completed']);self.assertIsNone(result['limits']['thinking_limit_hits'])
            body=json.loads(call.call_args.args[0].data);self.assertNotIn('tools',body);self.assertEqual(body['max_tokens'],65536)
    def test_resume_preserves_completed_wrong_answers(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';p.write_text(json.dumps(cfg));out=Path(d)/'run'
            args=['run','--config',str(p),'--id','101','--passes','1','--results',str(out)]
            with patch.object(runner,'validate'),patch.object(runner,'endpoint') as endpoint,patch.object(runner,'response',return_value={'outcome':'fail','passed':False,'completed':True}) as respond:
                endpoint.return_value.__enter__.return_value=Endpoint(cfg["models"][0]["url"],"test","private");runner.main(args);runner.main(args)
                self.assertEqual(respond.call_count,1)
            state=json.loads((out/'matrix.json').read_text());self.assertEqual(len(state['records']),1);self.assertEqual(next(iter(state['records'].values()))['outcome'],'fail')
    def test_through_pass_takes_earlier_passes_first(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';p.write_text(json.dumps(cfg));out=Path(d)/'run'
            base=['run','--config',str(p),'--id','101','--results',str(out)]
            with patch.object(runner,'validate'),patch.object(runner,'endpoint') as endpoint,patch.object(runner,'response',return_value={'outcome':'pass','passed':True,'completed':True}) as respond:
                endpoint.return_value.__enter__.return_value=Endpoint(cfg['models'][0]['url'],'test','private')
                runner.main(base+['--passes','2'])
                # A saved pass count of 2 still allows taking pass 1 alone for newly selected fixtures.
                runner.main(['run','--config',str(p),'--id','102','--results',str(out),'--passes','2','--through-pass','1'])
                self.assertEqual(respond.call_count,3)
            state=json.loads((out/'matrix.json').read_text());self.assertEqual(state['passes'],2)
            self.assertEqual(sorted(k.split('/',1)[1] for k in state['records']),['F101-v1/pass-001','F101-v1/pass-002','F102-v1/pass-001'])
            with self.assertRaises(SystemExit):runner.main(base+['--passes','2','--through-pass','3'])
    def test_published_passes_are_not_repeated(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        sample={'model_id':cfg['models'][0]['id'],'fixture_id':'101','fixture_version':1,'pass':1}
        # Only a sample from the same epoch (none, for an endpoint) and profile counts as already published.
        for record,runs in [({**sample,'epoch':None,'profile':cfg['profile']},2),(sample,3),({**sample,'epoch':None,'profile':{'name':'other'}},3)]:
            published={'records':[{'record':record}]}
            with tempfile.TemporaryDirectory() as d,patch('public_site.load_results',return_value=published),patch('public_site.public_export',return_value={}):
                p=Path(d)/'c.json';p.write_text(json.dumps(cfg));out=Path(d)/'run'
                with patch.object(runner,'validate'),patch.object(runner,'endpoint') as endpoint,patch.object(runner,'response',return_value={'outcome':'pass','passed':True,'completed':True}) as respond:
                    endpoint.return_value.__enter__.return_value=Endpoint(cfg['models'][0]['url'],'test','private')
                    runner.main(['run','--config',str(p),'--id','101','--passes','3','--skip-published','--published',d,'--results',str(out)])
                    self.assertEqual(respond.call_count,runs,record)
    def test_skip_published_needs_a_results_folder(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';p.write_text(json.dumps(cfg))
            with patch.object(runner,'validate'),self.assertRaisesRegex(ValueError,'needs --published'):
                runner.main(['run','--config',str(p),'--id','101','--skip-published','--results',str(Path(d)/'run')])
    def test_published_folder_is_passed_through(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        with tempfile.TemporaryDirectory() as d,patch('public_site.load_results',return_value={'records':[]}) as load,patch('public_site.public_export',return_value={}):
            p=Path(d)/'c.json';p.write_text(json.dumps(cfg))
            with patch.object(runner,'validate'),patch.object(runner,'endpoint') as endpoint,patch.object(runner,'response',return_value={'outcome':'pass','passed':True,'completed':True}):
                endpoint.return_value.__enter__.return_value=Endpoint(cfg['models'][0]['url'],'test','private')
                runner.main(['run','--config',str(p),'--id','101','--skip-published','--published',d,'--results',str(Path(d)/'run')])
            self.assertEqual(load.call_args.kwargs['results'],Path(d).resolve())
    def test_omlx_backends_accept_only_sampling_and_deadline_overrides(self):
        for backend,extra in [('omlx',{'checkpoint':'/nonexistent','executable':'/nonexistent'}),('installed',{'url':'http://127.0.0.1:9000','model':'test'})]:
            cfg=self.config();cfg['models']=[{'id':'m','label':'M','backend':backend,'deployment':'local',**extra}]
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'c.json'
                cfg['profile']={'name':'greedy','overrides':{'temperature':0,'top_p':1.0,'top_k':0}}
                p.write_text(json.dumps(cfg));runner.load_config(p)
                cfg['profile']={'name':'short','overrides':{'thinking_tokens':100}}
                p.write_text(json.dumps(cfg))
                with self.assertRaisesRegex(ValueError,'only sampling'):runner.load_config(p)
                cfg['profile']={'name':'offload-deadline','overrides':{'author_seconds':14400,'transport_timeout_seconds':14400},'watchdog':'enforce','stall_seconds':1800}
                p.write_text(json.dumps(cfg));loaded=runner.load_config(p)
                row={'id':'001','version':1,'kind':'coding','group':'g','targets':[]}
                pol=runner.effective(row,loaded,'off',1)
                self.assertEqual((pol['author_seconds'],pol['watchdog'],pol['stall_seconds']),(14400,'enforce',1800))
    def test_watchdog_settings_need_a_named_profile(self):
        cfg=self.config()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json'
            for profile,message in [({'name':'standard','watchdog':'enforce'},'named profile'),({'name':'x','watchdog':'kill'},'observe or enforce'),({'name':'x','stall_seconds':5},'at least 60')]:
                cfg['profile']=profile;p.write_text(json.dumps(cfg))
                with self.assertRaisesRegex(ValueError,message):runner.load_config(p)
    def test_memory_guard_profile(self):
        cfg=self.config();cfg['models']=[{'id':'m','label':'M','backend':'installed','deployment':'local','url':'http://127.0.0.1:9000','model':'test'}]
        row={'id':'001','version':1,'kind':'coding','group':'g','targets':[]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json'
            cfg['profile']={'name':'guard-38','memory_guard':{'tier':'custom','ceiling_gb':38}}
            p.write_text(json.dumps(cfg));loaded=runner.load_config(p)
            self.assertEqual(runner.effective(row,loaded,'off',1)['memory_guard'],{'tier':'custom','ceiling_gb':38})
            for profile,message in [({'name':'standard','memory_guard':{'tier':'safe'}},'named profile'),
                                    ({'name':'x','memory_guard':{'tier':'huge'}},'needs a tier'),
                                    ({'name':'x','memory_guard':{'tier':'custom'}},'exactly when'),
                                    ({'name':'x','memory_guard':{'tier':'balanced','ceiling_gb':40}},'exactly when'),
                                    ({'name':'x','memory_guard':{'tier':'custom','ceiling_gb':0}},'exactly when')]:
                cfg['profile']=profile;p.write_text(json.dumps(cfg))
                with self.assertRaisesRegex(ValueError,message):runner.load_config(p)
            cfg['models']=[{'id':'m','label':'M','backend':'omlx','deployment':'local','checkpoint':'/nonexistent','executable':'/nonexistent'}]
            cfg['profile']={'name':'guard-38','memory_guard':{'tier':'custom','ceiling_gb':38}};p.write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError,'installed oMLX backend'):runner.load_config(p)
        self.assertNotIn('memory_guard',runner.effective(row,self.config(),'off',1))
    def test_standard_profile_policy_has_no_watchdog_keys(self):
        cfg=self.config();row={'id':'001','version':1,'kind':'coding','group':'g','targets':[]}
        self.assertNotIn('watchdog',runner.effective(row,cfg,'off',1))

    def test_changed_configuration_cannot_resume(self):
        cfg=self.config();cfg['profile']={'name':'custom'}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';p.write_text(json.dumps(cfg));out=Path(d)/'run';out.mkdir()
            (out/'matrix.json').write_text(json.dumps({'configuration_sha256':'different'}))
            with self.assertRaisesRegex(ValueError,'fresh'):runner.main(['run','--config',str(p),'--id','101','--results',str(out)])
