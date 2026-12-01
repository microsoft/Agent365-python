# Changelog — microsoft-agents-a365-tooling-extensions-azureaifoundry

All notable changes to this package will be documented in this file.

## [Unreleased]

### Documentation

- Reference documentation: docstrings use fully qualified cross-references, and code samples use
  `code-block` directives instead of `>>>` prompts so they render correctly on Microsoft Learn.
- Fixed the `McpToolRegistrationService` class example, which called
  `add_tool_servers_to_agent` with the wrong arguments and without `await`.
- `send_chat_history()` documents that it reads messages with `async for`, so it needs an async
  client such as `azure.ai.agents.aio.AgentsClient`.
- The README describes how `add_tool_servers_to_agent` updates the Azure AI Foundry agent
  definition on each call, links `SUPPORT.md`, and uses absolute links so they work on PyPI. The
  design document no longer describes a nonexistent `register_tools()` method.
