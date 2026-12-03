# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, List, Optional, Sequence

from agent_framework import (
    AgentSession,
    RawAgent,
    Message,
    HistoryProvider,
    MCPStreamableHTTPTool,
)
import httpx

if TYPE_CHECKING:
    from agent_framework.openai import OpenAIChatClient

from microsoft_agents.hosting.core import Authorization, TurnContext

from microsoft_agents_a365.runtime import OperationResult
from microsoft_agents_a365.runtime.utility import Utility
from microsoft_agents_a365.tooling.models import ChatHistoryMessage, ToolOptions
from microsoft_agents_a365.tooling.services.mcp_tool_server_configuration_service import (
    McpToolServerConfigurationService,
)
from microsoft_agents_a365.tooling.utils.constants import Constants
from microsoft_agents_a365.tooling.utils.utility import (
    get_mcp_platform_authentication_scope,
    is_development_environment,
)


# Default timeout for MCP server HTTP requests (in seconds)
MCP_HTTP_CLIENT_TIMEOUT_SECONDS = 90.0


class McpToolRegistrationService:
    """
    Provides MCP tool registration services for Agent Framework agents.

    This service handles registration and management of MCP (Model Context Protocol)
    tool servers with Agent Framework agents. Create a new service for each turn: call
    :meth:`microsoft_agents_a365.tooling.extensions.agentframework.services.mcp_tool_registration_service.McpToolRegistrationService.add_tool_servers_to_agent`
    to create that turn's agent with its MCP tools, and call
    :meth:`microsoft_agents_a365.tooling.extensions.agentframework.services.mcp_tool_registration_service.McpToolRegistrationService.cleanup`
    in a ``finally`` block when the turn ends.
    """

    _orchestrator_name: str = "AgentFramework"

    def __init__(self, logger: Optional[logging.Logger] = None):
        """
        Initialize the MCP Tool Registration Service for Agent Framework.

        Args:
            logger: Logger instance for logging operations.
        """
        self._logger = logger or logging.getLogger(self.__class__.__name__)
        self._mcp_server_configuration_service = McpToolServerConfigurationService(
            logger=self._logger
        )
        self._connected_servers = []
        self._http_clients: List[httpx.AsyncClient] = []

    async def add_tool_servers_to_agent(
        self,
        chat_client: OpenAIChatClient,
        agent_instructions: str,
        initial_tools: List[object],
        auth: Authorization,
        auth_handler_name: str,
        turn_context: TurnContext,
        auth_token: Optional[str] = None,
    ) -> RawAgent:
        """
        Create a RawAgent with the MCP tool servers discovered for the current turn.

        Each call creates a new ``agent_framework.RawAgent`` with ``initial_tools`` plus one
        ``MCPStreamableHTTPTool`` for each discovered MCP server. Each MCP tool carries the
        current caller's Authorization token in its request headers, so use the returned agent
        only for the current turn. Create a separate service for each turn and call
        :meth:`microsoft_agents_a365.tooling.extensions.agentframework.services.mcp_tool_registration_service.McpToolRegistrationService.cleanup`
        in a ``finally`` block when the turn ends; it closes the MCP tools and HTTP clients that
        the service created. A server whose tool can't be created is logged and skipped.

        Args:
            chat_client (agent_framework.openai.OpenAIChatClient): The chat client for the
                agent. ``OpenAIChatClient`` supports both OpenAI and Azure OpenAI.
            agent_instructions (str): Instructions for the agent behavior.
            initial_tools (typing.List[object]): Tools to add to the agent in addition to the
                MCP tools.
            auth (microsoft_agents.hosting.core.app.oauth.authorization.Authorization): Used to
                exchange the caller's token for MCP platform access and for each server's
                audience.
            auth_handler_name (str): Name of the authorization handler.
            turn_context (microsoft_agents.hosting.core.turn_context.TurnContext): Turn context
                for the current turn.
            auth_token (typing.Optional[str]): Optional token for MCP server discovery. If it's
                not provided outside a development environment, it's obtained by exchanging a
                token through ``auth``.

        Returns:
            agent_framework.RawAgent: A new agent with the initial tools and this turn's MCP
            tools registered.

        Raises:
            Exception: If token exchange, MCP server discovery, or agent creation fails.

        Example:
            .. code-block:: python

                from microsoft_agents_a365.tooling.extensions.agentframework import (
                    McpToolRegistrationService,
                )

                # Create a new service for each turn.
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
                    result = await agent.run(user_message)
                finally:
                    await service.cleanup()
        """
        try:
            is_dev = is_development_environment()
            if not auth_token and not is_dev:
                # Only exchange a token in production; dev mode uses BEARER_TOKEN* env vars instead.
                scopes = get_mcp_platform_authentication_scope()
                authToken = await auth.exchange_token(turn_context, scopes, auth_handler_name)
                auth_token = authToken.token

            # In dev mode, agentic_app_id is not needed for manifest-based discovery.
            agentic_app_id = (
                "" if is_dev else Utility.resolve_agent_identity(turn_context, auth_token)
            )

            self._logger.info(f"Listing MCP tool servers for agent {agentic_app_id}")

            options = ToolOptions(orchestrator_name=self._orchestrator_name)

            # Get MCP server configurations — pass auth context so each server receives
            # its own per-audience Authorization token (V1 = shared ATG, V2 = per-GUID).
            server_configs = await self._mcp_server_configuration_service.list_tool_servers(
                agentic_app_id=agentic_app_id,
                auth_token=auth_token,
                options=options,
                authorization=auth,
                auth_handler_name=auth_handler_name,
                turn_context=turn_context,
            )

            self._logger.info(f"Loaded {len(server_configs)} MCP server configurations")

            # Create the agent with all tools (initial + MCP tools)
            all_tools = list(initial_tools)

            # Add servers as MCPStreamableHTTPTool instances
            for config in server_configs:
                # Use mcp_server_name if available (not None or empty), otherwise fall back to mcp_server_unique_name
                server_name = config.mcp_server_name or config.mcp_server_unique_name

                try:
                    # Merge base (non-auth) headers with per-server headers from list_tool_servers.
                    # server.headers already contains the correct per-audience Authorization token.
                    base_headers = {
                        Constants.Headers.USER_AGENT: Utility.get_user_agent_header(
                            self._orchestrator_name
                        )
                    }
                    server_headers = dict(config.headers) if config.headers else {}
                    # Fall back to the shared discovery token when no per-server
                    # Authorization header was attached (e.g. dev mode without
                    # BEARER_TOKEN* env vars, or legacy V1 callers).
                    if Constants.Headers.AUTHORIZATION not in server_headers and auth_token:
                        server_headers[Constants.Headers.AUTHORIZATION] = (
                            auth_token
                            if auth_token.lower().startswith(
                                f"{Constants.Headers.BEARER_PREFIX.lower()} "
                            )
                            else f"{Constants.Headers.BEARER_PREFIX} {auth_token}"
                        )
                    headers = {**base_headers, **server_headers}  # server auth takes precedence

                    # Create httpx client with auth headers configured
                    http_client = httpx.AsyncClient(
                        headers=headers, timeout=MCP_HTTP_CLIENT_TIMEOUT_SECONDS
                    )
                    self._http_clients.append(http_client)

                    # Create and configure MCPStreamableHTTPTool with http_client
                    mcp_tools = MCPStreamableHTTPTool(
                        name=server_name,
                        url=config.url,
                        http_client=http_client,
                        description=f"MCP tools from {server_name}",
                    )

                    # Let Agent Framework handle the connection automatically
                    self._logger.info(f"Created MCP plugin for '{server_name}' at {config.url}")

                    all_tools.append(mcp_tools)
                    self._connected_servers.append(mcp_tools)

                    self._logger.info(f"Added MCP plugin '{server_name}' to agent tools")

                except Exception as tool_ex:
                    self._logger.warning(
                        f"Failed to create MCP plugin for {server_name}: {tool_ex}"
                    )
                    continue

            # Create the RawAgent
            agent = RawAgent(
                client=chat_client,
                tools=all_tools,
                instructions=agent_instructions,
            )

            self._logger.info(f"Agent created with {len(all_tools)} total tools")
            return agent

        except Exception as ex:
            self._logger.error(f"Failed to add tool servers to agent: {ex}")
            raise

    def _convert_chat_messages_to_history(
        self,
        chat_messages: Sequence[Message],
    ) -> List[ChatHistoryMessage]:
        """
        Convert Agent Framework Message objects to ChatHistoryMessage format.

        This internal helper method transforms Agent Framework's native Message
        objects into the ChatHistoryMessage format expected by the MCP platform's
        real-time threat protection endpoint.

        Args:
            chat_messages: Sequence of Message objects to convert.

        Returns:
            List of ChatHistoryMessage objects ready for the MCP platform.

        Note:
            - If message_id is None, a new UUID is generated
            - Role is extracted via the .value property of the Role object
            - Timestamp is set to current UTC time (Message has no timestamp)
            - Messages with empty or whitespace-only content are filtered out and
              logged at WARNING level. This is because ChatHistoryMessage requires
              non-empty content for validation. The filtered messages will not be
              sent to the MCP platform.
        """
        history_messages: List[ChatHistoryMessage] = []
        current_time = datetime.now(timezone.utc)

        for msg in chat_messages:
            message_id = msg.message_id if msg.message_id is not None else str(uuid.uuid4())
            if msg.role is None:
                self._logger.warning(
                    "Skipping message %s with missing role during conversion", message_id
                )
                continue
            # Defensive handling: use .value if role is an enum, otherwise convert to string
            role = msg.role.value if hasattr(msg.role, "value") else str(msg.role)
            content = msg.text if msg.text is not None else ""

            # Skip messages with empty content as ChatHistoryMessage validates non-empty content
            if not content.strip():
                self._logger.warning(
                    "Skipping message %s with empty content during conversion", message_id
                )
                continue

            history_message = ChatHistoryMessage(
                id=message_id,
                role=role,
                content=content,
                timestamp=current_time,
            )
            history_messages.append(history_message)

            self._logger.debug(
                "Converted message %s with role '%s' to ChatHistoryMessage", message_id, role
            )

        return history_messages

    async def send_chat_history_messages(
        self,
        chat_messages: Sequence[Message],
        turn_context: TurnContext,
        tool_options: Optional[ToolOptions] = None,
    ) -> OperationResult:
        """
        Send chat history messages to the MCP platform for real-time threat protection.

        This is the primary implementation method that handles message conversion
        and delegation to the core tooling service.

        Args:
            chat_messages (typing.Sequence[agent_framework.Message]): Agent Framework messages
                to send. Can be empty - the request will still be sent to register the user
                message from ``turn_context.activity.text``.
            turn_context (microsoft_agents.hosting.core.turn_context.TurnContext): Turn context
                from the Agents SDK containing conversation info.
            tool_options (typing.Optional[microsoft_agents_a365.tooling.models.tool_options.ToolOptions]):
                Optional configuration for the request. Defaults to Agent Framework-specific
                options if not provided.

        Returns:
            microsoft_agents_a365.runtime.operation_result.OperationResult: The result of the
            operation, indicating success or failure.

        Raises:
            ValueError: If chat_messages or turn_context is None.

        Note:
            Even if chat_messages is empty or all messages are filtered during
            conversion, the request will still be sent to the MCP platform. This
            ensures the user message from turn_context.activity.text is registered
            correctly for real-time threat protection.

        Example:
            .. code-block:: python

                from agent_framework import Message
                from microsoft_agents_a365.tooling.extensions.agentframework import (
                    McpToolRegistrationService,
                )

                service = McpToolRegistrationService()
                messages = [Message("user", ["Hello"])]
                result = await service.send_chat_history_messages(messages, turn_context)
                if result.succeeded:
                    print("Chat history sent successfully")
        """
        # Input validation
        if chat_messages is None:
            raise ValueError("chat_messages cannot be None")

        if turn_context is None:
            raise ValueError("turn_context cannot be None")

        self._logger.info(f"Send chat history initiated with {len(chat_messages)} messages")

        # Use default options if not provided
        if tool_options is None:
            tool_options = ToolOptions(orchestrator_name=self._orchestrator_name)

        # Convert messages to ChatHistoryMessage format
        history_messages = self._convert_chat_messages_to_history(chat_messages)

        # Call core service even with empty history_messages to register
        # the user message from turn_context.activity.text in the MCP platform.
        if len(history_messages) == 0:
            self._logger.info(
                "Empty history messages (either no input or all filtered), "
                "still sending to register user message"
            )

        # Delegate to core service
        result = await self._mcp_server_configuration_service.send_chat_history(
            turn_context=turn_context,
            chat_history_messages=history_messages,
            options=tool_options,
        )

        if result.succeeded:
            self._logger.info(
                f"Chat history sent successfully with {len(history_messages)} messages"
            )
        else:
            self._logger.error(f"Failed to send chat history: {result}")

        return result

    async def send_chat_history_from_store(
        self,
        chat_message_store: HistoryProvider,
        turn_context: TurnContext,
        tool_options: Optional[ToolOptions] = None,
        *,
        session: AgentSession,
    ) -> OperationResult:
        """
        Send chat history from an Agent Framework history provider to the MCP platform.

        This is a convenience method that reads the session's messages from the store and
        delegates to ``send_chat_history_messages()``.

        Args:
            chat_message_store: Agent Framework ``HistoryProvider`` containing the
                conversation history.
            turn_context (microsoft_agents.hosting.core.turn_context.TurnContext): Turn context
                from the Agents SDK containing conversation info.
            tool_options (typing.Optional[microsoft_agents_a365.tooling.models.tool_options.ToolOptions]):
                Optional configuration for the request.
            session (agent_framework.AgentSession): The session whose history to send. Pass the
                same session you ran the agent with. Messages are read with
                ``chat_message_store.get_messages(session.session_id, state=...)``, using the
                state the agent keeps for the store in ``session.state``.

        Returns:
            microsoft_agents_a365.runtime.operation_result.OperationResult: The result of the
            operation, indicating success or failure.

        Raises:
            ValueError: If chat_message_store, turn_context, or session is None.

        Example:
            .. code-block:: python

                from agent_framework import Agent, InMemoryHistoryProvider
                from microsoft_agents_a365.tooling.extensions.agentframework import (
                    McpToolRegistrationService,
                )

                history = InMemoryHistoryProvider()
                agent = Agent(client=chat_client, context_providers=[history])
                session = agent.create_session()
                await agent.run(user_message, session=session)

                service = McpToolRegistrationService()
                result = await service.send_chat_history_from_store(
                    history, turn_context, session=session
                )
        """
        # Input validation
        if chat_message_store is None:
            raise ValueError("chat_message_store cannot be None")

        if turn_context is None:
            raise ValueError("turn_context cannot be None")

        if session is None:
            raise ValueError("session cannot be None")

        # Extract the session's messages from the store
        messages = await chat_message_store.get_messages(
            session.session_id,
            state=session.state.get(chat_message_store.source_id),
        )

        # Delegate to the primary implementation
        return await self.send_chat_history_messages(
            chat_messages=messages,
            turn_context=turn_context,
            tool_options=tool_options,
        )

    async def cleanup(self):
        """Close the MCP tools and HTTP clients this service created.

        Use one service per turn and call this in a ``finally`` block when the turn ends:
        after it returns, the agents that ``add_tool_servers_to_agent`` created can no longer
        call their MCP servers. Errors while closing are logged instead of raised.
        """
        try:
            # Close MCP server connections
            for plugin in self._connected_servers:
                try:
                    if hasattr(plugin, "close"):
                        await plugin.close()
                except Exception as cleanup_ex:
                    self._logger.debug(f"Error during plugin cleanup: {cleanup_ex}")
            self._connected_servers.clear()

            # Close httpx clients to prevent connection/file descriptor leaks
            for http_client in self._http_clients:
                try:
                    await http_client.aclose()
                except Exception as client_ex:
                    self._logger.debug(f"Error closing http client: {client_ex}")
            self._http_clients.clear()
        except Exception as ex:
            self._logger.debug(f"Error during service cleanup: {ex}")
