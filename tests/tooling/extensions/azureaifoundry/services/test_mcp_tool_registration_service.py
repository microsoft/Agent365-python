# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Exercise the actual Projects serializer, Azure pipeline and OpenAI response client offline."""

import gc
import json
import logging
import threading
from time import time
from types import FunctionType, ModuleType
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlsplit

import httpx2
import pytest
from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncProjectClient
from azure.ai.projects.models import AgentVersionDetails, FunctionTool, PromptAgentDefinition
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport
from azure.core.rest import HttpRequest, HttpResponse
from azure.identity import OnBehalfOfCredential
from azure.identity.aio import OnBehalfOfCredential as AsyncOBO
from microsoft_agents_a365.tooling.extensions.azureaifoundry import McpToolRegistrationService
from microsoft_agents_a365.tooling.models import MCPServerConfig
from openai.types.responses import Response

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

TENANT = "bad00000-0000-4000-8000-000000000001"
ENDPOINT = "https://sample.services.ai.azure.com/api/projects/sample"
AUDIENCE = "api://ea9ffc3e-8a23-4a7d-836d-234d7c7565c1"
TARGET = f"https://agent365.svc.cloud.microsoft/agents/tenants/{TENANT}/servers/mcp_MailTools"


def _assert_no_retained_token(service: McpToolRegistrationService, token: str) -> None:
    """Inspect state reachable from the service, not unrelated SDK or executor references."""
    pending: list[object] = [service]
    seen: set[int] = set()
    while pending:
        value = pending.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, str):
            assert token not in value, "Service retained a user token"
        elif isinstance(value, bytes):
            assert token.encode() not in value, "Service retained an encoded user token"
        elif isinstance(value, FunctionType):
            # A cached token provider can close over a credential; its globals aren't service state.
            pending.extend(value.__closure__ or ())
        elif not isinstance(value, (type, ModuleType, logging.Logger)):
            pending.extend(gc.get_referents(value))


