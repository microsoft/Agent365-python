# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Foundry Projects 2.x prompt agents, delegated MCP connections and conversation history."""

import asyncio
import logging
import os
import re
from collections.abc import Sequence
from copy import deepcopy
from typing import Never

from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncProjectClient
from azure.ai.projects.models import AgentReference, AgentVersionDetails, PromptAgentDefinition
from azure.identity import OnBehalfOfCredential
from azure.identity.aio import OnBehalfOfCredential as AsyncOnBehalfOfCredential
from microsoft_agents.hosting.core import TurnContext
from microsoft_agents_a365.runtime import OperationError, OperationResult
from microsoft_agents_a365.tooling.models import ChatHistoryMessage, ToolOptions
from microsoft_agents_a365.tooling.services.mcp_tool_server_configuration_service import (
    McpToolServerConfigurationService,
)
from openai import AsyncOpenAI, OpenAI
from openai.types.conversations import ConversationItem, Message
from openai.types.responses import Response
from openai.types.responses.response_input_param import FunctionCallOutput, McpApprovalResponse

from ._delegation import (
    Bindings,
    Project,
    identifier,
    missing_tools,
    tenant_guid,
    validate_project,
    verified_tools,
)

_FOUNDRY_SCOPE = "https://ai.azure.com/.default"
TurnInput = str | list[McpApprovalResponse | FunctionCallOutput]


def _check_destination(client: OpenAI | AsyncOpenAI) -> None:
    # Do not send a user's Foundry token to an API-compatible but unrelated endpoint.
    if not re.fullmatch(
        r"https://[a-z0-9-]+\.services\.ai\.azure\.com/api/projects/[A-Za-z0-9_-]+/openai/v1/",
        str(client.base_url),
    ):
        raise ValueError("A public Azure Foundry project endpoint is required")
    if os.getenv("OPENAI_CUSTOM_HEADERS") or any(
        key.lower() in {"authorization", "api-key", "x-ms-user-identity"}
        for key in client.default_headers
    ):
        raise ValueError("Custom request identity headers are not supported for delegated calls")


def _turn_input(value: TurnInput) -> TurnInput:
    """Only text and typed continuations; other item kinds can add tools to the conversation."""
    if isinstance(value, str):
        return value
    if not isinstance(value, list) or not value:
        raise ValueError("Expected text or a nonempty list of tool continuations")
    result: list[McpApprovalResponse | FunctionCallOutput] = []
    for item in value:
        if isinstance(item, dict):
            if (
                item.get("type") == "mcp_approval_response"
                and item.keys() <= {"type", "approve", "approval_request_id", "reason"}
                and isinstance(item.get("approve"), bool)
                and isinstance(item.get("approval_request_id"), str)
                and isinstance(item.get("reason", ""), str)
            ) or (
                item.get("type") == "function_call_output"
                and item.keys() == {"type", "call_id", "output"}
                and isinstance(item.get("call_id"), str)
                and isinstance(item.get("output"), str)
            ):
                result.append(item.copy())
                continue
        raise ValueError("Only MCP approval responses and text function outputs are supported")
    return result


def _history(items: Sequence[ConversationItem]) -> list[ChatHistoryMessage]:
    messages = []
    for item in items:
        if item is None:
            continue
        if not hasattr(item, "type"):
            raise TypeError("Pass OpenAI conversation items, not classic thread messages")
        if item.type != "message":
            continue  # Function calls/results, reasoning, MCP approval requests, etc.
        if not isinstance(item, Message):
            raise TypeError("Expected an OpenAI conversation Message")
        if item.id is None or item.role is None:
            continue
        parts = []
        for part in item.content or ():
            if part.type in ("input_text", "output_text", "text") and part.text:
                parts.append(part.text)
            elif part.type == "refusal" and part.refusal:
                parts.append(part.refusal)
        text = " ".join(parts)
        if not text.strip():
            continue
        # Core validates role and timestamp. Never relabel a developer/tool message as a user
        # message, or substitute the conversation's timestamp or the current time.
        messages.append(
            ChatHistoryMessage(
                id=item.id,
                role=item.role,
                content=text,
                timestamp=getattr(item, "created_at", None),
            )
        )
    return messages


