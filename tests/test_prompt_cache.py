import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import bench


class PromptCache(unittest.TestCase):
    def test_clearing_empties_both_caches(self):
        with mock.patch.object(bench.server_config, 'Admin') as admin:
            bench.clear_prompt_cache(object())
        paths = [c.args[0] for c in admin.return_value.call.call_args_list]
        self.assertEqual(paths, ['/admin/api/ssd-cache/clear', '/admin/api/hot-cache/clear'])

    def test_needs_one_request_and_one_guest(self):
        for extra in ([], ['--max-guests', '2', '--max-concurrent-requests', '1']):
            with self.assertRaises(SystemExit):
                bench.main(['plan', '--clear-prompt-cache', *extra])


if __name__ == '__main__':
    unittest.main()


class ConstrainedToolCalls(unittest.TestCase):
    def test_model_definition_turns_it_on_and_default_keeps_it_off(self):
        import server_config
        pol = {'context_tokens': 1, 'max_output_tokens': 2, 'temperature': 0.6, 'top_p': 1, 'top_k': 20, 'thinking_tokens': None}
        self.assertIs(server_config.expected_model(pol, 1, {})['constrained_tool_calls'], False)
        want = server_config.expected_model(pol, 1, {}, True)
        self.assertIs(want['constrained_tool_calls'], True)
        self.assertIn('constrained_tool_calls', server_config.differences(want, {'constrained_tool_calls': False}))
        self.assertNotIn('constrained_tool_calls', server_config.differences(want, {'constrained_tool_calls': True}))
        off = server_config.expected_model(pol, 1, {})
        self.assertNotIn('constrained_tool_calls', server_config.differences(off, {}))
        self.assertIn('constrained_tool_calls', server_config.differences(off, {'constrained_tool_calls': True}))
