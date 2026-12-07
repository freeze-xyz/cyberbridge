"use strict";
// Guest access in a real browser: two fresh contexts (like incognito windows), no sign-in, all services, isolation.
// Needs CB_PLAYWRIGHT_MODULE and CB_CHROME. Starts examples/guest-e2e-server.py. No live AI and no external requests.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE || "playwright-core");
const root = path.resolve(__dirname, "..");
setTimeout(() => { console.log("FAIL: overall timeout"); process.exit(2); }, 240000).unref();
const ROUTES = ["dashboard", "secure", "verify", "recover", "assistant", "actions", "assets", "history", "settings",
                "assistant-receptionist", "knowledge", "reports"];
async function visitor(browser, address, viewport, label) {
  const context = await browser.newContext({viewport});
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [], offOrigin = new Set(), cognitoCalls = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) errors.push(message.text()); });
  page.on("request", request => {
    const url = new URL(request.url());
    if (url.origin !== address) offOrigin.add(url.origin);
    if (url.pathname.startsWith("/api/") && !url.pathname.startsWith("/api/guest/")) cognitoCalls.push(url.pathname);
  });
  await page.goto(`${address}/`);
  await page.waitForFunction(() => typeof state !== "undefined" && state.session?.authenticated === true && state.workspace);
  assert.equal(await page.locator('[data-event="cognito-sign-in"]').count(), 0, "no sign-in step");
  const business = await page.evaluate(() => state.workspace.profile.business_id);
  const rendered = [];
  for (const route of ROUTES) {
    await page.goto(`${address}/#${route}`);
    await page.waitForTimeout(200);
    const text = await page.locator("#main-content").innerText();
    assert.ok(text.trim().length > 40, `${label} ${route} renders`);
    assert.doesNotMatch(text, /Sign in to CyberBridge/, `${label} ${route} needs no sign-in`);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${label} ${route} overflow`);
    rendered.push(route);
  }
  const results = await page.evaluate(async () => {
    const questions = (await request("/api/secure")).secure.questionnaire.questions;
    const secure = await request("/api/secure/assessments", "POST", {request_id: crypto.randomUUID().replaceAll("-", ""),
      answers: Object.fromEntries(questions.map(q => [q.key, q.key === "mfa" ? "no" : "yes"]))});
    const verify = await request("/api/verify/investigations", "POST", {request_id: crypto.randomUUID().replaceAll("-", ""), kind: "message",
      asset_ids: ["onboard-email"], inputs: {sender: "updates@relay.example", identity: "supplier.example", subject: "Fictional review",
      message: "Please share your one-time code today.", trusted_domain: "supplier.example", reference: "Fictional"}});
    const recover = await request("/api/recover/incidents", "POST", {request_id: crypto.randomUUID().replaceAll("-", ""), category: "guided",
      description: "Fictional", asset_ids: [], finding_ids: [], exposures: ["credentials"], symptoms: ["login"], resources: ["admin"], occurred: "2026-12-07T11:30"});
    const explain = await request("/api/ai/explain", "POST", {module: "secure"});
    const reception = await request("/api/receptionist", "POST", {message: "We already paid RM5000 to a scammer", locale: "en"});
    const library = await request("/api/knowledge/search", "POST", {query: "backup"});
    const report = await request("/api/reports/summary", "POST", {locale: "en"});
    const scenario = await request("/api/ai/scenario", "POST", {module: "account_exposure", mode: "rule_based"});
    await request("/api/assets", "POST", {request_id: crypto.randomUUID().replaceAll("-", ""), label: `Private asset ${location.port}`, kind: "device"});
    return {issues: secure.secure.issues.length, reviews: verify.response.investigations.length, cases: recover.response.incidents.length,
            connections: explain.connections.length, urgent: reception.urgent, articles: library.articles.length,
            summary: !!report.executive_summary, scenario: scenario.baseline.status};
  });
  await page.reload();
  await page.waitForFunction(() => state.workspace);
  const sameAfterReload = await page.evaluate(() => state.workspace.profile.business_id);
  assert.equal(sameAfterReload, business, "a reload keeps the same guest workspace");
  assert.deepEqual(errors, []);
  assert.deepEqual([...offOrigin], []);
  assert.deepEqual(cognitoCalls, [], "guests never call Cognito-authorized routes");
  return {context, page, business, rendered, results};
}
(async () => {
  // CB_SITE runs the same checks against a deployed site (rule-based scenarios only, never live AI).
  const server = process.env.CB_SITE ? {kill() {}} :
    spawn(process.env.CB_PYTHON || "python", ["-B", path.join(root, "examples", "guest-e2e-server.py")], {cwd: root, windowsHide: true});
  const address = process.env.CB_SITE ? new URL(process.env.CB_SITE).origin : await new Promise((resolve, reject) => {
    server.stdout.on("data", chunk => { const url = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/)?.[0]; if (url) resolve(url); });
    server.once("exit", code => reject(new Error(`server exited ${code}`)));
  });
  const browser = await chromium.launch({executablePath: process.env.CB_CHROME || undefined, headless: true});
  try {
    const a = await visitor(browser, address, {width: 1440, height: 1000}, "desktop guest A");
    const b = await visitor(browser, address, {width: 390, height: 844}, "mobile guest B");
    assert.notEqual(a.business, b.business, "separate workspaces");
    const seenByB = await b.page.evaluate(() => request("/api/workspace"));
    const seenByA = await a.page.evaluate(() => request("/api/workspace"));
    assert.equal(seenByB.workspace.assets.filter(item => item.label.startsWith("Private asset")).length, 1);
    assert.equal(seenByA.workspace.assets.filter(item => item.label.startsWith("Private asset")).length, 1);
    const reportB = JSON.stringify(await b.page.evaluate(() => request("/api/reports/summary")));
    assert.equal((reportB.match(/Private asset/g) || []).length <= 1, true);
    const privateId = workspace => workspace.assets.find(item => item.label.startsWith("Private asset")).record_id;
    assert.notEqual(privateId(seenByA.workspace), privateId(seenByB.workspace), "guest B cannot see guest A's private asset");
    await a.page.goto(`${address}/#settings`);
    await a.page.getByRole("button", {name: /Sign out/}).first().click();
    await a.page.waitForFunction(business => typeof state !== "undefined" && state.workspace && state.workspace.profile.business_id !== business, a.business);
    console.log(`PASS desktop guest A: ${a.rendered.length} routes without sign-in; services ${JSON.stringify(a.results)}`);
    console.log(`PASS mobile guest B: ${b.rendered.length} routes without sign-in; services ${JSON.stringify(b.results)}`);
    console.log("PASS isolation: separate business IDs and data; reload keeps the workspace; sign-out starts a fresh guest workspace");
    await browser.close();
    server.kill();
    process.exit(0);
  } catch (error) {
    console.error(error);
    await browser.close();
    server.kill();
    process.exit(1);
  }
})();
