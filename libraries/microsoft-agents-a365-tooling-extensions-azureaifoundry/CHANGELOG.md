# Changelog — microsoft-agents-a365-tooling-extensions-azureaifoundry

All notable changes to this package will be documented in this file.

## [Unreleased]

### Fixed

- `McpToolRegistrationService.send_chat_history` now works with both Azure AI Agents
  clients. With the sync `azure.ai.agents.AgentsClient` (the type it was annotated
  with, and what `AIProjectClient.agents` returns), it used `async for` on the sync
  pager and always returned a failed `OperationResult`. It now reads a sync client's
  messages in a worker thread, so the event loop isn't blocked, and keeps using
  `async for` with the async `azure.ai.agents.aio.AgentsClient`. The `agents_client`
  annotation now accepts either client.
