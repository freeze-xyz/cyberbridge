from copy import deepcopy
import os
import unittest
from unittest.mock import patch

from cyberbridge.core.access import AccessDenied, BusinessScope
from cyberbridge.core.models import BusinessProfile
from cyberbridge.platform.dynamo_store import DynamoStore
from cyberbridge.platform.lambda_api import identity, lambda_handler
from cyberbridge.platform.storage import Conflict, Workspace

ISSUER = "https://identity.example.my"
CONFIG = {"AWS_REGION": "ap-southeast-5", "CB_JWT_ISSUER": ISSUER, "CB_JWT_AUDIENCE": "platform",
          "CB_JWT_SCOPE": "workspace", "CB_DYNAMO_TABLE": "synthetic-table"}


def event(method="GET", path="/api/session"):
    return {"version": "2.0", "routeKey": "ANY /api/{proxy+}", "rawPath": path,
            "requestContext": {"http": {"method": method}, "authorizer": {"jwt": {
                "claims": {"iss": ISSUER, "sub": "synthetic-owner", "aud": "platform"}, "scopes": ["workspace"],
            }}}}


class ProductionTests(unittest.TestCase):
    def test_missing_or_wrong_region_configuration_fails_closed(self):
        for config in ({}, CONFIG | {"AWS_REGION": "ap-southeast-1"}, CONFIG | {"CB_JWT_SCOPE": ""}):
            with patch.dict(os.environ, config, clear=True), patch("cyberbridge.platform.lambda_api._production_platform") as store:
                self.assertEqual(503, lambda_handler(event(), None)["statusCode"])
                store.assert_not_called()

    def test_gateway_claims_are_required_and_not_read_from_headers(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch("cyberbridge.platform.lambda_api._production_platform") as store:
            for claims in ({}, {"iss": ISSUER, "sub": ""}, {"iss": ISSUER, "sub": "x", "aud": "elsewhere"}):
                data = event()
                data["requestContext"]["authorizer"]["jwt"]["claims"] = claims
                data["headers"] = {"x-actor-id": "dev-meranti", "authorization": "synthetic"}
                self.assertEqual(401, lambda_handler(data, None)["statusCode"])
            self.assertEqual(200, lambda_handler(event(), None)["statusCode"])
            self.assertEqual(404, lambda_handler(event("POST", "/api/dev/sign-in"), None)["statusCode"])
            store.assert_not_called()

    def test_subject_is_hashed_and_oversize_lambda_body_is_rejected_before_storage(self):
        data = event("POST", "/api/onboarding")
        actor = identity(data, ISSUER, "platform", "workspace")
        self.assertTrue(actor.startswith("actor-"))
        self.assertEqual(62, len(actor))
        data["body"] = "x" * 32_769
        with patch.dict(os.environ, CONFIG, clear=True), patch("cyberbridge.platform.lambda_api._production_platform") as store:
            self.assertEqual(413, lambda_handler(data, None)["statusCode"])
            store.assert_not_called()


class Cancelled(RuntimeError):
    response = {"Error": {"Code": "TransactionCanceledException"}}


class FakeDynamo:
    """Model the adapter's small DynamoDB request surface without credentials."""

    def __init__(self):
        self.items = {}
        self.writes = []

    @staticmethod
    def key(item):
        return item["pk"]["S"], item["sk"]["S"]

    def get_item(self, *, TableName, Key, ConsistentRead):
        assert ConsistentRead
        return deepcopy({"Item": self.items.get(self.key(Key), {})})

    def transact_get_items(self, *, TransactItems):
        return deepcopy({"Responses": [{"Item": self.items.get(self.key(item["Get"]["Key"]), {})} for item in TransactItems]})

    def transact_write_items(self, *, TransactItems):
        pending = self.items.copy()
        for step in TransactItems:
            if check := step.get("ConditionCheck"):
                current = self.items.get(self.key(check["Key"]), {})
                expected = check["ExpressionAttributeValues"]
                if current.get("active") != expected[":active"] or current.get("business_id") != expected[":business"]:
                    raise Cancelled
            else:
                put = step["Put"]
                item = put["Item"]
                key = self.key(item)
                existing = self.items.get(key)
                if put["ConditionExpression"] == "attribute_not_exists(pk)":
                    if existing:
                        raise Cancelled
                elif not existing or existing["revision"] != put["ExpressionAttributeValues"][":old"]:
                    raise Cancelled
                pending[key] = deepcopy(item)
        self.items = pending
        self.writes.append(TransactItems)
        return {}


class DynamoStoreTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeDynamo()
        self.store = DynamoStore(self.client, "synthetic-table")
        self.alpha = BusinessScope("alpha", "alice")
        self.beta = BusinessScope("beta", "bob")
        self.workspace = Workspace(BusinessProfile("alpha", "Synthetic Alpha", "Retail"))
        self.store.create(self.alpha, self.workspace)
        self.store.create(self.beta, Workspace(BusinessProfile("beta", "Synthetic Beta", "Retail")))

    def test_create_atomic_isolated_and_conditional(self):
        self.assertEqual(self.workspace, self.store.load(self.alpha).workspace)
        with self.assertRaises(AccessDenied):
            self.store.load(BusinessScope("alpha", "bob"))
        with self.assertRaises(Conflict):
            self.store.create(self.alpha, self.workspace)
        self.assertEqual(2, len(self.client.writes))

    def test_transaction_prevents_stale_writes_and_rechecks_membership(self):
        before = self.store.load(self.alpha)
        self.store.save(self.alpha, before, self.workspace)
        with self.assertRaises(Conflict):
            self.store.save(self.alpha, before, self.workspace)
        fresh = self.store.load(self.alpha)
        self.assertEqual(2, fresh.revision)
        self.client.items[("ACTOR#alice", "MEMBERSHIP")]["active"] = {"BOOL": False}
        with self.assertRaises(AccessDenied):
            self.store.save(self.alpha, fresh, self.workspace)
        self.assertEqual(3, len(self.client.writes))
