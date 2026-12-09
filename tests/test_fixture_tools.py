import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import fixture_tools
import tart_guest


class FakeGuest:
    def __init__(self, system='Linux'):
        self.calls = []
        self.system = system

    def run(self, *command, data=None, timeout=300, check=True):
        self.calls.append((command, data))
        if command[:2] == ('uname', '-s'):
            return mock.Mock(stdout=self.system.encode() + b'\n', returncode=0)
        if command[:2] == ('/bin/sh', '-ec') and 'exec' in command[2]:
            return mock.Mock(stdout=b'{"tools": {}}', stderr=b'', returncode=0)
        return mock.Mock(stdout=b'', stderr=b'', returncode=0)


class FixtureTools(unittest.TestCase):
    def test_only_the_listed_fixtures_need_tools(self):
        self.assertEqual(fixture_tools.needs('419'), ['cmake', 'go', 'ninja'])
        self.assertEqual(fixture_tools.needs('420'), ['cmake', 'go', 'ninja'])
        self.assertEqual(fixture_tools.needs('004'), [])
        self.assertEqual(fixture_tools.needs(None), [])

    def test_context_is_scoped_to_the_fixture(self):
        self.assertFalse(getattr(tart_guest.CONTEXT, 'tools', None))
        with fixture_tools.using('419'):
            self.assertEqual(tart_guest.CONTEXT.tools, ['cmake', 'go', 'ninja'])
        self.assertFalse(getattr(tart_guest.CONTEXT, 'tools', None))
        with fixture_tools.using('004'):
            self.assertFalse(tart_guest.CONTEXT.tools)

    def test_install_sends_each_verified_archive_and_runs_the_installer_offline(self):
        guest = FakeGuest('Darwin')
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'archive'
            archive.write_bytes(b'bytes')
            with mock.patch.object(fixture_tools, 'fetch', return_value=archive) as fetch:
                fixture_tools.install(guest, ['go', 'ninja'])
        self.assertEqual(fetch.call_count, 2)
        script = guest.calls[-1][1].decode()
        self.assertIn("staged=True", script)
        self.assertIn("names=['go', 'ninja']", script)
        sent = [c for c in guest.calls if c[1] == b'bytes']
        self.assertEqual(len(sent), 2)

    def test_fetch_rejects_a_download_that_does_not_match_its_pin(self):
        pin = {'filename': 'x.tar.gz', 'sha256': '0' * 64, 'size': 3, 'url': 'https://example.invalid/x'}
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.side_effect = [b'abc', b'']
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'ACB_TOOLCHAIN_CACHE': folder}), \
                mock.patch.object(fixture_tools.urllib.request, 'urlopen', return_value=reply):
            with self.assertRaisesRegex(ValueError, 'release pin'):
                fixture_tools.fetch(pin)
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
