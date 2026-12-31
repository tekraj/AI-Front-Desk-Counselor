"""Role-based access control.

Roles are coarse job functions; permissions are fine-grained capabilities.
Endpoints depend on permissions (never on role names) so the role matrix can
evolve without touching route code.
"""

from __future__ import annotations

from enum import StrEnum

from frontdesk_db.enums import Role

__all__ = ["ROLE_PERMISSIONS", "Permission", "Role", "has_permission", "permissions_for"]


class Permission(StrEnum):
    DASHBOARD_READ = "dashboard:read"
    SYSTEM_READ = "system:read"

    USERS_READ = "users:read"
    USERS_WRITE = "users:write"

    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_WRITE = "documents:write"
    DOCUMENTS_DELETE = "documents:delete"

    CHAT_READ = "chat:read"
    CHAT_RESPOND = "chat:respond"
    CHAT_MANAGE = "chat:manage"

    CALLS_READ = "calls:read"
    CALLS_MAKE = "calls:make"
    CALLS_CONTROL = "calls:control"
    CALLS_MONITOR = "calls:monitor"
    CALLS_RECORDINGS = "calls:recordings"

    DEVICES_READ = "devices:read"
    DEVICES_MANAGE = "devices:manage"

    SPEECH_USE = "speech:use"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.SUPERVISOR: frozenset(
        {
            Permission.DASHBOARD_READ,
            Permission.SYSTEM_READ,
            Permission.USERS_READ,
            Permission.DOCUMENTS_READ,
            Permission.DOCUMENTS_WRITE,
            Permission.DOCUMENTS_DELETE,
            Permission.CHAT_READ,
            Permission.CHAT_RESPOND,
            Permission.CHAT_MANAGE,
            Permission.CALLS_READ,
            Permission.CALLS_MAKE,
            Permission.CALLS_CONTROL,
            Permission.CALLS_MONITOR,
            Permission.CALLS_RECORDINGS,
            Permission.DEVICES_READ,
            Permission.SPEECH_USE,
        }
    ),
    Role.OPERATOR: frozenset(
        {
            Permission.DASHBOARD_READ,
            Permission.DOCUMENTS_READ,
            Permission.DOCUMENTS_WRITE,
            Permission.CHAT_READ,
            Permission.CHAT_RESPOND,
            Permission.CALLS_READ,
            Permission.CALLS_MAKE,
            Permission.SPEECH_USE,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.DASHBOARD_READ,
            Permission.DOCUMENTS_READ,
            Permission.CHAT_READ,
            Permission.CALLS_READ,
        }
    ),
}

ROLE_DESCRIPTIONS: dict[Role, str] = {
    Role.ADMIN: "Full access including user, device and system administration.",
    Role.SUPERVISOR: "Manages front-desk operations, monitors live calls and reviews recordings.",
    Role.OPERATOR: "Front-desk staff: answers chats and calls, uploads documents.",
    Role.VIEWER: "Read-only access to dashboards, documents, chats and call history.",
}


def permissions_for(role: Role | str) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(Role(role), frozenset())


def has_permission(role: Role | str, permission: Permission) -> bool:
    return permission in permissions_for(role)
