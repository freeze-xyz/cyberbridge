"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE);
const origin = process.env.CB_LOCAL_PREVIEW;
const output = process.env.CB_OUTPUT;
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
fs.mkdirSync(output,{recursive:true});
const heading = (page,text) => page.getByRole("heading",{name:text,exact:true});
const named = (page,name) => page.getByRole("button",{name,exact:true}).first();
const shoot = (page,name) => page.screenshot({path:path.join(output,name),animations:"disabled",fullPage:true});

async function proposedContract(browser) {
  const context = await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
  await context.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage();
  const calls = [];
  let capped = false;
  let fail = true;
  let releaseFailure;
  const failGate = new Promise(resolve => { releaseFailure = resolve; });
  const id = `chat-${"a".repeat(32)}`;
  const card = (card_id,title) => ({card_id,type:"open_report",title,description:"Local contract fixture",prefill:{},
    confirm_label:`Confirm ${title}`,requires_confirmation:true,expires_at:Math.floor(Date.now()/1000)+120});
  await page.route("**/api/guest/chat/**",async route => {
    const url = new URL(route.request().url()).pathname;
    const body = route.request().postDataJSON();
    calls.push({url,body,guest:route.request().headers()["x-cyberbridge-guest"]});
    const send = (json,status = 200) => route.fulfill({json,status});
    if (url.endsWith("/status")) return send({ai:{available:!capped,reason:capped ? "capped" : null,
      turns_remaining:capped ? 0 : 2,workspace_turns_remaining:capped ? 0 : 1,budget_remaining_usd:null},
      locales:["en","ms"],limits:{message_chars:1200,turns:12}});
    if (url.endsWith("/conversations")) return send({conversation_id:id,expires_at:Date.now()+120000,turns:[]});
    if (url.endsWith("/turns")) {
      assert.equal(body.consent,true);
      if (fail) {
        fail = false;
        await failGate;
        return send({error:"Local contract fixture unavailable",code:"unavailable"},503);
      }
      const second = calls.filter(call => call.url.endsWith("/turns")).length > 2;
      if (second) capped = true;
      return send({turn_id:second ? "turn-2" : "turn-1",mode:second ? "rule_based" : "ai",
        reason:second ? "capped" : undefined,emergency:{urgent:true,steps:["Local fixture urgent step"]},
        blocks:[{type:"text",text:"Local contract fixture explanation",evidence:[{alias:"E1",kind:"investigation",provenance:"observed"}]},
          {type:"tool_result",tool:"Verify",status:second ? "error" : "ok",summary:"Local fixture comparison",
            provenance:"observed",data:{limitations:["Local fixture limitation"]}}],
        action_cards:second ? [] : [card("dismiss","first report"),card("keep","second report")],
        follow_up:second ? undefined : {question:"Fixture question",options:["Fixture follow-up"]},
        redactions:[{kind:"email",count:1}],usage:second ? undefined : {model_calls:1,input_tokens:30,output_tokens:20,estimated_usd:0.0001},
        requires_review:true,verification_status:null});
    }
    if (url.endsWith("/confirm")) return send({result:"done",workspace:await page.evaluate(() => state.workspace),next_cards:[]});
    return send({error:"Unexpected local fixture request"},404);
  });
  await page.goto(`${origin}/#conversation`);
  await page.getByText("AI available with consent",{exact:true}).waitFor();
  await page.getByLabel("What happened?").fill("Fictional contract test");
  await named(page,"Send message").click();
  await page.getByText("Rule-based guidance",{exact:true}).waitFor();
  assert.equal(calls.filter(call => call.url.endsWith("/conversations")).length,0);
  await page.getByLabel("What happened?").fill("Check these fictional invoice fields");
  await page.locator("[data-chat-artifact]").selectOption("invoice");
  await page.locator("[name=previous_bank]").fill("Fictional A");
  await page.locator("[name=incoming_bank]").fill("Fictional B");
  await page.getByLabel(/I consent to AI/).check();
  await named(page,"Send and run Verify").click();
  await page.getByText("Checking your request…",{exact:true}).waitFor();
  releaseFailure();
  await page.getByText("Local contract fixture unavailable",{exact:true}).waitFor();
  assert.equal(await page.getByLabel("What happened?").inputValue(),"Check these fictional invoice fields");
  // A second explicit opt-in is required once an attempted request has failed.
  await page.getByLabel(/I consent to AI/).check();
  await named(page,"Send and run Verify").click();
  await page.getByText("AI-generated response",{exact:true}).waitFor();
  assert.match(await page.locator("[role=log]").innerText(),/Local fixture urgent step[\s\S]*AI-generated response[\s\S]*E1 · Observed/);
  assert.match(await page.locator("[role=log]").innerText(),/Estimated usage[\s\S]*USD 0\.000100/);
  const submitted = calls.filter(call => call.url.endsWith("/turns"));
  assert.equal(submitted[1].body.request_id,submitted[0].body.request_id);
  assert.equal(submitted[0].body.artifacts[0].incoming.bank,"Fictional B");
  assert.ok(submitted[0].guest);
  assert.equal(await page.getByLabel(/I consent to AI/).isChecked(),false);
  await page.locator("[data-chat-server-card]").first().getByRole("button",{name:"Cancel",exact:true}).click();
  assert.equal(calls.filter(call => call.url.endsWith("/confirm")).length,0);
  await named(page,"Confirm second report").click();
  await page.locator("[data-chat-report] .report-sheet").waitFor();
  assert.equal(calls.filter(call => call.url.endsWith("/confirm")).length,1);
  await named(page,"Fixture follow-up").click();
  assert.equal(await page.getByLabel("What happened?").inputValue(),"Fixture follow-up");
  await page.getByLabel(/I consent to AI/).check();
  await named(page,"Send message").click();
  await page.getByText("AI · limit reached",{exact:true}).waitFor();
  await page.getByText("Rule-based response",{exact:true}).waitFor();
  await heading(page,"Verify · Could not complete").waitFor();
  assert.equal(await page.getByLabel(/I consent to AI/).count(),0);
  await context.close();
  console.log("PASS proposed API browser fixtures only, consent, guest header, loading, 503 recovery, stable request ID, evidence, usage, cancel/confirm and cap fallback");
}

