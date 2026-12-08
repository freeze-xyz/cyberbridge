"use strict";
// Integrated release check: real frontend + real backend (examples/release-preview-server.py --mock-bedrock).
// Env: CB_PLAYWRIGHT_MODULE, CB_CHROME, CB_LOCAL_PREVIEW (http://127.0.0.1:PORT), CB_OUTPUT (screenshot folder).
// The model is the harness's generic mock. No network beyond loopback, no AWS, no Bedrock.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE);
const origin = process.env.CB_LOCAL_PREVIEW;
const output = process.env.CB_OUTPUT;
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
fs.mkdirSync(output,{recursive:true});
setTimeout(() => { console.log("FAIL: overall timeout"); process.exit(2); },300000).unref();
const named = (page,name) => page.getByRole("button",{name,exact:true}).first();
const shoot = (page,name) => page.screenshot({path:path.join(output,name),animations:"disabled",fullPage:true});
const control = body => fetch(`${origin}/__test/bedrock`,{method:"POST",body:JSON.stringify(body)}).then(r => r.json());
const api = (page,url,method = "GET",data) => page.evaluate(([u,m,d]) => request(u,m,d),[url,method,data]);
const FALSE_CLAIM = /\b(?:is|was|has been|are|now)\s+(?:independently\s+)?verified\b|verified safe|confirmed fraud|I have (?:reset|changed|blocked|reported)/i;

async function visitor(browser,viewport,label) {
  const context = await browser.newContext({viewport,reducedMotion:"reduce"});
  await context.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [], writes = [];
  page.on("pageerror",error => errors.push(error.message));
  page.on("request",request => { if (["POST","PATCH","PUT","DELETE"].includes(request.method())) writes.push(new URL(request.url()).pathname); });
  await page.goto(`${origin}/#conversation`);
  await page.getByRole("heading",{name:"Business security conversation"}).waitFor();
  await page.getByText("AI available with consent",{exact:true}).waitFor();
  return {context,page,errors,writes,label};
}

async function send(page,message,{consent = true,artifact,fields = {},checks = {}} = {}) {
  const before = await page.locator(".conversation-exchange").count();
  await page.locator("[data-chat-form=message] [name=question]").fill(message);
  if (artifact) {
    await page.locator('[data-chat-panel="evidence"] summary').click();
    await page.locator("[data-chat-artifact]").selectOption(artifact);
    for (const [name,value] of Object.entries(fields)) await page.locator(`[name=${name}]`).fill(value);
    for (const name of Object.keys(checks)) await page.locator(`[name=${name}]`).check();
    await page.locator('[data-chat-action="use-evidence"]').click();
  }
  if (consent) {
    await page.locator('[data-chat-panel="consent"] summary').click();
    await page.locator('[name="consent"]').check();
    await page.locator('[data-chat-action="use-consent"]').click();
  }
  await page.locator("[data-chat-form=message] button[type=submit]").click();
  await page.waitForFunction(count => document.querySelectorAll(".conversation-exchange").length > count && !document.querySelector(".cb-chat-main [role=status].notice"),before);
  const turn = page.locator(".conversation-exchange").last();
  for (const disclosure of await turn.locator(".cb-chat-tool summary").all()) await disclosure.click();
  return turn;
}

