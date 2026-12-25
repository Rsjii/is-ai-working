# AWS Serverless: what happens when an agent sends the same change twice

Code read: [awslabs/mcp](https://github.com/awslabs/mcp) at commit `5ec2f2da85` (2026-12-23). We read the code. We did not run it.

Scope: src/aws-serverless-mcp-server. 25 tools registered; 7 change something (sam_build, sam_deploy, sam_init, sam_local_invoke, configure_domain, deploy_webapp, update_webapp_frontend). The rest are guidance, schema, log and metric reads; the ESM tools only return templates and policies as text. tools/poller/ is not registered by server.py. Writes need --allow-write; judged with it on.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Done twice | 3 |
| Stays one | 2 |
| Refused | 2 |

## The server itself

- Sends a request again by itself: Yes, writes too. Direct AWS calls use a boto3 Config that sets only the user agent, so botocore default retries apply (legacy mode, up to 5 attempts, unless env changes it), writes included. Retries inside the SAM CLI subprocess were not traced.
- Timeout: AWS SDK: 60 s botocore default; SAM CLI subprocess: none set. run_command awaits the process with no limit.
- Idempotency key: none. No tool takes a token. request_certificate is sent without IdempotencyToken. create_invalidation gets a CallerReference made from the current second, so a later call is a new request.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `sam_local_invoke` | Done twice | Each call runs the function again; whatever the code does (writes, sends) happens a second time. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/sam/sam_local_invoke.py#L123) |
| `configure_domain` | Done twice | With the default create_certificate=true every call requests another certificate without an IdempotencyToken, then points the distribution at it. The alias is not added twice and the DNS record is an UPSERT. Only the optional create_certificate=false avoids the second certificate (then one). | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/webapps/configure_domain.py#L137) |
| `update_webapp_frontend` | Done twice | The files end up identical, but with invalidate_cache=true (default) and a CloudFront output a second invalidation is created, because CallerReference is the current timestamp. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/webapps/update_webapp_frontend.py#L197) |
| `sam_build` | Stays one | The build directory is overwritten with the result of the same sources. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/sam/sam_build.py#L138) |
| `deploy_webapp` | Stays one | Stack name is the project name and sam deploy gets --no-fail-on-empty-changeset, so the same stack and objects result. If the first background deploy is still running, the second one can fail and write 'failed' into the status file. | not set | deployment://{project_name} resource | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/webapps/utils/deploy_service.py#L269) |
| `sam_deploy` | Refused | Same stack name, so no second stack. With no changes SAM returns a non-zero exit code by default, and the tool reports 'Failed to deploy SAM project'. If samconfig sets no_fail_on_empty_changeset it reports success. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/sam/sam_deploy.py#L98) |
| `sam_init` | Refused | SAM CLI calls cookiecutter without overwrite_if_exists, so the second init finds the project directory and fails; files stay as they were. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/aws-serverless-mcp-server/awslabs/aws_serverless_mcp_server/tools/sam/sam_init.py#L136) |

## A fix

- Send an IdempotencyToken with the certificate request in `configure_domain`; ACM supports it.
- Set the three hints; none is set today.

## Already reported by others

- [feat(aws-serverless-mcp-server): deprecate in favor of the AWS MCP Server and the SAM CLI](https://github.com/awslabs/mcp/pull/5207) by wzxxing (closed): Deprecation proposal; no known issue about duplicate or repeated calls was found.

## What we are not certain of

- SAM CLI behaviour depends on the installed version; sam_init was read at aws-sam-cli HEAD; a custom location that is not a cookiecutter template may differ.
- configure_domain creates no DNS validation record, so its first call succeeds only if validation records already exist.
- botocore lines are from tag 1.43.62; this server locks 1.38.24.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
