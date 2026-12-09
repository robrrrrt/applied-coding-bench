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