async function primaryScenario(browser) {
  const v = await visitor(browser,{width:1440,height:1000},"desktop");
  const {page} = v;
  // Fictional setup: the business already answered the Secure check and reported no second sign-in step.
  const questions = (await api(page,"/api/secure")).secure.questionnaire.questions;
  await api(page,"/api/secure/assessments","POST",{request_id:crypto.randomUUID().replaceAll("-",""),
    answers:Object.fromEntries(questions.map(q => [q.key,q.key === "mfa" ? "no" : "yes"]))});
  await shoot(page,"01-conversation-desktop.png");

  const turn = await send(page,"Our supplier emailed new bank details and I typed our email password into the link https://pay-supp1ier.example/login. What do we do?",
    {artifact:"message",fields:{sender:"ap@pay-supp1ier.example",subject:"Urgent bank update",trusted_domain:"supplier.example",
      body:"Update our bank account today. Enter your email password to confirm."}});
  const text = await turn.innerText();
  assert.equal(await page.evaluate(() => {
    const dock = document.querySelector(".cb-chat-dock").getBoundingClientRect();
    return dock.top >= 0 && dock.bottom <= innerHeight && scrollY === 0 && document.querySelector(".app-shell").scrollTop === 0;
  }),true,"expanding a long evidence result keeps the desktop composer in view");
  // 1. Emergency guidance first, code-owned.
  assert.match(text,/What to do now[\s\S]*change the password[\s\S]*AI-generated response/);
  // 2-4. Real tool runs and observed indicators with limitations, then the contextual solution.
  for (const heading of ["Verify · message review · Completed","Verify · link structure · Completed","Recover · triage · Completed","Business records read · Completed"])
    assert.ok(text.includes(heading),heading);
  assert.match(text,/Observed indicators[\s\S]*Sender domain differs from the known domain/);
  assert.match(text,/destination, reputation, redirects and page content were not checked/);
  assert.match(text,/this looks like Business email or account compromise/);
  assert.match(text,/Your records show a gap in mfa/);
  assert.match(text,/Redacted by the service · link × 1/);
  assert.match(text,/You\s*[^\n]*\[link a1\]/i,"the stored, redacted text is what the transcript shows");
  // 5. No write before confirmation.
  assert.equal((await api(page,"/api/recover")).response.incidents.length,0);
  await shoot(page,"02-investigation-desktop.png");
  const card = page.locator("[data-chat-server-card]").filter({hasText:"Save incident plan: Business email or account compromise"});
  await card.getByRole("button",{name:"Confirm action"}).click();
  await page.locator("[data-chat-incident]").waitFor();
  const incidents = (await api(page,"/api/recover")).response.incidents;
  assert.equal(incidents.length,1);
  // 6. No duplicate: confirming the same card again returns already_done.
  const conversation = (await api(page,"/api/chat/conversations")).current;
  const done = conversation.cards.find(item => item.type === "create_incident");
  const again = await api(page,`/api/chat/conversations/${conversation.conversation_id}/cards/${done.card_id}/confirm`,"POST",
    {request_id:crypto.randomUUID().replaceAll("-","")});
  assert.equal(again.result,"already_done");
  assert.equal((await api(page,"/api/recover")).response.incidents.length,1);
  // 7-9. Action progress and Secure reassessment in a second turn.
  const second = await send(page,"Step one is done and we turned on 2-step verification.");
  assert.match(await second.innerText(),/Proposed progress update · Completed[\s\S]*Proposed Secure reassessment · Completed/);
  const update = page.locator("[data-chat-server-card]").filter({hasText:"Mark as done: Secure the affected account"});
  await update.getByRole("button",{name:"Confirm action"}).click();
  await page.getByText("1 / 3 reported complete",{exact:true}).waitFor();
  const reassess = page.locator("[data-chat-server-card]").filter({hasText:"Record your updated Secure answers"});
  assert.equal(await reassess.count(),1,"the newer reassessment superseded the follow-up");
  assert.equal(await reassess.locator("select[name=mfa]").inputValue(),"yes");
  await shoot(page,"03-actions-desktop.png");
  await reassess.getByText("Review reassessment answers",{exact:true}).click();
  await reassess.getByRole("button",{name:"Confirm action"}).click();
  await page.getByText("Action confirmed.",{exact:true}).waitFor();
  const mfa = (await api(page,"/api/secure")).secure.issues.find(item => item.key === "mfa");
  assert.deepEqual([mfa.status,mfa.provenance],["user_reported_resolved","self_reported"]);
  // 10. Evidence-linked report without verification claims.
  await named(page,"Preview security report").click();
  const sheet = page.locator("[data-chat-report] .report-sheet");
  await sheet.waitFor();
  const report = await sheet.innerText();
  assert.match(report,/Nothing in this report has been independently verified/);
  assert.match(report,/Conversation evidence links[\s\S]*Recover incident/);
  assert.match(report,/Business email or account compromise/);
  await shoot(page,"04-report-desktop.png");
  await page.emulateMedia({media:"print"});
  assert.equal(await sheet.isVisible(),true);
  assert.equal(await page.locator("[data-chat-form=message]").isVisible(),false);
  await page.pdf({path:path.join(output,"report-print.pdf"),preferCSSPageSize:true});
  await page.emulateMedia({media:"screen"});
  assert.doesNotMatch((await page.locator("#main-content").innerText()).replace(/Nothing in this report has been independently verified/g,""),FALSE_CLAIM);
  // Guest reload and conversation continuity.
  const business = await page.evaluate(() => state.workspace.profile.business_id);
  await page.reload();
  await page.getByRole("heading",{name:"Business security conversation"}).waitFor();
  await page.waitForFunction(() => document.querySelectorAll(".conversation-exchange").length === 2);
  assert.equal(await page.evaluate(() => state.workspace.profile.business_id),business);
  await page.locator("[data-chat-incident]").waitFor();
  assert.equal(await page.locator("[data-chat-server-card]").count(),0,"no pending cards after confirmation");
  console.log("PASS primary scenario: emergency first, 4 real tools, contextual solution, no write before confirmation, 1 incident (repeat confirm already_done), progress 1/3, self-reported reassessment, evidence-linked report, reload continuity");
  return {...v,conversation:conversation.conversation_id,card:done.card_id,business};
}

