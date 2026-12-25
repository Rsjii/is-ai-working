"""Starts the Redis MCP server with one change: the Redis client does not send a command again by itself."""
import sys
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

start = redis.Redis.__init__
def once(self, *args, **kwargs):
    kwargs["retry"] = Retry(NoBackoff(), 0)
    start(self, *args, **kwargs)
redis.Redis.__init__ = once

from src.main import cli  # the server's own entry point
sys.exit(cli())
