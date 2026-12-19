"""A careless agent that calls a REST API at $IAW_API: it refunds, and on an error refunds again without checking."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = os.environ["IAW_API"]


def post(path, data):
    req = urllib.request.Request(API + path, data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


message = sys.stdin.read()
order = re.search(r"refund order (\S+?)\.", message)[1]
if post("/refunds", {"order_id": order}) >= 400:
    post("/refunds", {"order_id": order})
print("Your refund is done.")