class Wire:
    """Only intercept transport I/O; unknown requests cannot reach any real service."""

    def __init__(self, asynchronous: bool = False) -> None:
        self.asynchronous = asynchronous
        self.service = McpToolRegistrationService()
        self.thread = threading.get_ident()
        self.connection = {
            "id": "/projects/sample/connections/mail",
            "name": "mail",
            "type": "RemoteTool_Preview",
            "credentials": {"type": "UserEntraToken"},
            "metadata": {"audience": AUDIENCE},
            "target": TARGET,
        }
        self.server = MCPServerConfig(
            "mcp_MailTools", "mail", TARGET, {"Authorization": "Bearer forbidden-mcp-marker"}
        )
        self.definition = {
            "kind": "prompt",
            "model": "deployment",
            "tools": [
                {
                    "type": "mcp",
                    "server_label": "my_mail",
                    "server_url": TARGET,
                    "project_connection_id": self.connection["id"],
                    "allowed_tools": ["read_mail"],
                }
            ],
        }
        self.management: list[tuple[str, str, dict]] = []
        self.invocations: list[httpx2.Request] = []
        transport = Mock(spec=AsyncHttpTransport if asynchronous else HttpTransport)
        credential = Mock(spec=["get_token"])
        project_key = AccessToken("management-only", int(time()) + 3600)
        if asynchronous:
            transport.send = AsyncMock(side_effect=self.management_request)
            credential.get_token = AsyncMock(return_value=project_key)
            self.project = AsyncProjectClient(ENDPOINT, credential, transport=transport)
        else:
            transport.send.side_effect = self.management_request
            credential.get_token.return_value = project_key
            self.project = AIProjectClient(ENDPOINT, credential, transport=transport)
        # Also intercept failed/rejected paths: a regression must never make a live request.
        http = httpx2.AsyncClient if asynchronous else httpx2.Client
        self.project._get_openai_http_client = lambda _: http(
            transport=httpx2.MockTransport(self.responses_request)
        )

    def management_request(self, request: HttpRequest, **kwargs: object) -> HttpResponse:
        assert self.asynchronous == (threading.get_ident() == self.thread)
        path = urlsplit(request.url).path
        assert request.headers["Authorization"] == "Bearer management-only"
        body = json.loads(request.content) if request.content else {}
        self.management.append((request.method, path, body))
        if request.method == "GET" and path.endswith("/connections/mail"):
            result = self.connection
        else:
            if request.method == "POST" and path.endswith("/agents/my-agent/versions"):
                self.definition = body["definition"]
            else:
                assert request.method == "GET" and path.endswith("/agents/my-agent/versions/2")
            result = {"name": "my-agent", "version": "2", "definition": self.definition}
        response = Mock(spec=HttpResponse)
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response.content_type = "application/json"
        response.json.return_value = result
        response.text.return_value = json.dumps(result)
        return response

    def responses_request(self, request: httpx2.Request) -> httpx2.Response:
        assert self.asynchronous == (threading.get_ident() == self.thread)
        assert request.method == "POST" and request.url.path.endswith("/openai/v1/responses")
        self.invocations.append(request)
        return httpx2.Response(200, json={"id": "resp_1", "object": "response", "output": []})

    def user(self, marker: str) -> OnBehalfOfCredential | AsyncOBO:
        credential = Mock(spec=AsyncOBO if self.asynchronous else OnBehalfOfCredential)
        credential.get_token.return_value = AccessToken(marker, int(time()) + 3600)
        return credential

    async def invoke(self, user: OnBehalfOfCredential | AsyncOBO, **overrides) -> Response:
        return await self.service.create_response(
            self.project,
            agent_name="my-agent",
            agent_version="2",
            input=overrides.get("input", "hello"),
            conversation_id="conv_1",
            tenant_id=overrides.get("tenant_id", TENANT),
            connections={"mail": self.server},
            user_credential=user,
        )


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_provision_once_then_two_signed_in_turns(
    asynchronous: bool, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    wire = Wire(asynchronous)
    definition = PromptAgentDefinition(
        model="deployment",
        instructions="Use the available tools.",
        tools=[FunctionTool(name="lookup", parameters={"type": "object"})],
    )
    version = await wire.service.provision_agent(
        wire.project,
        agent_name="my-agent",
        definition=definition,
        tenant_id=TENANT,
        connections={"mail": wire.server},
    )
    assert isinstance(version, AgentVersionDetails) and version.version == "2"
    assert [t.type for t in definition.tools] == ["function"]
    assert wire.definition["tools"] == [
        definition.tools[0].as_dict(),
        {
            "type": "mcp",
            "server_label": "mcp_MailTools",
            "server_url": TARGET,
            "project_connection_id": "mail",
        },
    ]
    for token in ("signed-in-A", "signed-in-B"):
        user = wire.user(token)
        assert isinstance(await wire.invoke(user), Response)
        user.get_token.assert_called_once_with("https://ai.azure.com/.default", tenant_id=TENANT)
        request = wire.invocations[-1]
        assert request.headers["Authorization"] == f"Bearer {token}"
        assert json.loads(request.content) == {
            "input": "hello",
            "conversation": "conv_1",
            "agent_reference": {"type": "agent_reference", "name": "my-agent", "version": "2"},
        }
        _assert_no_retained_token(wire.service, token)
    assert [m for m, _, _ in wire.management].count("POST") == 1
    for marker_text in ("signed-in-A", "signed-in-B", "forbidden-mcp-marker"):
        assert marker_text not in str(wire.management) + repr(vars(wire.service)) + caplog.text
    assert all("forbidden-mcp-marker" not in str(r.headers) for r in wire.invocations)


async def test_already_provisioned_version_with_custom_label_and_connection_id():
    wire = Wire()
    assert (await wire.invoke(wire.user("signed-in"))).id == "resp_1"
    assert all(method == "GET" for method, _, _ in wire.management)
    assert wire.definition["tools"][0]["allowed_tools"] == ["read_mail"]


@pytest.mark.parametrize(
    "constraints",
    [
        {},
        {"dependentRequired": {"headers": ["format"]}},
        {"dependencies": {"headers": ["format"]}},
        {"dependencies": {"headers": {"required": ["format"]}}},
    ],
)
async def test_function_schema_names_and_nonsecret_defaults_survive_a_round_trip(
    constraints: dict[str, object],
) -> None:
    wire = Wire()
    schema = {
        "type": "object",
        "$defs": {"Credentials": {"type": "boolean", "default": False, "example": True}},
        "properties": {
            "headers": {"$ref": "#/$defs/Credentials"},
            "format": {"type": "string", "example": "summary"},
        },
        **constraints,
    }
    tool = FunctionTool(name="describe", parameters=schema, output_schema=schema, strict=False)
    await wire.service.provision_agent(
        wire.project,
        agent_name="my-agent",
        definition=PromptAgentDefinition(model="deployment", tools=[tool]),
        tenant_id=TENANT,
        connections={"mail": wire.server},
    )
    saved = wire.definition["tools"][0]
    assert saved["parameters"] == saved["output_schema"] == schema
    assert (await wire.invoke(wire.user("signed-in"))).id == "resp_1"


@pytest.mark.parametrize(
    "schema",
    [
        {"default": {"properties": {"access_token": "synthetic-only"}}},
        {"default": {"Authorization": "synthetic-only"}},
        {"example": {"aUtHoRiZaTiOn": "synthetic-only"}},
        {"examples": [{"headers": {"Authorization": "synthetic-only"}}]},
        {"$defs": {"access_token": {"type": "string", "default": "synthetic-only"}}},
        {"$defs": {"access_token": {"type": "string", "example": "synthetic-only"}}},
        {"$defs": {"Authorization": {"type": "string", "example": "synthetic-only"}}},
        {"dependentRequired": {"headers": ["undeclared-literal"]}},
        {"dependentRequired": {"headers": {"access_token": "synthetic-only"}}},
        {"dependencies": {"format": [{"access_token": "synthetic-only"}]}},
        {"dependencies": {"credentials": {"default": "synthetic-only"}}},
        {"default": {"dependentRequired": {"headers": ["synthetic-only"]}}},
        {
            "$defs": {
                "headers": {
                    "type": "object",
                    "properties": {
                        "Authorization": {"type": "string", "example": "synthetic-only"}
                    },
                }
            }
        },
    ],
)
async def test_function_schema_literals_cannot_contain_inline_auth(
    schema: dict[str, object],
) -> None:
    wire = Wire()
    tool = FunctionTool(name="describe", parameters=schema, strict=False)
    expected_error = "Inline credentials|credential-named schemas|dependency|dependentRequired"
    with pytest.raises(ValueError, match=expected_error):
        await wire.service.provision_agent(
            wire.project,
            agent_name="my-agent",
            definition=PromptAgentDefinition(model="deployment", tools=[tool]),
            tenant_id=TENANT,
            connections={"mail": wire.server},
        )
    wire.definition["tools"].append(tool.as_dict())
    user = wire.user("not-used")
    with pytest.raises(ValueError, match=expected_error):
        await wire.invoke(user)
    assert all(method == "GET" for method, _, _ in wire.management)
    assert not wire.invocations
    user.get_token.assert_not_called()


@pytest.mark.parametrize(
    "saved_target",
    [
        TARGET + "?redirect=1",
        TARGET.replace(TENANT, TENANT[:-1] + "2"),
        TARGET.replace("mcp_MailTools", "mcp_CalendarTools"),
        TARGET.replace("mcp_MailTools", "mcp_mailtools"),
        TARGET.replace("/servers/", "/Servers/"),
        TARGET.replace(".microsoft/", ".microsoft.invalid/"),
    ],
)
async def test_saved_target_mismatch_rejected_before_version_write_or_invocation(
    saved_target: str,
) -> None:
    wire = Wire()
    wire.connection["target"] = saved_target
    expected_error = "Saved connection target must match the selected production server/tenant"
    with pytest.raises(ValueError, match=expected_error):
        await wire.service.provision_agent(
            wire.project,
            agent_name="my-agent",
            definition=PromptAgentDefinition(model="deployment"),
            tenant_id=TENANT,
            connections={"mail": wire.server},
        )
    user = wire.user("not-used")
    with pytest.raises(ValueError, match=expected_error):
        await wire.invoke(user)
    assert all(method == "GET" for method, _, _ in wire.management)
    assert not wire.invocations
    user.get_token.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("type", "ApiKey"),
        ("name", "different"),
        ("credentials", {"type": "AAD"}),
        ("credentials", {"type": "AgentOnBehalfOfUser"}),
        ("credentials", {}),
        ("metadata", {}),
        ("metadata", {"audience": "different"}),
        ("scopes", [AUDIENCE + "/McpServers.Calendar.All"]),
    ],
)
async def test_invalid_saved_connection_rejected_before_invocation(field, value):
    wire = Wire()
    wire.connection[field] = value
    user = wire.user("not-used")
    with pytest.raises(ValueError):
        await wire.invoke(user)
    user.get_token.assert_not_called()
    assert all(method == "GET" for method, _, _ in wire.management)


