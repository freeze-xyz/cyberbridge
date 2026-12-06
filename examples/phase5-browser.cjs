"use strict";

const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE || "playwright-core");
const fixtures = require("./phase5-evaluation.json");

const backend = path.resolve(__dirname, "../backend");
const output = process.env.CB_BROWSER_OUTPUT;
const heading = (page,name) => page.getByRole("heading",{name,exact:true}).first().waitFor();
const nav = (page,name) => page.getByRole("navigation",{name:"Workspace",exact:true}).getByRole("link",{name,exact:true});
const text = (page,value) => page.getByText(value,{exact:true}).first().waitFor();

function startServer(database) {
  return new Promise((resolve,reject) => {
    const child = spawn(process.env.CB_PYTHON || "python",["-B","-m","cyberbridge.dev_server","--port","0","--db",database],{
      cwd:backend,windowsHide:true,env:{...process.env,CB_LIVE_AI:"false",AWS_EC2_METADATA_DISABLED:"true"},
    });
    const timer = setTimeout(() => { child.kill(); reject(new Error("Local startup timed out")); },15_000);
    child.stdout.on("data",data => {
      const match = data.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if (match) { clearTimeout(timer); resolve({child,address:match[0]}); }
    });
    child.on("error",error => { clearTimeout(timer); reject(error); });
    child.on("exit",code => { clearTimeout(timer); reject(new Error(`Server exited with ${code}`)); });
  });
}

async function screenshot(page,file) {
  if (!output) return;
  await page.evaluate(() => {
    document.querySelector("main").focus({preventScroll:true});
    window.scrollTo(0,0);
  });
  await page.screenshot({path:path.join(output,file),fullPage:true});
}

async function onboard(page,name,full) {
  await heading(page,"Set up your business");
  await page.getByLabel("Business name").fill(name);
  await page.getByLabel("Business type").selectOption("Retail");
  await page.getByLabel("Business size").selectOption({label:"2–10 people"});
  await page.getByRole("button",{name:"Continue",exact:true}).click();
  if (full) {
    await page.getByRole("checkbox",{name:"Website",exact:true}).check();
    await page.locator("input[name=website]").fill(fixtures.workspace.website);
  }
  await page.getByLabel("Business email platform").selectOption(full ? fixtures.workspace.email : "None");
  await page.getByLabel("Cloud storage platform").selectOption("None");
  await page.getByRole("button",{name:"Continue",exact:true}).click();
  await page.getByLabel("Employee accounts").selectOption("Individual accounts");
  await page.getByLabel("Backup practices").selectOption("Unsure");
  await page.getByRole("button",{name:"Create workspace",exact:true}).click();
  await heading(page,name);
}

async function assessment(page,mfa) {
  const groups = await page.locator("fieldset.question").all();
  assert.ok(groups.length > 4);
  for (const group of groups) {
    const key = await group.locator("input").first().getAttribute("name");
    await group.locator(`input[value="${key === "mfa" ? mfa : "yes"}"]`).check();
  }
  await page.getByRole("button",{name:"Save assessment",exact:true}).click();
  await text(page,"Assessment saved. Results are self-reported.");
}

