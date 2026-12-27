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
    def test_model_sampling_replaces_catalog_default_but_not_a_profile_override(self):
        cfg=self.config();model=cfg['models'][0];row=catalog.select(['101'])[0]
        base=runner.effective(row,cfg,'on',1);self.assertIs(runner.model_policy(model,base,cfg['profile']),base)
        model['sampling']={'temperature':0.7,'top_k':20,'source':'model card'}
        pol=runner.model_policy(model,base,cfg['profile'])
        self.assertEqual((pol['temperature'],pol['top_p'],pol['top_k'],pol['sampling_source']),(0.7,base['top_p'],20,'model card'))
        self.assertEqual((base['temperature'],base['top_p'],base['top_k']),(1.0,0.95,0))
        cfg['profile']={'name':'cool','overrides':{'temperature':0.2}}
        pol=runner.model_policy(model,runner.effective(row,cfg,'on',1),cfg['profile'])
        self.assertEqual((pol['temperature'],pol['top_k']),(0.2,20))
    def test_model_sampling_needs_known_controls_and_a_source(self):
        for bad in ({'temperature':1.0},{'source':'card'},{'temperature':1.0,'source':''},{'temperature':-1,'source':'card'},
                    {'top_p':0,'source':'card'},{'top_k':1.5,'source':'card'},{'seed':1,'temperature':1.0,'source':'card'},'card'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):runner.check_sampling(bad)
        runner.check_sampling({'temperature':1.0,'top_p':0.95,'top_k':0,'source':'card'})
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
    def test_published_passes_are_not_repeated(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        sample={'model_id':cfg['models'][0]['id'],'fixture_id':'101','fixture_version':1,'pass':1}
        # Only a sample with the same series label (none here) and profile counts as already published.
        for record,runs in [({**sample,'profile':cfg['profile']},2),(sample,3),({**sample,'series':'other','profile':cfg['profile']},3),({**sample,'profile':{'name':'other'}},3)]:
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
        for backend,extra in [('installed',{'url':'http://127.0.0.1:9000','model':'test'})]:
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
    def test_coding_policy_records_the_watchdog_mode_and_rule_version(self):
        cfg=self.config();row={'id':'001','version':1,'kind':'coding','group':'g','targets':[]}
        p=runner.effective(row,cfg,'off',1)
        self.assertEqual((p['watchdog'],p['watchdog_version'],p['stall_seconds']),('enforce',runner.watchdog.VERSION,1800))
        cfg['profile']={'name':'observe-only','watchdog':'observe'}
        self.assertEqual(runner.effective(row,cfg,'off',1)['watchdog'],'observe')
        self.assertNotIn('watchdog',runner.effective({**row,'kind':'response'},self.config(),'off',1))

    def test_changed_configuration_resumes_in_the_same_folder(self):
        cfg=self.config();cfg['profile']={'name':'endpoint','unverified_controls':['thinking_tokens']}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';out=Path(d)/'run'
            with patch.object(runner,'validate'),patch.object(runner,'endpoint') as endpoint,patch.object(runner,'response',return_value={'outcome':'pass','passed':True,'completed':True}):
                endpoint.return_value.__enter__.return_value=Endpoint(cfg['models'][0]['url'],'test','private')
                p.write_text(json.dumps(cfg));runner.main(['run','--config',str(p),'--id','101','--passes','1','--results',str(out)])
                # A changed deployment (here the model revision) adds its receipt; earlier samples keep theirs.
                cfg['models'][0]['revision']='two';p.write_text(json.dumps(cfg))
                runner.main(['run','--config',str(p),'--id','101','--passes','2','--results',str(out)])
            state=json.loads((out/'matrix.json').read_text())
            used=[r['deployment_sha256'] for r in state['records'].values()]
            self.assertEqual(len(set(used)),2);self.assertEqual(set(used),set(state['deployments']))
            self.assertEqual({v.get('revision') for v in state['deployments'].values()},{None,'two'})
