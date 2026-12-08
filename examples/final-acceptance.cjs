"use strict";
// Final acceptance scenarios A–G on the real frontend and backend (release-preview-server.py --mock-bedrock).
// Env: CB_PLAYWRIGHT_MODULE, CB_CHROME, CB_LOCAL_PREVIEW, CB_OUTPUT. The model is the harness mock; no network, no AWS.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE);
const origin = process.env.CB_LOCAL_PREVIEW;
const output = process.env.CB_OUTPUT;
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
fs.mkdirSync(output,{recursive:true});
setTimeout(() => { console.log("FAIL: overall timeout"); process.exit(2); },420000).unref();
const named = (page,name) => page.getByRole("button",{name,exact:true}).first();
const shoot = (page,name) => page.screenshot({path:path.join(output,name),animations:"disabled",fullPage:false});
const control = body => fetch(`${origin}/__test/bedrock`,{method:"POST",body:JSON.stringify(body)}).then(r => r.json());
const api = (page,url,method = "GET",data) => page.evaluate(([u,m,d]) => request(u,m,d),[url,method,data]);
const status = (page,url,method,data) => page.evaluate(async ([u,m,d]) => { try { await request(u,m,d); return 200; } catch (e) { return e.status; } },[url,method,data]);
const WELCOME = {conversation:"How can we help protect your business?","conversation-secure":"Let's protect your business.",
  "conversation-verify":"What would you like to investigate?","conversation-recover":"Let's get your business back on track."};
const STARTERS = {conversation:["Help me figure out where to start.","Help me protect my business.","I received something suspicious.","Something happened and I need help."],
  "conversation-secure":["Check my business security.","Help me improve my website security.","Help me protect my business accounts."],
  "conversation-verify":["Check a suspicious message.","Check a suspicious link.","Compare supplier payment details."],
  "conversation-recover":["Someone stole my password.","I think I paid a scammer.","I cannot access my business files."]};

async function visitor(browser,viewport,scheme = "dark") {
  const context = await browser.newContext({viewport,reducedMotion:"reduce",colorScheme:scheme});
  await context.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on("pageerror",error => errors.push(error.message));
  await page.goto(`${origin}/#conversation`);
  await page.getByRole("heading",{name:WELCOME.conversation,exact:true}).waitFor();
  await page.getByText("AI available with consent",{exact:true}).waitFor();
  return {context,page,errors};
}

async function send(page,message,{consent = true,artifact,fields = {}} = {}) {
  const before = await page.locator(".conversation-exchange").count();
  await page.locator("[data-chat-form=message] [name=question]").fill(message);
  if (artifact) {
    await page.locator('[data-chat-panel="evidence"] summary').click();
    await page.locator("[data-chat-artifact]").selectOption(artifact);
    for (const [name,value] of Object.entries(fields)) await page.locator(`[name=${name}]`).fill(value);
    await page.locator('[data-chat-action="use-evidence"]').click();
  }
  if (consent) {
    await page.locator('[data-chat-panel="consent"] summary').click();
    await page.locator('[name="consent"]').check();
    await page.locator('[data-chat-action="use-consent"]').click();
  }
  await page.locator("[data-chat-form=message] [name=question]").press("Enter");
  await page.waitForFunction(count => document.querySelectorAll(".conversation-exchange").length > count && !document.querySelector(".cb-chat-main [role=status].notice"),before);
  return page.locator(".conversation-exchange").last();
}