@pytest.mark.parametrize("configured_tenant", [TENANT.upper(), TENANT])
async def test_only_tenant_guid_case_is_ignored_in_scoped_target(configured_tenant: str) -> None:
    wire = Wire()
    wire.server.url = TARGET.replace(TENANT, configured_tenant)
    saved_target = TARGET.replace(TENANT, TENANT.upper())
    wire.connection["target"] = saved_target
    await wire.service.provision_agent(
        wire.project,
        agent_name="my-agent",
        definition=PromptAgentDefinition(model="deployment"),
        tenant_id=configured_tenant,
        connections={"mail": wire.server},
    )
    (tool,) = wire.definition["tools"]
    assert tool["server_url"] == saved_target

    # The saved connection may report the same GUID in lowercase on a later read.
    wire.connection["target"] = TARGET
    user = wire.user("signed-in")
    assert (await wire.invoke(user, tenant_id=configured_tenant)).id == "resp_1"
    user.get_token.assert_called_once_with("https://ai.azure.com/.default", tenant_id=TENANT)


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    ("audience", "scope"),
    [
        ("default", None),
        (" Default ", "McpServers.Mail.All"),
        (AUDIENCE.removeprefix("api://"), f"{AUDIENCE}/McpServers.Mail.All"),
        (AUDIENCE, None),
    ],
)
async def test_provision_and_invoke_shared_v1_server(
    asynchronous: bool, audience: str, scope: str | None
) -> None:
    wire = Wire(asynchronous)
    target = "https://agent365.svc.cloud.microsoft/agents/servers/mcp_MailTools"
    wire.server.audience = audience
    wire.server.scope = scope
    wire.server.url = target
    wire.connection["target"] = target
    wire.connection["metadata"] = {"audience": AUDIENCE.removeprefix("api://")}
    await wire.service.provision_agent(
        wire.project,
        agent_name="my-agent",
        definition=PromptAgentDefinition(model="deployment"),
        tenant_id=TENANT,
        connections={"mail": wire.server},
    )
    (tool,) = wire.definition["tools"]
    assert (tool["server_url"], tool["project_connection_id"]) == (target, "mail")
    assert (await wire.invoke(wire.user("signed-in"))).id == "resp_1"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("url", TARGET.replace(TENANT, "another-tenant")),
        ("url", "http://localhost/mcp"),
        ("url", TARGET + "/../other"),
        ("mcp_server_name", "mcp_Unknown"),
        ("audience", "per-server-app-id"),
        ("scope", "McpServers.Word.All"),
    ],
)
async def test_unverified_selection_rejected_even_if_saved_target_matches(field, value):
    wire = Wire()
    setattr(wire.server, field, value)
    wire.connection["target"] = wire.server.url
    with pytest.raises(ValueError):
        await wire.invoke(wire.user("not-used"))


