"use strict";

// CB_PLAYWRIGHT_MODULE may point to a local playwright-core installation.
// CB_UI_REPO can point to a staging directory with the Phase 10 backend and this frontend.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {mkdtemp, mkdir, rm} = require("node:fs/promises");
const {tmpdir} = require("node:os");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE || "playwright-core");

const baseline = process.env.CB_UI_BASELINE === "1";
const premium = !baseline && process.env.CB_PREMIUM_BEFORE !== "1";
const backend = path.join(process.env.CB_UI_REPO || path.resolve(__dirname,".."),"backend");
const output = process.env.CB_BROWSER_OUTPUT;
const sizes = {desktop:{width:1440,height:1000},mobile:{width:390,height:844}};
const businessName = device => device === "desktop" ? "Fictional Melati Retail" : "Fictional Sena Retail";
const pages = [
  ["dashboard",null], ["secure","Business security self-assessment"], ["verify","Verify"],
  ["recover","Recover"], ["assistant","AI Assistant"], ["assets","Digital Assets"], ["actions","Action Center"],
  ["settings","Settings"], ["assistant-receptionist","Receptionist"], ["reports","Security report"], ["knowledge","Knowledge library"],
  ["history","Activity and incident history"],
];
const button = (page,name) => page.getByRole("button",{name,exact:true}).first();
const heading = (page,name) => page.getByRole("heading",{name,exact:true}).first().waitFor();

async function startServer(database) {
  const child = spawn(process.env.CB_PYTHON || "python",["-B","-m","cyberbridge.dev_server","--port","0","--db",database],{
    cwd:backend,windowsHide:true,
    env:{...process.env,CB_LIVE_AI:"false",AWS_EC2_METADATA_DISABLED:"true"},
  });
  const address = await new Promise((resolve,reject) => {
    let stderr = "";
    function finish(error,value) {
      clearTimeout(timer);
      if (error) reject(error);
      else resolve(value);
    }
    const timer = setTimeout(() => {
      child.kill();
      finish(new Error("The loopback server did not start"));
    },15000);
    child.stderr.on("data",chunk => { stderr += chunk; });
    child.stdout.on("data",chunk => {
      const url = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
      if (url) finish(null,url);
    });
    child.once("error",finish);
    child.once("exit",code => finish(new Error(`Server exited (${code}): ${stderr}`)));
  });
  return {child,address};
}

async function capture(page,device,name) {
  await checkWidth(page,`${device} ${name}`);
  if (output) await page.screenshot({path:path.join(output,`${device}-${name}.png`),animations:"disabled",
    fullPage:["landing","landing-conversation","reports","report-ms"].includes(name)});
}

async function checkWidth(page,label) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true,`${label} horizontal overflow`);
}

async function onboard(page,address,device,writes) {
  await page.goto(`${address}/#sign-in`);
  await heading(page,"Sign in to CyberBridge");
  await page.getByRole("button",{name:/Meranti Studio/}).waitFor();
  await capture(page,device,"sign-in");
  await page.getByRole("button",{name:new RegExp(device === "desktop" ? "Meranti Studio" : "Selat Trading")}).first().click();
  await heading(page,"Set up your business");
  await page.getByLabel("Business name").fill(businessName(device));
  await page.getByLabel("Business type").selectOption("Retail");
  await page.getByLabel("Business size").selectOption({label:"2–10 people"});
  await button(page,"Continue").click();
  await page.getByRole("checkbox",{name:"Website",exact:true}).check();
  await page.getByLabel("Business website").fill("melati.example");
  await page.getByLabel("Business email platform").selectOption("Google Workspace");
  await page.getByLabel("Cloud storage platform").selectOption("Google Drive");
  await button(page,"Continue").click();
  await page.getByLabel("Employee accounts").selectOption("Individual accounts");
  await page.getByLabel("Backup practices").selectOption("Unsure");
  const name = page.locator('[name="extra_label"]');
  const kind = page.locator('[name="extra_kind"]');
  await name.fill("Fictional checkout tablet");
  await page.evaluate(() => document.querySelector('[name="extra_label"]').scrollIntoView({block:"center"}));
  await capture(page,device,"onboarding");
  if (!baseline) {
    await button(page,"Create workspace").click();
    assert.equal(await kind.evaluate(field => field.validity.valueMissing),true);
    assert.equal(writes.length,0);
  }
  if (!baseline) {
    await button(page,"Clear extra asset").click();
    await kind.selectOption("device");
    await button(page,"Create workspace").click();
    assert.equal(await name.evaluate(field => field.validity.valueMissing),true);
    await name.fill("    ");
    await button(page,"Create workspace").click();
    assert.equal(writes.length,0);
    await button(page,"Back").click();
    await button(page,"Continue").click();
    assert.equal(await kind.inputValue(),"device");
    await button(page,"Clear extra asset").click();
  }
  if (device === "desktop") {
    await name.fill("Fictional checkout tablet");
    await kind.selectOption("device");
  } else if (baseline) {
    await name.fill("");
  }
  if (!baseline && device === "desktop") {
    // Send one incomplete pair to the real server, bypassing native validation for this case.
    await page.route("**/api/onboarding", route => {
      const payload = route.request().postDataJSON();
      return route.continue({postData:JSON.stringify({...payload,assets:[{label:"Fictional checkout tablet",kind:""}]})});
    },{times:1});
    await button(page,"Create workspace").click();
    await page.locator("#extra-kind-error").getByText(/Choose a type for the extra asset/).waitFor();
    assert.equal(await kind.getAttribute("aria-invalid"),"true");
    assert.equal(await kind.evaluate(field => field === document.activeElement),true);
  }
  await button(page,"Create workspace").click();
  await heading(page,businessName(device));
  if (!baseline) assert.deepEqual(writes.at(-1).assets,device === "desktop" ?
    [{label:"Fictional checkout tablet",kind:"device"}] : [{label:"",kind:""}]);
}

