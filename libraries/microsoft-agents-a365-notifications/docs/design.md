# Notifications - Design Document

This document describes the architecture and design of the `microsoft-agents-a365-notifications` package.

## Overview

The notifications package provides agent notification handling and routing capabilities. It enables agents to respond to notifications from various Microsoft 365 channels (email, Word, Excel, PowerPoint) and lifecycle events.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Agent Application                            │
│                   (Microsoft Agents SDK)                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     AgentNotification                            │
│                                                                  │
│  ┌───────────────────┐  ┌───────────────────┐                   │
│  │ Channel Handlers  │  │ Lifecycle Handlers│                   │
│  │                   │  │                   │                   │
│  │ @on_email         │  │ @on_user_created  │                   │
│  │ @on_word          │  │ @on_user_deleted  │                   │
│  │ @on_excel         │  │ @on_lifecycle     │                   │
│  │ @on_powerpoint    │  │                   │                   │
│  └───────────────────┘  └───────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                  AgentNotificationActivity                       │
│          (Wraps Activity with notification metadata)             │
└─────────────────────────────────────────────────────────────────┘
```

## Key Components

### AgentNotification ([agent_notification.py](../microsoft_agents_a365/notifications/agent_notification.py))

The main class for registering notification handlers with an agent application.

```python
from microsoft_agents_a365.notifications import AgentNotification

# Initialize with agent application
notifications = AgentNotification(app)

# Register email notification handler
@notifications.on_email()
async def handle_email(context, state, notification):
    email = notification.email
    if email:
        print(f"Received email: {email.id}")

# Register lifecycle event handler
@notifications.on_user_created()
async def handle_user_created(context, state, notification):
    print("New user created!")
```

#### Constructor

```python
def __init__(
    self,
    app: Any,
    known_subchannels: Iterable[str | AgentSubChannel] | None = None,
    known_lifecycle_events: Iterable[str | AgentLifecycleEvent] | None = None,
):
```

**Parameters:**
- `app`: The agent application instance, typically an `AgentApplication` from `microsoft_agents.hosting.core`
- `known_subchannels`: Optional list of recognized subchannels (defaults to all `AgentSubChannel` values)
- `known_lifecycle_events`: Optional list of recognized lifecycle events (defaults to all `AgentLifecycleEvent` values)

#### Channel Notification Decorators

| Decorator | Subchannel | Description |
|-----------|------------|-------------|
| `@on_email()` | `email` | Handle email notifications |
| `@on_word()` | `word` | Handle Word document notifications |
| `@on_excel()` | `excel` | Handle Excel spreadsheet notifications |
| `@on_powerpoint()` | `powerpoint` | Handle PowerPoint notifications |
| `@on_agent_notification(channel_id)` | Custom | Handle any channel notification |

#### Lifecycle Event Decorators

| Decorator | Event | Description |
|-----------|-------|-------------|
| `@on_lifecycle()` | `*` | Handle all lifecycle events |
| `@on_user_created()` | `agenticuseridentitycreated` | Handle user creation events |
| `@on_user_workload_onboarding()` | `agenticuserworkloadonboardingupdated` | Handle workload onboarding |
| `@on_user_deleted()` | `agenticuserdeleted` | Handle user deletion events |
| `@on_user_undeleted()` | `agenticuserundeleted` | Handle user un-deletion events |
| `@on_user_updated()` | `agenticuseridentityupdated` | Handle user update events |
| `@on_user_manager_updated()` | `agenticusermanagerupdated` | Handle user manager update events |
| `@on_user_enabled()` | `agenticuserenabled` | Handle user enabled events |
| `@on_user_disabled()` | `agenticuserdisabled` | Handle user disabled events |
| `@on_agent_lifecycle_notification(event)` | Custom | Handle specific lifecycle event |

#### Handler Signature

```python
AgentHandler = Callable[[TContext, TState, AgentNotificationActivity], Awaitable[None]]

async def handler(
    context: TurnContext,      # Conversation context
    state: TurnState,          # Turn state
    notification: AgentNotificationActivity  # Notification data
) -> None:
    pass
```

### AgentNotificationActivity ([models/agent_notification_activity.py](../microsoft_agents_a365/notifications/models/agent_notification_activity.py))

Wraps an Activity with convenient access to notification-specific data.

```python
from microsoft_agents_a365.notifications import AgentNotificationActivity

# Inside a handler
notification = AgentNotificationActivity(context.activity)

