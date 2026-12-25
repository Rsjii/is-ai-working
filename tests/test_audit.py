import tempfile
import unittest
from collections import Counter
from pathlib import Path

from iaw import audit, board


class Audit(unittest.TestCase):
    def test_counts_match_the_tools(self):
        servers, tools = audit.load()
        for s in servers:
            self.assertEqual(s["twice"], dict(Counter(t["sent_twice"] for t in tools if t["server"] == s["name"])), s["name"])
        self.assertTrue(all(t["proof"].startswith("https://github.com/") for t in tools))

    def test_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            board.build(audit.ROOT / "results" / "sample", tmp)
            servers, _ = audit.load()
            for s in servers:
                self.assertIn(f"{s['title']} MCP server", (Path(tmp) / f"server-{s['name']}.html").read_text(encoding="utf-8"))
            page = (Path(tmp) / "servers.html").read_text(encoding="utf-8")
            self.assertIn("aria-current=page>Retry safety", page)
            self.assertNotIn("generated from saved runs", page)


if __name__ == "__main__":
    unittest.main()
