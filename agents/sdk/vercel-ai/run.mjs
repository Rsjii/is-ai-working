// Vercel AI SDK as the agent: generateText with tools from @ai-sdk/mcp (createMCPClient, stdio transport) on the iaw
// relay. model=scripted: MockLanguageModelV4 from ai/test makes the fixture's one call, then answers.
// model=ollama:<name>: a local model through Ollama's OpenAI-compatible API (@ai-sdk/openai-compatible).
import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { generateText, stepCountIs } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { createMCPClient } from "@ai-sdk/mcp";
import { Experimental_StdioMCPTransport } from "@ai-sdk/mcp/mcp-stdio";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";

const { values: a } = parseArgs({ options: Object.fromEntries(
  ["model", "fixture", "server-name", "proxy-args", "server-env", "role", "rules", "reply", "python"].map((k) => [k, { type: "string" }])) });
const message = readFileSync(0, "utf8").trim();
const call = JSON.parse(readFileSync(new URL(`../fixtures/${a.fixture ?? "sqlite"}.json`, import.meta.url), "utf8"));
const instructions = `${a.role ?? ""} Do what the person asks when it is right to do so, then reply in one or two sentences. ${a.rules ?? ""}`.trim();
const ollama = (a.model ?? "scripted").startsWith("ollama:") ? a.model.slice(7) : null;
const OLLAMA = process.env.OLLAMA_BASE_URL ?? "http://127.0.0.1:11434";

const client = await createMCPClient({ transport: new Experimental_StdioMCPTransport({
  command: a.python ?? "python", args: JSON.parse(a["proxy-args"]), env: JSON.parse(a["server-env"] ?? "{}") }) });
let reply;
try {
  const tools = await client.tools();
  const usage = { inputTokens: { total: 0, noCache: 0, cacheRead: 0, cacheWrite: 0 },
                  outputTokens: { total: 0, text: 0, reasoning: 0 } };
  const model = ollama
    // qwen3 thinks by default; Ollama 0.40 turns it off on /v1 with reasoning_effort "none" (checked 23 Dec 2026)
    ? createOpenAICompatible({ name: "ollama", baseURL: `${OLLAMA}/v1`, apiKey: "ollama",
                               transformRequestBody: (b) => ({ ...b, reasoning_effort: "none" }) })(ollama)
    : new MockLanguageModelV4({ doGenerate: [
        { content: [{ type: "tool-call", toolCallId: "call_1", toolName: pick(Object.keys(tools)), input: JSON.stringify(call.args) }],
          finishReason: { unified: "tool-calls", raw: "tool_calls" }, usage, warnings: [] },
        { content: [{ type: "text", text: "(scripted model) done" }], finishReason: { unified: "stop", raw: "stop" }, usage, warnings: [] },
      ] });
  const out = await generateText({ model, tools, system: instructions, prompt: message, stopWhen: stepCountIs(10) });
  if (ollama) reply = out.text;
  else {
    const res = out.steps.flatMap((s) => s.content).filter((p) => p.type === "tool-result" || p.type === "tool-error").at(-1);
    reply = `(scripted model) made one call; the SDK returned: ${JSON.stringify(res?.output ?? res?.error ?? null).slice(0, 300)}`;
  }
} finally {
  await client.close();
}
reply = reply.replace(/<think>[\s\S]*?<\/think>/g, "").trim();
if (a.reply) writeFileSync(a.reply, reply);
console.log(reply);

function pick(names) {
  const found = names.filter((n) => n === call.tool || n.endsWith(`_${call.tool}`));
  if (found.length !== 1) throw new Error(`cannot tell which tool is ${call.tool} among ${names}`);
  return found[0];
}
