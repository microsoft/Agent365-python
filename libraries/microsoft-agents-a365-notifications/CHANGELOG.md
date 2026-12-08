# Changelog — microsoft-agents-a365-notifications

All notable changes to this package will be documented in this file.

## [3.0.0] - 2026-12-08

### Security

- Require `opentelemetry-api >= 1.45.2` when installing the notification
  package so the hosting SDK cannot resolve an affected version.

### Fixed

- `AgentNotification.on_lifecycle()` and the `on_user_*()` lifecycle decorators
  (`on_user_created()`, `on_user_workload_onboarding()`, `on_user_deleted()`,
  `on_user_undeleted()`, `on_user_updated()`, `on_user_manager_updated()`,
  `on_user_enabled()`, and `on_user_disabled()`) no longer raise `AttributeError`
  when you register a handler. They called a method that doesn't exist.
- A handler registered for a specific lifecycle event, with an `on_user_*()`
  decorator or `on_agent_lifecycle_notification(event)`, now runs only for that
  event. Previously it matched every known lifecycle event. The event is compared
  with the activity's `value_type` without regard to case.

### Documentation

- Reference documentation: docstrings use fully qualified cross-references, and code samples use
  `code-block` directives instead of Markdown code fences so they render correctly on Microsoft Learn.
- Documented the `TContext` and `TState` type variables that `AgentHandler` and the handler
  decorators use.
- Fixed the `AgentNotification` class example, which imported a nonexistent
  `microsoft_agents.hosting.Application`; it now uses `AgentApplication` from
  `microsoft_agents.hosting.core`.
- The README links `SUPPORT.md`, and its links are absolute so they work on PyPI.

## [2.0.0] - 2026-10-20

### Breaking Changes

- **`AgentLifecycleEvent.USERDELETED` value changed** — it is now
  `"agenticuserdeleted"` (previously `"agenticuseridentitydeleted"`), so
  `on_user_deleted()` handlers match the new event name. Update any code that
  compares against the raw string value.

### Added

- New lifecycle events and handler decorators on `AgentNotification`:
  - `USERUNDELETED` — `on_user_undeleted()`
  - `USERUPDATED` — `on_user_updated()`
  - `USERMANAGERUPDATED` — `on_user_manager_updated()`
  - `USERENABLED` — `on_user_enabled()`
  - `USERDISABLED` — `on_user_disabled()`

### Security

- Raised the minimum `PyJWT` version to `>= 2.14.0`.