async function makeFinding(page,address) {
  await page.goto(`${address}/#secure`);
  await heading(page,"Business security self-assessment");
  for (const question of await page.locator("fieldset.question").all()) {
    const name = await question.locator("input").first().getAttribute("name");
    await question.locator(`input[value=${name === "mfa" ? "no" : "yes"}]`).check();
  }
  await button(page,"Save assessment").click();
  await page.getByText("Assessment saved. Results are self-reported.",{exact:true}).waitFor();
}

async function checkContrast(page) {
  const samples = await page.evaluate(() => {
    const tokens = getComputedStyle(document.documentElement);
    const pairs = [["--ink","--bg"],["--muted","--bg"],["--accent","--surface"],
      ["--accent-ink","--accent"],["--priority-high","--priority-high-bg"],["--priority-medium","--priority-medium-bg"]];
    const luminance = token => {
      const hex = tokens.getPropertyValue(token).trim().slice(1);
      const rgb = hex.length === 3 ? [...hex].map(digit => digit.repeat(2)) : hex.match(/.{2}/g);
      return rgb.map(channel => parseInt(channel,16)/255)
        .map(value => value <= 0.04045 ? value/12.92 : ((value+0.055)/1.055)**2.4)
        .reduce((total,value,index) => total + value*[0.2126,0.7152,0.0722][index],0);
    };
    return pairs.map(pair => {
      const [lighter,darker] = pair.map(luminance).sort((a,b) => b-a);
      return [pair.join(" / "),(lighter+0.05)/(darker+0.05)];
    });
  });
  for (const [label,ratio] of samples) assert.ok(ratio >= 4.5,`${label} contrast is ${ratio.toFixed(2)}:1`);
}