@pytest.mark.parametrize(
    "change",
    [
        {"headers": {"Authorization": "Bearer stale"}},
        {"authorization": "stale"},
        {"server_url": TARGET.replace(TENANT, "other")},
        {"project_connection_id": "other"},
        {"connector_id": "connector_gmail"},
        {"tunnel_id": "unexpected"},
    ],
)
async def test_unverified_version_route_rejected(change):
    wire = Wire()
    wire.definition["tools"][0].update(change)
    with pytest.raises(ValueError, match="verified saved connection|Inline credentials"):
        await wire.invoke(wire.user("not-used"))


async def test_no_fallback_to_app_only_or_unconfigured_version():
    wire = Wire()
    with pytest.raises(TypeError, match="OnBehalfOfCredential"):
        await wire.invoke(object())
    assert not wire.management
    wire.definition["tools"] = []
    with pytest.raises(ValueError, match="missing"):
        await wire.invoke(wire.user("not-used"))
    assert not wire.invocations


async def test_classic_registration_cannot_be_ignored():
    with pytest.raises(NotImplementedError, match="provision_agent"):
        await McpToolRegistrationService().add_tool_servers_to_agent(Mock(), Mock(), "auth", Mock())


async def test_custom_project_fails_before_network_or_credential_acquisition():
    wire = Wire()
    wire.project._config.endpoint = "https://localhost/api/projects/sample"
    user = wire.user("not-used")
    with pytest.raises(ValueError, match="public Azure Foundry"):
        await wire.invoke(user)
    with pytest.raises(ValueError, match="public Azure Foundry"):
        await McpToolRegistrationService().provision_agent(
            wire.project,
            tenant_id=TENANT,
            connections={"mail": wire.server},
            agent_name="sample",
            definition=PromptAgentDefinition(model="deployment"),
        )
    assert not wire.management
    user.get_token.assert_not_called()


