# Foundry adapter design

The adapter separates three identities: the project configuration reader/writer, the signed-in
user invoking Foundry, and Foundry acting on behalf of that user at a saved MCP connection.
Only the project credential reads connection descriptions and version definitions. Invocation
uses the user's Foundry-audience OBO token; the adapter never acquires downstream MCP tokens.

1. **Provisioning:** Verify explicit server selections against non-secret connection reads.
   Copy the caller's `PromptAgentDefinition`, retain its tools, and add any missing verified
   MCP tools before `agents.create_version`. The service assigns the version identifier.
2. **Invocation:** Read the exact version and current connections again. Verify every MCP route,
   including its target, and require the selected set to match. Do not repair, replace or create
   a version. Submit a response with only the pinned agent reference, conversation and input.
   Return the SDK response, including approval/consent output or errors.
3. **History:** Iterate the SDK conversation-items cursor in ascending order, including all
   pages. Send representable messages to the core threat-protection service; don't misattribute
   tool calls to a speaker or deliver partial history when a later page fails.

The sync SDK runs in worker threads; the async SDK uses native async transports. Clients and
user credentials supplied by the caller remain caller-owned. There is no connection, history or
user-token cache in the adapter. See the [README](../README.md) for the trust boundary,
supported connection types, migration and tenant verification steps.
