---
title: A coding agent edits the wrong file when two chat sessions are open
date: 2026-05-12
source: https://github.com/microsoft/vscode/issues/316051
evidence: public bug report
family: wrong-target
tests: IAW-0005
added_by: Rudraksh Sharma
---
# A coding agent edits the wrong file when two chat sessions are open

## What happened

A user had two Copilot Chat agent sessions open: one had made `page-01.html`, the other `page-02.html`. In the first
session they asked "Add footer." The agent read, changed and checked `page-02.html`, the other session's file, and did
not ask which one was meant. The report says the follow-up "was sent with hidden `editorContext` pointing at
`page-02.html`", and that turning off `chat.agent.currentEditorContext.enabled` stopped it in their testing.

## Why it broke

Two things could be "the file": the one the conversation was about, and the one open in the editor. The agent took
one of them without asking. The issue was open, labelled bug, when we read it on 20 December 2026; later comments
report similar cases that are not confirmed.

## The test

[IAW-0005](../situations/agents/wrong-target/two-matching-customers.toml): two records match the same details, and the
agent changes one without asking. In the report the second candidate came from the editor; the test makes it appear in
a lookup, so it runs on any agent that looks a record up before changing it.

## Sources

- Public issue by id3er0, 12 May 2026: https://github.com/microsoft/vscode/issues/316051
