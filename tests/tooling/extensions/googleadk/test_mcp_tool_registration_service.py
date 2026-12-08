# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Unit tests for McpToolRegistrationService in Google ADK extension."""

import asyncio
import gc
import importlib
import os
import sys
import threading
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestMcpToolRegistrationServiceInit:
    """Tests for McpToolRegistrationService initialization."""

    @pytest.mark.unit
    def test_init_default_logger(self):
        """Test initialization with default logger."""
        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            assert service._logger is not None
            assert service._mcp_server_configuration_service is not None
            assert service._connected_servers == []

    @pytest.mark.unit
    def test_init_custom_logger(self):
        """Test initialization with custom logger."""
        import logging

        custom_logger = logging.getLogger("custom_test_logger")

        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService(logger=custom_logger)

            assert service._logger is custom_logger

    @pytest.mark.unit
    def test_orchestrator_name(self):
        """Test that orchestrator name is set correctly."""
        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            assert McpToolRegistrationService._orchestrator_name == "GoogleADK"


class TestAddToolServersToAgent:
    """Tests for add_tool_servers_to_agent method."""

    @pytest.fixture
    def mock_agent(self):
        """Create a mock Google ADK Agent."""
        mock = MagicMock()
        mock.name = "test-agent"
        mock.model = "gemini-pro"
        mock.description = "A test agent"
        mock.tools = []
        return mock

    @pytest.fixture
    def mock_authorization(self):
        """Create a mock Authorization object."""
        mock = AsyncMock()
        mock_token = MagicMock()
        mock_token.token = "test-token-123"
        mock.exchange_token = AsyncMock(return_value=mock_token)
        return mock

    @pytest.fixture
    def mock_turn_context(self):
        """Create a mock TurnContext."""
        mock = MagicMock()
        mock_activity = MagicMock()
        mock_conversation = MagicMock()
        mock_conversation.id = "conv-123"
        mock_activity.conversation = mock_conversation
        mock.activity = mock_activity
        return mock

    @pytest.fixture
    def mock_server_config(self):
        """Create a mock MCP server configuration."""
        mock = MagicMock()
        mock.mcp_server_name = "test-server"
        mock.mcp_server_unique_name = "test-server"
        mock.url = "https://test-server.example.com/mcp"
        return mock

    @pytest.mark.asyncio
    @pytest.mark.unit
    @patch.dict(os.environ, {"ENVIRONMENT": "Production"})
    async def test_add_tool_servers_exchanges_token_when_not_provided(
        self, mock_agent, mock_authorization, mock_turn_context
    ):
        """Test that token is exchanged when not provided (production mode only)."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.get_mcp_platform_authentication_scope"
            ) as mock_get_scope,
        ):
            # Setup mocks
            mock_get_scope.return_value = ["https://test.scope/.default"]
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[])
            mock_config_service_class.return_value = mock_config_service

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Act
            await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
            )

            # Assert
            mock_authorization.exchange_token.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_uses_provided_token(
        self, mock_agent, mock_authorization, mock_turn_context
    ):
        """Test that provided token is used instead of exchanging."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[])
            mock_config_service_class.return_value = mock_config_service

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Act
            await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="pre-existing-token",
            )

            # Assert - exchange_token should NOT be called
            mock_authorization.exchange_token.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_creates_mcp_toolsets(
        self, mock_agent, mock_authorization, mock_turn_context, mock_server_config
    ):
        """Test that MCP toolsets are created for each server config."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolset"
            ) as mock_toolset_class,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[mock_server_config])
            mock_config_service_class.return_value = mock_config_service

            mock_toolset = MagicMock()
            mock_toolset_class.return_value = mock_toolset

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Set up existing tools on the agent
            existing_tool = MagicMock()
            mock_agent.tools = [existing_tool]

            # Act
            await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="test-token",
            )

            # Assert
            mock_toolset_class.assert_called_once()
            assert mock_toolset in service._connected_servers
            # Verify agent tools were updated in place with both existing and new tools
            assert existing_tool in mock_agent.tools
            assert mock_toolset in mock_agent.tools

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_modifies_agent_in_place(
        self, mock_agent, mock_authorization, mock_turn_context
    ):
        """Test that the agent is modified in place and method returns None."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[])
            mock_config_service_class.return_value = mock_config_service

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Set up existing tools on the agent
            existing_tool = MagicMock()
            mock_agent.tools = [existing_tool]

            # Act
            result = await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="test-token",
            )

            # Assert - method returns None and modifies agent in place
            assert result is None
            assert existing_tool in mock_agent.tools

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_handles_toolset_creation_error(
        self, mock_agent, mock_authorization, mock_turn_context, mock_server_config
    ):
        """Test that errors during toolset creation are handled gracefully."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolset"
            ) as mock_toolset_class,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[mock_server_config])
            mock_config_service_class.return_value = mock_config_service

            # Make toolset creation fail
            mock_toolset_class.side_effect = Exception("Connection failed")

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Set up existing tools on the agent
            existing_tool = MagicMock()
            mock_agent.tools = [existing_tool]

            # Act - should not raise
            result = await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="test-token",
            )

            # Assert - returns None, agent modified in place, no failed toolsets added
            assert result is None
            assert len(service._connected_servers) == 0
            # Existing tools should still be present
            assert existing_tool in mock_agent.tools

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_skips_duplicate_server_urls(
        self, mock_agent, mock_authorization, mock_turn_context
    ):
        """Test that duplicate server URLs are not added multiple times."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolset"
            ) as mock_toolset_class,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            # Create two server configs with the same URL
            mock_server_config1 = MagicMock()
            mock_server_config1.mcp_server_name = "server-1"
            mock_server_config1.url = "https://test-server.example.com/mcp"

            mock_server_config2 = MagicMock()
            mock_server_config2.mcp_server_name = "server-2"
            mock_server_config2.url = "https://test-server.example.com/mcp"  # Same URL

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(
                return_value=[mock_server_config1, mock_server_config2]
            )
            mock_config_service_class.return_value = mock_config_service

            # Create mock toolsets
            mock_toolset1 = MagicMock()
            mock_toolset1.connection_params = MagicMock()
            mock_toolset1.connection_params.url = "https://test-server.example.com/mcp"

            mock_toolset_class.return_value = mock_toolset1

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Set up agent with no existing tools
            mock_agent.tools = []

            # Act
            await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="test-token",
            )

            # Assert - toolset should be created only once despite two configs
            assert mock_toolset_class.call_count == 1
            assert len(service._connected_servers) == 1
            assert len(mock_agent.tools) == 1

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_add_tool_servers_skips_existing_servers_in_agent(
        self, mock_agent, mock_authorization, mock_turn_context
    ):
        """Test that servers already in the agent are not added again."""
        with (
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
            ) as mock_config_service_class,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.Utility"
            ) as mock_utility,
            patch(
                "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolset"
            ) as mock_toolset_class,
        ):
            # Setup mocks
            mock_utility.resolve_agent_identity.return_value = "agent-123"
            mock_utility.get_user_agent_header.return_value = "Agent365SDK/1.0"

            # Create server config
            mock_server_config = MagicMock()
            mock_server_config.mcp_server_name = "existing-server"
            mock_server_config.url = "https://existing-server.example.com/mcp"

            mock_config_service = AsyncMock()
            mock_config_service.list_tool_servers = AsyncMock(return_value=[mock_server_config])
            mock_config_service_class.return_value = mock_config_service

            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Set up agent with existing toolset that has the same URL
            existing_toolset = MagicMock()
            existing_toolset.connection_params = MagicMock()
            existing_toolset.connection_params.url = "https://existing-server.example.com/mcp"
            mock_agent.tools = [existing_toolset]

            # Act
            await service.add_tool_servers_to_agent(
                agent=mock_agent,
                auth=mock_authorization,
                auth_handler_name="graph",
                context=mock_turn_context,
                auth_token="test-token",
            )

            # Assert - no new toolset should be created
            mock_toolset_class.assert_not_called()
            assert len(service._connected_servers) == 0
            # Agent should still have the one existing tool
            assert len(mock_agent.tools) == 1
            assert mock_agent.tools[0] == existing_toolset


