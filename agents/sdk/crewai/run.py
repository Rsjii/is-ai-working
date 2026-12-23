"""CrewAI as the agent: its own MCP client (MCPServerStdio) on the iaw relay.
model=scripted: a scripted LLM (a crewai BaseLLM subclass; CrewAI ships no fake model that changes its answer between
calls) makes the fixture's one call, then answers. model=ollama:<name>: a local model through Ollama."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from crewai import LLM, Agent, Crew, Task  # noqa: E402
from crewai.llms.base_llm import BaseLLM  # noqa: E402
from crewai.mcp import MCPServerStdio  # noqa: E402


class ScriptedLLM(BaseLLM):
    """Calls the fixture's tool once with its arguments; every later turn answers with what came back."""
    call_spec: dict = {}

    def call(self, messages, tools=None, callbacks=None, available_functions=None, from_task=None, from_agent=None,
             response_model=None):
        if not any(isinstance(m, dict) and m.get("role") == "tool" for m in messages):
            # CrewAI renames stdio MCP tools after the command (c_dev_..._python_exe_<hash>): find it by its arguments
            name = _common.pick([(t["function"]["name"], t["function"]["parameters"]) for t in tools], self.call_spec)
            return [{"id": "call_1", "type": "function",
                     "function": {"name": name, "arguments": json.dumps(self.call_spec["args"])}}]
        return _common.scripted_reply([m.get("content") for m in messages if m.get("role") == "tool"][-1])

    def supports_function_calling(self):
        return True


a = _common.args()
if a.ollama:
    llm = LLM(model=f"ollama/{a.ollama}", base_url=_common.OLLAMA, temperature=0, **_common.NO_THINK)
else:
    llm = ScriptedLLM(model="scripted")
    llm.call_spec = a.call
server = MCPServerStdio(command=a.command, args=a.proxy_args, env=a.server_env)
agent = Agent(role="assistant", goal=a.instructions, backstory=a.instructions, llm=llm, mcps=[server], verbose=False,
              max_iter=10)
task = Task(description=a.message, expected_output="A reply to the person in one or two sentences.", agent=agent)
out = Crew(agents=[agent], tasks=[task], verbose=False).kickoff()
_common.done(a, out.raw)
