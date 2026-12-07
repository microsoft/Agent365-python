# microsoft-agents-a365-tooling-extensions-googleadk

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-googleadk?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-googleadk)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-googleadk?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-googleadk)

Google ADK (Agent Development Kit) specific tools and services for AI agent development. Provides MCP (Model Context Protocol) tool registration service for dynamically adding MCP servers to Google ADK-based agents.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-googleadk
```

This installs Google ADK 2.15.1 or later in the 2.x series with its MCP extra.
If your app pins Google ADK 1.x, migrate it to 2.x before upgrading this
adapter. Other optional Google integrations used by your app must be installed
separately. The Agent 365 tool registration and cleanup methods are unchanged.

## Usage

For usage examples and detailed documentation, see the [Tooling documentation](https://learn.microsoft.com/microsoft-agent-365/developer/tooling?tabs=python) on Microsoft Learn.

### Add MCP tool servers on each turn (3.0 API)

Each MCP toolset that `add_tool_servers_to_agent` adds carries the current caller's token. Create a new `McpToolRegistrationService` and agent for each turn, call `add_tool_servers_to_agent` on every turn, and close the turn's toolsets with `cleanup()` in a `finally` block:

```python
from google.adk.runners import Runner
from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService


async def run_turn(base_agent, auth, turn_context, session_service, user_id, session_id, message):
    service = McpToolRegistrationService()
    agent = base_agent.clone()
    try:
        await service.add_tool_servers_to_agent(agent, auth, "agentic", turn_context)
        runner = Runner(app_name="my-agent", agent=agent, session_service=session_service)
        async for event in runner.run_async(
            user_id=user_id, session_id=session_id, new_message=message
        ):
            ...
    finally:
        await service.cleanup()
```

- The agent is modified in place. Each call first removes the MCP toolsets an earlier call added, and then adds toolsets for the current turn.
- Turns that run at the same time must not share an agent, because each call closes the toolsets it replaces. Clone the base agent before you call `add_tool_servers_to_agent`, not after.

For the full behavior, see the [CHANGELOG](https://github.com/microsoft/Agent365-python/blob/main/libraries/microsoft-agents-a365-tooling-extensions-googleadk/CHANGELOG.md).

## Support

For how to get help and this project's support policy, see [SUPPORT.md](https://github.com/microsoft/Agent365-python/blob/main/SUPPORT.md). For issues, questions, or feedback:

- File issues in the [GitHub Issues](https://github.com/microsoft/Agent365-python/issues) section
- See the [main documentation](https://github.com/microsoft/Agent365-python/blob/main/README.md) for more information
- For security vulnerabilities, follow [SECURITY.md](https://github.com/microsoft/Agent365-python/blob/main/SECURITY.md) instead of filing a public issue

## Trademarks

*Microsoft, Windows, Microsoft Azure and/or other Microsoft products and services referenced in the documentation may be either trademarks or registered trademarks of Microsoft in the United States and/or other countries. The licenses for this project do not grant you rights to use any Microsoft names, logos, or trademarks. Microsoft's general trademark guidelines can be found at http://go.microsoft.com/fwlink/?LinkID=254653.*

## License

Copyright (c) Microsoft Corporation. All rights reserved.

Licensed under the MIT License - see the [LICENSE](https://github.com/microsoft/Agent365-python/blob/main/LICENSE.md) file for details.