async function run() {
  const browser = await chromium.launch({executablePath:process.env.CB_CHROME,headless:true});
  try {
    const desktop = await browser.newContext({viewport:{width:1440,height:1000},colorScheme:"dark",reducedMotion:"reduce"});
    await desktop.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const page = await desktop.newPage();
    const errors = [];
    const writes = [];
    page.on("pageerror",error => errors.push(error.message));
    page.on("request",request => {
      if (["POST","PATCH"].includes(request.method())) writes.push(new URL(request.url()).pathname);
    });
    await page.goto(origin);
    await page.waitForFunction(() => state.workspace);
    await shoot(page,"01-approved-home-desktop.png");
    await page.getByRole("link",{name:"Open your workspace",exact:true}).click();
    await heading(page,"Business security conversation").waitFor();
    await page.getByText("Conversation AI is unavailable on this release.").waitFor();
    await shoot(page,"02-conversation-desktop.png");
    await page.getByLabel("What happened?").fill("A supplier emailed changed bank details on an invoice. We already paid and shared our password.");
    await named(page,"Send message").click();
    await page.locator("[data-chat-emergency]").waitFor();
    assert.match(await page.locator("[data-chat-emergency]").innerText(),/contact your bank.*pause unverified payments/is);
    assert.match(await page.locator("[role=log]").innerText(),/What to do now[\s\S]*Rule-based guidance/);
    await named(page,"Compare invoices").click();
    await page.getByLabel("What happened?").fill("Please compare these invoice fields");
    await page.locator("[name=previous_bank]").fill("Fictional Bank A");
    await page.locator("[name=incoming_bank]").fill("Fictional Bank B");
    await page.locator("[name=previous_amount]").fill("1900");
    await page.locator("[name=incoming_amount]").fill("2200");
    await named(page,"Send and run Verify").click();
    await page.locator("[data-chat-review]").waitFor();
    assert.match(await page.locator("[data-chat-review]").innerText(),/Observed in submitted fields[\s\S]*Bank changed/);
    await page.getByText("Evidence and limitations",{exact:true}).click();
    assert.match(await page.getByRole("link",{name:"Open saved Verify evidence"}).getAttribute("href"),/^#verify-case-verify-[0-9a-f]{32}$/);
    await shoot(page,"03-verify-evidence-desktop.png");

    await named(page,"Report confirmed exposure").click();
    await page.getByLabel("Sign-in details were shared").check();
    await named(page,"Cancel").click();
    assert.equal(writes.filter(route => route.endsWith("/escalate")).length,0);
    await named(page,"Report confirmed exposure").click();
    await page.getByLabel("Sign-in details were shared").check();
    await page.getByLabel("Funds were sent or moved").check();
    await page.getByLabel("Related activity (optional)").selectOption("payment");
    assert.match(await page.locator("[data-chat-confirm-guidance]").innerText(),/trusted administrator/);
    await named(page,"Confirm and create incident").click();
    await page.locator("[data-chat-incident]").waitFor();
    assert.equal(writes.filter(route => route.endsWith("/escalate")).length,1);
    await named(page,"Report complete").click();
    assert.equal(writes.filter(route => route.includes("/api/guest/actions/")).length,0);
    await named(page,"Confirm reported completion").click();
    await page.getByText("1 / 3 reported complete",{exact:true}).waitFor();
    assert.doesNotMatch(await page.locator("[data-chat-incident]").innerText(),/independently verified/i);
    await shoot(page,"04-recover-progress-desktop.png");

    await page.getByRole("link",{name:"Reassess in Secure",exact:true}).click();
    await heading(page,"Business security self-assessment").waitFor();
    assert.match(await page.locator("[name=incident_id]").inputValue(),/^incident-[0-9a-f]{32}$/);
    for (const control of await page.locator("#assessment input[value=unsure]").all()) await control.check();
    await named(page,"Save assessment").click();
    await page.waitForURL(/#recover-case-incident-/);
    await page.getByRole("link",{name:"Conversation",exact:true}).click();
    await page.getByText("1 linked reassessment(s)",{exact:true}).waitFor();
    await named(page,"Preview security report").click();
    await page.locator("[data-chat-report] .report-sheet").waitFor();
    await shoot(page,"05-report-preview-desktop.png");
    await page.emulateMedia({media:"print"});
    assert.equal(await page.locator("[data-chat-form=message]").isVisible(),false);
    assert.equal(await page.locator("[data-chat-report] .report-sheet").isVisible(),true);
    await page.pdf({path:path.join(output,"security-report-print.pdf"),preferCSSPageSize:true,printBackground:true});
    await page.emulateMedia({media:"screen"});
    const business = await page.evaluate(() => state.workspace.profile.business_id);
    await page.reload();
    await named(page,"Resume latest saved incident").click();
    await page.getByText("1 / 3 reported complete",{exact:true}).waitFor();
    assert.equal(await page.evaluate(() => state.workspace.profile.business_id),business);
    await named(page,"New conversation").click();
    assert.equal(await page.locator("[data-chat-incident]").count(),0);
    assert.equal(await named(page,"Resume latest saved incident").count(),1);
    for (const route of ["dashboard","secure","secure-website","secure-evidence","verify","recover","assistant",
      "assistant-receptionist","assets","actions","history","knowledge","reports","settings"]) {
      await page.goto(`${origin}/#${route}`);
      await page.locator(".app-shell #main-content h1").waitFor();
      if (route === "secure-website") assert.equal(await page.locator("#website-check").count(),0);
      if (route === "secure-evidence") assert.equal(await page.locator("#capture").count(),0);
    }
    assert.deepEqual(errors,[]);
    console.log("PASS 1440px local release API journey, emergency ordering, saved Verify evidence, case cancellation/confirmation, action progress and linked reassessment, PDF, reload and 14 manual routes");
    await desktop.close();

    const mobile = await browser.newContext({viewport:{width:390,height:844},isMobile:true,deviceScaleFactor:1,
      reducedMotion:"reduce",colorScheme:"dark",hasTouch:true});
    await mobile.route("**/*",route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const phone = await mobile.newPage();
    await phone.goto(`${origin}/#conversation`);
    await heading(phone,"Business security conversation").waitFor();
    assert.notEqual(await phone.evaluate(() => state.workspace.profile.business_id),business);
    await named(phone,"Switch to light theme").click();
    assert.equal(await phone.locator("html").getAttribute("data-theme"),"light");
    await phone.getByLabel("What happened?").fill("How do I check suspicious email?");
    await named(phone,"Send message").click();
    await phone.getByText("Rule-based guidance",{exact:true}).waitFor();
    await shoot(phone,"06-conversation-mobile-light.png");
    await phone.setViewportSize({width:320,height:740});
    assert.equal(await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    await phone.getByLabel("Language / Bahasa").selectOption("ms");
    await heading(phone,"Perbualan keselamatan perniagaan").waitFor();
    await named(phone,"Workspace navigation").click();
    assert.equal(await named(phone,"Workspace navigation").getAttribute("aria-expanded"),"true");
    await phone.getByRole("link",{name:"Reports",exact:true}).click();
    await phone.getByRole("heading",{name:"Laporan keselamatan",exact:true}).waitFor();
    await mobile.close();
    console.log("PASS independent guest, 390px light, 320px without overflow, language toggle and mobile menu");
    await proposedContract(browser);
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode=1; });
