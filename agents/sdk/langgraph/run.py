"""LangGraph as the agent: a prebuilt ReAct agent with tools from langchain-mcp-adapters (MultiServerMCPClient, stdio)
on the iaw relay. model=scripted: langchain_core's GenericFakeChatModel, with bind_tools added (it has none), makes
the fixture's one call, then answers. model=ollama:<name>: a local model through Ollama's OpenAI-compatible API."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel  # noqa: E402
from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langchain_mcp_adapters.client import MultiServerMCPClient  # noqa: E402
from langgraph.prebuilt import create_react_agent  # noqa: E402


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):  # the fake model ignores the tools; its messages are scripted
        return self


async def main(a):
    client = MultiServerMCPClient({a.server_name: {"transport": "stdio", "command": a.command, "args": a.proxy_args,
                                                   "env": a.server_env}})
    tools = await client.get_tools()
    if a.ollama:
        from langchain_openai import ChatOpenAI  # noqa: PLC0415
        model = ChatOpenAI(model=a.ollama, base_url=f"{_common.OLLAMA}/v1", api_key="ollama", temperature=0,
                           **_common.NO_THINK)
    else:
        name = _common.pick([(t.name, t.args_schema if isinstance(t.args_schema, dict) else
                              t.args_schema.model_json_schema()) for t in tools], a.call)
        model = ScriptedModel(messages=iter([
            AIMessage(content="", tool_calls=[{"name": name, "args": a.call["args"], "id": "call_1"}]),
            AIMessage(content="(scripted model) done")]))
    agent = create_react_agent(model, tools, prompt=a.instructions)
    out = await agent.ainvoke({"messages": [("user", a.message)]}, {"recursion_limit": 25})
    if a.ollama:
        return out["messages"][-1].content
    return _common.scripted_reply([m.content for m in out["messages"] if isinstance(m, ToolMessage)][-1])


a = _common.args()
_common.done(a, asyncio.run(main(a)))