async function fallbacks(page) {
  await named(page,"New conversation").click();
  // Rule-based when consent is not given, still with tools and emergency guidance.
  let turn = await send(page,"We shared our password with a fake page",{consent:false});
  assert.match(await turn.innerText(),/What to do now[\s\S]*Rule-based response[\s\S]*AI not used because consent was not given[\s\S]*Recover · triage · Completed/);
  // Provider failure: one attempt, not retried, labelled.
  const before = (await control({})).calls;
  await control({mode:"fail"});
  turn = await send(page,"We shared our password with a fake page again");
  assert.match(await turn.innerText(),/Rule-based response[\s\S]*did not respond; it was not retried/);
  assert.equal((await control({mode:"normal"})).calls,before + 1);
  // Unsafe model text never reaches the page.
  await control({mode:"unsafe"});
  turn = await send(page,"Is our account safe now that we shared a password?");
  assert.match(await turn.innerText(),/Rule-based response[\s\S]*did not pass safety checks/);
  assert.doesNotMatch(await page.locator("#main-content").innerText(),/verified safe/);
  await control({mode:"normal"});
  // Allowance exhaustion: the consent box disappears and turns are labelled as limited.
  await control({per_workspace:1});
  await page.reload();
  await page.getByText(/Rule-based guidance · AI allowance used up/).waitFor();
  assert.equal(await page.locator('[data-chat-panel="consent"]').count(),0);
  turn = await send(page,"We shared our password",{consent:false});
  assert.match(await turn.innerText(),/Rule-based response[\s\S]*AI allowance used up/);
  await control({per_workspace:8});
  console.log("PASS fallbacks: no consent, provider failure (1 call, no retry), unsafe output rejected, allowance exhaustion labelled");
}

async function ransomwareMalay(browser,primary) {
  const v = await visitor(browser,{width:390,height:844},"mobile");
  const {page} = v;
  assert.notEqual(await page.evaluate(() => state.workspace.profile.business_id),primary.business);
  // Isolation: another guest cannot read, write to or confirm the first guest's conversation.
  for (const [url,method,data] of [[`/api/chat/conversations/${primary.conversation}`,"GET"],
    [`/api/chat/conversations/${primary.conversation}/turns`,"POST",{request_id:"b".repeat(32),message:"hi"}],
    [`/api/chat/conversations/${primary.conversation}/cards/${primary.card}/confirm`,"POST",{request_id:"c".repeat(32)}]]) {
    const status = await page.evaluate(async ([u,m,d]) => { try { await request(u,m,d); return 200; } catch (error) { return error.status; } },[url,method,data]);
    assert.equal(status,404,url);
  }
  assert.equal((await api(page,"/api/chat/conversations")).current,null);
  await page.getByLabel("Language / Bahasa").selectOption("ms");
  await page.getByRole("heading",{name:"Perbualan keselamatan perniagaan"}).waitFor();
  const turn = await send(page,"Semua fail kami disulitkan dan ada nota tebusan pada komputer kedai");
  const text = await turn.innerText();
  assert.match(text,/Tindakan segera[\s\S]*mengasingkan peranti/);
  assert.match(text,/Recover · triaj · Selesai/);
  assert.match(text,/Suspected ransomware/);
  assert.ok(await page.locator("[data-chat-server-card]").filter({hasText:"Simpan pelan insiden: Suspected ransomware"}).count());
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
  await shoot(page,"05-ransomware-mobile-ms.png");
  assert.deepEqual(v.errors,[]);
  await v.context.close();
  console.log("PASS scenario 2 (Malay ransomware, 390px): isolation 404 x3, Malay emergency, ransomware triage and card, no overflow");
}

