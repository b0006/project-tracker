# Database schema (planktonic)

Generated from [`apps/api/prisma/schema.prisma`](https://github.com/ulbi-project-group-12/planktonic/blob/0123456789abcdef0123456789abcdef01234567/apps/api/prisma/schema.prisma) at commit [`0123456`](https://github.com/ulbi-project-group-12/planktonic/commit/0123456789abcdef0123456789abcdef01234567), 2026-11-20 14:03 UTC.

Database: postgresql · 9 models · 3 enums

Read-only: the tracker generates this page from the schema file and refreshes it after a push to the schema.

## Diagram

```mermaid
erDiagram
    "User" {
        String id PK
        String email UK
        String name
        String tz
        String homepage
        Int tokenVersion
        BigInt telegramChat UK
        DateTime createdAt
    }
    "Session" {
        String id PK
        String userId FK
        String refreshHash
        DateTime revokedAt
    }
    "Workspace" {
        String id PK
        String slug UK
        Uk_ country
    }
    "WorkspaceMember" {
        String workspaceId PK, FK
        String userId PK, FK
        WorkspaceRole role
    }
    "Channel" {
        String id PK
        String workspaceId FK
        ChannelType type
        BigInt lastSeq
        String dmKey UK
        String topic
    }
    "Message" {
        String id PK
        String channelId FK
        String authorId FK
        String clientMsgId
        BigInt seq
        String parentId FK
        String body
        Unsupported embedding
    }
    "Attachment" {
        String fileId PK
        String messageId FK, UK
    }
    "Task" {
        String id PK
        Int number
        Int pk_
    }
    "end" {
        Int id PK
    }
    "User" ||--o{ "Session" : "user"
    "Workspace" ||--o{ "WorkspaceMember" : "workspace"
    "User" ||--o{ "WorkspaceMember" : "user"
    "Workspace" ||--o{ "Channel" : "workspace"
    "Channel" ||--o{ "Message" : "channel"
    "User" ||--o{ "Message" : "author"
    "Message" |o--o{ "Message" : "parent"
    "Message" }o--o{ "Task" : "tasks"
    "Message" |o--o| "Attachment" : "message"
```

## Models

### User

A person who can sign in.

Table: `users`

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @default(dbgenerated("uuidv7()")) @db.Uuid` |  |
| email | `String` | no | `@unique` |  |
| name | `String` | no |  |  |
| tz | `String` | no | `@default("Europe/Moscow")` |  |
| homepage | `String` | yes | `@default("http://x.io/a")` |  |
| tokenVersion | `Int` | no | `@default(0)` |  |
| telegramChat | `BigInt` | yes | `@unique @map("telegram_chat_id")` |  |
| createdAt | `DateTime` | no | `@default(now()) @db.Timestamptz(6)` |  |
| memberships | [`WorkspaceMember[]`](#workspacemember) | — |  |  |
| messages | [`Message[]`](#message) | — | `@relation("author")` |  |
| sessions | [`Session[]`](#session) | — |  |  |

### Session

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @db.Uuid` |  |
| userId | `String` | no | `@db.Uuid` |  |
| user | [`User`](#user) | no | `@relation(fields: [userId], references: [id], onDelete: Cascade)` |  |
| refreshHash | `String` | no |  |  |
| revokedAt | `DateTime` | yes |  |  |

Indexes: `@@index([userId, revokedAt])`

### Workspace

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @db.Uuid` |  |
| slug | `String` | no | `@unique` |  |
| country | [`Uk`](#uk) | no | `@default(GB)` |  |
| members | [`WorkspaceMember[]`](#workspacemember) | — |  |  |
| channels | [`Channel[]`](#channel) | — |  |  |

### WorkspaceMember

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| workspaceId | `String` | no | `@db.Uuid` |  |
| userId | `String` | no | `@db.Uuid` |  |
| role | [`WorkspaceRole`](#workspacerole) | no | `@default(MEMBER)` |  |
| workspace | [`Workspace`](#workspace) | no | `@relation(fields: [workspaceId], references: [id])` |  |
| user | [`User`](#user) | no | `@relation(fields: [userId], references: [id])` |  |

Primary key: `@@id([workspaceId, userId])`

### Channel

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @db.Uuid` |  |
| workspaceId | `String` | no | `@db.Uuid` |  |
| workspace | [`Workspace`](#workspace) | no | `@relation(fields: [workspaceId], references: [id])` |  |
| type | [`ChannelType`](#channeltype) | no |  |  |
| lastSeq | `BigInt` | no | `@default(0)` |  |
| dmKey | `String` | yes | `@unique` |  |
| topic | `String` | no | `@default("a // b")` |  |
| messages | [`Message[]`](#message) | — |  |  |

### Message

One chat message. `seq` only on root messages.

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @db.Uuid` |  |
| channelId | `String` | no | `@db.Uuid` |  |
| channel | [`Channel`](#channel) | no | `@relation(fields: [channelId], references: [id])` |  |
| authorId | `String` | no | `@db.Uuid` |  |
| author | [`User`](#user) | no | `@relation("author", fields: [authorId], references: [id])` |  |
| clientMsgId | `String` | no | `@db.Uuid` |  |
| seq | `BigInt` | yes |  |  |
| parentId | `String` | yes | `@db.Uuid` |  |
| parent | [`Message`](#message) | yes | `@relation("thread", fields: [parentId], references: [id])` |  |
| replies | [`Message[]`](#message) | — | `@relation("thread")` |  |
| body | `String` | no | `@default("")` |  |
| tasks | [`Task[]`](#task) | — |  |  |
| attachment | [`Attachment`](#attachment) | yes |  |  |
| embedding | `Unsupported("vector(1536)")` | yes |  |  |

Indexes: `@@index([channelId, seq(sort: Desc)])`

Unique: `@@unique([authorId, clientMsgId])`

### Attachment

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| fileId | `String` | no | `@id @db.Uuid` |  |
| messageId | `String` | yes | `@unique @db.Uuid` |  |
| message | [`Message`](#message) | yes | `@relation(fields: [messageId], references: [id])` |  |

### Task

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @db.Uuid` |  |
| number | `Int` | no |  |  |
| pk | `Int` | no |  |  |
| messages | [`Message[]`](#message) | — |  |  |

Unique: `@@unique([number])`

### end

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `Int` | no | `@id` |  |

## Enums

### Uk

| Value | Mapped to | Description |
|---|---|---|
| GB |  |  |
| NI |  |  |

### WorkspaceRole

Database type: `workspace_role`

| Value | Mapped to | Description |
|---|---|---|
| OWNER |  |  |
| ADMIN |  | Can manage members. |
| MEMBER | `member` |  |

### ChannelType

| Value | Mapped to | Description |
|---|---|---|
| PUBLIC |  |  |
| PRIVATE |  |  |
| DM |  |  |
