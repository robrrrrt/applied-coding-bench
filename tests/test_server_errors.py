import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import bench


class ServerErrors(unittest.TestCase):
    def reply(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'response.sse'
        path.write_text(text)
        return path

    def test_error_in_a_successful_reply(self):
        error = json.dumps({'type': 'error', 'error': {'code': 'prefill_memory_aborted'}})
        self.assertTrue(bench.server_error(self.reply(error), 200))
        self.assertTrue(bench.server_error(self.reply('event: error\ndata: ' + error + '\n\n'), 200))

    def test_status(self):
        self.assertTrue(bench.server_error(None, 409))
        self.assertTrue(bench.server_error(None, 502))
        self.assertFalse(bench.server_error(None, 400))

    def test_empty_completion_is_an_error(self):
        stream = ('data: {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}\n'
                  'data: {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 0}}\n')
        self.assertTrue(bench.server_error(self.reply(stream), 200))
        self.assertTrue(bench.empty_reply({'type': 'message', 'content': [], 'usage': {'output_tokens': 0}}))
        self.assertFalse(bench.empty_reply({'type': 'message', 'content': [{'type': 'text', 'text': 'x'}], 'usage': {'output_tokens': 1}}))

    def test_model_reply_is_not_an_error(self):
        stream = 'data: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "error"}}\n'
        self.assertFalse(bench.server_error(self.reply(stream), 200))


if __name__ == '__main__':
    unittest.main()


class Looping(unittest.TestCase):
    def test_single_line_of_repeats(self):
        import responses
        self.assertTrue(responses.looping("Let me think. " + "hmm, " * 3000))
        self.assertFalse(responses.looping("A normal paragraph of reasoning. " * 3 + "Then a different conclusion follows here."))
