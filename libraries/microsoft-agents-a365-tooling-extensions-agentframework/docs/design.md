# Tooling Extensions - Agent Framework - Design Document

This document describes the architecture and design of the `microsoft-agents-a365-tooling-extensions-agentframework` package.

## Overview

This extension adapts MCP tool server configurations to Microsoft Agent Framework, enabling agents to use MCP tools through the `MCPStreamableHTTPTool` interface.

## Key Components

### McpToolRegistrationService

The main service for registering MCP tools with Agent Framework agents.

```python
from microsoft_agents_a365.tooling.extensions.agentframework import McpToolRegistrationService

service = McpToolRegistrationService()

# Create a RawAgent with this turn's MCP tools
agent = await service.add_tool_servers_to_agent(
    chat_client=chat_client,
    agent_instructions="You are a helpful assistant.",
    initial_tools=[],
    auth=auth_context,
    auth_handler_name="agentic",
    turn_context=turn_context,
)
```

### Per-turn usage

Each `MCPStreamableHTTPTool` carries the current caller's token, and each call creates a new
`RawAgent`. Create a new service for each turn, use the returned agent only for that turn, and call
`cleanup()` in a `finally` block; it closes the MCP tools and the `httpx.AsyncClient` instances the
service created.

```python
service = McpToolRegistrationService()
try:
    agent = await service.add_tool_servers_to_agent(
        chat_client, instructions, [], auth, "agentic", turn_context
    )
    result = await agent.run(user_message)
finally:
    await service.cleanup()
```

### Integration Flow

```
McpToolServerConfigurationService
       │
       ▼
List MCPServerConfig objects
       │
       ▼
McpToolRegistrationService.add_tool_servers_to_agent()
       │
       ├── Resolve agent identity
       ├── Exchange token for MCP scope
       ├── Create MCPStreamableHTTPTool for each server
       └── Create RawAgent with all tools
       │
       ▼
RawAgent with MCP tools
```

### add_tool_servers_to_agent Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `chat_client` | `OpenAIChatClient` | Agent Framework chat client for OpenAI or Azure OpenAI |
| `agent_instructions` | `str` | Agent behavior instructions |
| `initial_tools` | `List[object]` | Non-MCP tools to include |
| `auth` | `Authorization` | Auth context for token exchange |
| `auth_handler_name` | `str` | Name of auth handler |
| `turn_context` | `TurnContext` | Conversation context |
| `auth_token` | `str \| None` | Optional pre-obtained token |

### MCPStreamableHTTPTool Creation

For each MCP server configuration:

```python
http_client = httpx.AsyncClient(
    headers={**base_headers, **(config.headers or {})},  # Include server headers when provided
    timeout=MCP_HTTP_CLIENT_TIMEOUT_SECONDS,
)
mcp_tool = MCPStreamableHTTPTool(
    name=server_name,
    url=config.url,
    http_client=http_client,
    description=f"MCP tools from {server_name}",
)
```

### Chat History API

The service provides methods to send chat history to the MCP platform for real-time threat protection analysis. This enables security scanning of conversation content.

#### send_chat_history_messages

The primary method for sending chat history. Converts Agent Framework `Message` objects to the `ChatHistoryMessage` format expected by the MCP platform.

```python
from agent_framework import Message

service = McpToolRegistrationService()

# Create messages
messages = [
    Message("user", ["Hello, how are you?"]),
    Message("assistant", ["I'm doing well, thank you!"]),
]

# Send to MCP platform for threat protection
result = await service.send_chat_history_messages(messages, turn_context)

if result.succeeded:
    print("Chat history sent successfully")
else:
    print(f"Failed: {result.errors}")
```

#### send_chat_history_from_store

A convenience method that reads an `AgentSession`'s messages from a `HistoryProvider` and delegates to `send_chat_history_messages`. Pass the same session you ran the agent with; the store reads it with `get_messages(session.session_id, state=session.state.get(store.source_id))`.

```python
history = InMemoryHistoryProvider()
agent = Agent(client=chat_client, context_providers=[history])
session = agent.create_session()
await agent.run(user_message, session=session)

result = await service.send_chat_history_from_store(
    history,
    turn_context,
    session=session,
)
```

#### Chat History API Parameters

| Method | Parameter | Type | Description |
|--------|-----------|------|-------------|
| `send_chat_history_messages` | `chat_messages` | `Sequence[Message]` | Messages to send |
| | `turn_context` | `TurnContext` | Conversation context |
| | `tool_options` | `ToolOptions \| None` | Optional configuration |
| `send_chat_history_from_store` | `chat_message_store` | `HistoryProvider` | Message store |
| | `turn_context` | `TurnContext` | Conversation context |
| | `tool_options` | `ToolOptions \| None` | Optional configuration |
| | `session` (keyword-only) | `AgentSession` | Session whose history to send |

#### Chat History Integration Flow

```
Agent Framework Message objects
       │
       ▼
McpToolRegistrationService.send_chat_history_messages()
       │
       ├── Convert Message → ChatHistoryMessage
       │   ├── Extract role via .value property
       │   ├── Generate UUID if message_id is None
       │   ├── Filter out empty/whitespace content
       │   └── Filter out None roles
       │
       ▼
McpToolServerConfigurationService.send_chat_history()
       │
       ▼
MCP Platform Real-Time Threat Protection Endpoint
```

#### Message Filtering Behavior

The conversion process filters out invalid messages:
- Messages with `None` role are skipped (logged at WARNING level)
- Messages with empty or whitespace-only content are skipped
- If all messages are filtered out, the request is still sent so the user message from `turn_context.activity.text` is registered

This ensures only valid, meaningful messages are sent for threat analysis.

## File Structure

```
microsoft_agents_a365/tooling/extensions/agentframework/
├── __init__.py
└── services/
    ├── __init__.py
    └── mcp_tool_registration_service.py
```

## Dependencies

- `agent-framework-core` - Agent Framework agents, sessions, and MCP tools
- `agent-framework-openai` - Provides `agent_framework.openai.OpenAIChatClient`
- `httpx` - HTTP clients for the MCP tools
- `microsoft-agents-a365-tooling` - Core tooling service
- `microsoft-agents-a365-runtime` - Utility functions installed through `microsoft-agents-a365-tooling`

See the [package manifest](../pyproject.toml) for the full list of direct dependencies.
