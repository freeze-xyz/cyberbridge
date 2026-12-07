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

// The draft-contract fixture that lived here was replaced by examples/release-browser.cjs, which drives the real
// backend. This file now covers the fallback journey for a backend without /api/chat (release-preview-server.py --no-chat).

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
    assert.match(await page.locator("[data-chat-confirm-guidance]").innerText(),/change the password[\s\S]*sign out all active sessions/);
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
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode=1; });
