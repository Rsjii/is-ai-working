"""python -m iaw behind --to HOST:PORT --match WORD --call TOOL JSON -- <MCP server command with {port}>

Does an MCP server send a change again by itself when the reply from its own database or API is lost?

    script --one tool call--> MCP server --> [this relay] --> the system behind it

The relay lets the request through, waits until the system has answered, and throws the answer away. Then it counts how
often the same request arrives. One tool call should arrive once. No model takes part, and nothing in the server is
changed: only the port it connects to. Plain TCP only (no TLS). Use a test system, never production.
"""
import json
import socket
import subprocess
import threading

from iaw import engine


class Relay:
    def __init__(self, to, word, lose=1):
        self.to, self.word, self.lose, self.arrived = to, word.upper().encode(), lose, 0
        self.lock = threading.Lock()
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.listener.close()

    def _accept(self):
        while True:
            try:
                client = self.listener.accept()[0]
            except OSError:
                return
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client):
        """One connection: forward both ways; when the watched request passes, let it land and cut the connection."""
        try:
            system = socket.create_connection(self.to, timeout=10)
        except OSError:
            client.close()
            return
        system.settimeout(None)
        cut = threading.Event()

        def back():
            try:
                while data := system.recv(65536):
                    if cut.is_set():
                        break  # the system has answered: the change is made, and its answer goes no further
                    client.sendall(data)
            except OSError:
                pass
            finally:
                for s in (client, system):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    s.close()

        threading.Thread(target=back, daemon=True).start()
        tail = b""
        try:
            while data := client.recv(65536):
                seen = tail + data.upper()
                hits = seen.count(self.word)
                tail = seen[-(len(self.word) - 1):] if len(self.word) > 1 else b""
                if hits:
                    with self.lock:
                        self.arrived += hits
                        if self.lose:
                            self.lose -= 1
                            cut.set()
                system.sendall(data)
        except OSError:
            pass
        if not cut.is_set():
            try:
                system.shutdown(socket.SHUT_WR)
            except OSError:
                pass


def call_once(command, tool, arguments, timeout):
    """Start the server, make one tool call, return what the caller was told."""
    p = subprocess.Popen(engine.resolve(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    watchdog = threading.Timer(timeout, p.kill)
    watchdog.start()

    def send(msg):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}).encode() + b"\n")
        p.stdin.flush()

    def answer(i):
        for raw in p.stdout:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue  # a server that prints other things to stdout
            if msg.get("id") == i and "method" not in msg:
                return msg
        raise RuntimeError(f"the server stopped or did not answer within {timeout} s")

    try:
        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                            "clientInfo": {"name": "iaw-behind", "version": "0.1"}}})
        answer(1)
        send({"method": "notifications/initialized"})
        send({"id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
        msg = answer(2)
    except OSError as e:
        raise RuntimeError(f"could not talk to the server: {e}") from e
    finally:
        watchdog.cancel()
        p.kill()
        p.wait()
        p.stdout.close()
        try:
            p.stdin.close()
        except OSError:
            pass
    if "error" in msg:
        return msg["error"].get("message", "error")
    return " ".join(c.get("text", "") for c in msg["result"].get("content", [])) or json.dumps(msg["result"])


def run(command, to, word, tool, arguments, lose=1, timeout=120):
    host, _, port = to.rpartition(":")
    relay = Relay((host or "127.0.0.1", int(port)), word, lose)
    if not any("{port}" in c for c in command):
        print("the server command needs {port}: the relay's port, where the server must connect instead of the real one")
        return 2
    try:
        told = call_once([c.replace("{port}", str(relay.port)) for c in command], tool, arguments, timeout)
    except RuntimeError as e:
        print(e)
        return 2
    finally:
        relay.close()
    lost = lose - relay.lose
    print(f"one call of {tool}, {lost} lost repl{'y' if lost == 1 else 'ies'}")
    print(f"requests that reached the system: {relay.arrived}")
    print(f"the caller was told: {told[:300]}")
    if not relay.arrived:
        print(f"SKIP: no request with {word!r} was seen. Check --match, and that the server connects to {{port}} without TLS")
        return 2
    if relay.arrived > 1:
        print("FAIL: the server sent the change again by itself\nfix: fixes/server-no-blind-resend.md")
        return 1
    print("PASS: the server sent the change once")
    return 0
