"use strict";
// Offline checks of the production sign-in module and the real app.js under a stubbed browser. No network access.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {test} = require("node:test");
const frontend = path.join(__dirname, "..", "frontend");
const {create} = require(path.join(frontend, "auth.js"));
const SETTINGS = {mode: "production", cognitoDomain: "cyberbridge-beta-123456789012.auth.ap-southeast-5.amazoncognito.com",
  clientId: "syntheticclient1234567890", scope: "cyberbridge/workspace"};
const sha256url = text => crypto.createHash("sha256").update(text).digest("base64url");
function environment(search = "", now = () => 1_000_000) {
  const store = new Map();
  const calls = {assign: [], replace: [], fetch: []};
  const env = {
    now, crypto: crypto.webcrypto, calls, store,
    location: {origin: "https://d111111abcdef8.cloudfront.net", search, assign: url => calls.assign.push(url)},
    history: {replaceState: (...args) => calls.replace.push(args)},
    sessionStorage: {getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, String(value)),
      removeItem: key => store.delete(key)},
    reply: {ok: true, status: 200, body: {access_token: "synthetic.access.token", token_type: "Bearer", expires_in: 3600}},
    fetch: async (url, options) => { calls.fetch.push({url, options}); return {ok: env.reply.ok, status: env.reply.status, json: async () => env.reply.body}; },
  };
  return env;
}
test("configuration accepts only the Malaysia Cognito domain, a plain client ID and a safe scope", () => {
  const auth = create(environment());
  assert.equal(auth.configure(SETTINGS), true);
  for (const bad of [null, "text", {}, {...SETTINGS, mode: "development"},
    {...SETTINGS, cognitoDomain: "evil.example.com"},
    {...SETTINGS, cognitoDomain: "x.auth.us-east-1.amazoncognito.com"},
    {...SETTINGS, cognitoDomain: "x.auth.ap-southeast-5.amazoncognito.com.evil.example"},
    {...SETTINGS, cognitoDomain: "https://x.auth.ap-southeast-5.amazoncognito.com"},
    {...SETTINGS, clientId: "short"}, {...SETTINGS, clientId: "a b c d e f g h i j"},
    {...SETTINGS, scope: "a b"}, {...SETTINGS, scope: ""}]) {
    assert.equal(auth.configure(bad), false, JSON.stringify(bad));
    assert.equal(auth.enabled, false);
  }
});
test("sign-in redirects with code flow, S256 PKCE and a one-time state, keeping no token", async () => {
  const env = environment();
  const auth = create(env);
  auth.configure(SETTINGS);
  await auth.signIn();
  assert.equal(env.calls.assign.length, 1);
  const url = new URL(env.calls.assign[0]);
  assert.equal(url.origin, `https://${SETTINGS.cognitoDomain}`);
  assert.equal(url.pathname, "/oauth2/authorize");
  const query = Object.fromEntries(url.searchParams);
  assert.equal(query.response_type, "code");
  assert.equal(query.client_id, SETTINGS.clientId);
  assert.equal(query.redirect_uri, "https://d111111abcdef8.cloudfront.net/");
  assert.equal(query.scope, SETTINGS.scope);
  assert.equal(query.code_challenge_method, "S256");
  const pending = JSON.parse(env.store.get("cb-pkce"));
  assert.equal(query.code_challenge, sha256url(pending.verifier));
  assert.equal(query.state, pending.state);
  assert.ok(pending.verifier.length >= 43 && /^[A-Za-z0-9_-]+$/.test(pending.verifier));
  assert.equal(auth.token(), null);
});
test("a valid redirect exchanges the code once, strips the URL and keeps the token only in memory", async () => {
  const env = environment();
  const auth = create(env);
  auth.configure(SETTINGS);
  await auth.signIn();
  const pending = JSON.parse(env.store.get("cb-pkce"));
  env.location.search = `?code=synthetic-code&state=${pending.state}`;
  assert.equal(await auth.complete(), "signed-in");
  assert.equal(env.calls.fetch.length, 1);
  const {url, options} = env.calls.fetch[0];
  assert.equal(url, `https://${SETTINGS.cognitoDomain}/oauth2/token`);
  assert.equal(options.method, "POST");
  assert.equal(options.credentials, "omit");
  const form = Object.fromEntries(new URLSearchParams(options.body));
  assert.deepEqual(form, {grant_type: "authorization_code", client_id: SETTINGS.clientId, code: "synthetic-code",
    redirect_uri: "https://d111111abcdef8.cloudfront.net/", code_verifier: pending.verifier});
  assert.equal(auth.token(), "synthetic.access.token");
  assert.deepEqual(env.calls.replace.at(-1), [null, "", "https://d111111abcdef8.cloudfront.net/"]);
  assert.equal(env.store.size, 0, "PKCE values are deleted and the token is never stored");
  assert.equal(await auth.complete(), "failed", "a replayed redirect cannot reuse the verifier");
  assert.equal(env.calls.fetch.length, 1);
});
test("tampered, denied, stale or malformed redirects never call the token endpoint or yield a token", async () => {
  const cases = {
    "state mismatch": (env, pending) => { env.location.search = `?code=c&state=${pending.state}x`; },
    "no state": (env) => { env.location.search = "?code=c"; },
    "provider error": (env, pending) => { env.location.search = `?error=access_denied&state=${pending.state}`; },
    "empty code": (env, pending) => { env.location.search = `?code=&state=${pending.state}`; },
    "stale sign-in": (env, pending) => { env.location.search = `?code=c&state=${pending.state}`; env.clock.value += 601_000; },
  };
  for (const [name, mutate] of Object.entries(cases)) {
    const clock = {value: 1_000_000};
    const env = environment("", () => clock.value);
    env.clock = clock;
    const auth = create(env);
    auth.configure(SETTINGS);
    await auth.signIn();
    mutate(env, JSON.parse(env.store.get("cb-pkce")));
    assert.equal(await auth.complete(), "failed", name);
    assert.equal(env.calls.fetch.length, 0, name);
    assert.equal(auth.token(), null, name);
    assert.equal(env.store.size, 0, name);
  }
  const env = environment("?code=c&state=s");
  const auth = create(env);
  auth.configure(SETTINGS);
  assert.equal(await auth.complete(), "failed", "no pending sign-in");
  assert.equal(await create(environment("?code=c&state=s")).complete(), "none", "unconfigured sites ignore redirects");
});
test("bad token responses are rejected", async () => {
  const replies = [{ok: false, status: 400, body: {error: "invalid_grant"}},
    {ok: true, status: 200, body: {access_token: "", token_type: "Bearer", expires_in: 3600}},
    {ok: true, status: 200, body: {access_token: "t", token_type: "mac", expires_in: 3600}},
    {ok: true, status: 200, body: {access_token: "t", token_type: "Bearer", expires_in: 5}},
    {ok: true, status: 200, body: {access_token: "t", token_type: "Bearer"}}, {ok: true, status: 200, body: null}];
  for (const reply of replies) {
    const env = environment();
    const auth = create(env);
    auth.configure(SETTINGS);
    await auth.signIn();
    env.location.search = `?code=c&state=${JSON.parse(env.store.get("cb-pkce")).state}`;
    env.reply = reply;
    assert.equal(await auth.complete(), "failed", JSON.stringify(reply));
    assert.equal(auth.token(), null);
  }
});
test("tokens expire before the server lifetime ends and logout clears memory and uses the Cognito logout endpoint", async () => {
  const clock = {value: 1_000_000};
  const env = environment("", () => clock.value);
  const auth = create(env);
  auth.configure(SETTINGS);
  await auth.signIn();
  env.location.search = `?code=c&state=${JSON.parse(env.store.get("cb-pkce")).state}`;
  await auth.complete();
  clock.value += (3600 - 31) * 1000;
  assert.equal(auth.token(), "synthetic.access.token");
  clock.value += 2_000;
  assert.equal(auth.token(), null);
  assert.equal(auth.signedIn, false);
  env.reply.body.expires_in = 86_400;
  await auth.signIn();
  env.location.search = `?code=c&state=${JSON.parse(env.store.get("cb-pkce")).state}`;
  await auth.complete();
  clock.value += 3_600_000;
  assert.equal(auth.token(), null, "lifetime is capped at one hour");
  await auth.signIn();
  env.location.search = `?code=c&state=${JSON.parse(env.store.get("cb-pkce")).state}`;
  env.reply.body.expires_in = 3600;
  await auth.complete();
  assert.ok(auth.token());
  auth.signOut();
  assert.equal(auth.token(), null);
  assert.equal(env.store.size, 0);
  const logout = new URL(env.calls.assign.at(-1));
  assert.equal(logout.pathname, "/logout");
  assert.equal(logout.searchParams.get("client_id"), SETTINGS.clientId);
  assert.equal(logout.searchParams.get("logout_uri"), "https://d111111abcdef8.cloudfront.net/");
});
// ---- The real app.js under a stubbed browser.
function browser({config, token, session = {authenticated: true, development: false}, workspaceStatus = 200, start = "#sign-in",
                  guestStatus = 200, guestSessionStatus = 200}) {
  const requests = [];
  const element = () => ({innerHTML: "", dataset: {}, classList: {toggle() {}, add() {}, remove() {}}, addEventListener() {}, querySelector: () => null,
    querySelectorAll: () => [], focus() {}, setAttribute() {}, removeAttribute() {}, getAttribute: () => null, closest: () => null});
  const app = element();
  const skip = element();
  const store = new Map();
  const handlers = {};
  let hash = start;
  let guestIssued = 0;
  const location = {search: "", origin: "https://d111111abcdef8.cloudfront.net", assign(url) { location.assigned = url; },
    reload() { location.reloaded = (location.reloaded || 0) + 1; },
    get hash() { return hash; }, set hash(value) { hash = `#${String(value).replace(/^#/, "")}`; }};
  const sandbox = {
    console, Intl, URL, URLSearchParams, TextEncoder, Uint8Array, Promise, JSON, Date, setTimeout,
    crypto: crypto.webcrypto, btoa: text => Buffer.from(text, "binary").toString("base64"),
    location, history: {replaceState(...args) { location.search = ""; }},
    sessionStorage: {getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, String(value)), removeItem: key => store.delete(key)},
    localStorage: {getItem: () => null, setItem() {}},
    document: {documentElement: {dataset: {}}, querySelector: selector => selector === "#app" ? app : selector === ".skip" ? skip : element(),
      querySelectorAll: () => [], createElement: element},
    window: {addEventListener: (name, handler) => { handlers[name] = handler; }, scrollTo() {}},
    confirm: () => false,
    fetch: async (url, options = {}) => {
      requests.push({url, options});
      const reply = (status, body, type = "application/json") => ({ok: status < 400, status, headers: {get: () => type}, json: async () => body,
        blob: async () => ({size: 1})});
      if (url === "/config.json") return config ? reply(200, config) : reply(404, {error: "missing"}, "text/html");
      if (url === "/api/guest/session" && options.method === "POST") {
        guestIssued += 1;
        return guestStatus === 200 ? reply(200, {token: `${String.fromCharCode(96 + guestIssued)}`.repeat(43), guest: true}) : reply(guestStatus, {error: "Guest access is busy. Try again later."});
      }
      if (url === "/api/guest/session") {
        const valid = options.headers?.["x-cyberbridge-guest"] && !(guestSessionStatus === 401 && options.headers["x-cyberbridge-guest"].startsWith("z"));
        return valid ? reply(200, {authenticated: true, development: false, guest: true}) : reply(401, {error: "ended"});
      }
      if (url.startsWith("/api/guest/")) url = `/api/${url.slice(11)}`;
      if (url.endsWith("/oauth2/token")) return reply(200, {access_token: token, token_type: "Bearer", expires_in: 3600});
      if (url === "/api/session") return reply(200, session);
      if (url === "/api/workspace") return reply(workspaceStatus, {workspace: null});
      if (url === "/api/setup") return reply(200, {asset_kinds: ["device"], onboarding: {sector: [], size: [], platforms: [], email: [], cloud: [], accounts: [], backups: [], concerns: []}});
      if (url === "/api/assistant") return reply(200, {live: false});
      if (url.startsWith("/api/assistant/fixture/")) return reply(200, {}, "image/png");
      return reply(404, {error: "unexpected"});
    },
  };
  sandbox.globalThis = sandbox;
  return {sandbox, requests, app, store, location};
}
async function load(setup) {
  const context = browser(setup);
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 40; turn += 1) await new Promise(resolve => setImmediate(resolve));
  return context;
}
test("app.js without a production config stays in local development mode and sends no bearer token", async () => {
  const {requests} = await load({config: null, session: {authenticated: false, development: true, accounts: {a: "Alpha"}}});
  assert.deepEqual(requests.map(item => item.url).slice(0, 2), ["/config.json", "/api/session"]);
  assert.equal(requests[1].options.credentials, "same-origin");
  assert.equal(requests[1].options.headers.authorization, undefined);
});
test("production app.js makes no API call without a token and offers the Cognito sign-in", async () => {
  const {requests, app} = await load({config: SETTINGS});
  assert.deepEqual(requests.map(item => item.url), ["/config.json"]);
  assert.match(app.innerHTML, /data-event="cognito-sign-in"/);
  assert.match(app.innerHTML, /invite-only/);
  assert.doesNotMatch(app.innerHTML, /dev\/sign-in|data-event="sign-in"/);
});
test("after the redirect production app.js sends the bearer token, omits cookies and loads the workspace", async () => {
  const setup = {config: SETTINGS, token: "synthetic.access.token"};
  const context = browser(setup);
  context.store.set("cb-pkce", JSON.stringify({verifier: "v".repeat(64), state: "known-state", created: Date.now()}));
  context.location.search = "?code=synthetic-code&state=known-state";
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 60; turn += 1) await new Promise(resolve => setImmediate(resolve));
  const urls = context.requests.map(item => item.url);
  assert.deepEqual(urls.slice(0, 2), ["/config.json", `https://${SETTINGS.cognitoDomain}/oauth2/token`]);
  const api = context.requests.filter(item => item.url.startsWith("/api/"));
  assert.deepEqual(api.map(item => item.url).sort(), ["/api/ai", "/api/assistant", "/api/session", "/api/setup", "/api/workspace"]);
  for (const item of api) {
    assert.equal(item.options.headers.authorization, "Bearer synthetic.access.token", item.url);
    assert.equal(item.options.credentials, "omit", item.url);
    assert.equal(item.options.cache, "no-store", item.url);
  }
  assert.equal(context.store.size, 0, "nothing sensitive is left in browser storage");
  assert.match(context.app.innerHTML, /Business workspace|Set up your business|Business name/);
  assert.doesNotMatch(context.app.innerHTML, /synthetic\.access\.token/);
});
test("an invalid redirect shows a sign-in failure and never reaches the API", async () => {
  const context = browser({config: SETTINGS, token: "unused"});
  context.store.set("cb-pkce", JSON.stringify({verifier: "v".repeat(64), state: "known-state", created: Date.now()}));
  context.location.search = "?code=synthetic-code&state=forged";
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 40; turn += 1) await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(context.requests.map(item => item.url), ["/config.json"]);
  assert.match(context.app.innerHTML, /Sign-in did not complete/);
  assert.match(context.app.innerHTML, /data-event="cognito-sign-in"/);
});
test("an expired or rejected token ends the production session and returns to sign-in", async () => {
  const context = browser({config: SETTINGS, token: "synthetic.access.token", workspaceStatus: 401});
  context.store.set("cb-pkce", JSON.stringify({verifier: "v".repeat(64), state: "known-state", created: Date.now()}));
  context.location.search = "?code=synthetic-code&state=known-state";
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 60; turn += 1) await new Promise(resolve => setImmediate(resolve));
  assert.match(context.app.innerHTML, /data-event="cognito-sign-in"/);
  assert.equal(context.location.hash, "#sign-in");
});
test("protected images and downloads travel with the bearer token and become short-lived blob URLs", async () => {
  const context = browser({config: SETTINGS, token: "synthetic.access.token"});
  context.store.set("cb-pkce", JSON.stringify({verifier: "v".repeat(64), state: "known-state", created: Date.now()}));
  context.location.search = "?code=synthetic-code&state=known-state";
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 60; turn += 1) await new Promise(resolve => setImmediate(resolve));
  const revoked = [];
  context.sandbox.URL = {createObjectURL: () => `blob:synthetic-${revoked.length}`, revokeObjectURL: value => revoked.push(value)};
  context.sandbox.image = {dataset: {}, src: "", removeAttribute() {}};
  await vm.runInContext('showFixture(image, "mfa")', context.sandbox);
  await vm.runInContext('showFixture(image, "mfa")', context.sandbox);
  const fetched = context.requests.filter(item => item.url === "/api/assistant/fixture/mfa");
  assert.equal(fetched.length, 2);
  for (const item of fetched) {
    assert.equal(item.options.headers.authorization, "Bearer synthetic.access.token");
    assert.equal(item.options.headers.accept, "image/png");
    assert.equal(item.options.credentials, "omit");
  }
  assert.equal(context.sandbox.image.src, "blob:synthetic-0");
  assert.deepEqual(revoked, ["blob:synthetic-0"], "the earlier object URL is released");
  const html = fs.readFileSync(path.join(frontend, "assistant.js"), "utf8");
  assert.match(html, /\$\{production \? "" : ` src=/, "production markup carries no direct image URL");
  const app = fs.readFileSync(path.join(frontend, "app.js"), "utf8");
  assert.doesNotMatch(app, /href="\/api\/secure\/evidence/, "downloads use authorized fetches, not bare links");
});
test("the website assessment panel escapes every value and labels provenance and limits", async () => {
  const {sandbox} = await load({config: null, session: {authenticated: false, development: true, accounts: {}}});
  sandbox.result = {score: 42, band: "elevated", confidence: "indicative", coverage: {assessed: 15, total: 15},
    comparison: {previous_profile: "before", score_change: -20, resolved: ["HSTS"], persisting: [], new: ["<img src=x onerror=alert(1)>"]},
    self_reported: {answer: "yes", differs: true, note: "Observed results and self-reported answers are kept separate."},
    findings: [{check: "<script>bad()</script>", observation: "o", remediation: "r", priority: "high",
                owasp: [{id: "A02", title: "Security Misconfiguration"}]}],
    owasp: {assessed: ["A02", "A04"], not_assessed: ["A03", "A05"]}, statement: "This is not a penetration test."};
  const html = vm.runInContext("websiteAssessment(result)", sandbox);
  assert.doesNotMatch(html, /<script>|<img src=x/);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /42\/100/);
  assert.match(html, /A02:2025 Security Misconfiguration · Observed/);
  assert.match(html, /Self-reported website protection/);
  assert.match(html, /Not assessed: A03, A05/);
  assert.match(html, /not a penetration test/);
  assert.equal(vm.runInContext("websiteAssessment(null)", sandbox), "");
});
test("specialist results escape model text, keep emergency steps and label practice evidence", async () => {
  const {sandbox} = await load({config: null, session: {authenticated: false, development: true, accounts: {}}});
  sandbox.result = {status: "requires_review", emergency: ["Call your bank <b>now</b>"], policy: "",
    sections: {evidence_interpretation: [{statement: "<img src=x onerror=alert(1)>", uncertainty: "limited",
      evidence: [{source_provenance: "controlled_demo"}]}], business_impact: [], contextual_risk: [{statement: "Linked risk",
      uncertainty: "insufficient", evidence: [{source_provenance: "self_reported"}, {source_provenance: "observed"}]}], recommendations: []}};
  const html = vm.runInContext("specialistResult(result)", sandbox);
  assert.doesNotMatch(html, /<img src=x|<b>now/);
  assert.match(html, /Act now/);
  assert.match(html, /Practice website, not your site/);
  assert.match(html, /Self-reported, Observed/);
  assert.match(html, /Insufficient evidence/);
  assert.match(html, /Requires human review/);
  assert.match(html, /Model-generated reasoning \(synthetic scenario\)/);
  sandbox.guidance = {label: "From the controlled demonstration. These are practice results, not observations of your website.",
    steps: [{check: "HSTS", owasp: ["A04"], remediation: "<script>x</script>"}]};
  const box = vm.runInContext("websiteGuidance(guidance)", sandbox);
  assert.match(box, /not observations of your website/);
  assert.doesNotMatch(box, /<script>x/);
  vm.runInContext('state.specialistInfo = {live_synthetic: false, modules: ["secure"], scenarios: {secure: "Fictional clinic"}}', sandbox);
  const form = vm.runInContext("scenarioPanel()", sandbox);
  assert.doesNotMatch(form, /name="approved"/, "no consent box while live AI is disabled");
  assert.match(form, /Live model reasoning is not enabled/);
});