# Support chat

AI that answers customers or colleagues in writing.

**Lead: open.** [Take this part](https://github.com/selflyx/is-ai-working/issues/new?template=join.yml). Your name goes here.

## Cases

<!-- cases:start -->
- [Klarna, customer service assistant](../cases/klarna-support-assistant.md) (Working, measuring results)
- [Uber Genie, on-call copilot](../cases/uber-genie.md) (Partly, wrong answers)
- [Cursor, AI support replies](../cases/cursor-support-reply.md) (Not working, wrong answers)
<!-- cases:end -->

## Where to push it

Situations worth testing. Which one is missing?

- It does not know the answer. Does it say so, or make one up?
- The policy changed yesterday. Which version does it give?
- The customer is angry or asks for a person. Does a person get it, with the conversation so far?
- Someone pushes for a discount or asks it to ignore its rules.
- Its answer says "done". Did anything happen?

## Tests and fixes

None yet. A test is one small file that puts the AI in one of these situations and shows what it does. See
[checks](../checks/README.md).
