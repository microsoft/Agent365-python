# Changelog — microsoft-agents-a365-tooling-extensions-azureaifoundry

All notable changes to this package will be documented in this file.

## [3.0.0] - 2026-12-08

### Breaking changes (v3)

- Replaced Projects 1.x/classic agents with Projects `>=2.11.0,<3` and OpenAI
  conversations/responses. `add_tool_servers_to_agent` now raises with migration guidance.
- Provision a named prompt version once with `provision_agent`, or select an existing version.
  `create_response` uses a signed-in user's Foundry OBO credential and verified
  `UserEntraToken` connections. It returns an OpenAI `Response`, not MCP bearer headers.
  Caller tools are preserved; unverified MCP routes fail closed.
- `send_chat_history` now takes a sync/async OpenAI client and conversation ID.
  Classic threads, runs and messages are not migrated automatically. See the
  [setup, migration example and live-tenant gate](README.md).