async function invoiceOnly(browser) {
  const v = await visitor(browser,{width:1280,height:900},"desktop-2");
  const {page} = v;
  const turn = await send(page,"Our supplier sent an invoice with a different bank. Can you compare it with the last one?",
    {artifact:"invoice",fields:{previous_bank:"Fictional Bank A",incoming_bank:"Fictional Bank B",previous_amount:"1900",incoming_amount:"1900",
      previous_reference:"INV-1001",incoming_reference:"INV-1002"},checks:{reference_confirmed:true}});
  const text = await turn.innerText();
  assert.match(text,/Verify · invoice comparison · Completed[\s\S]*Bank changed/);
  assert.match(text,/Bank · changed/);
  assert.doesNotMatch(text,/What to do now/,"no emergency for an unpaid invoice question");
  assert.equal(await page.locator("[data-chat-server-card]").count(),0,"no incident proposed without a reported exposure");
  assert.equal((await api(page,"/api/recover")).response.incidents.length,0);
  await shoot(page,"06-invoice-desktop.png");
  assert.deepEqual(v.errors,[]);
  await v.context.close();
  console.log("PASS scenario 3 (invoice comparison only): observed field change, no emergency, no card, no incident");
}

async function usability(browser) {
  const {page,context,writes,errors} = await visitor(browser,{width:1440,height:900},"usability");
  const question = page.getByRole("textbox",{name:"What happened?"});
  await page.getByRole("heading",{name:"How can we help protect your business?",exact:true}).waitFor();
  await shoot(page,"07-welcome-desktop.png");
  const startingWrites = writes.length;
  const startingCalls = (await control({})).calls;
  for (const [mode,prompt] of [
    ["Secure","Help me improve my website security."],
    ["Verify","Compare supplier payment details."],
    ["Recover","I cannot access my business files."],
  ]) {
    await page.getByRole("navigation",{name:"Workspace"}).getByRole("link",{name:mode,exact:true}).click();
    await page.getByRole("heading",{name:mode,exact:true}).waitFor();
    assert.equal(await page.locator("#assessment,#verify-report,#incident-report").count(),0);
    await named(page,prompt).click();
    assert.equal(await question.inputValue(),prompt);
    assert.equal(writes.length,startingWrites);
  }
  assert.equal((await control({})).calls,startingCalls);
  await page.getByRole("link",{name:"All topics",exact:true}).click();
  await named(page,"New conversation").click();
  await page.getByRole("heading",{name:"How can we help protect your business?",exact:true}).waitFor();
  assert.equal(await question.inputValue(),"");
  await question.fill("Can you scan my business website");
  await question.press("Shift+Enter");
  assert.match(await question.inputValue(),/\n/);
  assert.equal(writes.length,startingWrites);

  let release;
  const inFlight = new Promise(resolve => { release = resolve; });
  await page.route("**/api/guest/chat/conversations/*/turns",async route => {
    assert.equal(route.request().postDataJSON().consent,false);
    await inFlight;
    const response = await route.fetch();
    const turn = await response.json();
    // Renderer-only test. The real backend rejects markup before AI text is returned.
    turn.blocks[0].text = "## First step\n**Check the source**\n- Use a trusted contact\n1. Save evidence\n<img src=x onerror=alert(1)>\n<script>window.executed=true</script>\n[unsafe](javascript:alert(1))";
    turn.follow_up = {question:"Who can confirm the source?",options:["I can ask my provider"]};
    await route.fulfill({response,json:turn});
  },{times:1});
  await question.press("Enter");
  await page.getByRole("status").filter({hasText:"Working on your request"}).waitFor();
  assert.equal(await named(page,"Send message").isDisabled(),true);
  release();
  const reply = page.locator(".cb-chat-reply").last();
  await reply.getByRole("heading",{name:"First step"}).waitFor();
  assert.equal(await reply.locator("strong").innerText(),"Check the source");
  assert.equal(await reply.locator("ul li").count(),1);
  assert.equal(await reply.locator("ol li").count(),1);
  assert.equal(await reply.locator("script,img,a").count(),0);
  assert.match(await reply.innerText(),/<img src=x/);
  await page.getByText(/does not visit or scan your business website/).waitFor();
  const afterReply = writes.length;
  await named(page,"I can ask my provider").click();
  assert.equal(await question.inputValue(),"I can ask my provider");
  assert.equal(writes.length,afterReply);
  assert.equal(await page.locator("input[type=file]").count(),0);
  assert.equal((await control({})).calls,startingCalls);
  for (const route of ["secure","verify","recover","assistant","assistant-receptionist","reports","dashboard","settings","history"]) {
    await page.goto(`${origin}/#${route}`);
    await page.locator(".app-shell #main-content h1").waitFor();
  }
  await page.getByRole("link",{name:"Resume conversation"}).click();
  await page.getByRole("heading",{name:"Business security conversation"}).waitFor();
  assert.equal(await page.locator(".cb-chat-turn").count(),1);
  assert.deepEqual(errors,[]);
  await context.close();

  const mobile = await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true,reducedMotion:"reduce"});
  await mobile.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const phone = await mobile.newPage();
  await phone.goto(`${origin}/#conversation-verify`);
  await phone.getByRole("heading",{name:"What would you like to investigate?"}).waitFor();
  await named(phone,"Switch to light theme").click();
  assert.equal(await phone.locator("html").getAttribute("data-theme"),"light");
  await shoot(phone,"08-verify-mobile-light.png");
  await named(phone,"Check a suspicious link.").click();
  await phone.getByText("Add evidence",{exact:true}).click();
  await phone.locator("[data-chat-artifact]").selectOption("url");
  await phone.getByLabel("Redacted address").fill("https://example.test/account");
  await shoot(phone,"09-evidence-mobile-light.png");
  await phone.getByLabel("Redacted address").press("Escape");
  assert.equal(await phone.locator('[data-chat-panel="evidence"]').getAttribute("open"),null);
  await phone.locator('[data-chat-panel="evidence"] summary').click();
  await named(phone,"Use this evidence").click();
  await named(phone,"Send message").click();
  await phone.getByText("Verify · link structure · Completed",{exact:true}).waitFor();
  await phone.locator(".cb-chat-tool summary").first().click();
  assert.equal(await phone.locator("input[type=file]").count(),0);
  await phone.setViewportSize({width:320,height:700});
  const bounds = await phone.locator(".cb-chat-dock").boundingBox();
  assert.ok(bounds.y >= 0 && bounds.y + bounds.height <= 700);
  assert.equal(await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
  await named(phone,"Workspace navigation").click();
  await phone.getByRole("link",{name:"Reports",exact:true}).click();
  await phone.getByRole("heading",{name:"Security report",exact:true}).waitFor();
  await mobile.close();
  console.log("PASS usability: mode starters save drafts without sending, keyboard input, genuine pending state, safe Markdown, unsupported capability messaging, manual routes, and persistent mobile composer at 320–390px");
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CB_CHROME,headless:true});
  try {
    const primary = await primaryScenario(browser);
    await fallbacks(primary.page);
    assert.deepEqual(primary.errors,[]);
    const unconfirmed = primary.writes.filter(url => /\/api\/guest\/(?:recover\/incidents|actions\/|secure\/assessments)/.test(url));
    assert.deepEqual(unconfirmed,["/api/guest/secure/assessments"],"only the fictional setup wrote directly; every other change went through a card");
    await primary.context.close();
    await ransomwareMalay(browser,primary);
    await invoiceOnly(browser);
    await usability(browser);
    console.log("PASS integrated release browser check");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
