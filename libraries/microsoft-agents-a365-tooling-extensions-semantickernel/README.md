# microsoft-agents-a365-tooling-extensions-semantickernel

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-semantickernel?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-semantickernel)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-semantickernel?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-semantickernel)

Semantic Kernel specific tools and services for AI agent development. Provides MCP (Model Context Protocol) tool registration service for dynamically adding MCP servers to Semantic Kernel-based agents.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-semantickernel
```

## Usage

For usage examples and detailed documentation, see the [Tooling documentation](https://learn.microsoft.com/microsoft-agent-365/developer/tooling?tabs=python) on Microsoft Learn.

### Add MCP tool servers on each turn (3.0 API)

Each MCP plugin that `add_tool_servers_to_agent` adds carries the current caller's token. Create a new `McpToolRegistrationService` and kernel for each turn, call `add_tool_servers_to_agent` on every turn, and close the turn's plugins with `cleanup_connections()` in a `finally` block:

```python
from microsoft_agents_a365.tooling.extensions.semantickernel import McpToolRegistrationService
from semantic_kernel.connectors.ai import FunctionChoiceBehavior
from semantic_kernel.connectors.ai.chat_completion_client_base import ChatCompletionClientBase
from semantic_kernel.contents import ChatHistory


async def run_turn(base_kernel, auth, turn_context, user_message):
    service = McpToolRegistrationService()
    kernel = base_kernel.clone()
    try:
        await service.add_tool_servers_to_agent(kernel, auth, "agentic", turn_context)
        chat = kernel.get_service(type=ChatCompletionClientBase)
        settings = kernel.get_prompt_execution_settings_from_service_id(chat.service_id)
        settings.function_choice_behavior = FunctionChoiceBehavior.Auto()
        history = ChatHistory()
        history.add_user_message(user_message)
        return await chat.get_chat_message_content(history, settings, kernel=kernel)
    finally:
        await service.cleanup_connections()
```

- The kernel is modified in place. Each call first removes the MCP plugins an earlier call added, including copies made by `Kernel.clone()`, and then adds plugins for the current turn.
- Turns that run at the same time must not share a kernel, because each call closes the plugins it replaces. Give each turn its own kernel, for example a `clone()` of a base kernel without these plugins.

For the full behavior, see the [CHANGELOG](https://github.com/microsoft/Agent365-python/blob/main/libraries/microsoft-agents-a365-tooling-extensions-semantickernel/CHANGELOG.md).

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