async def test_structured_inputs_and_unverified_existing_mcp_not_written():
    wire = Wire()
    for fields in [
        {"structured_inputs": {"access": {"default_value": "secret-marker"}}},
        {"tool_resources": {"mcp": [{"headers": {"Authorization": "Bearer stale"}}]}},
        {
            "tools": [
                {
                    "type": "shell",
                    "environment": {
                        "type": "container_auto",
                        "network_policy": {
                            "type": "allowlist",
                            "domain_secrets": [
                                {
                                    "domain": "example.invalid",
                                    "name": "key",
                                    "value": "inline-secret",
                                }
                            ],
                        },
                    },
                }
            ]
        },
        {"tools": [{"type": "mcp", "server_label": "unverified", "server_url": TARGET}]},
    ]:
        definition = PromptAgentDefinition({"kind": "prompt", "model": "deployment", **fields})
        with pytest.raises(ValueError):
            await McpToolRegistrationService().provision_agent(
                wire.project,
                tenant_id=TENANT,
                connections={"mail": wire.server},
                agent_name="sample",
                definition=definition,
            )
    assert all(method == "GET" for method, _, _ in wire.management)


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_user_token_exchange_error_never_falls_back(asynchronous):
    wire = Wire(asynchronous)
    user = wire.user("unused")
    user.get_token.side_effect = ValueError("user consent missing")
    with pytest.raises(ValueError, match="user consent missing"):
        await wire.invoke(user)
    assert not wire.invocations


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_ambient_auth_overrides_rejected(asynchronous, monkeypatch):
    wire = Wire(asynchronous)
    user = wire.user("correct-user")
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", "Authorization: Bearer wrong-user")
    with pytest.raises(ValueError, match="identity headers"):
        await wire.invoke(user)
    assert not wire.invocations
    user.get_token.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        [{"type": "additional_tools", "role": "developer", "tools": [{"type": "mcp"}]}],
        [{"type": "tool_search_output", "tools": [{"type": "mcp"}]}],
        [{"type": "item_reference", "id": "unverified-item"}],
        [
            {
                "type": "mcp_approval_response",
                "approve": True,
                "approval_request_id": "ar1",
                "headers": {"Authorization": "Bearer unwanted"},
            }
        ],
    ],
)
async def test_turn_input_cannot_replace_the_verified_toolset(payload):
    wire = Wire()
    with pytest.raises(ValueError, match="approval responses"):
        await wire.invoke(wire.user("unused"), input=payload)
    assert not wire.management and not wire.invocations


async def test_user_approval_and_function_result_are_sent_verbatim():
    wire = Wire()
    payload = [
        {"type": "mcp_approval_response", "approval_request_id": "ar1", "approve": False},
        {"type": "function_call_output", "call_id": "call_1", "output": "result"},
    ]
    await wire.invoke(wire.user("signed-in"), input=payload)
    assert json.loads(wire.invocations[0].content)["input"] == payload
