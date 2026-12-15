import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import public_site as site

class PublicSite(unittest.TestCase):
    def test_result_export_excludes_private_runtime_and_connection_fields(self):
        state={'schema':1,'models':[{'id':'m','label':'M','url':'https://secret.example','api_key':'secret'}],'records':{'r':{'model_id':'m','fixture_id':'101','fixture_version':1,'pass':1,'outcome':'pass','passed':True,'completed':True,'error':'secret','runtime_settings':{'api_key':'secret'},'thinking':'private'}}}
        result=site.public_export(state);text=json.dumps(result)
        self.assertNotIn('secret',text);self.assertNotIn('private',text);self.assertEqual(result['records']['r']['outcome'],'pass')
    def test_rendering_is_independent_of_collection_metadata(self):
        model={'id':'m'};fixture={'id':'101','version':1}
        r={'model_id':'m','fixture_id':'101','fixture_version':1,'pass':1,'outcome':'fail','completed':True}
        before=site.cell(model,fixture,{'records':[{'record':r,'series':'m'}]})
        r.update(note='extra',controller_lock_sha256='abc')
        self.assertEqual(before,site.cell(model,fixture,{'records':[{'record':r,'series':'m'}]}))
    def test_time_range_includes_failed_completions_excludes_timeouts(self):
        row={'id':'101','version':1};base={'model_id':'m','fixture_id':'101','fixture_version':1}
        records=[{**base,'completed':True,'outcome':'pass','grade':{'seconds':5}},{**base,'completed':True,'outcome':'fail','grade':{'seconds':20}},{**base,'completed':False,'outcome':'timeout','grade':{'seconds':1800}}]
        data={'models':[{'id':'m','deployment':'local'}],'records':[{'record':r,'series':'m'} for r in records]}
        self.assertEqual(site.times(row,data,'local'),'0:05–0:20 (m:ss; 2 completed samples, concurrency 1)');self.assertEqual(site.times(row,data,'cloud'),'Not yet measured')
    def test_runtime_epoch_summary_matches_current_pins(self):
        self.assertEqual(site.current_epoch_mismatches(),[])
        epochs=site.runtime_epochs()
        self.assertEqual([k for k,v in epochs.items() if v['current']],[json.loads((site.ROOT/'environment/runtime-epochs.json').read_text())['current']])
        for e in epochs.values():
            self.assertTrue((site.ROOT/e['patches']).exists());self.assertTrue(e['pins_url'].endswith('environment/environment.json'))
    def test_external_results_folder_with_campaigns(self):
        r={'model_id':'m','fixture_id':'101','fixture_version':1,'pass':1,'outcome':'pass','passed':True,'completed':True,'epoch':'R2'}
        state={'schema':1,'models':[{'id':'m','label':'Model M'}],'records':{'m/F101-v1/pass-001':r}}
        catalog_before=(site.ROOT/'FIXTURES.md').read_text()
        with tempfile.TemporaryDirectory() as d:
            results=Path(d)/'res';run=results/'campaigns/c1/R2/runs/x';run.mkdir(parents=True)
            (run/'fixture-results.json').write_text(json.dumps(state))
            data=site.load_results(results=results)
            self.assertEqual(data['sources'],['campaigns/c1/R2/runs/x/fixture-results.json'])
            self.assertEqual([m['label'] for m in data['models']],['Model M · R2'])
            site.build(results=results,out=Path(d)/'out',source_base='https://example.test/res/blob/main/')
            payload=json.loads((Path(d)/'out/data.json').read_text())
            self.assertEqual(payload['source_base'],'https://example.test/res/blob/main/')
            self.assertEqual(payload['records'][0]['source'],'campaigns/c1/R2/runs/x/fixture-results.json')
            text=(results/'RESULTS.md').read_text()
            self.assertIn('Model M · R2',text);self.assertIn(site.HARNESS+'FIXTURES.md',text)
            self.assertIn('(campaigns/c1/R2/runs/x/fixture-results.json)',text)
        # This repository's catalog is left alone.
        self.assertEqual((site.ROOT/'FIXTURES.md').read_text(),catalog_before)
    def test_default_build_writes_catalog_and_forwarding_page(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'site').mkdir();(root/'site/stale.js').write_text('old')
            with unittest.mock.patch.object(site,'fixtures',return_value=[]):site.build(root)
            self.assertIn(site.RESULTS_SITE,(root/'FIXTURES.md').read_text())
            self.assertEqual(sorted(p.name for p in (root/'site').iterdir()),['.nojekyll','index.html'])
            self.assertIn('url='+site.RESULTS_SITE,(root/'site/index.html').read_text())
            self.assertFalse((root/'results').exists())
    def test_catalog_has_complete_sections_and_real_prompt_links(self):
        data=site.load_results();rows=site.fixtures(data)
        self.assertEqual(len(rows),len(site.catalog()['fixtures']))
        for row in rows:
            for key in ('description','why','architecture','grading','parameters','local_time','cloud_time'):self.assertTrue(row[key],(row['id'],key))
            if row['status']!='blocked':
                self.assertTrue(row['prompts'],row['id'])
                for prompt in row['prompts']:self.assertTrue((site.ROOT/prompt).is_file())
    def test_attempt_conflicts_are_rejected_not_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);state={'models':[{'id':'m','label':'M'}],'records':{'a':{'model_id':'m','fixture_id':'101','fixture_version':1,'pass':1,'outcome':'pass'}}}
            for name in ('a','b'):
                f=root/'results/runs'/name/'fixture-results.json';f.parent.mkdir(parents=True);f.write_text(json.dumps(state));state['records']['a']['outcome']='fail'
            with self.assertRaisesRegex(ValueError,'Conflicting'):site.load_results(root)
    def test_epochs_and_profiles_are_separate_rows_not_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base={'model_id':'m','fixture_id':'101','fixture_version':1,'pass':1}
            records={'old':{**base,'outcome':'pass'},'new':{**base,'outcome':'fail','epoch':'R2'},
                     'greedy':{**base,'outcome':'pass','epoch':'R2','profile':{'name':'greedy','overrides':{'temperature':0}}},
                     'cloud':{**base,'model_id':'c','outcome':'pass','epoch':None}}
            f=root/'results/runs/a/fixture-results.json';f.parent.mkdir(parents=True)
            f.write_text(json.dumps({'models':[{'id':'m','label':'M'},{'id':'c','label':'C','deployment':'cloud'}],'records':records}))
            data=site.load_results(root)
            self.assertEqual([(m['id'],m['label']) for m in data['models']],[('m@R1','M · R1'),('m@R2','M · R2'),('m@R2+greedy','M · R2 · greedy'),('c','C')])
            self.assertEqual(len(data['records']),4)
            self.assertEqual(site.cell(data['models'][1],{'id':'101','version':1,'status':'active'},data),'Fail')
    def test_sample_identity_reads_old_records_as_r1_standard(self):
        r={'model_id':'m','fixture_id':'101','fixture_version':1,'pass':2}
        self.assertEqual(site.sample_identity(r),('m','101',1,2,'R1','standard'))
        self.assertEqual(site.sample_identity({**r,'epoch':None,'profile':{'name':'p'}}),('m','101',1,2,None,'p'))


class LegacyNames(unittest.TestCase):
    def test_earlier_n_gram_keys_export_as_ple(self):
        import public_site
        state = {'models': [{'id': 'm', 'label': 'M', 'ngrams': True}],
                 'records': {'k': {'model_id': 'm', 'policy': {'ngram_placement': 'ssd_when_applicable'}}}}
        out = public_site.public_export(state)
        self.assertEqual(out['models'][0]['ple'], True)
        self.assertEqual(out['records']['k']['policy'], {'ple_placement': 'ssd_when_applicable'})
