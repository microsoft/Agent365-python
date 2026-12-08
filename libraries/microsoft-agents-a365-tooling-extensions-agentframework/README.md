# microsoft-agents-a365-tooling-extensions-agentframework

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-agentframework?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-agentframework)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-agentframework?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-agentframework)

Agent Framework specific tools and services for AI agent development. Provides MCP (Model Context Protocol) tool registration service for dynamically adding MCP servers to Agent Framework agents.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-agentframework
```

The adapter installs Agent Framework core and its OpenAI chat client, not the
`agent-framework` bundle of all providers. If your application uses another
provider or memory store, install that integration separately.

Moving from the retired Agent 365 Python Semantic Kernel connector? Follow the
[v3 migration guide](https://github.com/microsoft/Agent365-python/blob/e3a036564331d34a43b216b522412887f6ac6d07/docs/semantic-kernel-migration.md) for registration,
history, and cleanup changes.

## Usage

For usage examples and detailed documentation, see the [Tooling documentation](https://learn.microsoft.com/microsoft-agent-365/developer/tooling?tabs=python) on Microsoft Learn.

### Add MCP tool servers on each turn (3.0 API)

`add_tool_servers_to_agent` creates a new `RawAgent` whose MCP tools carry the current caller's token. Create a new `McpToolRegistrationService` for each turn, call `add_tool_servers_to_agent` on every turn, and close the turn's MCP tools and HTTP clients with `cleanup()` in a `finally` block:

```python
from microsoft_agents_a365.tooling.extensions.agentframework import McpToolRegistrationService


async def run_turn(chat_client, auth, turn_context, user_message):
    service = McpToolRegistrationService()
    try:
        agent = await service.add_tool_servers_to_agent(
            chat_client=chat_client,
            agent_instructions="You are a helpful assistant.",
            initial_tools=[],
            auth=auth,
            auth_handler_name="agentic",
            turn_context=turn_context,
        )
        return await agent.run(user_message)
    finally:
        await service.cleanup()
```

Use the returned agent only for the turn it was created for.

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
