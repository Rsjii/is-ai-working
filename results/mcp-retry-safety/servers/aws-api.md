# AWS API: what happens when an agent sends the same change twice

Code read: [awslabs/mcp](https://github.com/awslabs/mcp) at commit `5ec2f2da85` (2026-12-23). We read the code. We did not run it.

Scope: src/aws-api-mcp-server. 2 tools by default (suggest_aws_commands, call_aws) plus get_execution_plan behind EXPERIMENTAL_AGENT_SCRIPTS. 1 changes something (call_aws). The other two are read-only lookups.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Depends on the input | 1 |

## The server itself

- Sends a request again by itself: Yes, writes too. call_aws builds every boto3 client with retries adaptive, total_max_attempts 3 (env AWS_MAX_ATTEMPTS). Adaptive mode registers the standard retry handler, which retries connection errors, read timeouts (HTTPClientError), 500/502/503/504 and throttling, without looking at whether the operation writes. So one call_aws call can send a write up to 3 times. AWS CLI customization commands (for example s3 cp) use the CLI driver with botocore defaults instead.
- Timeout: 10 s connect, 60 s read. Set on the boto3 Config for every non-customization command, per attempt.
- Idempotency key: accepted. The server has no key logic of its own. The agent can pass an AWS token flag (for example --client-token) inside the command string. If it does not, botocore fills members marked idempotencyToken with a new uuid4 per API call. That covers botocore's own retries of that one call (the parameters are filled before the request is built and the retry loop resends it), not a second call_aws from the agent. Operations without such a member (ec2 create-vpc, sns publish, s3 put-object) get nothing.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `call_aws` | Depends on the input | A second call_aws is a new API call with a new auto token, so the command decides. 'ec2 run-instances' without --client-token: two (second instances). With the same --client-token and parameters: one. 's3api put-object' same key and body: stays one (same object; a new version if the bucket is versioned); with --if-none-match '*': error. 'sns publish' to a standard topic: two messages; FIFO topic with the same --message-deduplication-id inside the dedup interval: one. Read commands: no change. | correct | call_aws | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-api-mcp-server/awslabs/aws_api_mcp_server/core/parser/interpretation.py#L88) |

## A fix

- Tell the agent in the tool description to pass --client-token on operations that support it, and to use the same value when it retries.

## Already reported by others

- [chore(aws-api-mcp-server): expose AWS_MAX_ATTEMPTS](https://github.com/awslabs/mcp/pull/2457) by arnewouters (merged): Made the retry count configurable; AWS_MAX_ATTEMPTS=1 turns the server's retries off.
- [fix(aws-api-mcp-server): change retry from 3 to 2](https://github.com/awslabs/mcp/pull/1744) by awsjjzhou (closed): Proposal to lower retries to avoid overloading services; not about duplicate writes; closed.

## What we are not certain of

- botocore lines were read at tag 1.43.62 (the uv.lock version).
- Retry behaviour of AWS CLI customization commands (CLI driver, s3transfer) was not traced.
- Some services ignore or lack tokens; only the three named examples were checked against docs.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
