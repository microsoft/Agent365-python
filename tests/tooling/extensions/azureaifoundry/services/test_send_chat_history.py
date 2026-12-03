# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Conversation-item conversion, core delivery and real sync/async cursor pagination."""

import asyncio
import threading
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
from microsoft_agents.hosting.core import TurnContext
from microsoft_agents_a365.runtime import OperationError, OperationResult
from microsoft_agents_a365.tooling.extensions.azureaifoundry import McpToolRegistrationService
from microsoft_agents_a365.tooling.models import ToolOptions
from openai import AsyncOpenAI, OpenAI
from openai.types.conversations import Message

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


@pytest.fixture
def service() -> McpToolRegistrationService:
    service = McpToolRegistrationService()
    service._mcp_server_configuration_service = Mock()
    service._mcp_server_configuration_service.send_chat_history = AsyncMock(
        return_value=OperationResult.success()
    )
    return service


def _msg(message_id="msg_A", role="user", **extra):
    return {
        "id": message_id,
        "type": "message",
        "role": role,
        "status": "completed",
        "content": [{"type": "input_text", "text": "first"}],
        **extra,
    }


@pytest.mark.parametrize("asynchronous", [True, False])
async def test_real_paginated_history_oldest_first(service, asynchronous):
    loop_thread = threading.get_ident()
    cursors = []

    def page(request: httpx2.Request) -> httpx2.Response:
        assert (threading.get_ident() == loop_thread) == asynchronous
        assert request.url.path.endswith("/conversations/conv_1/items")
        assert request.url.params["order"] == "asc"
        after = request.url.params.get("after")
        cursors.append(after)
        if after is None:
            data = [
                _msg(created_at=1700000000),
                {
                    "type": "function_call",
                    "id": "fc_1",
                    "call_id": "call_1",
                    "name": "lookup",
                    "arguments": '{"not":"chat"}',
                    "status": "completed",
                },
            ]
        else:
            assert after == "fc_1"
            data = [
                _msg(
                    "msg_B",
                    "assistant",
                    content=[
                        {"type": "output_text", "text": "my", "annotations": []},
                        {"type": "output_text", "text": "answer", "annotations": []},
                    ],
                ),
                _msg("msg_C", "system", content=[{"type": "text", "text": "system text"}]),
            ]
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": data,
                "first_id": data[0]["id"],
                "last_id": data[-1]["id"],
                "has_more": after is None,
            },
        )

    args = {"base_url": "https://offline.invalid/openai/v1", "api_key": "offline", "max_retries": 0}
    transport = httpx2.MockTransport(page)
    options = ToolOptions(orchestrator_name="my-orchestrator")
    context = Mock(spec=TurnContext)
    if asynchronous:
        async with AsyncOpenAI(
            **args, http_client=httpx2.AsyncClient(transport=transport)
        ) as client:
            result = await service.send_chat_history(client, "conv_1", context, options)
    else:
        with OpenAI(**args, http_client=httpx2.Client(transport=transport)) as client:
            result = await service.send_chat_history(client, "conv_1", context, options)
    assert result.succeeded and cursors == [None, "fc_1"]
    send = service._mcp_server_configuration_service.send_chat_history
    send.assert_awaited_once()
    kwargs = send.await_args.kwargs
    assert kwargs["turn_context"] is context and kwargs["options"] is options
    history = kwargs["chat_history_messages"]
    assert [(m.id, m.role, m.content) for m in history] == [
        ("msg_A", "user", "first"),
        ("msg_B", "assistant", "my answer"),
        ("msg_C", "system", "system text"),
    ]
    assert history[0].timestamp == datetime.fromtimestamp(1700000000, tz=UTC)
    assert history[1].timestamp is None


