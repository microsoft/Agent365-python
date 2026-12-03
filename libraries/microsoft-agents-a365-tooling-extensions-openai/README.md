# microsoft-agents-a365-tooling-extensions-openai

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-openai?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-openai)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-openai?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-openai)

OpenAI Agents SDK specific tools and services for AI agent development. Provides MCP (Model Context Protocol) tool registration service for dynamically adding MCP servers to OpenAI Agents SDK-based agents.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-openai
```

## Usage

For usage examples and detailed documentation, see the [Tooling documentation](https://learn.microsoft.com/microsoft-agent-365/developer/tooling?tabs=python) on Microsoft Learn.

### Add MCP tool servers on each turn (3.0 API)

Each MCP server that `add_tool_servers_to_agent` connects carries the current caller's token. Create a new `McpToolRegistrationService` for each turn, call `add_tool_servers_to_agent` on every turn, and close the turn's servers with `cleanup_all_servers()` in a `finally` block:

```python
from agents import Runner
from microsoft_agents_a365.tooling.extensions.openai import McpToolRegistrationService


async def run_turn(base_agent, auth, turn_context, user_message):
    service = McpToolRegistrationService()
    try:
        agent = await service.add_tool_servers_to_agent(
            base_agent, auth, "agentic", turn_context
        )
        return await Runner.run(agent, user_message)
    finally:
        await service.cleanup_all_servers()
```

- Start with a base agent that doesn't hold servers from this method. Use the returned agent for the turn: it can be the original if its server list needs no changes. Clone the base yourself before applying turn-specific settings.
- Turns that run at the same time must not share a returned agent or its clones, because each call closes the servers it replaces.
- Servers from an earlier call are reused only when they're still connected and their URL and headers, including the token, are unchanged. Every other server from an earlier call is closed.

For the full behavior, see the [CHANGELOG](https://github.com/microsoft/Agent365-python/blob/main/libraries/microsoft-agents-a365-tooling-extensions-openai/CHANGELOG.md).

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