# Access notification type
if notification.notification_type == NotificationTypes.EMAIL_NOTIFICATION:
    email = notification.email
    print(f"Email ID: {email.id}")
    print(f"Conversation: {email.conversation_id}")

# Access raw activity
raw_activity = notification.activity
```

**Properties:**
| Property | Type | Description |
|----------|------|-------------|
| `activity` | `Activity` | The underlying Activity object |
| `channel` / `sub_channel` | `str \| None` | Channel and subchannel from `activity.channel_id` |
| `type` / `value` | `str \| None` / `Any` | Activity type and value payload |
| `notification_type` | `NotificationTypes \| None` | Type of notification |
| `email` | `EmailReference \| None` | Email metadata (for email notifications) |
| `wpx_comment` | `WpxComment \| None` | Document comment data |

`as_model(model)` validates the activity value against a Pydantic model of your own and returns
`None` if validation fails.

### AgentSubChannel ([models/agent_subchannel.py](../microsoft_agents_a365/notifications/models/agent_subchannel.py))

Enum of supported notification subchannels.

```python
from microsoft_agents_a365.notifications import AgentSubChannel

class AgentSubChannel(str, Enum):
    EMAIL = "email"
    EXCEL = "excel"
    WORD = "word"
    POWERPOINT = "powerpoint"
    FEDERATED_KNOWLEDGE_SERVICE = "federatedknowledgeservice"
```

### AgentLifecycleEvent ([models/agent_lifecycle_event.py](../microsoft_agents_a365/notifications/models/agent_lifecycle_event.py))

Enum of supported lifecycle events.

```python
from microsoft_agents_a365.notifications import AgentLifecycleEvent

class AgentLifecycleEvent(str, Enum):
    USERCREATED = "agenticuseridentitycreated"
    USERWORKLOADONBOARDINGUPDATED = "agenticuserworkloadonboardingupdated"
    USERDELETED = "agenticuserdeleted"
    USERUNDELETED = "agenticuserundeleted"
    USERUPDATED = "agenticuseridentityupdated"
    USERMANAGERUPDATED = "agenticusermanagerupdated"
    USERENABLED = "agenticuserenabled"
    USERDISABLED = "agenticuserdisabled"
```

### EmailReference ([models/email_reference.py](../microsoft_agents_a365/notifications/models/email_reference.py))

Entity for email notification metadata.

```python
class EmailReference(Entity):
    type: Literal["emailNotification"] = "emailNotification"
    id: str | None = None                 # Email message ID
    conversation_id: str | None = None    # Email conversation thread ID
    html_body: str | None = None          # HTML content of the email body
```

### EmailResponse ([models/email_response.py](../microsoft_agents_a365/notifications/models/email_response.py))

Entity for an email reply. `EmailResponse.create_email_response_activity(html_body)` returns a
message `Activity` with an `EmailResponse` entity attached.

```python
class EmailResponse(Entity):
    type: Literal["emailResponse"] = "emailResponse"
    html_body: str = ""                   # HTML content of the reply
```

### WpxComment ([models/wpx_comment.py](../microsoft_agents_a365/notifications/models/wpx_comment.py))

Entity for Word/PowerPoint/Excel comment notifications.

```python
class WpxComment(Entity):
    type: Literal["wpxComment"] = "wpxComment"
    odata_id: str | None = None           # OData ID of the comment resource
    document_id: str | None = None        # Document that contains the comment
    parent_comment_id: str | None = None  # Parent comment, for replies
    comment_id: str | None = None         # Comment ID
```

### NotificationTypes ([models/notification_types.py](../microsoft_agents_a365/notifications/models/notification_types.py))

Constants for notification type identifiers.

```python
class NotificationTypes(str, Enum):
    EMAIL_NOTIFICATION = "emailNotification"
    WPX_COMMENT = "wpxComment"
    AGENT_LIFECYCLE = "agentLifecycle"
```

## Routing Logic

### Channel Notification Routing

When a notification arrives, the routing logic:

1. Extracts channel and subchannel from `context.activity.channel_id`
2. Normalizes to lowercase for comparison
3. Matches against registered handlers:
   - Channel must match exactly
   - Subchannel `*` matches any subchannel
   - Otherwise subchannel must be in known subchannels and match exactly

```python
def route_selector(context: TurnContext) -> bool:
    ch = context.activity.channel_id
    received_channel = (ch.channel if ch else "").lower()
    received_subchannel = (ch.sub_channel if ch and ch.sub_channel else "").lower()

    if received_channel != registered_channel:
        return False
    if registered_subchannel == "*":
        return True
    if registered_subchannel not in self._known_subchannels:
        return False
    return received_subchannel == registered_subchannel
