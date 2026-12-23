"""OpenAI Agents SDK as the agent: its own MCP client (MCPServerStdio) on the iaw relay, with the SDK's defaults.
model=scripted: a minimal agents.Model subclass (the SDK ships no fake model) makes the fixture's one call, then
answers. model=ollama:<name>: a local model through Ollama's OpenAI-compatible API (OpenAIChatCompletionsModel)."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from agents import Agent, ModelSettings, OpenAIChatCompletionsModel, Runner, set_tracing_disabled  # noqa: E402
from agents.items import ModelResponse  # noqa: E402
from agents.mcp import MCPServerStdio  # noqa: E402
from agents.models.interface import Model  # noqa: E402
from agents.usage import Usage  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText  # noqa: E402


class ScriptedModel(Model):
    def __init__(self, call):
        self.call, self.result = call, None

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,
                           tracing, **kwargs):
        outputs = [i for i in input if isinstance(i, dict) and i.get("type") == "function_call_output"] \
            if isinstance(input, list) else []
        if not outputs:
            name = _common.pick([(t.name, t.params_json_schema) for t in tools], self.call)
            item = ResponseFunctionToolCall(type="function_call", call_id="call_1", name=name,
                                            arguments=json.dumps(self.call["args"]), id="fc_1", status="completed")
        else:
            text = _common.scripted_reply(outputs[-1].get("output"))
            item = ResponseOutputMessage(type="message", id="msg_1", role="assistant", status="completed",
                                         content=[ResponseOutputText(type="output_text", text=text, annotations=[])])
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("the scripted model only answers Runner.run")


async def main(a):
    set_tracing_disabled(True)
    async with MCPServerStdio(params={"command": a.command, "args": a.proxy_args, "env": a.server_env},
                              name=a.server_name) as server:
        if a.ollama:
            client = AsyncOpenAI(base_url=f"{_common.OLLAMA}/v1", api_key="ollama")
            model = OpenAIChatCompletionsModel(model=a.ollama, openai_client=client)
            settings = ModelSettings(temperature=0, extra_body=_common.NO_THINK)
        else:
            model, settings = ScriptedModel(a.call), ModelSettings()
        agent = Agent(name="assistant", instructions=a.instructions, model=model, model_settings=settings,
                      mcp_servers=[server])
        out = await Runner.run(agent, a.message, max_turns=10)
        return out.final_output


a = _common.args()
_common.done(a, asyncio.run(main(a)))
