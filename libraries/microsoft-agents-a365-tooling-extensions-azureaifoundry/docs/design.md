# Tooling Extensions - Azure AI Foundry - Design Document

This document describes the architecture and design of the `microsoft-agents-a365-tooling-extensions-azureaifoundry` package.

## Overview

This extension adds the MCP tool servers discovered for an agent to an Azure AI Foundry agent
definition as `McpTool` definitions, and sends Azure AI Foundry thread messages to the MCP
platform for real-time threat protection.

## Key Components

### McpToolRegistrationService

The main service for registering MCP tools with Azure AI Foundry agents.

The registration helper uses the Agent 365 identity as the update target (an empty ID
in development); it doesn't accept a separate Foundry agent ID. It sends a replacement
tool list, even when discovery returns no tools. It doesn't preserve unrelated tools.

### Integration Flow

```
McpToolServerConfigurationService.list_tool_servers()
       │
       ▼
List MCPServerConfig objects (with per-server Authorization headers)
       │
       ▼
McpToolRegistrationService.add_tool_servers_to_agent()
       │
       ├── Create an McpTool for each server (approval mode "never")
       ├── Set the Authorization and User-Agent headers
       └── project_client.agents.update_agent(..., tools=..., tool_resources=...)
       │
       ▼
Azure AI Foundry Agent with MCP tools
```

The update is not a run. Foundry classic accepts MCP headers in `tool_resources` for each
run and does not persist them on the agent. The caller must supply those resources when
creating the run; the registration helper does not return them. See the
[Foundry MCP contract](https://learn.microsoft.com/azure/foundry-classic/agents/how-to/tools-classic/model-context-protocol#how-it-works).
The MCP tools run in Foundry, so the adapter holds no MCP connections and has no cleanup method.

### Chat History API

- `send_chat_history_messages(turn_context, messages, tool_options=None)` converts a sequence of
  `ThreadMessage` objects to `ChatHistoryMessage` and sends them to the MCP platform.
- `send_chat_history(agents_client, thread_id, turn_context, tool_options=None)` reads the
  thread's messages and then delegates to `send_chat_history_messages()`. It accepts either the
  async client (`azure.ai.agents.aio.AgentsClient`), whose pager it reads with `async for`, or the
  sync client (`azure.ai.agents.AgentsClient`, for example `project_client.agents`), whose pager it
  reads in a worker thread so the event loop isn't blocked.

Both return an `OperationResult`.

## File Structure

```
microsoft_agents_a365/tooling/extensions/azureaifoundry/
├── __init__.py
└── services/
    ├── __init__.py
    └── mcp_tool_registration_service.py
```

## Dependencies

- `azure-ai-projects`, `azure-ai-agents`, and `azure-identity` - Azure AI Foundry SDK
- `microsoft-agents-a365-tooling` - Core tooling service
- `microsoft-agents-a365-runtime` - Utility functions
