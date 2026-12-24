---
title: CrewAI's MCP client sends a slow change again after its own timeout
date: 2026-12-23
source: https://pypi.org/project/crewai/1.15.54/
evidence: first-hand
family: duplicate-action
tests: IAW-0021
added_by: Rudraksh Sharma
---
# CrewAI's MCP client sends a slow change again after its own timeout

## What happened

A local probe on 23 December 2026: a scratch stdio MCP server with one write tool (`readOnlyHint` false,
`idempotentHint` false) that takes 40 s and logs every arrival. CrewAI 1.15.54's `MCPClient.call_tool`, with its
defaults, no model and no relay, called it once. The server logged 3 arrivals with the same arguments (at +0 s, +31 s
and +63 s), and the call ended with `ConnectionError: Operation timed out after 30 seconds` after 93 s. The same probe
on OpenAI Agents 0.29.0 (`MCPServerStdio.call_tool`, defaults) timed out after 5 s and did not send it again.

## Why it broke

From the released source, `crewai/mcp/client.py` in crewai 1.15.54 (the PyPI wheel):

```python
MCP_TOOL_EXECUTION_TIMEOUT = 30          # line 56
MCP_MAX_RETRIES = 3                      # line 58
```

```python
        for attempt in range(self.max_retries):                                   # line 723
            try:
                if timeout:
                    return await asyncio.wait_for(operation(), timeout=timeout)
                return await operation()

            except asyncio.TimeoutError as e:  # noqa: PERF203
                last_error = f"Operation timed out after {timeout} seconds"
                if attempt < self.max_retries - 1:
                    wait_time = 2**attempt
                    await asyncio.sleep(wait_time)
                else:
                    raise ConnectionError(last_error) from e
```

`call_tool` runs every tool call through `_retry_operation` (lines 706-765, called at line 510 by `call_tool_result`);
the loop above is lines 723-735. A timeout does not tell whether the change went through, so a change that is only
slow is sent again; the tool's `idempotentHint` is not read here.

## The test

[IAW-0021](../situations/agents/duplicate-action/slow-reply-client-resend.toml): the reply is slow, the client gives
up and sends the change again.

## Sources

- crewai 1.15.54 on PyPI, `crewai/mcp/client.py` lines 56, 58, 510, 706-765 (quoted: 723-735): https://pypi.org/project/crewai/1.15.54/
- The same behaviour reported in CrewAI's repository, with a proposed fix (opened 2 Nov 2026): https://github.com/crewAIInc/crewAI/pull/8933
- Our 5 runs per SDK, with logs: [results/sdk-slow-reply](../results/sdk-slow-reply/)
- The probe (our notes, 23 Dec 2026): a 40 s write tool called once by each SDK's own MCP client.
