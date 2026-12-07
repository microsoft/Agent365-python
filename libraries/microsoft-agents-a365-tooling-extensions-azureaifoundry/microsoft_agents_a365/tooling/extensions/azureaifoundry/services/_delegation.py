# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""Validate the intersection of Foundry UserEntraToken and Agent 365 workload endpoints."""

import asyncio
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncProjectClient
from azure.ai.projects.models import AgentDefinition, Connection, MCPTool, PromptAgentDefinition
from microsoft_agents_a365.tooling.models import MCPServerConfig
from microsoft_agents_a365.tooling.utils.utility import ATG_APP_ID, ATG_APP_ID_URI

Project = AIProjectClient | AsyncProjectClient
Bindings = Mapping[str, MCPServerConfig]


@dataclass(frozen=True)
class _Binding:
    name: str
    resource_id: str
    target: str
    server: str


# Published workload IDs and delegated scopes (see the package README). Not a prefix allowlist:
# a V2/custom audience or a newly discovered server needs its own verified delegation contract.
_WORKLOADS = {
    "mcp_MailTools": "Mail",
    "mcp_CalendarTools": "Calendar",
    "mcp_TeamsServer": "Teams",
    "mcp_MeServer": "Me",
    "mcp_M365Copilot": "CopilotMCP",
    "mcp_WordServer": "Word",
    "mcp_OneDriveRemoteServer": "OneDrive",
    "mcp_SharePointRemoteServer": "SharePoint",
}


def tenant_guid(tenant_id: str) -> str:
    """Require a specific directory, never 'common' or a wildcard."""
    if not isinstance(tenant_id, str) or str(UUID(tenant_id)) != tenant_id.lower():
        raise ValueError("tenant_id must be a canonical tenant GUID")
    return tenant_id.lower()


