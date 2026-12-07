"""Phase 6: REST API Cognito events, production configuration, tenant isolation and beta infrastructure."""
from datetime import UTC, datetime
import json
from pathlib import Path
import os
import re
import time
import unittest
from unittest.mock import patch
from cyberbridge.handler import lambda_handler as health_handler
from cyberbridge.platform.dynamo_store import DynamoStore
from cyberbridge.platform.lambda_api import identity, lambda_handler
from cyberbridge.platform.service import Platform
from test_platform import business
from test_production import FakeDynamo
ROOT = Path(__file__).resolve().parent.parent
POOL = "ap-southeast-5_SyntheticPool"
ISSUER = f"https://cognito-idp.ap-southeast-5.amazonaws.com/{POOL}"
CLIENT = "syntheticclient1234567890"
SCOPE = "cyberbridge/workspace"
CONFIG = {"AWS_REGION": "ap-southeast-5", "CB_JWT_ISSUER": ISSUER, "CB_JWT_AUDIENCE": CLIENT,
          "CB_JWT_SCOPE": SCOPE, "CB_DYNAMO_TABLE": "synthetic-table"}
def claims(subject="user-alpha", **overrides):
    """Claims as API Gateway copies them (all strings) after the user pool authorizer accepted an access token."""
    values = {"sub": subject, "iss": ISSUER, "client_id": CLIENT, "token_use": "access", "scope": f"openid {SCOPE}",
              "exp": str(int(time.time()) + 3600)}
    values.update(overrides)
    return {key: value for key, value in values.items() if value is not None}
def rest(method="GET", path="/api/session", body=None, token_claims=None, **extra):
    event = {"resource": "/api/{proxy+}", "path": path, "httpMethod": method,
             "headers": {"Content-Type": "application/json", "Authorization": "Bearer synthetic"},
             "requestContext": {"resourcePath": "/api/{proxy+}", "stage": "prod",
                                "authorizer": {"claims": claims() if token_claims is None else token_claims}},
             "body": None if body is None else json.dumps(body), "isBase64Encoded": False}
    event.update(extra)
    return event
def call(event, platform=None):
    with patch.dict(os.environ, CONFIG, clear=True), patch("cyberbridge.platform.lambda_api._production_platform",
                                                          return_value=platform or Platform(DynamoStore(FakeDynamo(), "t"))):
        response = lambda_handler(event, None)
    return response["statusCode"], (json.loads(response["body"]) if response.get("body") else {}), response
class RestEventTests(unittest.TestCase):
    def test_valid_cognito_access_token_claims_identify_one_hashed_actor(self):
        actor = identity(rest(), ISSUER, CLIENT, SCOPE)
        self.assertRegex(actor, r"^actor-[0-9a-f]{56}$")
        self.assertEqual(actor, identity(rest(), ISSUER, CLIENT, SCOPE))
        self.assertNotEqual(actor, identity(rest(token_claims=claims("user-beta")), ISSUER, CLIENT, SCOPE))
        self.assertEqual((200, {"authenticated": True, "development": False}), call(rest())[:2])
    def test_missing_wrong_or_unusable_claims_are_unauthorized(self):
        bad = {
            "no authorizer context": None,
            "empty claims": {},
            "id token": claims(token_use="id"),
            "no token use": claims(token_use=None),
            "missing scope": claims(scope="openid"),
            "lookalike scope": claims(scope="cyberbridge/workspace-admin"),
            "other client": claims(client_id="anotherclient123456"),
            "other issuer": claims(iss="https://cognito-idp.ap-southeast-5.amazonaws.com/ap-southeast-5_Other"),
            "empty subject": claims(sub=""),
            "scope not a string": claims(scope=["cyberbridge/workspace"]),
        }
        for name, token_claims in bad.items():
            event = rest(token_claims=token_claims or {})
            if token_claims is None:
                event["requestContext"].pop("authorizer")
            with self.subTest(name), patch("cyberbridge.platform.lambda_api._production_platform") as store:
                with patch.dict(os.environ, CONFIG, clear=True):
                    self.assertEqual(401, lambda_handler(event, None)["statusCode"])
                store.assert_not_called()
    def test_expired_tokens_are_refused_in_either_claim_format(self):
        past = int(time.time()) - 5
        formatted = datetime.fromtimestamp(past, UTC).strftime("%a %b %d %H:%M:%S UTC %Y")
        for exp in (str(past), formatted):
            with self.subTest(exp):
                self.assertEqual(401, call(rest(token_claims=claims(exp=exp)))[0])
        self.assertEqual(200, call(rest(token_claims=claims(exp="unreadable-format")))[0])
    def test_only_the_workspace_proxy_resource_is_accepted_and_headers_never_supply_identity(self):
        for override in ({"resource": "/health"}, {"resource": "/api"}, {"httpMethod": None}):
            with self.subTest(override):
                self.assertEqual(401, call(rest(**override))[0])
        spoof = rest(headers={"x-actor-id": "dev-meranti", "X-Business-Id": "business-other", "authorization": "x"})
        self.assertEqual(200, call(spoof)[0])
        self.assertEqual(404, call(rest("POST", "/api/dev/sign-in", {"account": "dev-meranti"}))[0])
        self.assertEqual(404, call(rest("GET", "/api/dev/session"))[0])
    def test_request_body_rules_survive_the_rest_event_shape(self):
        self.assertEqual(415, call(rest("POST", "/api/onboarding", body=business(), headers={"Content-Type": "text/plain"}))[0])
        self.assertEqual(200, call(rest("POST", "/api/onboarding", body=business(), headers={"content-TYPE": "application/json; charset=utf-8"}))[0])
        self.assertEqual(413, call({**rest("POST", "/api/onboarding"), "body": "x" * 32_769})[0])
        self.assertEqual(400, call({**rest("POST", "/api/onboarding"), "body": "[1]"})[0])
        self.assertEqual(400, call({**rest("POST", "/api/onboarding"), "body": "!!", "isBase64Encoded": True})[0])
    def test_responses_are_never_cacheable_and_carry_security_headers(self):
        _, _, response = call(rest())
        self.assertEqual("no-store", response["headers"]["cache-control"])
        self.assertEqual("nosniff", response["headers"]["x-content-type-options"])
        self.assertIn("max-age=", response["headers"]["strict-transport-security"])
    def test_health_function_accepts_rest_and_http_api_events_only_for_get_health(self):
        self.assertEqual(200, health_handler({"resource": "/health", "httpMethod": "GET"}, None)["statusCode"])
        self.assertEqual(200, health_handler({"version": "2.0", "routeKey": "GET /health"}, None)["statusCode"])
        for event in ({"resource": "/health", "httpMethod": "POST"}, {"resource": "/other", "httpMethod": "GET"}, None, {}):
            self.assertEqual(404, health_handler(event, None)["statusCode"])
class BetaTenantTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeDynamo()
        self.platform = Platform(DynamoStore(self.client, "synthetic-table"))
    def call(self, subject, method, path, body=None):
        return call(rest(method, path, body, token_claims=claims(subject)), self.platform)
    def test_two_invited_testers_get_separate_workspaces_and_cannot_cross_read(self):
        self.assertEqual(200, self.call("tester-a", "POST", "/api/onboarding", business("Synthetic Alpha"))[0])
        self.assertEqual(200, self.call("tester-b", "POST", "/api/onboarding", business("Synthetic Beta"))[0])
        _, alpha, _ = self.call("tester-a", "GET", "/api/workspace")
        _, beta, _ = self.call("tester-b", "GET", "/api/workspace")
        self.assertEqual("Synthetic Alpha", alpha["workspace"]["profile"]["display_name"])
        self.assertEqual("Synthetic Beta", beta["workspace"]["profile"]["display_name"])
        # Fixed onboarding record IDs repeat across tenants because every record is addressed inside its own business.
        self.assertEqual(200, self.call("tester-b", "PUT", "/api/assets/onboard-email", {"label": "Beta only", "kind": "email_service"})[0])
        _, alpha_after, _ = self.call("tester-a", "GET", "/api/workspace")
        self.assertEqual(alpha["workspace"]["assets"], alpha_after["workspace"]["assets"])
        self.assertNotIn("Beta only", json.dumps(alpha_after))
        added = self.call("tester-a", "POST", "/api/assets", {"request_id": "c" * 32, "label": "Alpha laptop", "kind": "device"})[1]
        private = next(asset["record_id"] for asset in added["workspace"]["assets"] if asset["label"] == "Alpha laptop")
        self.assertEqual(404, self.call("tester-b", "PUT", f"/api/assets/{private}", {"label": "Taken", "kind": "device"})[0])
        self.assertIn(self.call("tester-b", "DELETE", f"/api/assets/{private}", {})[0], (200, 404))  # Idempotent inside B only.
        _, alpha_final, _ = self.call("tester-a", "GET", "/api/workspace")
        self.assertIn("Alpha laptop", json.dumps(alpha_final))
        self.assertNotIn("Alpha laptop", json.dumps(self.call("tester-b", "GET", "/api/workspace")[1]))
        self.assertEqual(2, len([key for key in self.client.items if key[1] == "MEMBERSHIP"]))
    def test_client_supplied_business_or_actor_fields_never_change_scope(self):
        self.call("tester-a", "POST", "/api/onboarding", business("Synthetic Alpha"))
        self.call("tester-b", "POST", "/api/onboarding", business("Synthetic Beta"))
        alpha_business = next(item["business_id"]["S"] for key, item in self.client.items.items()
                              if key[1] == "MEMBERSHIP" and "business_id" in item)
        status, _, _ = self.call("tester-b", "POST", "/api/assets", {"label": "Injected", "kind": "device", "request_id": "r" * 32,
                                                                   "business_id": alpha_business, "actor_id": "tester-a"})
        self.assertEqual(400, status)
        _, alpha, _ = self.call("tester-a", "GET", "/api/workspace")
        self.assertNotIn("Injected", json.dumps(alpha))
    def test_a_revoked_membership_ends_access_immediately_even_with_a_valid_token(self):
        self.call("tester-a", "POST", "/api/onboarding", business())
        self.assertEqual(200, self.call("tester-a", "GET", "/api/workspace")[0])
        for key, item in self.client.items.items():
            if key[1] == "MEMBERSHIP":
                item["active"] = {"BOOL": False}
        self.assertIn(self.call("tester-a", "GET", "/api/workspace")[0], (403, 404))
        self.assertNotIn("Synthetic", json.dumps(self.call("tester-a", "GET", "/api/workspace")[1]))
    def test_evidence_upload_and_download_stay_disabled_in_production(self):
        self.call("tester-a", "POST", "/api/onboarding", business())
        upload = {"request_id": "a" * 32, "category": "mfa", "image": "AAAA", "redacted": True}
        self.assertEqual(404, self.call("tester-a", "POST", "/api/secure/evidence", upload)[0])
        self.assertEqual(404, self.call("tester-a", "GET", "/api/secure/evidence/image-" + "a" * 32)[0])
    def test_live_ai_stays_disabled_without_deployment_approval(self):
        self.call("tester-a", "POST", "/api/onboarding", business())
        self.assertEqual(200, self.call("tester-a", "GET", "/api/assistant")[0])
        status, body, _ = self.call("tester-a", "POST", "/api/assistant", {"mode": "live", "request_id": "b" * 32,
                                                                           "approved": True, "route": "secure"})
        self.assertGreaterEqual(status, 400)
        self.assertNotIn("bedrock-runtime", json.dumps(body))
class BetaInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = (ROOT / "template.yaml").read_text(encoding="utf-8")
    def block(self, name):
        match = re.search(rf"^  {name}:\n(?:    .*\n|\n)+", self.template, re.M)
        self.assertIsNotNone(match, name)
        return match[0]
    def test_uses_rest_api_with_cognito_authorizer_and_no_http_api(self):
        self.assertNotIn("AWS::Serverless::HttpApi", self.template)
        self.assertNotIn("AWS::ApiGatewayV2", self.template)
        self.assertEqual(1, self.template.count("Type: AWS::Serverless::Api"))
        api = self.block("BetaApi")
        for expected in ("DefaultAuthorizer: CognitoUsers", "UserPoolArn: !GetAtt UserPool.Arn", "AuthorizationScopes: [cyberbridge/workspace]",
                         "ThrottlingRateLimit: 10", "ThrottlingBurstLimit: 20", "Type: REGIONAL"):
            self.assertIn(expected, api)
        self.assertEqual(2, self.template.count("Authorizer: NONE"), "only the health and guest routes are public")
        self.assertIn("Path: /api/guest/{proxy+}", self.template)
        self.assertIn("Default: 'false'", self.template.split("EnableGuestAccess:")[1].split("GuestSessionsPerHour:")[0])
    def test_cognito_is_invite_only_with_code_flow_and_no_client_secret_or_implicit_flow(self):
        pool, client = self.block("UserPool"), self.block("UserPoolClient")
        self.assertIn("AllowAdminCreateUserOnly: true", pool)
        self.assertIn("MinimumLength: 12", pool)
        self.assertIn("AllowedOAuthFlows: [code]", client)
        self.assertNotIn("implicit", client.lower())
        self.assertIn("AllowedOAuthScopes: [cyberbridge/workspace]", client)
        self.assertIn("GenerateSecret: false", client)
        self.assertIn("EnableTokenRevocation: true", client)
        self.assertNotIn("ALLOW_USER_PASSWORD_AUTH", client)
    def test_website_bucket_is_private_and_reachable_only_through_this_distribution(self):
        bucket, policy = self.block("SiteBucket"), self.block("SiteBucketPolicy")
        for setting in ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls", "RestrictPublicBuckets"):
            self.assertIn(f"{setting}: true", bucket)
        self.assertIn("SSEAlgorithm: AES256", bucket)
        self.assertIn("Service: cloudfront.amazonaws.com", policy)
        self.assertIn("AWS:SourceArn", policy)
        self.assertNotIn("Principal: '*'\n            Action: s3:GetObject", policy)
        self.assertNotIn("WebsiteConfiguration", self.template)
        self.assertIn("OriginAccessControlOriginType: s3", self.block("SiteAccessControl"))
    def test_cloudfront_uses_https_and_never_caches_the_api(self):
        distribution = self.block("SiteDistribution")
        self.assertIn("ViewerProtocolPolicy: redirect-to-https", distribution)
        self.assertIn("PathPattern: /api/*", distribution)
        api = distribution[distribution.index("PathPattern"):]
        self.assertIn("CachePolicyId: 4135ea2d-6df8-44a3-9df3-4b5a84be39ad", api)
        self.assertIn("OriginRequestPolicyId: b689b0a8-53d0-40ab-baf2-68738e2966ac", api)
        self.assertIn("ViewerProtocolPolicy: https-only", api)
        self.assertIn("OriginPath: /prod", distribution)
        self.assertIn("PriceClass_100", distribution)
        headers = self.block("SiteHeaders")
        self.assertIn("script-src 'self'", headers)
        self.assertIn("frame-ancestors 'none'", headers)
        self.assertNotRegex(headers, r"script-src[^;]*(unsafe|https?:)")
    def test_least_privilege_and_no_bedrock_access_unless_the_pilot_is_enabled(self):
        self.assertIn("Default: 'false'", self.template.split("EnableSyntheticAi:")[1].split("AiFoundationModel:")[0])
        before_pilot = self.template.split("InvokeApprovedSyntheticInference")[0]
        self.assertNotIn("bedrock:", before_pilot)
        self.assertEqual(1, len(re.findall(r"^\s+Policies:", self.block("PlatformRole"), re.M)))
        for action in re.findall(r"Action:\s*\[?([^\n\]]+)", self.template):
            if action.strip() != "s3:*":  # The only wildcard is the Deny for insecure transport.
                self.assertNotRegex(action, r"(?<![\w:])\*|:\*")
        self.assertEqual(1, self.template.count("Action: s3:*"))
        self.assertLess(self.template.index("Effect: Deny"), self.template.index("Action: s3:*"))
        self.assertNotIn("Resource: '*'", self.template)
        self.assertNotIn("Resource: \"*\"", self.template)
        self.assertNotIn("dynamodb:Scan", self.template)
        self.assertNotIn("dynamodb:Query", self.template)
    def test_runtime_retention_region_and_data_settings(self):
        self.assertEqual(2, self.template.count("RetentionInDays: 14"))
        self.assertEqual(2, self.template.count("Runtime: python3.14"))
        self.assertIn("ap-southeast-5", self.template)
        self.assertIn("BillingMode: PAY_PER_REQUEST", self.template)
        self.assertIn("PointInTimeRecoveryEnabled: true", self.template)
        self.assertIn("DeletionPolicy: Retain", self.block("BusinessData"))
        env = self.block("PlatformFunction")
        self.assertIn("CB_JWT_AUDIENCE: !Ref UserPoolClient", env)
        self.assertNotIn("CB_DEV", env)
        self.assertNotIn("sqlite", env.lower())
    def test_deployment_files_keep_parameters_explicit_and_the_beta_regional(self):
        script = (ROOT / "scripts" / "deploy-beta.ps1").read_text(encoding="utf-8")
        self.assertIn("EnableSyntheticAi=false", script)
        self.assertIn("ap-southeast-5", script)
        self.assertNotIn("create-access-key", script)
        self.assertNotIn("bedrock-runtime", script.lower())
        self.assertNotIn("invoke-model", script.lower())
        config = (ROOT / "samconfig.toml").read_text(encoding="utf-8")
        self.assertIn('profile = "sandbox"', config)
        self.assertIn("EnableSyntheticAi=false", config)
class FrontendSourceTests(unittest.TestCase):
    def test_tokens_never_touch_persistent_storage_and_no_external_assets_are_used(self):
        auth = (ROOT / "frontend" / "auth.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage", auth)
        self.assertNotRegex(auth, r"sessionStorage\.setItem\([^)]*(token|access)", )
        self.assertIn("code_challenge_method", auth)
        self.assertNotIn("implicit", auth.lower())
        for name in ("index.html", "app.js", "assistant.js", "response.js", "auth.js"):
            text = (ROOT / "frontend" / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?:src|href)=[\"']https?://", name)
        index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertLess(index.index("/auth.js"), index.index("/app.js"))
        app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertNotRegex(app, r"localStorage\.setItem\((?!\"cb-theme\")")
    def test_development_server_serves_the_auth_module_but_never_a_production_config(self):
        from cyberbridge.dev_server import STATIC
        self.assertIn("/auth.js", STATIC)
        self.assertNotIn("/config.json", STATIC)
if __name__ == "__main__":
    unittest.main()