async function exerciseIntelligence(page,address,device) {
  await page.goto(`${address}/#assistant-receptionist`);
  await heading(page,"Receptionist");
  const rawMessage = "We already paid RM5000 to a new supplier account. Fictional marker 7QT";
  await page.getByLabel("What happened?").fill(rawMessage);
  await button(page,"Get guidance").click();
  await heading(page,"Act now");
  assert.equal(await page.locator(".urgent-guidance").evaluate(block => block === document.activeElement),true);
  const result = page.locator("#reception-result");
  assert.match(await result.textContent(),/997/);
  assert.doesNotMatch(await result.textContent(),/Fictional marker 7QT/);
  assert.equal(await page.getByLabel("What happened?").inputValue(),"");
  assert.equal(await result.locator("h3").first().textContent(),"Act now");
  assert.equal(await result.getByRole("link",{name:"Report an incident"}).getAttribute("href"),"#recover-new");
  await capture(page,device,"receptionist-urgent");
  await page.getByLabel("Language / Bahasa").selectOption("ms");
  await heading(page,"Penyambut tetamu");
  await page.getByLabel("Apakah yang berlaku?").fill("Akaun e-mel kami telah digodam");
  await button(page,"Dapatkan panduan").click();
  await heading(page,"Bertindak sekarang");
  assert.match(await result.textContent(),/mendesak/);

  await page.goto(`${address}/#knowledge`);
  await heading(page,"Pustaka pengetahuan");
  await page.getByRole("link",{name:"Turn on a second sign-in step",exact:true}).waitFor();
  await page.getByLabel("Kata carian").fill("backup restore");
  await page.getByLabel("Perkhidmatan",{exact:true}).selectOption("secure");
  await button(page,"Cari").click();
  const match = page.locator("#knowledge-matches").getByRole("link",{name:"Buat sandaran dan uji pemulihan"});
  await match.click();
  await heading(page,"Buat sandaran dan uji pemulihan");
  await heading(page,"Langkah yang perlu diambil");
  assert.equal(await page.locator("article ol").getAttribute("lang"),"en");
  await page.reload();
  assert.equal(await page.locator("html").getAttribute("lang"),"ms-MY");
  await page.goto(`${address}/#settings`);
  await heading(page,"Tetapan");
  await page.getByLabel("Language / Bahasa").selectOption("en");
  await page.goto(`${address}/#knowledge-mfa-basics`);
  await heading(page,"Turn on a second sign-in step");
  const reference = page.locator("article a[target='_blank']").first();
  assert.equal(await reference.getAttribute("rel"),"noopener noreferrer");
  assert.match(await reference.getAttribute("href"),/^https:\/\/(?:knowledge\.workspace\.google\.com|learn\.microsoft\.com)\//);
}

async function createLinkedRecords(page,address) {
  await page.goto(`${address}/#verify`);
  await page.getByLabel("Sender address").fill("synthetic@relay.example");
  await page.getByLabel("Message content").fill("Privacy marker 9PT: please share your OTP.");
  await page.getByRole("checkbox",{name:"Google Workspace",exact:true}).check();
  await button(page,"Review and save").click();
  await heading(page,"For your business");
  await page.getByRole("link",{name:"Report exposure in Recover",exact:true}).click();
  await page.getByRole("checkbox",{name:"Sign-in details were shared",exact:true}).check();
  await page.getByRole("checkbox",{name:/My business is reporting/}).check();
  await button(page,"Create incident plan").click();
  await heading(page,"Recovery checklist");
  await page.goto(`${address}/#secure`);
  await button(page,"Explain my records").click();
  const explanation = page.locator("[data-specialist-result]");
  await explanation.getByRole("heading",{name:"Connections across services"}).waitFor();
  const connection = explanation.locator(".connection-item").filter({hasText:/Requests for sign-in details/});
  assert.match(await connection.textContent(),/Self-reported/);
  assert.match(await connection.textContent(),/Observed/);
  assert.match(await connection.textContent(),/Reported by your business/);
  const first = explanation.locator(".ranked-list > li").first();
  assert.match(await first.textContent(),/Contain the reported incident/);
  assert.doesNotMatch(await explanation.textContent(),/Fix: [a-z_ ]+$|Fix: mfa|Fix: shared/m, "plain-language recommendations");
  assert.match(await first.getByRole("link",{name:"Open next step"}).getAttribute("href"),/^#recover-case-incident-/);
  await page.goto(`${address}/#actions`);
  await page.getByText("Your business reported an open incident. Follow its containment steps first.",{exact:true}).first().waitFor();
  await page.goto(`${address}/#secure-website`);
  await heading(page,"Check the demonstration website");
  await page.getByRole("checkbox",{name:/I authorize a read-only check/}).check();
  await button(page,"Run website check").click();
  await page.getByText("Demonstration observations saved.",{exact:true}).waitFor();
  await page.goto(`${address}/#assistant`);
  await heading(page,"Synthetic specialist demonstration");
  await page.getByLabel("Scenario",{exact:true}).selectOption("account_exposure");
  await button(page,"Run scenario").click();
  await heading(page,"Rule-based baseline");
  assert.equal(await page.locator('input[name="approved"]').count(),0);
}

async function verifyReport(page,address,device) {
  await page.goto(`${address}/#reports`);
  await heading(page,"Security report");
  assert.equal(await button(page,"Print / Save as PDF").isVisible(),false);
  await button(page,"Generate report").click();
  const sheet = page.locator(".report-sheet");
  await sheet.getByRole("heading",{name:businessName(device),exact:true}).waitFor();
  assert.match(await sheet.textContent(),/Nothing in this report has been independently verified/);
  assert.match(await sheet.textContent(),/Self-reported/);
  assert.doesNotMatch(await sheet.textContent(),/Privacy marker 9PT|synthetic@relay\.example|Fictional marker 7QT/);
  if (device === "desktop") {
    assert.match(await sheet.textContent(),/Practice website results/);
    assert.match(await sheet.textContent(),/Observed in submitted fields/);
    assert.match(await sheet.textContent(),/Contain the reported incident/);
    assert.match(await sheet.textContent(),/Executive summary/);
    assert.match(await sheet.textContent(),/Start with/);
    const titles = await sheet.locator(".ranked-list > li > strong").allTextContents();
    assert.equal(new Set(titles).size,titles.length,"no duplicate recommendations");
    assert.ok(titles.every(title => !/^Fix: /.test(title)),"no internal labels");
    assert.equal(await sheet.locator(".ranked-list > li").filter({hasNot:page.locator(".evidence-list")}).count(),0,
      "every recommendation shows supporting evidence");
  } else {
    assert.doesNotMatch(await sheet.textContent(),/Fictional Melati Retail|Practice website results|Contain the reported incident/);
    await page.getByLabel("Language / Bahasa").selectOption("ms");
    await heading(page,"Laporan keselamatan");
    await button(page,"Jana laporan").click();
    await sheet.getByRole("heading",{name:"Ringkasan ruang kerja"}).waitFor();
    await capture(page,device,"report-ms");
    await page.getByLabel("Language / Bahasa").selectOption("en");
    await button(page,"Generate report").click();
    await sheet.waitFor();
  }
  if (device === "desktop") {
    await page.evaluate(() => { window.print = () => { document.body.dataset.printRequested = "yes"; }; });
    await button(page,"Print / Save as PDF").click();
    assert.equal(await page.locator("body").getAttribute("data-print-requested"),"yes");
    await page.emulateMedia({media:"print"});
    assert.equal(await button(page,"Generate report").isVisible(),false);
    assert.equal(await page.getByRole("navigation",{name:"Workspace",exact:true}).isVisible(),false);
    const pdf = await page.pdf({format:"A4",...(output ? {path:path.join(output,"synthetic-security-report.pdf")} : {})});
    assert.ok(pdf.length > 1000);
    // Pagination: compare exported pages with the print height of the report at A4 content width (178 x 265 mm).
    const pdfPages = (pdf.toString("latin1").match(/\/Type\s*\/Page(?!s)/g) || []).length;
    await page.setViewportSize({width:673,height:1002});
    const printHeight = await page.evaluate(() => document.documentElement.scrollHeight);
    const minimumPages = Math.max(1,Math.ceil(printHeight / 1002));
    const emptySections = await page.locator(".report-section:has(> .empty)").evaluateAll(nodes => nodes.filter(node => getComputedStyle(node).display !== "none").length);
    console.log(`PDF pages: ${pdfPages} (content needs about ${minimumPages}; print height ${printHeight}px; visible empty sections ${emptySections})`);
    assert.ok(pdfPages <= minimumPages + 1,"no more than one page lost to section breaks");
    assert.equal(emptySections,0,"empty report sections are omitted from print");
    await page.setViewportSize(sizes[device]);
    await page.emulateMedia({media:"screen"});
  }
  await capture(page,device,"reports");
}

async function exerciseDemo(page,device,apiPosts) {
  const stage = page.locator("[data-demo-chat]");
  const launcher = button(page,"Open example conversation");
  const documentBox = () => stage.evaluate(node => {
    const box = node.getBoundingClientRect();
    return {left:box.left + window.scrollX,top:box.top + window.scrollY,width:box.width,height:box.height};
  });
  const originalBox = await documentBox();
  const requestsBefore = apiPosts.length;
  assert.equal(await launcher.getAttribute("aria-expanded"),"false");
  assert.equal(await stage.locator(".shield-orbit").evaluate(node => getComputedStyle(node).animationName),"shield-orbit");
  await launcher.focus();
  await page.keyboard.press("Enter");
  assert.equal(await launcher.count(),0);
  const closer = button(page,"Close example");
  assert.equal(await closer.getAttribute("aria-expanded"),"true");
  await stage.getByRole("region",{name:"Illustrative transcript"}).getByText(/Pause the payment/).waitFor();
  assert.deepEqual(await documentBox(),originalBox,"opening the example does not shift layout");
  await capture(page,device,"landing-conversation");
  await page.keyboard.press("Escape");
  assert.equal(await launcher.getAttribute("aria-expanded"),"false");
  assert.equal(await launcher.evaluate(node => node === document.activeElement),true);
  await page.emulateMedia({reducedMotion:"reduce"});
  assert.equal(await stage.locator(".shield-orbit").evaluate(node => getComputedStyle(node).animationName),"none");
  await launcher.click();
  assert.equal(await stage.locator(".demo-turn").first().evaluate(node => getComputedStyle(node).animationName),"none");
  await closer.click();
  await page.emulateMedia({reducedMotion:"no-preference"});
  assert.equal(apiPosts.length,requestsBefore,"the public demonstration makes no API posts");
  await button(page,"Switch to dark theme").click();
  await capture(page,device,"dark-landing");
  await button(page,"Switch to light theme").click();
}

async function exerciseAssistantChat(page,address,device) {
  await page.goto(`${address}/#assistant`);
  await heading(page,"AI Assistant");
  const form = page.locator("#assistant-ask");
  const question = form.getByLabel("Your question");
  const send = button(page,"Ask assistant");
  const pending = form.getByRole("status");
  const log = page.getByRole("log",{name:"Workspace conversation"});
  const expand = button(page,"Expand conversation");
  const fit = button(page,"Fit conversation");
  const sample = "How can we protect Google Workspace?";
  await question.fill(sample);

  let release;
  const ready = new Promise(resolve => { release = resolve; });
  let posted;
  await page.route("**/api/assistant",async route => {
    if (route.request().method() !== "POST") return route.fallback();
    posted = route.request().postDataJSON();
    await ready;
    await route.fallback();
  },{times:1});
  try {
    await send.click();
    await pending.getByText("Working…").waitFor();
    assert.equal(await send.isDisabled(),true);
    await expand.focus();
    await page.keyboard.press("Space");
    assert.equal(await fit.getAttribute("aria-expanded"),"true");
    assert.equal(await question.inputValue(),sample);
    assert.equal(await pending.isVisible(),true);
    await capture(page,device,"assistant-loading");
  } finally { release(); }

  await log.getByText("Offline workspace guidance",{exact:true}).waitFor();
  assert.equal(posted.mode,"offline");
  assert.equal(posted.question,sample);
  await log.getByText("Self-reported",{exact:true}).first().waitFor();
  await log.getByRole("heading",{name:/Suggested next steps/}).waitFor();
  assert.equal(await log.locator(".assistant-bubble").evaluate(node => getComputedStyle(node).animationName),"message-in");
  await capture(page,device,"assistant-answer");
  await fit.click();
  assert.equal(await expand.getAttribute("aria-expanded"),"false");

  await page.route("**/api/assistant",route => route.fulfill({status:503,json:{error:"Assistant temporarily unavailable"}}),{times:1});
  await question.fill("What should I check next?");
  await send.click();
  await form.getByRole("alert").getByText("Assistant temporarily unavailable").waitFor();
  assert.equal(await send.isDisabled(),false);
  assert.equal(await question.inputValue(),"What should I check next?");
  assert.equal(await log.locator(".assistant-bubble").count(),1,"only the successful request adds advice");
  await capture(page,device,"assistant-error");
  await button(page,"Clear conversation").click();
  assert.equal(await log.locator(".assistant-bubble").count(),0);
  await page.emulateMedia({reducedMotion:"reduce"});
  await question.fill(sample);
  await send.click();
  await log.getByText("Offline workspace guidance",{exact:true}).waitFor();
  assert.equal(await log.locator(".assistant-bubble").evaluate(node => getComputedStyle(node).animationName),"none");
  await page.emulateMedia({reducedMotion:"no-preference"});
  await button(page,"Switch to dark theme").click();
  await capture(page,device,"dark-assistant");
  await button(page,"Switch to light theme").click();
}

async function exerciseSecondaryForms(page,address) {
  await page.goto(`${address}/#assets`);
  await button(page,"Add asset").click();
  await button(page,"Cancel").click();
  await button(page,"Add asset").click();
  await page.getByLabel("Asset name").fill("Fictional kiosk");
  await page.getByLabel("Asset type",{exact:true}).selectOption("device");
  await button(page,"Save asset").click();
  await button(page,"Edit Fictional kiosk").click();
  await page.getByLabel("Asset name").fill("Fictional checkout kiosk");
  await button(page,"Save asset").click();
  page.once("dialog",dialog => dialog.accept());
  await button(page,"Remove Fictional checkout kiosk").click();
  await page.getByText("Asset removed.",{exact:true}).waitFor();

  await page.goto(`${address}/#secure-findings`);
  await page.getByLabel("Finding status",{exact:true}).first().selectOption("work");
  await button(page,"Save finding status").click();
  await page.getByText("Finding status saved.",{exact:true}).waitFor();
  await page.goto(`${address}/#secure-evidence`);
  await heading(page,"Submit a synthetic screenshot");
  const screenshot = await page.request.get(`${address}/api/assistant/fixture/mfa`);
  assert.ok(screenshot.ok(),"built-in fictional screenshot is available");
  await page.getByLabel("Capture category").selectOption("mfa");
  await page.locator("#capture input[type=file]").setInputFiles({name:"fixture.png",mimeType:"image/png",buffer:await screenshot.body()});
  await page.getByRole("checkbox",{name:/I used synthetic data/}).check();
  await button(page,"Save screenshot").click();
  await page.getByText("Screenshot saved for human review.",{exact:true}).waitFor();
  const download = page.waitForEvent("download");
  await button(page,"Download PNG").click();
  assert.equal((await download).suggestedFilename(),"cyberbridge-evidence.png");
  await page.getByRole("link",{name:"Open in Assistant",exact:true}).click();
  await button(page,"Check saved evidence").click();
  await heading(page,"Screenshot result");
  await page.goto(`${address}/#secure-evidence`);
  page.once("dialog",dialog => dialog.accept());
  await button(page,"Delete screenshot").click();
  await page.getByText("Screenshot deleted.",{exact:true}).waitFor();

  await page.goto(`${address}/#verify-url`);
  await page.getByLabel("Suspicious URL").fill("https://example.invalid/fictional-invoice");
  await button(page,"Review and save").click();
  await page.waitForURL("**/#verify-case-*");
  page.once("dialog",dialog => dialog.accept());
  await button(page,"Remove saved report").click();
  await page.getByText("Saved investigation details removed.",{exact:true}).waitFor();
}

async function inspectDevice(browser,address,device) {
  const page = await browser.newPage({viewport:sizes[device]});
  page.setDefaultTimeout(10000);
  const errors = [];
  const writes = [];
  const apiPosts = [];
  page.on("pageerror",error => errors.push(error.message));
  page.on("console",message => {
    if (message.type() !== "error") return;
    const text = message.text();
    const resource = message.location().url;
    const expected = [
      // Loopback deliberately has no production configuration. Its fallback can require a session.
      ["/config.json","401"],["/config.json","404"],["/api/ai","404"],["/api/onboarding","400"],["/api/assistant","503"],
    ];
    if (expected.some(([path,status]) => resource === address + path && text.includes(`status of ${status}`))) return;
    errors.push(`Console (${resource.replace(address,"")}): ${text}`);
  });
  await page.route("**/*",route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== address) {
      errors.push(`Unexpected off-origin request: ${url.origin}`);
      return route.abort();
    }
    if (request.method() === "POST" && url.pathname.startsWith("/api/")) {
      apiPosts.push(url.pathname);
      if (["/api/assistant","/api/assistant/screenshot","/api/ai/scenario"].includes(url.pathname) &&
          request.postDataJSON().mode === "live_synthetic") {
        errors.push("Unexpected live model request");
        return route.abort();
      }
    }
    if (url.pathname === "/api/onboarding" && request.method() === "POST") writes.push(request.postDataJSON());
    return route.continue();
  });
  try {
    await page.goto(address);
    await page.getByRole("heading",{level:1}).waitFor();
    await capture(page,device,"landing");
    if (premium) await exerciseDemo(page,device,apiPosts);
    if (!baseline) {
      await checkContrast(page);
      await page.setViewportSize({width:320,height:760});
      await checkWidth(page,"320px landing");
      await page.setViewportSize(sizes[device]);
      await page.getByRole("link",{name:"How it works",exact:true}).first().click();
      await heading(page,"A clear path from questions to actions");
      await page.getByRole("link",{name:"Services",exact:true}).click();
      await heading(page,"Secure, Verify and Recover");
      await page.goto(`${address}/#register`);
      await heading(page,"Set up a business workspace");
      await capture(page,device,"register");
    }
    await onboard(page,address,device,writes);
    await makeFinding(page,address);
    for (const [route,title] of pages.slice(0,baseline ? 8 : pages.length)) {
      await page.goto(`${address}/#${route}`);
      await heading(page,title || businessName(device));
      await capture(page,device,route);
      if (!baseline) {
        await page.setViewportSize({width:320,height:760});
        await checkWidth(page,`320px ${route}`);
        await page.setViewportSize(sizes[device]);
      }
      if (route === "dashboard") await page.getByText("Self-reported",{exact:true}).first().waitFor();
    }
    if (premium) {
      await exerciseAssistantChat(page,address,device);
      if (device === "desktop") await exerciseSecondaryForms(page,address);
    }
    if (!baseline) {
      await exerciseIntelligence(page,address,device);
      if (device === "desktop") await createLinkedRecords(page,address);
      await verifyReport(page,address,device);
      await page.setViewportSize({width:320,height:760});
      await capture(page,device,"report-narrow");
      const sidebar = page.locator("#workspace-menu");
      assert.equal(await sidebar.isVisible(),false);
      await button(page,"Workspace navigation").click();
      assert.equal(await sidebar.isVisible(),true);
      assert.equal(await button(page,"Workspace navigation").getAttribute("aria-expanded"),"true");
      await page.keyboard.press("Escape");
      assert.equal(await button(page,"Workspace navigation").getAttribute("aria-expanded"),"false");
      assert.equal(await sidebar.isVisible(),false);
      assert.equal(await button(page,"Workspace navigation").evaluate(control => control === document.activeElement),true);
      await page.getByRole("link",{name:"Skip to content"}).focus();
      await page.keyboard.press("Enter");
      assert.equal(await page.locator("main").evaluate(main => main === document.activeElement),true);
    }
    await page.setViewportSize(sizes[device]);
    await page.goto(`${address}/#dashboard`);
    await heading(page,businessName(device));
    await button(page,"Switch to dark theme").click();
    await capture(page,device,"dark-dashboard");
    if (!baseline) await checkContrast(page);
    await page.reload();
    assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
    await page.goto(`${address}/#settings`);
    await heading(page,"Settings");
    if (!baseline) {
      await page.getByRole("radio",{name:"Light",exact:true}).check();
      assert.equal(await page.locator("html").getAttribute("data-theme"),"light");
    }
    await button(page,"Sign out").click();
    await heading(page,"Sign in to CyberBridge");
    if (!baseline) {
      await page.goto(`${address}/#reports`);
      await heading(page,"Sign in to CyberBridge");
      assert.equal(await page.locator(".report-sheet").count(),0);
    }
    assert.deepEqual(errors,[]);
    if (premium) console.log(`PASS ${device} premium chat: keyboard, reduced motion, stable example layout, real request, loading, error and recovery`);
    console.log(`PASS ${device} (${sizes[device].width}px): ${baseline ? "8 baseline routes" : "12 workspace routes, receptionist, knowledge, priorities, scoped reports and language"}, onboarding, assessment, theme and sign-out`);
  } finally {
    await page.close();
  }
}

async function main() {
  const scratch = await mkdtemp(path.join(tmpdir(),"cyberbridge-phase11-"));
  let browser;
  let server;
  try {
    if (output) await mkdir(output,{recursive:true});
    server = await startServer(path.join(scratch,"synthetic.sqlite3"));
    browser = await chromium.launch({executablePath:process.env.CB_CHROME || undefined,headless:true,
      args:["--disable-background-networking","--disable-crash-reporter"]});
    console.log(`Chromium ${browser.version()}`);
    for (const device of Object.keys(sizes)) await inspectDevice(browser,server.address,device);
  } finally {
    if (browser) await browser.close();
    if (server?.child.exitCode === null) {
      const stopped = new Promise(resolve => server.child.once("exit",resolve));
      server.child.kill();
      await stopped;
    }
    await rm(scratch,{recursive:true,force:true});
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
