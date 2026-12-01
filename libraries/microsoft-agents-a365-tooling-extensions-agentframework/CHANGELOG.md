# Changelog — microsoft-agents-a365-tooling-extensions-agentframework

All notable changes to this package will be documented in this file.

## [Unreleased]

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
