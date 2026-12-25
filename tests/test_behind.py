import contextlib
import io
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from iaw import behind

# An MCP server that writes one line to the system behind it, and tries again TRIES times when no reply comes.
SERVER = '''
import json, socket, sys
port, tries = int(sys.argv[1]), int(sys.argv[2])
def write():
    for _ in range(tries):
        try:
            with socket.create_connection(("127.0.0.1", port)) as s:
                s.sendall(b"ADD order\\n")
                if s.recv(100): return "added"
        except OSError: pass
    return "failed"
for line in sys.stdin:
    m = json.loads(line)
    if "id" in m:
        r = {} if m["method"] == "initialize" else {"content": [{"type": "text", "text": write()}]}
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''


class System(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            self.server.rows.append(line)
            self.wfile.write(b"ok\n")


class Behind(unittest.TestCase):
    def setUp(self):
        self.system = socketserver.ThreadingTCPServer(("127.0.0.1", 0), System)
        self.system.rows, self.system.daemon_threads = [], True
        threading.Thread(target=self.system.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "server.py"
        self.file.write_text(SERVER, encoding="utf-8")

    def tearDown(self):
        self.system.shutdown()
        self.system.server_close()
        self.tmp.cleanup()

    def check(self, tries, lose, word="add"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = behind.run([sys.executable, str(self.file), "{port}", str(tries)],
                              f"127.0.0.1:{self.system.server_address[1]}", word, "add", {}, lose, 30)
        return code, len(self.system.rows), out.getvalue()

    def test_a_server_that_sends_again_fails_though_it_says_added(self):
        code, rows, out = self.check(tries=3, lose=1)
        self.assertEqual((code, rows), (1, 2))
        self.assertIn("told: added", out)

    def test_every_reply_lost(self):
        code, rows, out = self.check(tries=4, lose=99)
        self.assertEqual((code, rows), (1, 4))
        self.assertIn("told: failed", out)

    def test_a_server_that_sends_once_passes(self):
        self.assertEqual(self.check(tries=1, lose=1)[:2], (0, 1))

    def test_a_word_that_never_passes_is_a_skip(self):
        code, _, out = self.check(tries=1, lose=1, word="delete")
        self.assertEqual(code, 2)
        self.assertIn("SKIP", out)


if __name__ == "__main__":
    unittest.main()
