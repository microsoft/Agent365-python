# Migrate the Agent 365 Python Semantic Kernel connector to Agent Framework

The stable Python v3 release does not ship
`microsoft-agents-a365-tooling-extensions-semantickernel` or provide a
replacement under its old import path. This
decision is specific to the Agent 365 Python adapter, not Semantic Kernel
itself or other language SDKs. For Azure AI Projects 2.x, the Semantic Kernel
maintainers [recommend Microsoft Agent Framework](https://github.com/microsoft/semantic-kernel/issues/13646).
Existing published connector releases, including v3 prereleases, remain available and unchanged
([historical changelog](changelogs/tooling-extensions-semantickernel.md)).
This change does not uninstall a deployed application or migrate its data.

## Replace the dependency

In a new environment, replace `microsoft-agents-a365-tooling-extensions-semantickernel`
with `microsoft-agents-a365-tooling-extensions-agentframework` on your chosen
Agent 365 SDK release. The Agent Framework adapter includes the OpenAI chat
client integration. Install any other providers your application uses explicitly.
Keep your old environment and lockfile until you have verified tool calls and
history in the new application. Do not mix Agent 365 releases that require
different exact versions of the core packages.

## Change registration and history handling

The replacement is not an import rename. Instead of adding plugins to an
existing `Kernel`, pass a chat client and your initial tools to the Agent
Framework service and **run the returned agent**. Keep the same Agents SDK
authorization handler and turn context. Create a service for each turn and
close it in `finally`:

```python
from microsoft_agents_a365.tooling.extensions.agentframework.services import (
    McpToolRegistrationService,
)

service = McpToolRegistrationService()
try:
    agent = await service.add_tool_servers_to_agent(
        chat_client=chat_client,
        agent_instructions=instructions,
        initial_tools=tools,
        auth=authorization,
        auth_handler_name=auth_handler_name,
        turn_context=turn_context,
    )
    response = await agent.run(user_message)
finally:
    await service.cleanup()
```

Port your own SK plugins to tools supported by Agent Framework; the adapter
does not convert them. For explicit history, pass a sequence of Agent
Framework `Message` objects to `send_chat_history_messages(messages, turn_context)`.
For a configured `HistoryProvider`, pass the **session used for the run**
to `send_chat_history_from_store(provider, turn_context, session=session)`.
Check the returned `OperationResult`. SK `ChatHistory`, filters, and persisted
conversations are not converted by installing the new adapter.
