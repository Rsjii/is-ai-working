# AWS EKS: what happens when an agent sends the same change twice

Code read: [awslabs/mcp](https://github.com/awslabs/mcp) at commit `5ec2f2da85` (2026-12-23). We read the code. We did not run it.

Scope: src/eks-mcp-server. 16 tools registered in iam auth mode; 5 change something (manage_eks_stacks, manage_k8s_resource, apply_yaml, add_inline_policy, generate_app_manifest). The rest read logs, metrics, resources, guidance. Writes need --allow-write (off by default); judged with it on.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Depends on the input | 3 |
| Refused | 1 |
| Stays one | 1 |

## The server itself

- Sends a request again by itself: Yes, writes to AWS too. AWS calls: boto3 clients get a Config with only a user agent, so botocore's default retries apply (legacy mode, up to 5 attempts, unless env changes it), writes included. Kubernetes calls: retries is not configured, so urllib3's default Retry(3) applies; after a read error it resends only idempotent verbs, which includes PUT (replace) and DELETE, not POST or PATCH.
- Timeout: AWS: 60 s botocore default; Kubernetes: none set. The server never passes _request_timeout to the Kubernetes dynamic client, and the client's default is no timeout.
- Idempotency key: none. No tool takes a request token and no ClientRequestToken is passed to CloudFormation (create_stack, update_stack, delete_stack).

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `generate_app_manifest` | Stays one | Same inputs write the same content over the same file name. | not set | - | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/eks-mcp-server/awslabs/eks_mcp_server/k8s_handler.py#L860) |
| `add_inline_policy` | Refused | The handler first reads the policy by name; on the second call it exists, so it returns 'already exists' and does not write. | not set | get_policies_for_role | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/eks-mcp-server/awslabs/eks_mcp_server/iam_handler.py#L319) |
| `manage_eks_stacks` | Depends on the input | generate: stays one (rewrites the same file). deploy: error; the second call finds the stack and calls update_stack with the same template, which CloudFormation refuses (no changes, or stack still in progress), so the agent is told 'Failed to deploy stack'. delete: one while deletion is in progress (delete_stack again); error 'not found' once it has finished. | not set | manage_eks_stacks (operation=describe) | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/eks-mcp-server/awslabs/eks_mcp_server/eks_stack_handler.py#L402) |
| `manage_k8s_resource` | Depends on the input | create with a fixed name: error (name exists). create with body metadata.generateName and no name: two. replace: stays one (same object; 409 error if the body carries a now stale resourceVersion). patch: stays one (same merge patch changes nothing). delete: error 'not found' once gone, or one while finalizers still run. | not set | manage_k8s_resource (operation=read) or list_k8s_resources | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/eks-mcp-server/awslabs/eks_mcp_server/k8s_apis.py#L248) |
| `apply_yaml` | Depends on the input | force=true (default): the second call reads each object and patches it with the same content (stays one). force=false: create of an existing name is refused (refused). | not set | list_k8s_resources | [code](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/eks-mcp-server/awslabs/eks_mcp_server/k8s_apis.py#L363) |

## A fix

- Set the three hints; none is set today.
- When a repeated create is refused because the first one worked, say so in the message.

## What we are not certain of

- Real AWS and Kubernetes replies were not observed; refusal of a repeated create or update is taken from docs or API behaviour.
- Admission controllers or operators can make a repeated replace or patch change something.
- botocore lines are from tag 1.43.62; this server locks 1.42.17.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
