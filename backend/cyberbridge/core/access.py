"""Resolve business scope from authoritative membership data."""

from dataclasses import dataclass
from typing import Protocol

from .validation import identifier


class AccessDenied(PermissionError):
    pass


@dataclass(frozen=True, slots=True)
class BusinessScope:
    """Internal authorization result issued by BusinessAccess."""

    business_id: str
    actor_id: str

    def __post_init__(self) -> None:
        identifier(self.business_id, "business_id")
        identifier(self.actor_id, "actor_id")


class MembershipSource(Protocol):
    def is_member(self, actor_id: str, business_id: str) -> bool: ...


class InMemoryMemberships:
    """Membership fixtures for local development and tests."""

    def __init__(self, memberships: frozenset[tuple[str, str]]) -> None:
        for actor_id, business_id in memberships:
            identifier(actor_id, "actor_id")
            identifier(business_id, "business_id")
        self._memberships = frozenset(memberships)

    def is_member(self, actor_id: str, business_id: str) -> bool:
        return (actor_id, business_id) in self._memberships


class BusinessAccess:
    def __init__(self, memberships: MembershipSource) -> None:
        self._memberships = memberships

    def require(self, actor_id: str, business_id: str) -> BusinessScope:
        """Use an actor ID established by a trusted caller, never a client body."""
        scope = BusinessScope(business_id, actor_id)
        if self._memberships.is_member(actor_id, business_id) is not True:
            raise AccessDenied("Business access denied")
        return scope
