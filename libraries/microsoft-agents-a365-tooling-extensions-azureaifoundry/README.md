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

### MCP registration and run credentials (3.0 API)

`add_tool_servers_to_agent` calls `project_client.agents.update_agent()` with the Agent 365 identity (an empty ID in development), not a separately supplied Foundry agent ID. The call replaces the tool list rather than appending to it; if discovery returns no tools it can clear existing tools. Don't use it on an agent whose other tools must be preserved.

Updating an agent does **not** authenticate a run. In Foundry classic, pass the caller's MCP headers in `tool_resources` when creating each run for the intended Foundry agent. The adapter does not create that run or return its resources. See [Connect an MCP server to Foundry Agent Service](https://learn.microsoft.com/azure/foundry-classic/agents/how-to/tools-classic/model-context-protocol#how-it-works). Foundry hosts the MCP connections; the adapter has no cleanup method.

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
