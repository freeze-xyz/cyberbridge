"use strict";

// CB_PLAYWRIGHT_MODULE may point to a local playwright-core installation.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {mkdtemp, mkdir, rm} = require("node:fs/promises");
const {tmpdir} = require("node:os");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE || "playwright-core");

const baseline = process.env.CB_UI_BASELINE === "1";
const backend = path.join(process.env.CB_UI_REPO || path.resolve(__dirname,".."),"backend");
const output = process.env.CB_BROWSER_OUTPUT;
const sizes = {desktop:{width:1440,height:1000},mobile:{width:390,height:844}};
const fixtureName = "Fictional Melati Retail";
const pages = [
  ["dashboard",fixtureName], ["secure","Business security self-assessment"], ["verify","Verify"],
  ["recover","Recover"], ["assistant","AI Assistant"], ["assets","Digital Assets"], ["actions","Action Center"],
  ["settings","Settings"], ["assistant-receptionist","Receptionist preview"], ["reports","Security report preview"],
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
    fullPage:["landing","reports"].includes(name)});
}

async function checkWidth(page,label) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true,`${label} horizontal overflow`);
}

async function onboard(page,address,device,writes) {
  await page.goto(`${address}/#sign-in`);
  await page.getByRole("button",{name:new RegExp(device === "desktop" ? "Meranti Studio" : "Selat Trading")}).first().click();
  await heading(page,"Set up your business");
  await page.getByLabel("Business name").fill(fixtureName);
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
  await button(page,"Create workspace").click();
  await heading(page,fixtureName);
  if (!baseline) assert.deepEqual(writes.map(body => body.assets),device === "desktop" ?
    [[{label:"Fictional checkout tablet",kind:"device"}]] : [[]]);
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

async function inspectDevice(browser,address,device) {
  const page = await browser.newPage({viewport:sizes[device]});
  const errors = [];
  const writes = [];
  const requests = [];
  page.on("pageerror",error => errors.push(error.message));
  await page.route("**/*",route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== address) {
      errors.push(`Unexpected off-origin request: ${url.origin}`);
      return route.abort();
    }
    if (url.pathname.startsWith("/api/")) requests.push(url.pathname);
    if (url.pathname === "/api/onboarding" && request.method() === "POST") writes.push(request.postDataJSON());
    return route.continue();
  });
  try {
    await page.goto(address);
    await page.getByRole("heading",{level:1}).waitFor();
    await capture(page,device,"landing");
    if (!baseline) {
      await checkContrast(page);
      await page.setViewportSize({width:320,height:760});
      await checkWidth(page,"320px landing");
      await page.setViewportSize(sizes[device]);
    }
    await onboard(page,address,device,writes);
    await makeFinding(page,address);
    for (const [route,title] of pages.slice(0,baseline ? 8 : pages.length)) {
      await page.goto(`${address}/#${route}`);
      await heading(page,title);
      await capture(page,device,route);
      if (!baseline) {
        await page.setViewportSize({width:320,height:760});
        await checkWidth(page,`320px ${route}`);
        await page.setViewportSize(sizes[device]);
      }
      if (route === "dashboard") await page.getByText("Self-reported",{exact:true}).first().waitFor();
    }
    if (!baseline) {
      await page.goto(`${address}/#assistant-receptionist`);
      await heading(page,"Receptionist preview");
      const requestCount = requests.length;
      await page.getByLabel("Example request").selectOption("payment");
      await page.getByText("Suggested service: Verify",{exact:true}).waitFor();
      await page.getByRole("link",{name:"Preview example report"}).click();
      await heading(page,"Security report preview");
      assert.equal(await page.getByText(fixtureName,{exact:true}).count(),1); // Sidebar only.
      assert.equal(await page.locator(".report-sheet").getByText("Self-reported",{exact:true}).count(),1);
      assert.equal(await page.locator(".report-sheet").getByText("Observed",{exact:true}).count(),1);
      assert.equal(await page.locator(".report-sheet").getByText("Inferred",{exact:true}).count(),1);
      assert.equal(requests.length,requestCount);
      await page.setViewportSize({width:320,height:760});
      await capture(page,device,"report-narrow");
      await button(page,"Workspace navigation").click();
      assert.equal(await button(page,"Workspace navigation").getAttribute("aria-expanded"),"true");
      await page.keyboard.press("Escape");
      assert.equal(await button(page,"Workspace navigation").getAttribute("aria-expanded"),"false");
      assert.equal(await button(page,"Workspace navigation").evaluate(control => control === document.activeElement),true);
      await page.getByRole("link",{name:"Skip to content"}).focus();
      await page.keyboard.press("Enter");
      assert.equal(await page.locator("main").evaluate(main => main === document.activeElement),true);
    }
    await page.setViewportSize(sizes[device]);
    await page.goto(`${address}/#dashboard`);
    await heading(page,fixtureName);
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
    console.log(`PASS ${device} (${sizes[device].width}px): ${baseline ? 8 : 10} workspace routes, onboarding, assessment, theme and sign-out`);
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