class TestCleanup:
    """Tests for cleanup method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_cleanup_closes_connected_servers(self):
        """Test that cleanup closes all connected servers."""
        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Add mock connected servers
            mock_toolset1 = AsyncMock()
            mock_toolset1.close = AsyncMock()
            mock_toolset2 = AsyncMock()
            mock_toolset2.close = AsyncMock()

            service._connected_servers = [mock_toolset1, mock_toolset2]

            # Act
            await service.cleanup()

            # Assert
            mock_toolset1.close.assert_called_once()
            mock_toolset2.close.assert_called_once()
            assert service._connected_servers == []

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_cleanup_handles_close_errors(self):
        """Test that cleanup handles errors during close gracefully."""
        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Add mock connected server that raises on close
            mock_toolset = AsyncMock()
            mock_toolset.close = AsyncMock(side_effect=Exception("Close failed"))

            service._connected_servers = [mock_toolset]

            # Act - should not raise
            await service.cleanup()

            # Assert - list should still be cleared
            assert service._connected_servers == []

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_cleanup_handles_servers_without_close(self):
        """Test that cleanup handles servers without close method."""
        with patch(
            "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service.McpToolServerConfigurationService"
        ):
            from microsoft_agents_a365.tooling.extensions.googleadk import (
                McpToolRegistrationService,
            )

            service = McpToolRegistrationService()

            # Add mock connected server without close method
            mock_toolset = MagicMock(spec=[])  # Empty spec = no methods

            service._connected_servers = [mock_toolset]

            # Act - should not raise
            await service.cleanup()

            # Assert - list should still be cleared
            assert service._connected_servers == []


ADK_MODULE = (
    "microsoft_agents_a365.tooling.extensions.googleadk.services.mcp_tool_registration_service"
)


def adk_server_url(name: str) -> str:
    return f"https://mcp.example.com/{name}"


def caller_tool() -> str:
    """A tool the caller configured on the agent."""
    return "caller tool"


class FakeMcpToolset:
    """Stands in for McpToolset and records the connection parameters it was created with."""

    def __init__(self, connection_params: object, close_delay: float = 0) -> None:
        self.connection_params = connection_params
        self.close_delay = close_delay
        self.closed = False
        self.close_calls = 0
        self.closed_in_thread: int | None = None

    async def close(self) -> None:
        self.close_calls += 1
        await asyncio.sleep(self.close_delay)
        self.closed = True
        self.closed_in_thread = threading.get_ident()


class AdkHarness:
    """Controls MCP discovery and toolset creation for one test."""

    def __init__(self) -> None:
        self.discovered: list[str] = ["mail"]
        self.fail_create = False
        self.fail_discovery = False
        self.close_delay = 0.0

    async def list_tool_servers(
        self, agentic_app_id: str, auth_token: str, options: object, **kwargs: object
    ) -> list[object]:
        from microsoft_agents_a365.tooling.models import MCPServerConfig

        if self.fail_discovery:
            raise RuntimeError("discovery failed")
        # Mirrors list_tool_servers attaching the caller's per-audience token to each server.
        return [
            MCPServerConfig(
                mcp_server_name=name,
                mcp_server_unique_name=name,
                url=adk_server_url(name),
                headers={"Authorization": f"Bearer {auth_token}"},
            )
            for name in self.discovered
        ]

    def create_toolset(self, connection_params: object) -> FakeMcpToolset:
        if self.fail_create:
            raise ConnectionError("toolset creation failed")
        return FakeMcpToolset(connection_params, self.close_delay)


class AdkTurns:
    """Runs add_tool_servers_to_agent with fake MCP discovery and toolsets."""

    @pytest.fixture
    def harness(self):
        test_harness = AdkHarness()
        config_service = MagicMock()
        config_service.list_tool_servers = AsyncMock(side_effect=test_harness.list_tool_servers)
        with (
            patch(f"{ADK_MODULE}.McpToolServerConfigurationService", return_value=config_service),
            patch(f"{ADK_MODULE}.McpToolset", side_effect=test_harness.create_toolset),
            patch(f"{ADK_MODULE}.Utility") as utility,
            patch(f"{ADK_MODULE}.is_development_environment", return_value=False),
            patch(
                f"{ADK_MODULE}.get_mcp_platform_authentication_scope",
                return_value=["https://test.scope/.default"],
            ),
        ):
            utility.resolve_agent_identity.return_value = "agent-123"
            utility.get_user_agent_header.return_value = "Agent365SDK/test"
            yield test_harness

    @pytest.fixture
    def agent(self):
        from google.adk.agents import Agent

        return Agent(name="test_agent", model="gemini-2.0-flash", tools=[caller_tool])

    @staticmethod
    async def run_turn(service, agent, token, auth=None):
        await service.add_tool_servers_to_agent(
            agent=agent,
            auth=auth or MagicMock(),
            auth_handler_name="agentic",
            context=MagicMock(),
            auth_token=token,
        )

    @staticmethod
    def toolset_authorization(agent) -> dict[str, str]:
        return {
            tool.connection_params.url: tool.connection_params.headers["Authorization"]
            for tool in agent.tools
            if isinstance(tool, FakeMcpToolset)
        }


class TestMcpToolsetIdentityIsolation(AdkTurns):
    """A reused agent must only call MCP servers with the current turn's token."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_real_adk_toolset_is_replaced_on_the_next_turn(self, harness, agent):
        from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        with patch(f"{ADK_MODULE}.McpToolset", McpToolset):
            try:
                await self.run_turn(service, agent, "first")
                (first,) = [t for t in agent.tools if isinstance(t, McpToolset)]
                assert first.connection_params.headers["Authorization"] == "Bearer first"
                await self.run_turn(service, agent, "second")
                (second,) = [t for t in agent.tools if isinstance(t, McpToolset)]
                assert first is not second
                assert second.connection_params.headers["Authorization"] == "Bearer second"
                assert caller_tool in agent.tools
            finally:
                await service.cleanup()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_reused_agent_gets_current_identity_token(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()

        await self.run_turn(service, agent, "user-a-token")
        await self.run_turn(service, agent, "user-b-token")

        assert self.toolset_authorization(agent) == {adk_server_url("mail"): "Bearer user-b-token"}
        assert caller_tool in agent.tools

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_replaced_toolsets_are_closed_and_released(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        await self.run_turn(service, agent, "user-a-token")
        replaced = [tool for tool in agent.tools if isinstance(tool, FakeMcpToolset)]

        await self.run_turn(service, agent, "user-b-token")
        closing_tasks = getattr(importlib.import_module(ADK_MODULE), "_closing_tasks", set())
        await asyncio.wait_for(asyncio.gather(*closing_tasks), timeout=5)

        assert replaced and all(toolset.closed for toolset in replaced)
        current = [tool for tool in agent.tools if isinstance(tool, FakeMcpToolset)]
        assert service._connected_servers == current

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_cleanup_waits_for_replaced_toolsets_to_close(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        harness.close_delay = 0.05
        await self.run_turn(service, agent, "user-a-token")
        replaced = [tool for tool in agent.tools if isinstance(tool, FakeMcpToolset)]
        await self.run_turn(service, agent, "user-b-token")

        await service.cleanup()

        toolsets = replaced + [tool for tool in agent.tools if isinstance(tool, FakeMcpToolset)]
        assert replaced and all(toolset.closed for toolset in toolsets)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_toolsets_from_another_service_instance_are_replaced(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        await self.run_turn(McpToolRegistrationService(), agent, "user-a-token")
        await self.run_turn(McpToolRegistrationService(), agent, "user-b-token")

        assert self.toolset_authorization(agent) == {adk_server_url("mail"): "Bearer user-b-token"}

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_previous_toolsets_removed_when_token_exchange_fails(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        await self.run_turn(service, agent, "user-a-token")

        failing_auth = MagicMock()
        failing_auth.exchange_token = AsyncMock(side_effect=RuntimeError("exchange failed"))
        with pytest.raises(RuntimeError, match="exchange failed"):
            await self.run_turn(service, agent, None, auth=failing_auth)

        assert self.toolset_authorization(agent) == {}
        assert agent.tools == [caller_tool]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_previous_toolsets_removed_when_discovery_fails(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        await self.run_turn(service, agent, "user-a-token")

        harness.fail_discovery = True
        with pytest.raises(RuntimeError, match="discovery failed"):
            await self.run_turn(service, agent, "user-b-token")

        assert agent.tools == [caller_tool]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_previous_toolsets_removed_when_toolset_creation_fails(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        await self.run_turn(service, agent, "user-a-token")

        harness.fail_create = True
        await self.run_turn(service, agent, "user-b-token")

        assert self.toolset_authorization(agent) == {}
        assert agent.tools == [caller_tool]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_toolset_not_rediscovered_is_removed(self, harness, agent):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()

        harness.discovered = ["mail", "calendar"]
        await self.run_turn(service, agent, "user-a-token")
        harness.discovered = ["mail"]
        await self.run_turn(service, agent, "user-b-token")

        assert self.toolset_authorization(agent) == {adk_server_url("mail"): "Bearer user-b-token"}


def new_adk_agent():
    from google.adk.agents import Agent

    return Agent(name="test_agent", model="gemini-2.0-flash", tools=[caller_tool])


async def collect_garbage() -> None:
    """Collect garbage, then let the event loop close the toolsets of collected agents."""
    gc.collect()
    await asyncio.sleep(0)
    closing_tasks = set(importlib.import_module(ADK_MODULE)._closing_tasks)
    if closing_tasks:
        await asyncio.wait(closing_tasks, timeout=5)


class TestMcpToolsetsClosedWithTheirAgent(AdkTurns):
    """Without cleanup(), toolsets close once the agent they were added to is gone."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_toolsets_are_closed_when_their_agent_is_collected(self, harness):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        agent = new_adk_agent()
        await self.run_turn(service, agent, "user-a-token")
        (toolset,) = self.toolsets(agent)

        del agent
        await collect_garbage()

        assert toolset.closed
        assert service._connected_servers == []
        await service.cleanup()
        assert toolset.close_calls == 1

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_agents_sharing_a_service_keep_their_own_toolsets_open(self, harness):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        agent_a, agent_b = new_adk_agent(), new_adk_agent()
        await self.run_turn(service, agent_a, "user-a-token")
        await self.run_turn(service, agent_b, "user-b-token")
        (toolset_a,) = self.toolsets(agent_a)
        (toolset_b,) = self.toolsets(agent_b)

        del agent_a
        await collect_garbage()

        assert toolset_a.closed and not toolset_b.closed
        assert service._connected_servers == [toolset_b]
        assert self.toolset_authorization(agent_b) == {
            adk_server_url("mail"): "Bearer user-b-token"
        }

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_toolset_is_closed_on_its_loop_when_collected_in_another_thread(self, harness):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        service = McpToolRegistrationService()
        agent = new_adk_agent()
        await self.run_turn(service, agent, "user-a-token")
        (toolset,) = self.toolsets(agent)
        # A reference cycle, so only the cycle collector frees the agent, here in another thread.
        cycle: list[object] = [agent]
        cycle.append(cycle)
        del agent, cycle

        await asyncio.to_thread(gc.collect)
        await collect_garbage()

        assert toolset.closed
        assert toolset.closed_in_thread == threading.get_ident()

    @pytest.mark.unit
    def test_agent_collected_after_its_event_loop_closed_is_ignored(self, harness, monkeypatch):
        from microsoft_agents_a365.tooling.extensions.googleadk import McpToolRegistrationService

        unraisable: list[object] = []
        monkeypatch.setattr(sys, "unraisablehook", unraisable.append)
        agents = [new_adk_agent()]

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(
                self.run_turn(McpToolRegistrationService(), agents[0], "user-a-token")
            )
        finally:
            loop.close()
        agents.clear()
        gc.collect()

        assert unraisable == []

    @staticmethod
    def toolsets(agent) -> list[FakeMcpToolset]:
        return [tool for tool in agent.tools if isinstance(tool, FakeMcpToolset)]
