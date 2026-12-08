# Microsoft Agent 365 SDK - Python

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-runtime?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-runtime/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-runtime?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-runtime/)
[![CI - Build, Test, and Publish SDKs](https://github.com/microsoft/Agent365-python/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/microsoft/Agent365-python/actions/workflows/ci.yml)
[![CodeQL](https://github.com/microsoft/Agent365-python/actions/workflows/github-code-scanning/codeql/badge.svg?branch=main)](https://github.com/microsoft/Agent365-python/actions/workflows/github-code-scanning/codeql)
[![License](https://img.shields.io/github/license/microsoft/Agent365-python?label=License)](LICENSE.md)
[![Python Version](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python)](https://www.python.org/)
[![Contributors](https://img.shields.io/github/contributors/microsoft/Agent365-python?label=Contributors&logo=github)](https://github.com/microsoft/Agent365-python/graphs/contributors)

> **Observability has moved.** This repository no longer builds or releases the Agent365 observability packages. Use [Microsoft OpenTelemetry Distro](https://github.com/microsoft/opentelemetry-distro-python) ([`microsoft-opentelemetry` on PyPI](https://pypi.org/project/microsoft-opentelemetry/)). Existing consumers must follow the **[Observability migration guide](docs/observability-migration.md)**; this is not a drop-in replacement. Notifications, Runtime, and Tooling remain here.

> #### Note:
> Use the information in this README to contribute to this open-source project. To learn about using this SDK in your projects, refer to the [Microsoft Agent 365 Developer documentation](https://learn.microsoft.com/microsoft-agent-365/developer/).

The Microsoft Agent 365 SDK extends the Microsoft 365 Agents SDK with enterprise-grade notifications, runtime utilities, and tooling for building production-ready agents for M365, Teams, Copilot Studio, and Webchat.

The Microsoft Agent 365 SDK in this repository focuses on three core areas:

- **Notifications**: Agent notification services and models for handling user notifications
- **Runtime**: Core utilities and extensions for agent runtime operations
- **Tooling**: Developer tools and utilities for building sophisticated agent applications

## Survey

Please help improve the Microsoft Agent 365 SDK and CLI by taking our survey: [Agent365 SDK Integration Feedback Survey](https://forms.office.com/r/wj0edu361y)

## Current Project State

This project is currently in active development. Packages are published to PyPI as they become available.

### Public PyPI feed

The best way to consume this SDK is via our PyPI packages found here: [pypi.org](https://pypi.org/search/?q=microsoft-agents-a365). All packages begin with **microsoft-agents-a365**.

### Upgrading to 3.0

These notes describe the Python v3 source. Check the package's release history on PyPI before upgrading: an unpinned `pip install` normally selects a stable release, and an earlier prerelease may not include everything documented here.

Python v3 has seven packages: Notifications, Runtime, Tooling, and the Agent Framework, Azure AI Foundry, Google ADK, and OpenAI tooling extensions. Before you upgrade:

- **Observability packages are retired.** The `microsoft-agents-a365-observability-*` packages aren't released in 3.0. Move to `microsoft-opentelemetry` by following the [Observability migration guide](docs/observability-migration.md).
- **Migrate Python Semantic Kernel applications to Agent Framework.** There is no stable v3 wheel for `microsoft-agents-a365-tooling-extensions-semantickernel`. Existing releases remain available. Use the [Agent Framework adapter](libraries/microsoft-agents-a365-tooling-extensions-agentframework/README.md) for v3; replacing the package name alone does not migrate a Semantic Kernel application.
- **Move classic Foundry agents to Projects 2.x.** The [Foundry adapter](libraries/microsoft-agents-a365-tooling-extensions-azureaifoundry/README.md) requires `azure-ai-projects>=2.11.0,<3`. Use `provision_agent` at deployment and `create_response` with a pinned version and the signed-in user's credential each turn. The old `add_tool_servers_to_agent` call raises; classic threads and runs are not migrated. Configure and verify the delegated project connections before switching users over.
- **Runtime observability helpers are removed.** `get_observability_authentication_scope()`, `PROD_OBSERVABILITY_SCOPE`, and `PROD_OBSERVABILITY_CLUSTER_CATEGORY` are no longer in `microsoft-agents-a365-runtime`. See the [Runtime CHANGELOG](libraries/microsoft-agents-a365-runtime/CHANGELOG.md).
- **Pass the session when sending Agent Framework chat history.** `send_chat_history_from_store` requires the keyword argument `session=` on `main`. The `3.0.0.dev5` prerelease predates this change. See the [Agent Framework CHANGELOG](libraries/microsoft-agents-a365-tooling-extensions-agentframework/CHANGELOG.md).
- **Register MCP servers for each turn.** The [OpenAI](libraries/microsoft-agents-a365-tooling-extensions-openai/README.md) and [Google ADK](libraries/microsoft-agents-a365-tooling-extensions-googleadk/README.md) adapters attach the current caller's token to MCP connections. Create a new `McpToolRegistrationService` for each turn, call `add_tool_servers_to_agent`, and close the turn's connections in `finally` with `cleanup_all_servers()` (OpenAI) or `cleanup()` (Google ADK).

Each package's `CHANGELOG.md` lists its changes.

## Working with this codebase

### Prerequisites

- Python 3.11 or later
- pip or uv package manager
- Git

### Building the project

1. Clone the repository:

   ```bash
   git clone https://github.com/microsoft/Agent365-python.git
   cd Agent365-python
   ```

2. Create a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. Build the packages:

   Bash (macOS/Linux):

   ```bash
   export AGENT365_PYTHON_SDK_PACKAGE_VERSION="0.1.0"
   uv sync --locked --all-extras --dev
   output="$(mktemp -d)"
   uv build --all-packages --wheel --out-dir "$output"
   uv run --frozen --no-sync python scripts/verify_release_artifacts.py "$output" --version "$AGENT365_PYTHON_SDK_PACKAGE_VERSION"
   ```

   PowerShell (Windows):

   ```powershell
   # Set the version
   $env:AGENT365_PYTHON_SDK_PACKAGE_VERSION = "0.1.0"
   
   # Use a new, empty output directory for each build (PowerShell)
   uv sync --locked --all-extras --dev
   $output = Join-Path ([System.IO.Path]::GetTempPath()) ("agent365-wheels-" + [guid]::NewGuid())
   uv build --all-packages --wheel --out-dir $output
   uv run --frozen --no-sync python scripts\verify_release_artifacts.py $output --version $env:AGENT365_PYTHON_SDK_PACKAGE_VERSION
   ```

4. Run tests:

   ```bash
   pytest tests/
   ```

## Project Structure

- **libraries/microsoft-agents-a365-notifications**: Microsoft Agent 365 Notifications SDK - Agent notification services and models
- **libraries/microsoft-agents-a365-runtime**: Microsoft Agent 365 Runtime - Core runtime utilities and extensions
- **libraries/microsoft-agents-a365-tooling**: Microsoft Agent 365 Tooling SDK - Agent tooling and MCP integration
- **libraries/microsoft-agents-a365-tooling-extensions-agentframework**: Agent Framework tooling extensions
- **libraries/microsoft-agents-a365-tooling-extensions-azureaifoundry**: Azure AI Foundry tooling extensions
- **libraries/microsoft-agents-a365-tooling-extensions-googleadk**: Google ADK tooling extensions
- **libraries/microsoft-agents-a365-tooling-extensions-openai**: OpenAI tooling extensions

- For sample applications, see the [Microsoft Agent 365 SDK Samples repository](https://github.com/microsoft/Agent365-Samples/tree/main/python)
- **tests/**: Unit, package metadata, and release-artifact tests

Python v3 no longer ships the Semantic Kernel tooling connector. See
[Migrate to the Agent Framework adapter](docs/semantic-kernel-migration.md).

## Support

For details on how to get help and the support policy for this project, see [SUPPORT.md](SUPPORT.md). For issues, questions, or feedback:

- **Issues**: Please file issues in the [GitHub Issues](https://github.com/microsoft/Agent365-python/issues) section
- **Documentation**: See the [Microsoft Agents 365 developer documentation](https://learn.microsoft.com/microsoft-agent-365/developer/)
- **Security**: For security issues, please see [SECURITY.md](SECURITY.md)

## Contributing

This project welcomes contributions and suggestions. Most contributions require you to agree to a Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us the rights to use your contribution. For details, visit <https://cla.opensource.microsoft.com>.

When you submit a pull request, a CLA bot will automatically determine whether you need to provide a CLA and decorate the PR appropriately (e.g., status check, comment). Simply follow the instructions provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/). For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.

## Useful Links

### Microsoft 365 Agents SDK

The core SDK for building conversational AI agents for Microsoft 365 platforms.

- [Microsoft 365 Agents SDK - C# /.NET repository](https://github.com/Microsoft/Agents-for-net)
- [Microsoft 365 Agents SDK - NodeJS /TypeScript repository](https://github.com/Microsoft/Agents-for-js)
- [Microsoft 365 Agents SDK - Python repository](https://github.com/Microsoft/Agents-for-python)
- [Microsoft 365 Agents documentation](https://learn.microsoft.com/microsoft-365/agents-sdk/)

### Microsoft Agent 365 SDK

Enterprise-grade extensions for notifications, runtime utilities, and developer tools. Python observability is maintained separately in the [Microsoft OpenTelemetry Distro](https://github.com/microsoft/opentelemetry-distro-python).

- [Microsoft Agent 365 SDK - C# /.NET repository](https://github.com/microsoft/Agent365-dotnet)
- [Microsoft Agent 365 SDK - Python repository](https://github.com/microsoft/Agent365-python) - You are here
- [Microsoft Agent 365 SDK - Node.js/TypeScript repository](https://github.com/microsoft/Agent365-nodejs)
- [Microsoft Agent 365 SDK Samples repository](https://github.com/microsoft/Agent365-Samples)
- [Microsoft Agent 365 developer documentation](https://learn.microsoft.com/microsoft-agent-365/developer/)

### Additional Resources

- [Python Documentation](https://learn.microsoft.com/python/api/?view=m365-agents-sdk&preserve-view=true)


## Trademarks

*Microsoft, Windows, Microsoft Azure and/or other Microsoft products and services referenced in the documentation may be either trademarks or registered trademarks of Microsoft in the United States and/or other countries. The licenses for this project do not grant you rights to use any Microsoft names, logos, or trademarks. Microsoft's general trademark guidelines can be found at http://go.microsoft.com/fwlink/?LinkID=254653.*

## License

Copyright (c) Microsoft Corporation. All rights reserved.

Licensed under the MIT License - see the [LICENSE](LICENSE.md) file for details.