@pytest.mark.parametrize(
    "items",
    [
        [],
        [None],
        [Message.model_construct(**_msg(message_id=None))],
        [Message.model_construct(**_msg(role=None))],
        [Message.model_construct(**_msg(content=None))],
        [Message.model_validate(_msg(content=[]))],
        [Message.model_validate(_msg(content=[{"type": "input_text", "text": "  "}]))],
        [Message.model_validate(_msg(content=[{"type": "input_image", "detail": "auto"}]))],
    ],
)
async def test_empty_or_filtered_history_still_sends_current_turn(service, items):
    original = ToolOptions(orchestrator_name=None)
    result = await service.send_chat_history_messages(Mock(), items, original)
    args = service._mcp_server_configuration_service.send_chat_history.await_args.kwargs
    assert result.succeeded and args["chat_history_messages"] == []
    assert args["options"].orchestrator_name == "AzureAIFoundry"
    assert original.orchestrator_name is None


async def test_concurrent_calls_preserve_context_refusals_and_default_options(service):
    contexts = [Mock(spec=TurnContext), Mock(spec=TurnContext)]
    messages = [
        Message.model_validate(
            _msg(str(i), "assistant", content=[{"type": "refusal", "refusal": f"declined {i}"}])
        )
        for i in range(2)
    ]
    results = await asyncio.gather(*[
        service.send_chat_history_messages(c, [m]) for c, m in zip(contexts, messages, strict=True)
    ])
    assert all(result.succeeded for result in results)
    calls = service._mcp_server_configuration_service.send_chat_history.await_args_list
    for i, call in enumerate(calls):
        assert call.kwargs["turn_context"] is contexts[i]
        assert call.kwargs["options"].orchestrator_name == "AzureAIFoundry"
        assert call.kwargs["chat_history_messages"][0].content == f"declined {i}"


@pytest.mark.parametrize("role", ["developer", "tool", "unknown"])
async def test_unsupported_text_roles_are_not_relabeled(service, role):
    with pytest.raises(ValueError):
        await service.send_chat_history_messages(Mock(), [Message.model_validate(_msg(role=role))])
    service._mcp_server_configuration_service.send_chat_history.assert_not_awaited()


async def test_validation_and_removed_classic_boundaries(service):
    with pytest.raises(ValueError, match="turn_context"):
        await service.send_chat_history_messages(None, [])
    with pytest.raises(ValueError, match="messages"):
        await service.send_chat_history_messages(Mock(), None)
    with pytest.raises(ValueError, match="client"):
        await service.send_chat_history(None, "conv_1", Mock())
    with pytest.raises(ValueError, match="turn_context"):
        await service.send_chat_history(Mock(), "conv_1", None)
    for blank in (None, "", "  "):
        with pytest.raises(ValueError, match="conversation_id"):
            await service.send_chat_history(Mock(), blank, Mock())
    with pytest.raises(TypeError, match="not a classic thread"):
        await service.send_chat_history(object(), "thread_1", Mock())
    with pytest.raises(TypeError, match="classic thread"):
        await service.send_chat_history_messages(Mock(), [object()])


async def test_core_result_and_error_contract(service):
    send = service._mcp_server_configuration_service.send_chat_history
    failure = OperationResult.failed(OperationError(RuntimeError("core failure")))
    send.return_value = failure
    assert await service.send_chat_history_messages(Mock(), []) is failure
    send.side_effect = RuntimeError("unavailable")
    assert not (await service.send_chat_history_messages(Mock(), [])).succeeded
    send.side_effect = ValueError("invalid turn context")
    with pytest.raises(ValueError, match="invalid turn context"):
        await service.send_chat_history_messages(Mock(), [])


@pytest.mark.parametrize("error", ["empty", "second-page-403", "timeout", "connection"])
async def test_history_fetch_errors_never_deliver_partial_history(service, error):
    def handle(request):
        if error == "timeout":
            raise httpx2.ReadTimeout("timeout")
        if error == "connection":
            raise httpx2.ConnectError("unavailable")
        if request.url.params.get("after"):
            return httpx2.Response(403, json={"error": {"message": "forbidden"}})
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": [] if error == "empty" else [_msg()],
                "has_more": error != "empty",
                "last_id": "msg_A",
            },
        )

    async with AsyncOpenAI(
        api_key="offline",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle)),
    ) as client:
        result = await service.send_chat_history(client, "conv_1", Mock())
    send = service._mcp_server_configuration_service.send_chat_history
    if error == "empty":
        assert result.succeeded and send.await_args.kwargs["chat_history_messages"] == []
    else:
        assert not result.succeeded
        send.assert_not_awaited()
