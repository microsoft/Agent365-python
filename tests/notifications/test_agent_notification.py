# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Unit tests for AgentNotification lifecycle handler registration and routing."""

from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, Mock

import pytest
from microsoft_agents.activity import Activity, ChannelId
from microsoft_agents.hosting.core import TurnContext
from microsoft_agents_a365.notifications import (
    AgentLifecycleEvent,
    AgentNotification,
    AgentNotificationActivity,
)

Selector = Callable[[TurnContext], bool]
RouteHandler = Callable[[TurnContext, object], Awaitable[None]]

LIFECYCLE_DECORATORS = {
    "on_user_created": AgentLifecycleEvent.USERCREATED,
    "on_user_workload_onboarding": AgentLifecycleEvent.USERWORKLOADONBOARDINGUPDATED,
    "on_user_deleted": AgentLifecycleEvent.USERDELETED,
    "on_user_undeleted": AgentLifecycleEvent.USERUNDELETED,
    "on_user_updated": AgentLifecycleEvent.USERUPDATED,
    "on_user_manager_updated": AgentLifecycleEvent.USERMANAGERUPDATED,
    "on_user_enabled": AgentLifecycleEvent.USERENABLED,
    "on_user_disabled": AgentLifecycleEvent.USERDISABLED,
}


def _lifecycle_context(value_type: str | None, channel: str = "agents") -> TurnContext:
    context = Mock(spec=TurnContext)
    fields: dict[str, object] = {"value_type": value_type} if value_type is not None else {}
    context.activity = Activity(
        type="event",
        name="agentLifecycle",
        channel_id=ChannelId(channel=channel),
        **fields,
    )
    return context


def _register(decorator_name: str, **kwargs: object) -> tuple[Selector, RouteHandler, Mock]:
    app = Mock()
    notifications = AgentNotification(app)
    getattr(notifications, decorator_name)(**kwargs)(AsyncMock())
    app.add_route.assert_called_once()
    selector, route_handler = app.add_route.call_args.args
    return selector, route_handler, app


@pytest.mark.unit
@pytest.mark.parametrize("decorator_name", ["on_lifecycle", *LIFECYCLE_DECORATORS])
def test_lifecycle_decorator_registers_route(decorator_name: str) -> None:
    """Each lifecycle decorator registers a route and forwards add_route kwargs."""
    _, _, app = _register(decorator_name, rank=5)

    assert app.add_route.call_args.kwargs == {"rank": 5}


@pytest.mark.unit
@pytest.mark.parametrize(("decorator_name", "event"), LIFECYCLE_DECORATORS.items())
def test_lifecycle_decorator_matches_only_its_event(
    decorator_name: str, event: AgentLifecycleEvent
) -> None:
    """A specific lifecycle decorator matches its own event and no other."""
    selector, _, _ = _register(decorator_name)

    for other in AgentLifecycleEvent:
        assert selector(_lifecycle_context(other.value)) is (other is event)


@pytest.mark.unit
def test_lifecycle_event_match_is_case_insensitive() -> None:
    """The received value_type is compared case-insensitively."""
    selector, _, _ = _register("on_user_created")

    assert selector(_lifecycle_context("AgenticUserIdentityCreated")) is True


@pytest.mark.unit
@pytest.mark.parametrize(
    ("value_type", "channel"),
    [(None, "agents"), (AgentLifecycleEvent.USERCREATED.value, "msteams")],
)
def test_lifecycle_decorator_rejects_non_matching_activity(
    value_type: str | None, channel: str
) -> None:
    """Missing value_type or a non-agents channel does not match."""
    selector, _, _ = _register("on_user_created")

    assert selector(_lifecycle_context(value_type, channel=channel)) is False


@pytest.mark.unit
def test_on_lifecycle_matches_every_lifecycle_event() -> None:
    """on_lifecycle uses the wildcard and matches every lifecycle event."""
    selector, _, _ = _register("on_lifecycle")

    for event in AgentLifecycleEvent:
        assert selector(_lifecycle_context(event.value)) is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_lifecycle_route_handler_wraps_activity() -> None:
    """The registered route passes an AgentNotificationActivity to the user's handler."""
    app = Mock()
    handler = AsyncMock()
    AgentNotification(app).on_user_created()(handler)
    _, route_handler = app.add_route.call_args.args
    context = _lifecycle_context(AgentLifecycleEvent.USERCREATED.value)
    state = Mock()

    await route_handler(context, state)

    handler.assert_awaited_once()
    called_context, called_state, notification = handler.await_args.args
    assert called_context is context
    assert called_state is state
    assert isinstance(notification, AgentNotificationActivity)
    assert notification.activity is context.activity
