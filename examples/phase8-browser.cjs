"use strict";

// Optional local-only regression runner. Point CB_PLAYWRIGHT_MODULE at an installed playwright-core.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {mkdtemp, mkdir, rm, writeFile} = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const {chromium} = require(process.env.CB_PLAYWRIGHT_MODULE || "playwright-core");

const backend = path.resolve(__dirname,"../backend");
const output = process.env.CB_BROWSER_OUTPUT;
const suites = [];
const titles = {
  account:"Business email or account compromise", website:"Website compromise", data:"Potential customer data exposure",
  payment:"Suspicious payment or financial fraud", files:"Lost or inaccessible business files", ransomware:"Suspected ransomware",
};
const role = (page,type,name) => page.getByRole(type,{name,exact:true}).first();
const heading = (page,name) => role(page,"heading",name).waitFor();
const button = (page,name) => role(page,"button",name);

function startServer(database) {
  return new Promise((resolve,reject) => {
    const child = spawn(process.env.CB_PYTHON || "python",["-B","-m","cyberbridge.dev_server","--port","0","--db",database],{
      cwd:backend,windowsHide:true,env:{...process.env,CB_LIVE_AI:"false",AWS_EC2_METADATA_DISABLED:"true"},
    });
    const timer = setTimeout(()=>{ child.kill(); reject(new Error("The local audit server did not start")); },15000);
    child.stdout.on("data",data=>{
      const address=data.toString().match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
      if (address) { clearTimeout(timer); resolve({child,address}); }
    });
    child.once("error",error=>{ clearTimeout(timer); reject(error); });
  });
}

async function onboard(page) {
  await page.getByRole("button",{name:/Meranti Studio/}).click();
  await heading(page,"Set up your business");
  await page.getByLabel("Business name").fill("Fictional Melati Retail");
  await page.getByLabel("Business type").selectOption("Retail");
  await page.getByLabel("Business size").selectOption({label:"2–10 people"});
  await button(page,"Continue").click();
  await role(page,"checkbox","Website").check();
  await page.locator("input[name=website]").fill("melati.example");
  await page.getByLabel("Business email platform").selectOption("Google Workspace");
  await page.getByLabel("Cloud storage platform").selectOption("Google Drive");
  await button(page,"Continue").click();
  await page.getByLabel("Employee accounts").selectOption("Individual accounts");
  await page.getByLabel("Backup practices").selectOption("Unsure");
  await button(page,"Create workspace").click();
  await heading(page,"Fictional Melati Retail");
}

async function screen(page,name) {
  if (!output) return;
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:path.join(output,name+".png"),fullPage:true,animations:"disabled"});
}

async function visit(page,url,route) {
  await page.goto(`${url}/#${route}`,{waitUntil:"domcontentloaded"});
}

async function report(page,url,kind) {
  await visit(page,url,"recover-new");
  await heading(page,"Report a business incident");
  await page.getByLabel("Incident type").selectOption(kind);
  await page.getByLabel("Incident description").fill("Fictional incident response exercise");
}

async function complete(page,index) {
  const form=page.locator("form[data-action-id]").nth(index);
  await form.getByLabel("Status",{exact:true}).selectOption("done");
  await form.getByRole("button",{name:"Save status"}).click();
  await page.getByText(`${index+1} of 3 steps reported complete.`,{exact:true}).waitFor();
}

async function assess(page,url,answer) {
  if (url) await visit(page,url,"secure");
  await heading(page,"Business security self-assessment");
  for(const group of await page.locator("fieldset.question").all()) {
    const key=await group.locator("input").first().getAttribute("name");
    await group.locator(`input[value=${key==="mfa"?answer:"yes"}]`).check();
  }
  await button(page,"Save assessment").click();
  await page.getByText("Assessment saved. Results are self-reported.",{exact:true}).waitFor();
}

