# Changelog — microsoft-agents-a365-tooling-extensions-agentframework

All notable changes to this package will be documented in this file.

## [3.0.0] - 2026-12-08

### Migration

- Agent Framework is the migration target for the retired Agent 365 Python
  Semantic Kernel connector. See the [v3 migration guide](../../docs/semantic-kernel-migration.md).

### Breaking Changes

- `McpToolRegistrationService.send_chat_history_from_store` now requires a
  keyword-only `session: AgentSession` argument, the session you ran the agent with:
  `await service.send_chat_history_from_store(history_provider, turn_context, session=session)`.
  Messages are read with `get_messages(session.session_id, state=...)`, using the state
  the agent keeps for the provider in `session.state`. Code that calls the method
  without `session` failed before this change too (see Fixed).

### Fixed

- Install only the Agent Framework core and OpenAI provider used by the adapter.
  The all-providers bundle previously installed unrelated dependencies including
  Mem0 and a Foundry provider that required a different Azure Projects SDK.
- Prevent a transitive Azure AI Search placeholder wheel from overwriting the
  Agent Framework package and causing `ImportError` for `AgentSession` and other exports.
- `send_chat_history_from_store` no longer raises `TypeError`. It called
  `HistoryProvider.get_messages()` without the required `session_id`, so every call
  failed.

### Documentation

- Reference documentation: docstrings use fully qualified cross-references, and code samples use
  `code-block` directives instead of `>>>` prompts so they render correctly on Microsoft Learn.
- The README and docstrings show the per-turn pattern: a new `McpToolRegistrationService` for each
  turn, `add_tool_servers_to_agent` on every turn, and `cleanup()` in a `finally` block. The design
  document now uses the current Agent Framework names (`RawAgent`, `Message`, `HistoryProvider`).
- The README links `SUPPORT.md`, and its links are absolute so they work on PyPI.

## [2.0.0] - 2026-10-20

### Security

- Raised minimum versions: `mcp >= 1.28.1`, `anyio >= 4.14.2`,
  `python-multipart >= 0.0.30`, and `pyasn1 >= 0.6.4`.
