# microsoft-agents-a365-tooling-extensions-azureaifoundry

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-azureaifoundry?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-azureaifoundry)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-azureaifoundry?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-azureaifoundry)

Azure AI Foundry specific tools and services for AI agent development. Provides MCP (Model Context Protocol) tool registration service for dynamically adding MCP servers to Azure AI Foundry agents.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-azureaifoundry
```

## Usage

For usage examples and detailed documentation, see the [Tooling documentation](https://learn.microsoft.com/microsoft-agent-365/developer/tooling?tabs=python) on Microsoft Learn.

### Add MCP tool servers on each turn (3.0 API)

`add_tool_servers_to_agent` discovers the MCP servers for the current turn and updates the Azure AI Foundry agent definition, through `project_client.agents.update_agent()`, with an MCP tool for each server. Each tool's Authorization header carries the token from that call, so the agent definition keeps using that token until you call the method again:

```python
from microsoft_agents_a365.tooling.extensions.azureaifoundry import McpToolRegistrationService

service = McpToolRegistrationService()
await service.add_tool_servers_to_agent(project_client, auth, "agentic", turn_context)
```

The MCP tools run in Azure AI Foundry, so this service doesn't hold MCP connections and has no cleanup method.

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
