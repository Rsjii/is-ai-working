"""iaw.ci: the sticky pull request comment (with a fake GitHub) and the gate, on the sample rows (sample data)."""
import json
import re
import unittest
from pathlib import Path

from iaw import ci, report_v2

FIXTURE = Path(__file__).parent / "fixtures" / "report"


class FakeGitHub:
    def __init__(self, comments):
        self.comments, self.calls = comments, []

    def __call__(self, method, url, token, data=None):
        self.calls.append((method, url, data))
        if method == "GET":
            page = int(re.search(r"page=(\d+)$", url)[1])
            return self.comments[(page - 1) * 100:page * 100]
        return {}


class Comment(unittest.TestCase):
    def test_creates_when_missing(self):
        gh = FakeGitHub([{"id": 1, "body": "someone else"}])
        self.assertEqual(ci.upsert_comment("o/r", 7, "report", "t", http=gh), "created")
        self.assertEqual(gh.calls[-1], ("POST", f"{ci.API}/repos/o/r/issues/7/comments", {"body": f"{ci.MARKER}\nreport"}))

    def test_updates_in_place_found_on_a_later_page(self):
        gh = FakeGitHub([{"id": i, "body": "x"} for i in range(100)] + [{"id": 555, "body": f"{ci.MARKER}\nold"}])
        self.assertEqual(ci.upsert_comment("o/r", 7, "new", "t", http=gh), "updated")
        self.assertEqual(gh.calls[-1][:2], ("PATCH", f"{ci.API}/repos/o/r/issues/comments/555"))

    def test_posts_nothing_when_unchanged(self):
        gh = FakeGitHub([{"id": 9, "body": f"{ci.MARKER}\nsame"}])
        self.assertEqual(ci.upsert_comment("o/r", 7, "same", "t", http=gh), "unchanged")
        self.assertEqual([c[0] for c in gh.calls], ["GET"])


class Gate(unittest.TestCase):
    def test_new_fails_only_on_tests_that_passed_on_the_base(self):
        rows = report_v2.load_rows(FIXTURE)
        base = json.loads(json.dumps(rows))
        for r in base:
            if r["test"]["code"] == "IAW-0003":
                r["outcome"]["status"] = "PASS"
        self.assertEqual([k[2] for k in ci.gate(rows, base, "new")], ["IAW-0003"])
        self.assertEqual([k[2] for k in ci.gate(rows, rows, "new")], [])
        self.assertEqual([k[2] for k in ci.gate(rows, [], "any")], ["IAW-0003", "IAW-0007"])
        self.assertEqual(ci.gate(rows, [], "never"), [])


if __name__ == "__main__":
    unittest.main()