async function main() {
  const scratch = await fs.mkdtemp(path.join(os.tmpdir(),"cyberbridge-browser-"));
  const errors = [];
  let server, browser;
  try {
    server = await startServer(path.join(scratch,"workspace.sqlite3"));
    browser = await chromium.launch({executablePath:process.env.CB_CHROME || undefined,headless:true,
      args:["--disable-background-networking","--disable-crash-reporter"]});
    const watch = page => {
      page.on("pageerror",error => errors.push(error.message));
      page.on("request",request => { if (new URL(request.url()).origin !== server.address) errors.push("Off-origin request"); });
      page.setDefaultTimeout(10_000);
    };
    const desk = await browser.newContext({viewport:{width:1440,height:1000}});
    const page = await desk.newPage();
    watch(page);
    await page.goto(`${server.address}/#sign-in`);
    await page.getByRole("button",{name:/Meranti Studio/}).click();
    await onboard(page,fixtures.workspace.name,true);
    const workspace = (await (await page.request.get(`${server.address}/api/workspace`)).json()).workspace;
    assert.deepEqual(workspace.assets.map(asset => asset.kind).sort(),["email_service","website"]);
    await nav(page,"Secure").click();
    await heading(page,"Business security self-assessment");
    await assessment(page,"no");
    await text(page,"The business reported a gap in multi-factor authentication.");

    await nav(page,"AI Assistant").click();
    await heading(page,"AI Assistant");
    await text(page,"Live Bedrock is off");
    await page.locator("#assistant-ask textarea").fill(fixtures.assistant[0].question);
    await page.getByRole("button",{name:"Ask assistant",exact:true}).click();
    await text(page,"In Google Workspace, ask the admin to review 2-Step Verification for staff accounts.");
    await page.getByRole("button",{name:"Read training sample",exact:true}).click();
    await text(page,"MFA · ON");
    assert.ok(await page.locator("[data-assistant-fixture]").evaluate(image => image.naturalWidth === 400));
    await screenshot(page,"assistant-secure.png");

    await nav(page,"Verify").click();
    const message = fixtures.message;
    await page.getByLabel("Sender address").fill(message.sender);
    await page.getByLabel("Claimed sender name or domain").fill(message.claimed_domain);
    await page.getByLabel("Subject",{exact:true}).fill(message.subject);
    await page.getByLabel("Message content").fill(message.body);
    await page.getByLabel("Separately known domain (optional)").fill(message.trusted_domain);
    await page.getByRole("checkbox",{name:"Google Workspace",exact:true}).check();
    await page.getByRole("button",{name:"Review and save",exact:true}).click();
    await heading(page,"Detected warning signs");
    await text(page,"Sender domain differs from the known domain");
    const reviewHash = new URL(page.url()).hash;
    const reviewId = reviewHash.slice("#verify-case-".length);
    assert.equal((await (await page.request.get(`${server.address}/api/recover`)).json()).response.incidents.length,0);
    await page.getByRole("link",{name:"Explain in Assistant"}).click();
    await page.locator("#assistant-ask textarea").fill("What does this saved report mean?");
    await page.getByRole("button",{name:"Ask assistant",exact:true}).click();
    await page.getByRole("log").getByRole("link",{name:"Sender domain differs from the known domain"}).waitFor();
    await screenshot(page,"assistant-verify.png");

    await page.goto(`${server.address}/${reviewHash}`);
    await page.getByRole("link",{name:"Report exposure in Recover"}).click();
    await page.getByRole("checkbox",{name:"Sign-in details were shared",exact:true}).check();
    await page.getByRole("checkbox",{name:"Unexpected sign-in",exact:true}).check();
    await page.getByRole("checkbox",{name:"Trusted administrator",exact:true}).check();
    await page.getByRole("checkbox",{name:/My business is reporting/}).check();
    await page.getByRole("button",{name:"Create incident plan",exact:true}).click();
    await heading(page,"Recovery checklist");
    await text(page,"The business reported a gap in multi-factor authentication.");
    await text(page,"A submitted message contains indicators that need independent review.");
    const incidentHash = new URL(page.url()).hash;
    const incidentId = incidentHash.slice("#recover-case-".length);
    await page.getByRole("link",{name:"Explain in Assistant"}).click();
    await page.getByRole("button",{name:"Ask assistant",exact:true}).click();
    await text(page,"Ask your administrator to secure the affected account and revoke active sessions.");
    await screenshot(page,"assistant-recover.png");

    await page.goto(`${server.address}/${incidentHash}`);
    await heading(page,"Recovery checklist");
    for (let index = 0; index < 3; index++) {
      const task = page.locator("form[data-action-id]").nth(index);
      await task.getByLabel("Status",{exact:true}).selectOption("done");
      await task.getByRole("button",{name:"Save status"}).click();
      await text(page,`${index + 1} of 3 steps reported complete.`);
    }
    await page.getByRole("link",{name:"Open Action Center"}).click();
    await heading(page,"Action Center");
    assert.equal(await page.getByText("Open incident",{exact:true}).count(),3);
    await page.goto(`${server.address}/${incidentHash}`);
    await page.getByRole("link",{name:"Reassess in Secure"}).click();
    await heading(page,"Business security self-assessment");
    assert.equal(await page.getByLabel("Link to a Recover incident").inputValue(),incidentId);
    await assessment(page,"yes");
    await text(page,"1 linked Secure reassessment");
    await page.reload();
    await text(page,"1 linked Secure reassessment");
    await screenshot(page,"recovery-plan.png");
    await nav(page,"Dashboard").click();
    await heading(page,fixtures.workspace.name);
    await screenshot(page,"updated-dashboard.png");
    await nav(page,"Secure").click();
    await page.getByRole("navigation",{name:"Secure workspace",exact:true}).getByRole("link",{name:"Improvement history",exact:true}).click();
    await text(page,"User-reported resolved");
    await screenshot(page,"security-history.png");

    const mobileCtx = await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    const mobile = await mobileCtx.newPage();
    watch(mobile);
    await mobile.goto(`${server.address}/#sign-in`);
    await mobile.getByRole("button",{name:/Selat Trading/}).click();
    await onboard(mobile,"Fictional Selat",false);
    const isolated = await mobile.request.post(`${server.address}/api/assistant`,{
      headers:{Origin:server.address},data:{mode:"offline",locale:"en",question:"Open that case",case_id:reviewId},
    });
    assert.equal(isolated.status(),404);
    await mobile.getByRole("button",{name:"Switch to dark theme"}).click();
    await mobile.getByRole("button",{name:"Workspace navigation"}).click();
    await nav(mobile,"AI Assistant").click();
    await mobile.getByLabel("Language / Bahasa").selectOption("ms");
    await heading(mobile,"Pembantu AI");
    await mobile.locator("#assistant-ask textarea").fill(fixtures.assistant[1].question);
    await mobile.getByRole("button",{name:"Tanya pembantu",exact:true}).click();
    await text(mobile,"Tangguhkan bayaran atau balasan sementara anda menyemak permintaan itu.");
    assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth),390);
    await screenshot(mobile,"mobile-assistant-ms-dark.png");
    assert.deepEqual(errors,[]);
    console.log("Phase 5 Chromium passed: onboarding, adaptive assessment, offline screenshot fixture, scoped Secure/Verify/Recover guidance, explicit escalation, shared actions, reassessment, persistence, tenant isolation, mobile dark mode and Bahasa Malaysia.");
  } finally {
    if (browser) await browser.close();
    if (server?.child.exitCode === null) {
      const stopped = new Promise(resolve => server.child.once("exit",resolve));
      server.child.kill();
      await stopped;
    }
    await fs.rm(scratch,{recursive:true,force:true});
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