class McpToolRegistrationService:
    """Provision connection-backed tools once; invoke a pinned version for a signed-in user."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._mcp_server_configuration_service = McpToolServerConfigurationService(logger=logger)

    async def add_tool_servers_to_agent(self, *args: object, **kwargs: object) -> Never:
        """Classic in-place registration is not supported on Projects 2.x."""
        raise NotImplementedError(
            "Classic add_tool_servers_to_agent was removed. Use provision_agent once, then "
            "create_response with a pinned agent version and this turn's user credential."
        )

    async def provision_agent(
        self,
        project: Project,
        *,
        agent_name: str,
        definition: PromptAgentDefinition,
        tenant_id: str,
        connections: Bindings,
    ) -> AgentVersionDetails:
        """Create a new named version from an explicit prompt definition and saved connections."""
        validate_project(project)
        identifier(agent_name, "agent_name")
        tools = await verified_tools(project, connections, tenant_guid(tenant_id))
        additions = missing_tools(definition, tools)
        configured = deepcopy(definition)
        configured.tools = [*(configured.tools or ()), *additions]
        if isinstance(project, AsyncProjectClient):
            return await project.agents.create_version(agent_name=agent_name, definition=configured)
        return await asyncio.to_thread(
            project.agents.create_version, agent_name=agent_name, definition=configured
        )

    async def create_response(
        self,
        project: Project,
        *,
        agent_name: str,
        agent_version: str,
        conversation_id: str,
        input: TurnInput,
        tenant_id: str,
        connections: Bindings,
        user_credential: OnBehalfOfCredential | AsyncOnBehalfOfCredential,
    ) -> Response:
        """Run an existing version with the user's Foundry token, not MCP/discovery tokens.

        The project's credential is used only for the configuration reads. Foundry exchanges
        the invocation's delegated user identity according to each verified saved connection.
        """
        validate_project(project)
        turn_input = _turn_input(input)
        identifier(agent_name, "agent_name")
        identifier(agent_version, "agent_version")
        if not conversation_id or not conversation_id.strip():
            raise ValueError("conversation_id cannot be empty")
        tenant = tenant_guid(tenant_id)
        if isinstance(project, AsyncProjectClient):
            if not isinstance(user_credential, AsyncOnBehalfOfCredential):
                raise TypeError("An async OnBehalfOfCredential for this user is required")
            version = await project.agents.get_version(agent_name, agent_version)
        elif isinstance(project, AIProjectClient):
            if not isinstance(user_credential, OnBehalfOfCredential):
                raise TypeError("A sync OnBehalfOfCredential for this user is required")
            version = await asyncio.to_thread(project.agents.get_version, agent_name, agent_version)
        else:
            raise TypeError("Expected a Projects 2.x AIProjectClient")

        if version.name != agent_name or version.version != agent_version:
            raise ValueError("Retrieved agent does not match the requested name and version")
        tools = await verified_tools(project, connections, tenant)
        if missing_tools(version.definition, tools):
            raise ValueError("Pinned agent version is missing a selected delegated MCP tool")

        body = {"agent_reference": AgentReference(name=agent_name, version=agent_version).as_dict()}
        if isinstance(user_credential, AsyncOnBehalfOfCredential):

            async def async_key() -> str:
                return (await user_credential.get_token(_FOUNDRY_SCOPE, tenant_id=tenant)).token

            async with project.get_openai_client(api_key=async_key, max_retries=0) as client:
                _check_destination(client)
                return await client.responses.create(
                    conversation=conversation_id, input=turn_input, extra_body=body
                )

        def invoke() -> Response:
            def key() -> str:
                return user_credential.get_token(_FOUNDRY_SCOPE, tenant_id=tenant).token

            with project.get_openai_client(api_key=key, max_retries=0) as client:
                _check_destination(client)
                return client.responses.create(
                    conversation=conversation_id, input=turn_input, extra_body=body
                )

        return await asyncio.to_thread(invoke)

    async def send_chat_history_messages(
        self,
        turn_context: TurnContext,
        messages: Sequence[ConversationItem],
        tool_options: ToolOptions | None = None,
    ) -> OperationResult:
        """Send text from already-fetched conversation items in caller-supplied order."""
        if turn_context is None or messages is None:
            raise ValueError("turn_context and messages cannot be None")
        history = _history(messages)
        options = tool_options
        if options is None or options.orchestrator_name is None:
            options = ToolOptions(orchestrator_name="AzureAIFoundry")
        try:
            return await self._mcp_server_configuration_service.send_chat_history(
                turn_context=turn_context, chat_history_messages=history, options=options
            )
        except ValueError:
            raise
        except Exception as exc:
            return OperationResult.failed(OperationError(exc))

    async def send_chat_history(
        self,
        client: OpenAI | AsyncOpenAI,
        conversation_id: str,
        turn_context: TurnContext,
        tool_options: ToolOptions | None = None,
    ) -> OperationResult:
        """Read every conversation page oldest-first, without blocking the async event loop."""
        if client is None or turn_context is None:
            raise ValueError("client and turn_context cannot be None")
        if not conversation_id or not conversation_id.strip():
            raise ValueError("conversation_id cannot be empty")
        if not isinstance(client, (OpenAI, AsyncOpenAI)):
            raise TypeError(
                "Pass a project OpenAI client and conversation ID, not a classic thread"
            )
        try:
            if isinstance(client, AsyncOpenAI):
                items = [
                    item
                    async for item in client.conversations.items.list(conversation_id, order="asc")
                ]
            else:
                items = await asyncio.to_thread(
                    lambda: list(client.conversations.items.list(conversation_id, order="asc"))
                )
        except ValueError:
            raise
        except Exception as exc:
            return OperationResult.failed(OperationError(exc))
        return await self.send_chat_history_messages(turn_context, items, tool_options)