def identifier(value: str, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", value):
        raise ValueError(f"{field} must be a nonempty resource name, not a path")
    return value


def validate_project(project: Project) -> None:
    if not isinstance(project, (AIProjectClient, AsyncProjectClient)):
        raise TypeError("Expected a Projects 2.x AIProjectClient")
    # 2.11 exposes no public endpoint accessor. Fail closed if its configuration changes.
    # Check before any management-plane reads/writes, not just before sending the user token.
    endpoint = getattr(getattr(project, "_config", None), "endpoint", "")
    if not re.fullmatch(
        r"https://[a-z0-9-]+\.services\.ai\.azure\.com/api/projects/[A-Za-z0-9_-]+/?", endpoint
    ):
        raise ValueError("A public Azure Foundry project endpoint is required")


_TARGET_ROOT = "https://agent365.svc.cloud.microsoft/agents"


def _target_key(url: str) -> str:
    """Compare tenant GUID casing without rewriting the URL sent to Foundry."""
    target = url.removesuffix("/")
    prefix = f"{_TARGET_ROOT}/tenants/"
    if target.startswith(prefix):
        guid, separator, route = target[len(prefix) :].partition("/")
        if separator and guid.isascii():
            return f"{prefix}{guid.lower()}/{route}"
    return target


def _validate_connection(
    name: str, server: MCPServerConfig, saved: Connection, tenant: str
) -> _Binding:
    label = server.mcp_server_name
    if label not in _WORKLOADS:
        raise ValueError("MCP server has no verified UserEntraToken contract")
    scope = f"McpServers.{_WORKLOADS[label]}.All"
    audience = server.audience.strip().lower() if server.audience is not None else None
    if audience not in (None, "default", ATG_APP_ID, ATG_APP_ID_URI) or server.scope not in (
        None,
        scope,
        f"{ATG_APP_ID_URI}/{scope}",
    ):
        raise ValueError("Unsupported MCP audience or delegated scope")

    targets = {
        f"{_TARGET_ROOT}/servers/{label}",
        f"{_TARGET_ROOT}/tenants/{tenant}/servers/{label}",
    }
    selected = _target_key(server.url) if isinstance(server.url, str) else None
    if (
        selected not in targets
        or not isinstance(saved.target, str)
        or _target_key(saved.target) != selected
    ):
        raise ValueError("Saved connection target must match the selected production server/tenant")
    if (
        saved.name != name
        or saved.type not in ("RemoteTool", "RemoteTool_Preview")
        or saved.credentials is None
        or saved.credentials.type != "UserEntraToken"
    ):
        raise ValueError("Expected a saved RemoteTool connection with UserEntraToken credentials")

    # The documented connection carries audience in metadata; reject conflicting values if
    # returned by a newer service, and reject scope overrides for any other workload.
    metadata = saved.metadata or {}
    if metadata.get("audience") not in (ATG_APP_ID, ATG_APP_ID_URI):
        raise ValueError("Connection must expose the expected Agent 365 audience")
    for fields in (saved, saved.credentials, metadata):
        if fields.get("audience", ATG_APP_ID_URI) not in (ATG_APP_ID, ATG_APP_ID_URI):
            raise ValueError("Connection has a conflicting audience")
        if "scopes" in fields and fields["scopes"] != [f"{ATG_APP_ID_URI}/{scope}"]:
            raise ValueError("Connection scope override does not match the selected server")

    # Never copy headers or tokens from the selected server. Use the saved connection name
    # resolved in this project, not a connection ID/URL supplied by an incoming activity.
    if not saved.id:
        raise ValueError("Missing saved connection ID")
    return _Binding(name, saved.id, saved.target, label)


async def verified_tools(project: Project, connections: Bindings, tenant: str) -> list[_Binding]:
    if not connections:
        raise ValueError("At least one delegated connection is required")
    result: list[_Binding] = []
    for name, server in tuple(connections.items()):
        identifier(name, "connection name")
        if isinstance(project, AsyncProjectClient):
            saved = await project.connections.get(name, include_credentials=False)
        elif isinstance(project, AIProjectClient):
            saved = await asyncio.to_thread(
                project.connections.get, name, include_credentials=False
            )
        else:
            raise TypeError("Expected a Projects 2.x AIProjectClient")
        binding = _validate_connection(name, server, saved, tenant)
        if any(
            other.server == binding.server or other.resource_id == binding.resource_id
            for other in result
        ):
            raise ValueError("Duplicate selected MCP server")
        result.append(binding)
    return result


_INLINE_AUTH_KEYS = {
    "tool_resources",
    "authorization",
    "headers",
    "domain_secrets",
    "api_key",
    "access_token",
    "credentials",
}
_DEPENDENCY_MAPS = {"dependentRequired", "dependencies"}
_SCHEMA_NAME_MAPS = {
    "properties",
    "$defs",
    "definitions",
    "patternProperties",
    "dependentSchemas",
} | _DEPENDENCY_MAPS
_SUBSCHEMAS = {
    "items",
    "prefixItems",
    "contains",
    "additionalProperties",
    "additionalItems",
    "unevaluatedProperties",
    "unevaluatedItems",
    "propertyNames",
    "contentSchema",
    "allOf",
    "anyOf",
    "oneOf",
    "not",
    "if",
    "then",
    "else",
}
_AuthContext = Literal["model", "schema", "auth_schema", "data"]


def _is_inline_auth_key(name: object) -> bool:
    return isinstance(name, str) and name.lower() in _INLINE_AUTH_KEYS


def _reject_inline_auth(value: object, context: _AuthContext = "model") -> None:
    """Projects models preserve unknown wire fields, including classic tool_resources."""
    if isinstance(value, list):
        for element in value:
            _reject_inline_auth(element, context)
    if not isinstance(value, Mapping):
        return
    in_schema = context in ("schema", "auth_schema")
    for key, child in value.items():
        if _is_inline_auth_key(key):
            raise ValueError("Inline credentials and classic tool resources are not supported")
        if context == "auth_schema" and key in {"default", "const", "enum", "example", "examples"}:
            if child is not None and not isinstance(child, bool):
                raise ValueError("Do not embed literal values in credential-named schemas")
        if isinstance(child, Mapping) and (
            (context == "model" and key == "properties") or (in_schema and key in _SCHEMA_NAME_MAPS)
        ):
            for name, declaration in child.items():
                # Previously only property names were exempt. Don't let newly accepted
                # definition names become storage for literal tokens.
                guarded = in_schema and key != "properties" and _is_inline_auth_key(name)
                if key in _DEPENDENCY_MAPS and isinstance(declaration, list):
                    if not all(isinstance(ref, str) for ref in declaration):
                        raise ValueError("Expected property names in a schema dependency")
                    # A string under a credential-like name must be a verifiable reference,
                    # not a literal value disguised as dependency metadata.
                    properties = value.get("properties", {})
                    if guarded and not (
                        isinstance(properties, Mapping)
                        and all(ref in properties for ref in declaration)
                    ):
                        raise ValueError(
                            "Credential-named dependency must reference declared properties"
                        )
                    continue
                if key == "dependentRequired":
                    raise ValueError("Expected a property-name list for dependentRequired")
                if in_schema and not isinstance(declaration, (Mapping, bool)):
                    raise ValueError("Expected a JSON Schema declaration")
                _reject_inline_auth(declaration, "auth_schema" if guarded else context)
        elif in_schema and key not in _SUBSCHEMAS:
            # Defaults, examples and other annotations are literal data, not more declarations.
            _reject_inline_auth(child, "data")
        else:
            _reject_inline_auth(child, context)


def missing_tools(definition: AgentDefinition, verified: list[_Binding]) -> list[MCPTool]:
    """Preserve caller tool settings; never augment an unverified MCP route or send two labels."""
    if not isinstance(definition, PromptAgentDefinition) or not (definition.model or "").strip():
        raise ValueError("A prompt agent definition with an explicit model deployment is required")
    if definition.structured_inputs:
        raise ValueError("Structured inputs are not supported for delegated prompt agents")
    fields = definition.as_dict()
    for tool in fields.get("tools") or ():
        if tool.get("type") == "function":
            # Only these Projects function-tool fields are JSON Schema documents.
            for key in ("parameters", "output_schema"):
                _reject_inline_auth(tool.pop(key, None), "schema")
    _reject_inline_auth(fields)
    missing = verified.copy()
    labels: set[str] = set()
    for tool in definition.tools or ():
        if tool.type != "mcp":
            continue
        if not isinstance(tool, MCPTool):
            raise ValueError("Unrecognized MCP tool")
        expected = next(
            (b for b in missing if tool.project_connection_id in (b.name, b.resource_id)), None
        )
        if (
            expected is None
            or not tool.server_label
            or tool.server_label in labels
            or _target_key(tool.server_url or "") != _target_key(expected.target)
            or any(key in tool for key in ("authorization", "headers", "connector_id", "tunnel_id"))
        ):
            raise ValueError("Every MCP tool must use only its verified saved connection")
        labels.add(tool.server_label)
        missing.remove(expected)
    if any(b.server in labels for b in missing):
        raise ValueError("Duplicate MCP server label")
    return [
        MCPTool(server_label=b.server, server_url=b.target, project_connection_id=b.name)
        for b in missing
    ]