async function main() {
  const scratch = await mkdtemp(path.join(os.tmpdir(),"cyberbridge-phase8-"));
  if (output) await mkdir(output,{recursive:true});
  let browser, server;
  try {
    server = await startServer(path.join(scratch,"workspace.sqlite3"));
    const {address} = server;
    browser = await chromium.launch({executablePath:process.env.CB_CHROME || undefined,headless:true,
      args:["--disable-background-networking","--disable-crash-reporter"]});
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("request",request=>{ if (new URL(request.url()).origin !== address) errors.push("Unexpected off-origin request"); });
    await visit(page,address,"sign-in");
    await onboard(page);
    await page.getByText("0/8",{exact:true}).waitFor();
    await screen(page,"dashboard-after");
    suites.push({id:"AUD-05-browser",status:"PASS",coverage:"0/8"});

    for (const [kind,title] of Object.entries(titles)) {
      await report(page,address,kind);
      await button(page,"Create incident plan").click();
      await heading(page,"Recovery checklist");
      await heading(page,title);
      assert.equal(await page.locator("form[data-action-id]").count(),3);
      await complete(page,0);
      await page.reload();
      await page.getByText("1 of 3 steps reported complete.",{exact:true}).waitFor();
      suites.push({id:`AUD-01-browser-${kind}`,status:"PASS",steps:3,progressPersisted:true});
    }

    await report(page,address,"account");
    await role(page,"checkbox","Unexpected encryption or ransom message").check();
    await role(page,"checkbox","Funds were sent or moved").check();
    const immediate = page.locator("[data-recover-immediate]");
    assert.match(await immediate.textContent(),/isolate affected devices/);
    assert.match(await immediate.textContent(),/997/);
    await page.route("**/api/recover/incidents",route=>route.fulfill({status:503,json:{error:"Business storage is temporarily unavailable"}}));
    await button(page,"Create incident plan").click();
    await page.getByText("Business storage is temporarily unavailable",{exact:true}).waitFor();
    assert.match(await immediate.textContent(),/isolate affected devices/);
    await screen(page,"urgent-guidance-save-error");
    await page.unroute("**/api/recover/incidents");
    await button(page,"Create incident plan").click();
    await heading(page,"Suspected ransomware");
    suites.push({id:"AUD-02-browser",status:"PASS",immediateGuidanceAfter503:true});

    await assess(page,address,"no");
    await visit(page,address,"verify");
    await page.getByLabel("Sender address").fill("fictional@relay.example");
    await page.getByLabel("Separately known domain (optional)").fill("supplier.example");
    await page.getByLabel("Message content").fill("Fictional mixed-language exercise mentions a request to share an OTP.");
    await role(page,"checkbox","Google Workspace").check();
    await button(page,"Review and save").click();
    await heading(page,"For your business");
    await role(page,"link","Report exposure in Recover").click();
    await role(page,"checkbox","Sign-in details were shared").check();
    await page.getByRole("checkbox",{name:/My business is reporting/}).check();
    await button(page,"Create incident plan").click();
    await heading(page,"Recovery checklist");
    await page.getByText(/enable MFA for affected users in Google Workspace/).waitFor();
    await screen(page,"context-open-mfa");
    await complete(page,0);
    await role(page,"link","Reassess in Secure").click();
    await assess(page,null,"yes");
    await page.getByText("1 linked Secure reassessment",{exact:true}).waitFor();
    await report(page,address,"account");
    await role(page,"checkbox","Sign-in details were shared").check();
    await role(page,"checkbox","Google Workspace").check();
    await button(page,"Create incident plan").click();
    await heading(page,"Recovery checklist");
    await page.getByText(/Confirm the second sign-in step remains enabled/).waitFor();
    assert.equal(await page.getByText(/enable MFA for affected users/).count(),0);
    await screen(page,"context-remediated-mfa");
    suites.push({id:"AUD-06-browser-account",status:"PASS",currentGapChangesResponse:true,linkedReassessment:true});

    await visit(page,address,"verify-invoice");
    for (const [side,amount,account] of [["previous","100.00","9000001234"],["incoming","120.00","8000006789"]]) {
      await page.locator(`input[name=${side}_supplier]`).fill("Example Paperworks");
      await page.locator(`input[name=${side}_amount]`).fill(amount);
      await page.locator(`input[name=${side}_account]`).fill(account);
    }
    await page.getByRole("checkbox",{name:/independently checked the previous/}).check();
    await button(page,"Compare and save").click();
    await page.getByText("•••• 6789",{exact:true}).waitFor();
    await role(page,"link","Report exposure in Recover").click();
    await role(page,"checkbox","Funds were sent or moved").check();
    await page.getByRole("checkbox",{name:/My business is reporting/}).check();
    await button(page,"Create incident plan").click();
    await heading(page,"Recovery checklist");
    await page.getByText(/Flag the changed payment fields in the saved review/).waitFor();
    await screen(page,"payment-after");
    const caseLink = new URL(page.url()).hash;
    await role(page,"link","Open Action Center").click();
    await heading(page,"Action Center");
    await page.getByText("Contact your bank and verify changed details",{exact:true}).waitFor();
    await visit(page,address,caseLink.slice(1));
    await heading(page,"Recovery checklist");
    suites.push({id:"AUD-06-browser-payment",status:"PASS",invoiceEvidenceChangesResponse:true,actionCenterSynchronized:true});

    await visit(page,address,"secure-unknown-example");
    await heading(page,"Page unavailable");
    assert.deepEqual(errors,[]);
    suites.push({id:"AUD-09-browser",status:"PASS",uncaughtErrors:0});
    console.log(`${suites.length} Phase 8 browser checks passed`);
  } finally {
    if (process.env.CB_BROWSER_RESULTS) {
      await writeFile(process.env.CB_BROWSER_RESULTS,JSON.stringify({browser:browser?.version(),results:suites},null,2));
    }
    if (browser) await browser.close();
    if (server?.child.exitCode===null) {
      const stopped=new Promise(resolve=>server.child.once("exit",resolve));
      server.child.kill();
      await stopped;
    }
    await rm(scratch,{recursive:true,force:true});
  }
}

main().catch(error=>{ console.error(error); process.exitCode=1; });