```

### Lifecycle Event Routing

Lifecycle event routing:

1. Checks channel is `"agents"`
2. Checks activity name is `NotificationTypes.AGENT_LIFECYCLE`
3. Matches `*` for all events; otherwise the registered event must be a known lifecycle event and equal the activity's `value_type` (case-insensitive)

```python
registered_event = self._normalize_lifecycleevent(lifecycle_event)

def route_selector(context: TurnContext) -> bool:
    ch = context.activity.channel_id
    received_channel = (ch.channel if ch else "").lower()

    if received_channel != "agents":
        return False
    if context.activity.name != NotificationTypes.AGENT_LIFECYCLE:
        return False
    if registered_event == "*":
        return True
    if registered_event not in self._known_lifecycle_events:
        return False
    return self._normalize_lifecycleevent(context.activity.value_type) == registered_event
```

## Usage Example

```python
from microsoft_agents.activity import ChannelId
from microsoft_agents.hosting.core import AgentApplication, MemoryStorage, TurnState
from microsoft_agents_a365.notifications import AgentNotification, EmailResponse

# Create agent application
app = AgentApplication[TurnState](storage=MemoryStorage())

# Initialize notification handling
notifications = AgentNotification(app)

# Handle email notifications
@notifications.on_email()
async def handle_email(context, state, notification):
    email = notification.email
    if email is None:
        return

    # Process email content
    summary = await summarize_email(email.html_body)

    # Reply to the email
    await context.send_activity(
        EmailResponse.create_email_response_activity(f"<p>{summary}</p>")
    )

# Handle Word document comments
@notifications.on_word()
async def handle_word_comment(context, state, notification):
    comment = notification.wpx_comment
    if comment is None:
        return

    # Process document context
    response = await generate_response(comment.document_id, comment.comment_id)

    await context.send_activity(response)

# Handle user onboarding
@notifications.on_user_created()
async def handle_new_user(context, state, notification):
    # Send welcome message
    await context.send_activity("Welcome! I'm your AI assistant.")

# Handle custom notification
@notifications.on_agent_notification(ChannelId(channel="agents", sub_channel="custom"))
async def handle_custom(context, state, notification):
    pass
```

## Design Patterns

### Decorator Pattern

Notification handlers use Python decorators for registration:

```python
@notifications.on_email()
async def handler(context, state, notification):
    pass
```

The decorator:
1. Creates a route selector function
2. Wraps the handler to create `AgentNotificationActivity`
3. Registers the route with the application

### Adapter Pattern

`AgentNotificationActivity` adapts the raw `Activity` object to provide a notification-specific interface:

```python
class AgentNotificationActivity:
    def __init__(self, activity: Activity):
        self._activity = activity

    @property
    def email(self) -> EmailReference | None:
        # Email entity parsed from the activity's entities
```

## File Structure

```
microsoft_agents_a365/notifications/
├── __init__.py                           # Public API exports
├── agent_notification.py                 # Main AgentNotification class
└── models/
    ├── __init__.py
    ├── agent_notification_activity.py    # Activity wrapper
    ├── agent_subchannel.py               # AgentSubChannel enum
    ├── agent_lifecycle_event.py          # AgentLifecycleEvent enum
    ├── email_reference.py                # EmailReference entity
    ├── email_response.py                 # EmailResponse entity
    ├── notification_types.py             # NotificationTypes enum
    └── wpx_comment.py                    # WpxComment entity
```

## Testing

The repository's `tests/` folder doesn't have a notifications test suite yet. Run the existing
unit tests from the repository root with `uv run --frozen pytest tests/ -m "not integration"`.

## Dependencies

- `microsoft-agents-hosting-core` - TurnContext, TurnState, and AgentApplication types
- `microsoft-agents-activity` - ChannelId type

## Integration Points

The notifications package integrates with:

1. **Microsoft Agents SDK** - Provides the application framework and activity routing
2. **Microsoft 365** - Source of email, document, and lifecycle notifications
3. **Agent application** - Registered handlers process notifications

## Supported Notification Channels

| Channel | Subchannel | Description |
|---------|------------|-------------|
| `agents` | `email` | Email notifications |
| `agents` | `word` | Word document mentions/comments |
| `agents` | `excel` | Excel spreadsheet notifications |
| `agents` | `powerpoint` | PowerPoint notifications |
| `agents` | (lifecycle) | User lifecycle events |
