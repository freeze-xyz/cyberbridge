"use strict";
// Guest access in the approved frontend: no sign-in step, guest token routing, persistence, expiry and sign-out.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {test} = require("node:test");
const frontend = path.join(__dirname, "..", "frontend");
const SETTINGS = {mode: "production", cognitoDomain: "cyberbridge-beta-123456789012.auth.ap-southeast-5.amazoncognito.com",
  clientId: "syntheticclient1234567890", scope: "cyberbridge/workspace"};
function harness({start = "#home", stored = null, guestStatus = 200, expired = false} = {}) {
  const requests = [];
  const element = () => ({innerHTML: "", dataset: {}, classList: {toggle() {}, add() {}, remove() {}}, addEventListener() {}, querySelector: () => null,
    querySelectorAll: () => [], focus() {}, setAttribute() {}, removeAttribute() {}, getAttribute: () => null, closest: () => null});
  const app = element();
  const store = new Map(stored ? [["cb-guest", stored]] : []);
  let hash = start, issued = 0;
  const location = {search: "", origin: "https://d111111abcdef8.cloudfront.net", assign(url) { location.assigned = url; },
    reload() { location.reloaded = (location.reloaded || 0) + 1; },
    get hash() { return hash; }, set hash(value) { hash = `#${String(value).replace(/^#/, "")}`; }};
  const reply = (status, body, type = "application/json") => ({ok: status < 400, status, headers: {get: () => type}, json: async () => body, blob: async () => ({size: 1})});
  const sandbox = {
    console, Intl, URL, URLSearchParams, TextEncoder, Uint8Array, Promise, JSON, Date, setTimeout,
    crypto: crypto.webcrypto, btoa: text => Buffer.from(text, "binary").toString("base64"),
    location, history: {replaceState() {}},
    sessionStorage: {getItem: key => store.get(key) ?? null, setItem: (key, value) => store.set(key, String(value)), removeItem: key => store.delete(key)},
    localStorage: {getItem: () => null, setItem() {}},
    document: {documentElement: {dataset: {}}, querySelector: selector => selector === "#app" ? app : element(), querySelectorAll: () => [], createElement: element},
    window: {addEventListener() {}, scrollTo() {}},
    confirm: () => false,
    fetch: async (url, options = {}) => {
      requests.push({url, options});
      if (url === "/config.json") return reply(200, SETTINGS);
      if (url === "/api/guest/session" && options.method === "POST") {
        issued += 1;
        return guestStatus === 200 ? reply(200, {token: String.fromCharCode(96 + issued).repeat(43), guest: true}) : reply(guestStatus, {error: "Guest access is busy. Try again later."});
      }
      const token = options.headers?.["x-cyberbridge-guest"];
      if (!url.startsWith("/api/guest/")) return reply(401, {error: "Cognito route without token"});
      if (!token || expired && token === stored) return reply(401, {error: "The guest session has ended."});
      const inner = url.slice("/api/guest".length);
      if (inner === "/session") return reply(200, {authenticated: true, development: false, guest: true});
      if (inner === "/workspace") return reply(200, {workspace: {profile: {display_name: "Guest demo business", business_id: "business-x"}, assets: [], findings: [], actions: [], incidents: [], assessments: []}});
      if (inner === "/setup") return reply(200, {asset_kinds: ["device"], onboarding: {sector: [], size: [], platforms: [], email: [], cloud: [], accounts: [], backups: [], concerns: []}});
      if (inner === "/assistant") return reply(200, {live_synthetic: true});
      if (inner === "/secure") return reply(200, {secure: {issues: [], website_checks: [], captures: [], capture_guides: {}, incident_options: [], history: [], questionnaire: {questions: [], answers: []}}});
      if (inner === "/verify") return reply(200, {response: {investigations: [], incidents: [], options: {}}});
      if (inner === "/ai") return reply(200, {modules: ["secure"], live_synthetic: true, scenarios: {secure: "Fictional"}});
      return reply(200, {});
    },
  };
  sandbox.globalThis = sandbox;
  return {sandbox, requests, app, store, location};
}
async function run(options) {
  const context = harness(options);
  vm.createContext(context.sandbox);
  for (const name of ["auth.js", "specialists.js", "response.js", "assistant.js", "app.js"]) {
    vm.runInContext(fs.readFileSync(path.join(frontend, name), "utf8"), context.sandbox, {filename: name});
  }
  for (let turn = 0; turn < 60; turn += 1) await new Promise(resolve => setImmediate(resolve));
  return context;
}
test("a fresh visitor gets a guest workspace with no sign-in step", async () => {
  const context = await run();
  const urls = context.requests.map(item => item.url);
  assert.deepEqual(urls.slice(0, 3), ["/config.json", "/api/guest/session", "/api/guest/session"]);
  assert.equal(context.requests[1].options.method, "POST");
  assert.equal(context.requests[1].options.credentials, "omit");
  const api = context.requests.slice(2);
  assert.ok(api.length >= 4, "workspace data is loaded");
  for (const item of api) {
    assert.ok(item.url.startsWith("/api/guest/"), `${item.url} uses the guest route`);
    assert.equal(item.options.headers["x-cyberbridge-guest"], "a".repeat(43));
    assert.equal(item.options.headers.authorization, undefined, "no Cognito header for guests");
    assert.equal(item.options.credentials, "omit");
  }
  assert.ok(urls.includes("/api/guest/workspace"));
  assert.equal(context.sandbox.sessionStorage.getItem("cb-guest"), "a".repeat(43), "kept for this tab only");
  assert.equal(vm.runInContext("state.session.authenticated", context.sandbox), true);
  assert.equal(vm.runInContext("state.workspace.profile.display_name", context.sandbox), "Guest demo business");
  assert.doesNotMatch(context.app.innerHTML, /data-event="cognito-sign-in"/, "no mandatory sign-in");
});
test("a reload reuses the tab's guest workspace instead of creating a new one", async () => {
  const context = await run({stored: "s".repeat(43)});
  const posts = context.requests.filter(item => item.url === "/api/guest/session" && item.options.method === "POST");
  assert.equal(posts.length, 0);
  assert.equal(context.requests[1].options.headers["x-cyberbridge-guest"], "s".repeat(43));
});
test("an expired guest session is replaced automatically", async () => {
  const context = await run({stored: "z".repeat(43), expired: true});
  const posts = context.requests.filter(item => item.url === "/api/guest/session" && item.options.method === "POST");
  assert.equal(posts.length, 1);
  assert.equal(context.sandbox.sessionStorage.getItem("cb-guest"), "a".repeat(43));
  assert.equal(vm.runInContext("state.session.authenticated", context.sandbox), true);
});
test("a busy guest limit shows the error and makes no further API calls", async () => {
  const context = await run({guestStatus: 429});
  assert.deepEqual(context.requests.map(item => item.url), ["/config.json", "/api/guest/session"]);
  assert.match(vm.runInContext("state.failure", context.sandbox), /busy/);
  assert.equal(vm.runInContext("state.session.authenticated", context.sandbox), false);
});
test("opening #sign-in directly still offers Cognito and creates no guest", async () => {
  const context = await run({start: "#sign-in"});
  assert.deepEqual(context.requests.map(item => item.url), ["/config.json"]);
  assert.match(context.app.innerHTML, /data-event="cognito-sign-in"/);
});
test("sign-out ends the guest workspace and starts fresh on reload", async () => {
  const context = await run();
  vm.runInContext("clearGuest(); location.reload();", context.sandbox);
  assert.equal(context.sandbox.sessionStorage.getItem("cb-guest"), null);
  assert.equal(context.location.reloaded, 1);
  const app = fs.readFileSync(path.join(frontend, "app.js"), "utf8");
  assert.match(app, /action === "sign-out" && production\) \{\s*if \(guestToken\(\)\) \{ clearGuest\(\); location\.reload\(\); \}/);
});
test("Cognito tokens are never stored and the guest key holds only the guest token", async () => {
  const auth = fs.readFileSync(path.join(frontend, "auth.js"), "utf8");
  assert.doesNotMatch(auth, /localStorage/);
  const app = fs.readFileSync(path.join(frontend, "app.js"), "utf8");
  assert.equal((app.match(/sessionStorage\.setItem\(/g) || []).length, 1);
  assert.match(app, /sessionStorage\.setItem\(guestKey,result\.token\)/);
});
