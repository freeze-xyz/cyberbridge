"""DynamoDB transaction adapter. The caller supplies a Malaysia-region SDK client."""

import json

from ..core.access import AccessDenied, BusinessScope
from .storage import Conflict, Membership, Snapshot, StoreUnavailable, Workspace, encode_for_scope, read_workspace


def _key(partition: str, sort: str) -> dict:
    return {"pk": {"S": partition}, "sk": {"S": sort}}


def _business(business_id: str) -> dict:
    return _key(f"BUSINESS#{business_id}", "WORKSPACE")


def _actor(actor_id: str) -> dict:
    return _key(f"ACTOR#{actor_id}", "MEMBERSHIP")


AI_LEDGER = _key("SYSTEM#AI", "SYNTHETIC-PILOT")


def _member(item: dict) -> Membership | None:
    if not item:
        return None
    try:
        return Membership(item["business_id"]["S"], item["active"]["BOOL"] is True)
    except (TypeError, KeyError):
        raise StoreUnavailable("Membership storage is unavailable") from None


class DynamoStore:
    def __init__(self, client, table_name: str) -> None:
        self.client = client
        self.table_name = table_name

    def _call(self, operation: str, **arguments) -> dict:
        try:
            return getattr(self.client, operation)(**arguments)
        except Exception as error:
            details = getattr(error, "response", {})
            code = details.get("Error", {}).get("Code")
            if code in ("TransactionCanceledException", "TransactionConflictException"):
                raise Conflict("The workspace transaction could not be applied") from None
            raise StoreUnavailable("Business storage is unavailable") from None

    def membership(self, actor_id: str) -> Membership | None:
        result = self._call("get_item", TableName=self.table_name, Key=_actor(actor_id), ConsistentRead=True)
        return _member(result.get("Item", {}))

    def load(self, scope: BusinessScope) -> Snapshot:
        try:
            result = self._call("transact_get_items", TransactItems=[
                {"Get": {"TableName": self.table_name, "Key": _actor(scope.actor_id)}},
                {"Get": {"TableName": self.table_name, "Key": _business(scope.business_id)}},
            ])
            membership, workspace = (row.get("Item", {}) for row in result["Responses"])
            if _member(membership) != Membership(scope.business_id, True):
                raise AccessDenied("Business access denied")
            return Snapshot(read_workspace(workspace["data"]["S"], scope.business_id), int(workspace["revision"]["N"]))
        except (KeyError, TypeError, ValueError):
            raise StoreUnavailable("Business storage is unavailable") from None

    def _item(self, scope: BusinessScope, workspace: Workspace, revision: int) -> dict:
        return {**_business(scope.business_id), "data": {"S": encode_for_scope(scope, workspace)}, "revision": {"N": str(revision)}}

    def create(self, scope: BusinessScope, workspace: Workspace) -> None:
        membership = {**_actor(scope.actor_id), "business_id": {"S": scope.business_id}, "active": {"BOOL": True}}
        item = self._item(scope, workspace, 1)
        self._call("transact_write_items", TransactItems=[
            {"Put": {"TableName": self.table_name, "Item": membership, "ConditionExpression": "attribute_not_exists(pk)"}},
            {"Put": {"TableName": self.table_name, "Item": item, "ConditionExpression": "attribute_not_exists(pk)"}},
        ])

    def save(self, scope: BusinessScope, before: Snapshot, workspace: Workspace) -> None:
        item = self._item(scope, workspace, before.revision + 1)
        try:
            self._call("transact_write_items", TransactItems=[
                {"ConditionCheck": {
                    "TableName": self.table_name, "Key": _actor(scope.actor_id),
                    "ConditionExpression": "#business = :business AND #active = :active",
                    "ExpressionAttributeNames": {"#business": "business_id", "#active": "active"},
                    "ExpressionAttributeValues": {":business": {"S": scope.business_id}, ":active": {"BOOL": True}},
                }},
                {"Put": {"TableName": self.table_name, "Item": item,
                         "ConditionExpression": "#revision = :old", "ExpressionAttributeNames": {"#revision": "revision"},
                         "ExpressionAttributeValues": {":old": {"N": str(before.revision)}}}},
            ])
        except Conflict:
            if self.membership(scope.actor_id) != Membership(scope.business_id, True):
                raise AccessDenied("Business access denied") from None
            raise

    def read_ai_ledger(self, scope: BusinessScope) -> dict:
        """Read-only, strongly consistent view of the shared pilot ledger for an active member."""
        if self.membership(scope.actor_id) != Membership(scope.business_id, True):
            raise AccessDenied("Business access denied")
        current = self._call("get_item", TableName=self.table_name, Key=AI_LEDGER, ConsistentRead=True).get("Item")
        try:
            attempts = json.loads(current["data"]["S"]) if current else {}
        except (ValueError, TypeError, KeyError):
            raise StoreUnavailable("The AI pilot ledger is unavailable") from None
        if type(attempts) is not dict:
            raise StoreUnavailable("The AI pilot ledger is unavailable")
        return attempts

    def mutate_ai_ledger(self, scope: BusinessScope, change) -> None:
        for _ in range(4):
            if self.membership(scope.actor_id) != Membership(scope.business_id, True):
                raise AccessDenied("Business access denied")
            current = self._call("get_item", TableName=self.table_name, Key=AI_LEDGER, ConsistentRead=True).get("Item")
            try:
                attempts = json.loads(current["data"]["S"]) if current else {}
                revision = int(current["revision"]["N"]) if current else 0
                if type(attempts) is not dict:
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                raise StoreUnavailable("The AI pilot ledger is unavailable") from None
            item = {**AI_LEDGER, "data": {"S": json.dumps(change(attempts), separators=(",", ":"))}, "revision": {"N": str(revision + 1)}}
            update = {"TableName": self.table_name, "Item": item, "ConditionExpression": "attribute_not_exists(pk)"}
            if current:
                update.update(ConditionExpression="#revision = :old", ExpressionAttributeNames={"#revision": "revision"},
                              ExpressionAttributeValues={":old": {"N": str(revision)}})
            try:
                self._call("transact_write_items", TransactItems=[
                    {"ConditionCheck": {"TableName": self.table_name, "Key": _actor(scope.actor_id),
                     "ConditionExpression": "#business = :business AND #active = :active",
                     "ExpressionAttributeNames": {"#business": "business_id", "#active": "active"},
                     "ExpressionAttributeValues": {":business": {"S": scope.business_id}, ":active": {"BOOL": True}}}},
                    {"Put": update},
                ])
                return
            except Conflict:
                continue
        raise Conflict("The AI pilot ledger changed. No automatic model retry was performed.")
