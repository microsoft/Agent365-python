# microsoft-agents-a365-tooling-extensions-azureaifoundry

[![PyPI](https://img.shields.io/pypi/v/microsoft-agents-a365-tooling-extensions-azureaifoundry?label=PyPI&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-azureaifoundry)
[![PyPI Downloads](https://img.shields.io/pypi/dm/microsoft-agents-a365-tooling-extensions-azureaifoundry?label=Downloads&logo=pypi)](https://pypi.org/project/microsoft-agents-a365-tooling-extensions-azureaifoundry)

Use Microsoft Foundry **Projects 2.11 or later in the 2.x series** to provision a named prompt
agent with Agent 365 MCP tools and invoke a pinned version for a signed-in user. Foundry, not
this adapter, acquires the downstream MCP credentials.

## Installation

```bash
pip install microsoft-agents-a365-tooling-extensions-azureaifoundry
```

## Configure a delegated connection

1. Select the server from the [Agent 365 registry for your tenant](https://learn.microsoft.com/microsoft-agent-365/tooling-servers-overview).
   Supply that specific `MCPServerConfig` and the **trusted** saved connection name from your
   deployment configuration, not from chat input. The adapter does not discover servers or
   request an Agent 365 discovery token during a turn.
2. In your Foundry project, create a remote-tool connection using
   [Microsoft Entra client user delegation](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-user-delegation#configure-userentratoken).
   For example, the `properties` of a Mail connection named `delegated-mail` are:

   ```json
   {
     "category": "RemoteTool",
     "target": "https://agent365.svc.cloud.microsoft/agents/tenants/<tenant-guid>/servers/mcp_MailTools",
     "authType": "UserEntraToken",
     "audience": "api://ea9ffc3e-8a23-4a7d-836d-234d7c7565c1",
     "scopes": ["api://ea9ffc3e-8a23-4a7d-836d-234d7c7565c1/McpServers.Mail.All"],
     "metadata": {"type": "generic_mcp", "audience": "api://ea9ffc3e-8a23-4a7d-836d-234d7c7565c1"}
   }
   ```

3. Use a public Azure project endpoint and Foundry-audience (`AzureRbac`/`Entra`) access.
   Grant the deployment principal access to create versions; the runtime configuration reader
   needs only version and connection reads. Grant the signed-in user access to invoke the agent.
   Configure the middle-tier Entra app for [on-behalf-of authentication](https://learn.microsoft.com/entra/identity-platform/v2-oauth2-on-behalf-of-flow)
   and obtain the required delegated consent. Never use an Agent 365 downstream token as the
   assertion for this app. Restrict who can change the project connections and agent versions.

The adapter checks the saved connection (without reading secrets) before provisioning **and**
before invoking. Its target must match the selected production URL, server ID and, for
`/agents/tenants/{tenant}/servers/...`, the configured tenant. Only the tenant GUID is
compared case-insensitively; the host and server path must keep their exact spelling. The shared
`/agents/servers/{server}` form is also accepted; the OBO exchange still targets the specific
tenant. Known [workload/scope pairs](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-user-delegation#use-supported-scopes)
are Mail, Calendar, Teams, User, Copilot, Word, OneDrive and SharePoint. These workload-specific
servers are for existing integrations, not a substitute for the new Work IQ MCP server.
Custom/dev endpoints, unrecognized workloads, V2 per-server audiences, agent-blueprint-only
or app-only authentication, and structured input overrides are not supported. There is no
fallback. If the project cannot report the delegated credential type, target and audience,
the adapter fails rather than trusting a connection name or an operator-supplied auth label.

## Provision once, invoke each turn

The example uses async clients. Sync `AIProjectClient` and `OnBehalfOfCredential` are also
supported; the adapter methods remain awaitable and run blocking SDK operations off-loop.

```python
import os

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition
from azure.identity.aio import DefaultAzureCredential, OnBehalfOfCredential
from microsoft_agents_a365.tooling.extensions.azureaifoundry import McpToolRegistrationService
from microsoft_agents_a365.tooling.models import MCPServerConfig

tenant = os.environ["AZURE_TENANT_ID"].lower()  # trusted tenant GUID
endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
mail_url = f"https://agent365.svc.cloud.microsoft/agents/tenants/{tenant}/servers/mcp_MailTools"
bindings = {"delegated-mail": MCPServerConfig("mcp_MailTools", "mail", url=mail_url)}
service = McpToolRegistrationService()


async def provision():
    async with DefaultAzureCredential() as admin, AIProjectClient(endpoint, admin) as project:
        version = await service.provision_agent(
            project, tenant_id=tenant, connections=bindings, agent_name="mail-assistant",
            definition=PromptAgentDefinition(model=os.environ["FOUNDRY_MODEL_DEPLOYMENT_NAME"]),
        )
        return version.name, version.version  # save both in trusted deployment configuration


async def turn(validated_user_assertion, text, conversation_id=None):
    async with (
        DefaultAzureCredential() as reader,
        AIProjectClient(endpoint, reader) as config_project,
        OnBehalfOfCredential(
            tenant_id=tenant, client_id=os.environ["AZURE_CLIENT_ID"],
            client_secret=os.environ["AZURE_CLIENT_SECRET"], user_assertion=validated_user_assertion,
        ) as user,
        AIProjectClient(endpoint, user) as user_project,
        user_project.get_openai_client() as chat,
    ):
        if conversation_id is None:
            conversation_id = (await chat.conversations.create()).id
        response = await service.create_response(
            config_project, user_credential=user, tenant_id=tenant, connections=bindings,
            agent_name="mail-assistant", agent_version=os.environ["FOUNDRY_AGENT_VERSION"],
            conversation_id=conversation_id, input=text,
        )
        return conversation_id, response
```

Invoke `provision()` only at deployment. Alternatively, supply an already provisioned version
with matching connection-backed MCP tools. Caller-defined non-MCP tools, tool filters, labels
and approval settings are preserved. New MCP tools use Foundry's default approval policy.
In function parameter and output schemas, names such as `headers` in `properties` or `$defs`
are declarations, not inline credentials. Defaults and examples are stored in the agent
version: do not put credentials there. Credential-shaped objects in those values are rejected.
Credential-name checks ignore case; schema names and references retain their original spelling.
For credential-named definitions in `$defs`, omit literal defaults and examples, including
OpenAPI `example` and JSON Schema `examples`. Only boolean or null literals are unambiguous.
In `dependentRequired` or legacy `dependencies`, a property-name list keyed by a credential
name must reference names declared in the same schema's `properties`. Schema-valued
`dependencies` are checked like `dependentSchemas`; defaults and examples are still data.
The Foundry agent name is **not** the Agent 365 application identity GUID.

For each turn, validate the incoming user assertion for your app and bind the conversation ID
to that authenticated user and tenant in your own storage. Pass a **fresh user-specific**
credential, including on approval continuations. The per-response auth is the user's
`https://ai.azure.com/.default` token in the outgoing Foundry HTTP Authorization header.
There is **no** MCP credential payload to return, persist or replay. `create_response` returns
the actual OpenAI `Response`; inspect `response.output` for approvals, consent or tool errors
before using `response.output_text`. Supply any approved `mcp_approval_response` input on the
same conversation with the same user's identity. Never auto-approve requests from the model.
Inputs are limited to text or a list of MCP approval decisions and string-valued
`function_call_output` items. Tool-injecting items and inline credential configurations are
rejected. Unset `OPENAI_CUSTOM_HEADERS`; ambient headers must not override the user identity.

## Migrate from classic agents and threads

- Replace `add_tool_servers_to_agent(...)` (now raises) with explicit provisioning and
  invocation as above. Do not copy classic `tool_resources`, Authorization headers or tokens
  into a version, metadata, structured inputs, logs or conversation messages.
- Replace threads/runs with `conversations.create()` and `responses.create()` via
  `service.create_response`. Keep new conversation IDs; **there is no automatic migration of
  historical threads, messages or runs**. See [Foundry's migration guide](https://learn.microsoft.com/azure/foundry/agents/how-to/migrate).
- Send history with `await service.send_chat_history(chat, conversation_id, turn_context)`
  using the same user's OpenAI client; check `result.succeeded`. Alternatively, pass ordered
  OpenAI conversation items to `send_chat_history_messages`. Both preserve text, refusals,
  IDs and available timestamps. Non-message and non-text items are not chat; missing
  timestamps stay absent. Text with a role unsupported by Agent 365 (for example `developer`)
  raises rather than being attributed to another speaker. Empty history still sends the turn.

**Live-tenant release gate:** Offline tests cover SDK serialization, paging, identity
separation and rejection paths, not tenant configuration or downstream authorization. Confirm
that your project exposes the expected connection fields, verify its effective scopes and
consent, and exercise a real tool with two users having different access. Verify a denied
user cannot read the other user's data and missing consent fails without app-only fallback.
Changing a connection between validation and execution is not atomic; protect connection
writes with RBAC. Keep request-body and secret logging disabled.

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
