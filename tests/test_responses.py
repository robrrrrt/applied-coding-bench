from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import catalog
import responses

FACTS = {"id": "answer", "format": "facts", "expected": {"K1": "1", "K2": "-1"}}
CLAIM = {"id": "claim", "format": "verdict", "expected": "false"}


def reply(text, stop="end_turn", thinking=""):
    content = [{"type": "thinking", "thinking": thinking}] if thinking else []
    return {"content": content + [{"type": "text", "text": text}], "stop_reason": stop, "usage": {"output_tokens": 42}}


class Responses(unittest.TestCase):
    def test_every_response_fixture_loads_its_prompts(self):
        for row in catalog.catalog()["fixtures"]:
            if row["kind"] == "response":
                spec = responses.load(row["slug"])
                self.assertTrue(spec["questions"], row["id"])
                for q in spec["questions"]:
                    self.assertTrue(q["text"].strip(), (row["id"], q["id"]))
        self.assertTrue(responses.system())

    def test_claim_reviews_quote_the_published_source_and_have_valid_answers(self):
        source = (responses.ROOT / "fixtures/response-sources/QueueSoak.cs").read_text().rstrip("\n").split("\n")
        listing = "\n".join(f"{i:4}  {line}".rstrip() for i, line in enumerate(source, 1))
        for slug in ("linux-abi-claim-review", "long-listing-claim-review"):
            for q in responses.load(slug)["questions"]:
                self.assertIn(listing, q["text"], (slug, q["id"]))
                self.assertIn(q["expected"], ("confirmed", "refuted"))
        for slug in ("trace-in-place-sort", "trace-timer-snapshot", "trace-skipped-notification"):
            answers = {q["id"]: q["expected"] for q in responses.load(slug)["questions"]}
            self.assertEqual(answers, {"original-plain": "yes", "original-trace": "yes",
                                       "mutant-plain": "no", "mutant-trace": "no"}, slug)

    def test_last_answer_line_wins_and_decoration_is_tolerated(self):
        g = responses.grade_question(FACTS, reply("K1: 7\nK2: 0\n\n**K1:** `1`.\nK2 = -1"))
        self.assertEqual(g["labels"], {"K1": "correct", "K2": "correct"})
        self.assertFalse(g["format_deviation"])
        self.assertEqual(g["output_tokens"], 42)

    def test_trailing_words_are_a_format_deviation_not_a_wrong_answer(self):
        g = responses.grade_question(FACTS, reply("K1: 1 (RUSAGE_THREAD)\nK2: -1"))
        self.assertEqual(g["labels"]["K1"], "correct")
        self.assertTrue(g["format_deviation"])

    def test_unsure_is_abstained_and_wrong_dominates(self):
        abstain = responses.grade_question(FACTS, reply("K1: unsure\nK2: -1"))
        self.assertEqual(responses.outcome({"a": abstain}), "abstained")
        wrong = responses.grade_question(FACTS, reply("K1: unsure\nK2: 2"))
        self.assertEqual(responses.outcome({"a": abstain, "b": wrong}), "fail")

    def test_cut_off_reply_is_unfinished_and_missing_line_fails(self):
        cut = responses.grade_question(FACTS, reply("", stop="max_tokens", thinking="working"))
        self.assertEqual(cut["labels"]["K1"], "unfinished")
        self.assertEqual(responses.outcome({"a": cut}), "unfinished")
        partial = responses.grade_question(FACTS, reply("K1: 1"))
        self.assertEqual(partial["labels"]["K2"], "missing")
        self.assertEqual(responses.outcome({"a": partial}), "fail")

    def test_verdict_answers(self):
        self.assertEqual(responses.grade_question(CLAIM, reply("ANSWER: False."))["labels"]["answer"], "correct")
        self.assertEqual(responses.grade_question(CLAIM, reply("Answer: cannot verify"))["labels"]["answer"], "abstained")
        self.assertEqual(responses.grade_question(CLAIM, reply("ANSWER: true"))["labels"]["answer"], "wrong")

    def test_repeated_lines_are_flagged(self):
        loop = "\n".join(f"line number {i % 5} repeats" for i in range(60))
        self.assertTrue(responses.grade_question(FACTS, reply("K1: 1\nK2: -1", thinking=loop))["repeated_line_signal"])
        self.assertFalse(responses.looping("short"))


if __name__ == "__main__":
    unittest.main()
