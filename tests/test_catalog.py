import json
from pathlib import Path
import sys
import subprocess
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import catalog


class CatalogPolicy(unittest.TestCase):
    def test_cli_pass_count_and_required_offline_policy_are_effective(self):
        root=Path(__file__).resolve().parents[1]
        plan=json.loads(subprocess.check_output([
            sys.executable,str(root/'tools/bench.py'),'plan',
            '--id','F101','--group','kernel','--passes','2','--internet','on'],text=True))
        self.assertEqual(plan['passes'],2)
        self.assertEqual({r['id'] for r in plan['fixtures']},{'101','701','702','703','704','705'})
        self.assertTrue(all(r['policy']['passes']==2 for r in plan['fixtures']))
        recall=next(r for r in plan['fixtures'] if r['id']=='101')
        self.assertEqual(recall['policy']['internet'],'off')

    def test_ids_are_unique_and_full_scope_includes_preparation(self):
        rows=catalog.catalog()['fixtures']
        self.assertEqual(len({r['id'] for r in rows}),len(rows))
        selected=catalog.select()
        self.assertEqual({r['id'] for r in selected},{r['id'] for r in rows})
        self.assertTrue(all(r['version']==1 for r in rows))
        # Qualification can eventually admit every feasible fixture. Selection
        # must still include unfinished entries whenever they are present.
        with patch('catalog.catalog',return_value={'fixtures':[
                {'id':'901','group':'example','status':'active'},
                {'id':'902','group':'example','status':'preparing'},
                {'id':'903','group':'example','status':'blocked'}]}):
            self.assertEqual({r['id'] for r in catalog.select()},{'901','902','903'})

    def test_three_passes_by_default(self):
        root=Path(__file__).resolve().parents[1]
        plan=json.loads(subprocess.check_output([sys.executable,str(root/'tools/bench.py'),'plan','--id','F101'],text=True))
        self.assertEqual(plan['passes'],3)
        self.assertEqual(catalog.policy(catalog.select(['101'])[0])['passes'],3)

    def test_offline_is_mandatory_with_internet_flag_on(self):
        for row in catalog.select(groups=['abi-response']):
            self.assertEqual(catalog.policy(row,'on')['internet'],'off')
            self.assertEqual(catalog.policy(row,'off')['internet'],'off')
            self.assertEqual(catalog.policy(row)['thinking_tokens'],32768)

    def test_original_video_contract_is_preserved(self):
        row=catalog.select(['F001'])[0]
        policy=catalog.policy(row,'on')
        self.assertEqual(policy['max_output_tokens'],32768)
        self.assertIsNone(policy['thinking_tokens'])
        self.assertEqual(catalog.policy(row,'off')['internet'],'off')

    def test_selected_ids_and_groups_form_a_union(self):
        rows=catalog.select(['2','003'],['native'])
        self.assertEqual({r['id'] for r in rows},{'002','003'})
        for row in rows:
            p=catalog.policy(row)
            self.assertEqual((p['context_tokens'],p['max_output_tokens'],p['thinking_tokens']),
                             (131072,65536,32768))
            self.assertEqual((p['thinking_mode'],p['effort']),('adaptive','high'))
        with self.assertRaises(ValueError):catalog.select(['999'])
