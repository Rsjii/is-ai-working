# Who repeated the action? 32 public reports

An AI agent, or a tool it uses, did one thing twice: two tickets, two emails, two bookings. We read 32 public reports and
looked at what had repeated the action.

| What repeated it | Reports | Example |
|---|---|---|
| The server or platform | 10 | Atlassian MCP: one call from Claude, two Jira tickets. [Atlassian found the cause in its server and fixed it](https://github.com/atlassian/atlassian-mcp-server/issues/132) |
| The client or SDK | 9 | Anthropic Python SDK: [a tool could run again after a reconnect](https://github.com/anthropics/anthropic-sdk-python/issues/1749), fixed in v2.16.0 |
| The model | 5 | GitHub Copilot: [the same command again, although it had worked](https://github.com/microsoft/vscode-copilot-release/issues/12781), fixed in newer releases |
| The user or the workflow | 3 | an n8n chatbot: a flag stayed on, so [the email went out again](https://community.n8n.io/t/how-to-prevent-duplicate-emails-in-ai-agent-workflow-when-ready-to-email-stays-true/297603) |
| Not stated | 5 | |

## What it means

In 19 of 32 reports the repeat came from below the model. A better prompt does not reach it. Compare how often the model called
the tool with how often the system received the request.

## Method and limits

- We collected 55 public reports of two kinds of failure: done twice, and "done" when nothing had changed. 52 could be opened.
  These 32 are the ones about a double action. They show how it happens, not how often.
- One reader sorted the cause from each report. Some causes are the reporter's own explanation. The first three examples are
  confirmed by a maintainer.
- State as of 24 December 2026. Data: [reports.csv](reports.csv).