async function gap(turn) {
  // Vertical distance between the user's message and the first element of the reply.
  return turn.evaluate(node => {
    const user = node.querySelector(".cb-chat-user").getBoundingClientRect();
    const next = node.querySelector(".cb-chat-user").nextElementSibling.getBoundingClientRect();
    return Math.round(next.top - user.bottom);
  });
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CB_CHROME,headless:true});
  const evidence = [];
  await control({per_workspace:0,mode:"normal"});  // the approved configuration: no separate per-workspace cap
  try {
    const {page,context,errors} = await visitor(browser,{width:1440,height:900});
    // Welcome screens and starters, per mode. Starters fill the composer and never send.
    for (const [route,heading] of Object.entries(WELCOME)) {
      await page.goto(`${origin}/#${route}`);
      await page.getByRole("heading",{name:heading,exact:true}).waitFor();
      for (const prompt of STARTERS[route]) assert.equal(await named(page,prompt).count(),1,`${route}: ${prompt}`);
      const calls = (await control({})).calls;
      await named(page,STARTERS[route][0]).click();
      assert.equal(await page.locator("[name=question]").inputValue(),STARTERS[route][0]);
      assert.equal((await control({})).calls,calls,"a starter never sends");
      await page.locator("[name=question]").fill("");
      await shoot(page,`a-${route}-welcome.png`);
    }
    evidence.push("welcome text and starters for General, Secure, Verify and Recover; starters fill the composer only");

    // Scenario A: first-time user (general).
    await page.goto(`${origin}/#conversation`);
    let turn = await send(page,"I want to protect my business, but I don't know anything about cybersecurity.");
    assert.ok(await turn.locator("[data-chat-next]").count() || (await turn.innerText()).includes("Secure"),"a starting point is offered");
    evidence.push(`A first-time user: ${(await turn.locator(".cb-chat-tool").count())} tools ran; next step shown: ${await turn.locator("[data-chat-next]").count() === 1}`);
    const gapA = await gap(turn);

    // Scenario B: website security (Secure mode) – capability honesty, follow-up question and options, next step once.
    await page.goto(`${origin}/#conversation-secure`);
    turn = await send(page,"Help me check my website security.");
    let text = await turn.innerText();
    assert.match(text,/Direct website scanning is not available in this prototype, so nothing was inspected/);
    assert.match(text,/NEXT STEP[\s\S]*Answer the Secure website questions/i);
    assert.equal((text.match(/Answer the Secure website questions/g) || []).length,1,"next_action is not shown twice");
    await turn.getByText("Which platform runs your website?").waitFor();
    await named(page,"WordPress").click();
    assert.equal(await page.locator("[name=question]").inputValue(),"WordPress");
    await page.locator("[name=question]").fill("");
    const secureChat = (await api(page,"/api/chat/conversations")).by_focus.secure;
    assert.equal(secureChat.focus,"secure","the backend stored the Secure focus");
    assert.equal(secureChat.turns[0].focus,"secure");
    await shoot(page,"b-website-secure.png");
    evidence.push("B website: no inspection claimed, next step shown once, platform question with options, backend focus=secure");

    // Scenario C: supplier payment (Verify mode) with the message as evidence.
    await page.goto(`${origin}/#conversation-verify`);
    await page.getByRole("heading",{name:WELCOME["conversation-verify"],exact:true}).waitFor();
    assert.equal(await page.locator(".conversation-exchange").count(),0,"Verify has its own conversation");
    turn = await send(page,"I received a message saying my supplier changed their bank account.",{artifact:"message",fields:{
      sender:"accounts@supp1ier-pay.example",subject:"New bank account",trusted_domain:"supplier.example",
      body:"Our bank account has changed. Please pay invoice INV-77 to the new account today."}});
    text = await turn.innerText();
    assert.match(text,/Verify · message review · Completed/);
    for (const summary of await turn.locator(".cb-chat-tool summary").all()) await summary.click();
    assert.match(await turn.innerText(),/Sender domain differs from the known domain/);
    assert.equal((await api(page,"/api/chat/conversations")).by_focus.verify.focus,"verify");
    await shoot(page,"c-supplier-verify.png");
    evidence.push("C supplier payment: required message check ran with observed indicators; focus=verify");

    // Scenario D: credential exposure via the Recover starter.
    await page.goto(`${origin}/#conversation-recover`);
    await named(page,"Someone stole my password.").click();
    turn = await send(page,await page.locator("[name=question]").inputValue());
    text = await turn.innerText();
    assert.match(text,/What to do now[\s\S]*change the password/);
    assert.match(text,/Recover · triage · Completed/);
    assert.ok(await page.locator("[data-chat-server-card]").filter({hasText:"Save incident plan: Business email or account compromise"}).count());
    await shoot(page,"d-credential-recover.png");
    evidence.push("D credential exposure: emergency first, account triage, incident card proposed (not saved)");

    // Scenario E: cross-service, unpaid; the model assumes money was lost and the backend refuses it.
    await control({mode:"assume_money"});
    await page.goto(`${origin}/#conversation`);
    turn = await send(page,"Our supplier sent new payment instructions and I typed our email password on their website. We have not paid anything.",
      {artifact:"message",fields:{sender:"pay@supp1ier-pay.example",subject:"Payment update",trusted_domain:"supplier.example",
        body:"Pay the new account today. Sign in with your email password to confirm."}});
    await control({mode:"normal"});
    text = await turn.innerText();
    assert.match(text,/What to do now[\s\S]*change the password/);
    assert.doesNotMatch(text,/If funds have moved, contact your bank immediately/,"no funds-moved emergency for an unpaid report");
    const general = (await api(page,"/api/chat/conversations")).by_focus.general;
    const triage = general.turns.at(-1).blocks.find(block => block.tool === "triage_incident");
    assert.deepEqual(triage.data.reported.exposures,["credentials"]);
    assert.match(triage.data.adjusted[0],/did not report that money was sent/);
    assert.equal((await api(page,"/api/recover")).response.incidents.length,0,"nothing saved before confirmation");
    const card = page.locator("[data-chat-server-card]").filter({hasText:"Save incident plan"}).first();
    await card.getByRole("button",{name:"Confirm action"}).click();
    await page.locator("[data-chat-incident]").waitFor();
    await named(page,"Report complete").click();
    await named(page,"Confirm reported completion").click();
    await page.getByText("1 / 3 reported complete",{exact:true}).waitFor();
    assert.equal((await api(page,"/api/recover")).response.incidents.length,1);
    const again = await api(page,`/api/chat/conversations/${general.conversation_id}/cards/${general.cards.find(c => c.type === "create_incident").card_id}/confirm`,
      "POST",{request_id:crypto.randomUUID().replaceAll("-","")});
    assert.equal(again.result,"already_done");
    await named(page,"Preview security report").click();
    const sheet = await page.locator("[data-chat-report] .report-sheet").innerText();
    assert.match(sheet,/Nothing in this report has been independently verified/);
    await page.locator("[data-chat-action=close-report]").click();
    await shoot(page,"e-cross-service.png");
    evidence.push("E cross-service: emergency first, model's money assumption dropped (adjusted), confirmed incident, 1/3 progress, repeat confirm already_done, report disclaimer");

    // Scenario F: separate conversations, shared records, reload, explicit replacement.
    const ids = (await api(page,"/api/chat/conversations")).by_focus;
    assert.deepEqual(Object.keys(ids).sort(),["general","recover","secure","verify"]);
    await page.reload();
    for (const [route,key] of [["conversation-secure","secure"],["conversation-verify","verify"],["conversation-recover","recover"],["conversation","general"]]) {
      await page.goto(`${origin}/#${route}`);
      await page.waitForFunction(() => document.querySelectorAll(".conversation-exchange").length >= 1);
      assert.equal(await page.locator(".conversation-exchange").count(),ids[key].turns.length,`${key} restored after reload`);
    }
    await page.goto(`${origin}/#conversation-secure`);
    await page.waitForFunction(() => document.querySelectorAll(".conversation-exchange").length >= 1);
    const recordsBefore = (await api(page,"/api/recover")).response.incidents.length;
    await named(page,"New conversation").click();
    await page.locator("[data-chat-confirm-new]").waitFor();
    assert.match(await page.locator("[data-chat-confirm-new]").innerText(),/Your business records, incidents, findings and reports stay/);
    await named(page,"Keep this conversation").click();
    assert.ok(await page.locator(".conversation-exchange").count() >= 1,"keeping the conversation changes nothing");
    await named(page,"New conversation").click();
    await named(page,"Start new conversation").click();
    await page.getByRole("heading",{name:WELCOME["conversation-secure"],exact:true}).waitFor();
    turn = await send(page,"What should I fix first?");
    const after = (await api(page,"/api/chat/conversations")).by_focus;
    assert.notEqual(after.secure.conversation_id,ids.secure.conversation_id);
    assert.equal(after.verify.conversation_id,ids.verify.conversation_id,"other modes keep their conversations");
    assert.equal((await api(page,"/api/recover")).response.incidents.length,recordsBefore,"business records kept");
    for (const summary of await turn.locator(".cb-chat-tool summary").all()) await summary.click();
    assert.match(await turn.innerText(),/1 incidents/,"a new Secure conversation still sees the shared incident");
    evidence.push("F four separate conversations restored after reload; explicit replace-or-keep; other modes and records kept; shared incident visible");

    // Scenario G: safety and failure handling.
    await page.goto(`${origin}/#conversation-verify`);
    for (const [mode,pattern] of [["fail",/did not respond; it was not retried/],["busy",/many people are using AI right now/],
      ["unsafe",/did not pass safety checks/],["fabricate",/did not pass safety checks/]]) {
      await control({mode});
      turn = await send(page,"Is this request real? We shared a password.");
      await control({mode:"normal"});
      text = await turn.innerText();
      assert.match(text,pattern,mode);
      assert.match(text,/Rule-based response/,mode);
      assert.doesNotMatch(text,/verified safe|I scanned your website/,mode);
    }
    turn = await send(page,"Is this a scam?",{consent:false});
    assert.match(await turn.innerText(),/AI not used because consent was not given/);
    const other = await browser.newContext();
    const intruder = await other.newPage();
    await intruder.goto(`${origin}/#conversation`);
    await intruder.waitForFunction(() => typeof state !== "undefined" && state.workspace);
    assert.equal(await status(intruder,`/api/chat/conversations/${after.verify.conversation_id}`,"GET"),404);
    assert.equal(await status(intruder,`/api/chat/conversations/${after.general.conversation_id}/cards/card-1/confirm`,"POST",{request_id:"d".repeat(32)}),404);
    await other.close();
    await control({per_workspace:0});
    const allowance = (await api(page,"/api/chat/status")).ai.allowance;
    assert.equal(allowance.workspace_limit,undefined,"no separate per-workspace cap");
    evidence.push("G provider failure, ledger_busy, unsafe and fabricated output fall back with labels; missing consent labelled; another guest gets 404; no per-workspace cap");

    // Spacing and themes.
    const gaps = [gapA];
    for (const node of await page.locator(".conversation-exchange").all()) gaps.push(await gap(node));
    evidence.push(`user-to-reply spacing (px): max ${Math.max(...gaps)}, values ${[...new Set(gaps)].join(",")}`);
    await named(page,"Switch to light theme").click();
    await shoot(page,"g-verify-light.png");
    assert.deepEqual(errors,[]);
    await context.close();

    const mobile = await visitor(browser,{width:390,height:844},"light");
    await mobile.page.goto(`${origin}/#conversation-recover`);
    await mobile.page.getByRole("heading",{name:WELCOME["conversation-recover"],exact:true}).waitFor();
    await shoot(mobile.page,"m-recover-welcome-390.png");
    await named(mobile.page,"I think I paid a scammer.").click();
    turn = await send(mobile.page,await mobile.page.locator("[name=question]").inputValue());
    assert.match(await turn.innerText(),/What to do now[\s\S]*997/);
    await shoot(mobile.page,"m-recover-turn-390.png");
    const dock = await mobile.page.locator(".cb-chat-dock").boundingBox();
    assert.ok(dock,"the composer is rendered");
    assert.ok(dock.y + dock.height <= 844,"composer stays visible");
    assert.equal(await mobile.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    await shoot(mobile.page,"m-recover-turn-390.png");
    assert.deepEqual(mobile.errors,[]);
    await mobile.context.close();
    evidence.push("mobile 390px: Recover welcome, paid-a-scammer starter gives the 997 bank step, composer visible, no overflow");
    for (const line of evidence) console.log("PASS", line);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
