# Tooling Extensions - Azure AI Foundry - Design Document

This document describes the architecture and design of the `microsoft-agents-a365-tooling-extensions-azureaifoundry` package.

## Overview

This extension adds the MCP tool servers discovered for an agent to an Azure AI Foundry agent
definition as `McpTool` definitions, and sends Azure AI Foundry thread messages to the MCP
platform for real-time threat protection.

## Key Components

### McpToolRegistrationService

The main service for registering MCP tools with Azure AI Foundry agents.

```python
from microsoft_agents_a365.tooling.extensions.azureaifoundry import McpToolRegistrationService

service = McpToolRegistrationService()

# Updates the Azure AI Foundry agent definition with this turn's MCP tools
await service.add_tool_servers_to_agent(
    project_client=project_client,
    auth=auth,
    auth_handler_name="agentic",
    context=turn_context,
)
```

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

Each tool's Authorization header carries the token from the call that created it, so the agent
definition keeps using that token until `add_tool_servers_to_agent` is called again. The MCP tools
run in Azure AI Foundry, so the service holds no MCP connections and has no cleanup method.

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
