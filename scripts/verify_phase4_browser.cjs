// Production bundle with synthetic HTTP only. No salon database or real account.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || "playwright-core");
const root = path.resolve(__dirname, ".."), dist = path.join(root, "frontend/dist");
async function run() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome", headless: true });
  const cases = [], errors = [], requests = [];
  let page, actor = "desk", mode = "", held, release, status = "BOOKED", revoked = false;
  const day = "2026-11-23";
  const branches = [
    { id:"A",name:"Central salon",timezone:"Asia/Kolkata",currency_code:"INR",today:day },
    { id:"B",name:"Harbour salon",timezone:"America/New_York",currency_code:"USD",today:day }
  ];
  const codes = ["APPOINTMENT_VIEW","APPOINTMENT_CREATE","APPOINTMENT_UPDATE","BILLING_VIEW","BILLING_CREATE"];
  const invoice = { id:"old",invoice_number:"BILL-OLD",branch_id:"A",customer_name:"Earlier guest",currency_code:"INR",
    subtotal:"100",discount_amount:"0",tax_amount:"0",total_amount:"100",paid_amount:"0",balance_due:"75",
    credited_amount:"25",credited_tax_amount:"0",balance_carried_amount:"0",transferred_amount:"0",
    status:"PARTIALLY_PAID",created_at:"2026-09-01T10:00:00Z",lines:[],payments:[],credits:[],returns:[] };
  const appointment = { id:"visit",branch_id:"A",branch_name:"Central salon",customer_id:"guest",
    customer_name:"A guest",customer_phone:null,appointment_number:"APT-A",status:"BOOKED",booking_source:"APPOINTMENT",
    scheduled_start:day+"T04:30:00Z",scheduled_end:day+"T05:00:00Z",service_name:"Haircut",services:[],notes:null };
  try {
    page = await browser.newPage({ viewport:{width:1440,height:1000} });
    page.setDefaultTimeout(10000);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", async route => {
      const req = route.request(), url = new URL(req.url()), endpoint = url.pathname;
      if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))) {
        const file = path.resolve(dist, "."+(endpoint === "/"?"/index.html":endpoint));
        if(!file.startsWith(dist+path.sep)||!fs.existsSync(file)) return route.fulfill({status:404});
        return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
      }
      const headers = {"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Allow-Methods":"GET,POST,PATCH,OPTIONS"};
      const send=(json,status=200)=>route.fulfill({status,headers,json});
      if(req.method()==="OPTIONS") return route.fulfill({status:204,headers});
      requests.push(endpoint+url.search);
      if(endpoint==="/health")return send({status:"ok"});
      if(endpoint==="/auth/login"){actor=req.postDataJSON().username;return send({user_id:actor,organization_id:"org",access_token:"fixture",force_password_change:false});}
      if(endpoint==="/users/me/access") {
        const own = revoked ? [] : actor==="cashier"?["BILLING_VIEW"]:actor==="reception"?["APPOINTMENT_VIEW"]:codes;
        return send({permission_codes:own,organization_grants:[],shared_customer_permission_codes:[],
          branch_grants:{A:own,B:revoked?[]:["APPOINTMENT_VIEW"]}});
      }
      if(endpoint==="/dashboard/context")return send({branches:revoked?[]:branches});
      if(endpoint==="/dashboard/operations"){
        const branch=url.searchParams.get("branch_id"), date=url.searchParams.get("business_date");
        if(mode==="hold"&&branch==="A"){held();await new Promise(resolve=>release=resolve);}
        if(mode==="fail"||mode==="initialFail")return send({detail:"Temporary visit service failure"},503);
        return send({generated_at:new Date().toISOString(),business_date:date,branch_id:branch,list_limit:30,
          metrics:{visits:501,expected:status==="BOOKED"?500:499,checked_in:status==="BOOKED"?0:1,in_progress:1,completed:0,walk_ins:1,past_due:2,awaiting_checkout:0,cancelled:0,no_show:0},
          current_queue:{waiting:1,average_wait_minutes:12.5,oldest_arrival:day+"T01:00:00Z"},
          work_total:501,work:[{...appointment,id:branch==="A"?"visit":"b-visit",customer_name:branch+" guest",appointment_number:"APT-"+branch,status,checkout_ready:false}]});
      }
      if(endpoint==="/dashboard/finance")return send({generated_at:new Date().toISOString(),day_closed:false,list_limit:30,
        summary:{net_invoiced_total:"175.25",total_recorded_collections:"220.75",outstanding_balance_as_of_now:"75",deposit_liability_as_of_now:"400"},
        outstanding_count:1,outstanding:[{...invoice,customer_name_snapshot:"Earlier guest"}]});
      if(endpoint==="/appointments/visit/status"){assert.equal(req.postDataJSON().status,"CHECKED_IN");status="CHECKED_IN";return send({...appointment,status});}
      if(endpoint==="/appointments/context")return send({default_branch_id:"B",branches,branch_selection_required:false,can_manage_organization_settings:false});
      if(endpoint==="/appointments")return send(url.searchParams.has("appointment_id")?[{...appointment,status}]:[]);
      if(endpoint==="/appointment-settings")return send({effective_settings:{walk_ins_enabled:true}});
      if(endpoint==="/billing/context") {
        const b=branches.find(x=>x.id===url.searchParams.get("branch_id"))||branches[1];
        return send({branch_id:b.id,branches,currency_code:b.currency_code,policy:{default_tax_rate_percent:"0",allow_credit_sales:true},services:[],products:[],employees:[]});
      }
      if(endpoint==="/billing/invoices")return send([]); // target deliberately outside recent list
      if(endpoint==="/billing/invoices/old")return send(invoice);
      return send([]);
    });
    async function login(name="desk") {
      await page.goto("http://127.0.0.1:5173");
      await page.evaluate(()=>{localStorage.clear();sessionStorage.clear()});
      await page.reload();
      await page.getByLabel("Username",{exact:true}).fill(name);
      await page.getByLabel("Password",{exact:true}).fill("fixture");
      await page.getByLabel("Password",{exact:true}).press("Enter");
      await page.getByRole("heading",{name:"Daily operations",exact:true}).waitFor();
    }
    async function dashboard() {
      await page.getByRole("button",{name:"Dashboard",exact:true}).click();
      await page.getByText("A guest",{exact:true}).waitFor();
    }
    const visits=()=>page.getByRole("region",{name:"Visit operations"});
    const billing=()=>page.getByRole("region",{name:"Billing overview"});
    await login();
    await page.getByText("A guest",{exact:true}).waitFor();
    assert.match(await billing().innerText(), /175[.,]25/);
    assert.equal(await visits().getByText("501",{exact:true}).count(),1);
    cases.push("branch-scoped exact counts and currency precision render");
    await page.getByRole("button",{name:"Check in",exact:true}).click();
    await page.getByText("checked in",{exact:true}).waitFor();
    assert(requests.includes("/appointments/visit/status"));
    cases.push("direct check-in reuses existing endpoint and refreshes status");
    mode="fail";
    await page.getByRole("button",{name:"Refresh",exact:true}).click();
    await visits().getByRole("alert").waitFor();
    assert.match(await visits().innerText(),/Stale data/);
    assert.match(await visits().innerText(),/501/);
    assert(!await billing().getByRole("alert").count());
    mode="";
    await visits().getByRole("button",{name:"Retry",exact:true}).click();
    await visits().getByRole("alert").waitFor({state:"hidden"});
    cases.push("partial failure retains labelled last-good visits while finance succeeds");
    const heldRequest=new Promise(resolve=>held=resolve);
    mode="hold";
    await page.getByRole("button",{name:"Refresh",exact:true}).click();
    await heldRequest;
    await page.getByLabel("Dashboard branch").selectOption("B");
    await page.getByText("B guest",{exact:true}).waitFor();
    assert.equal(await billing().count(),0);
    assert.equal(await page.getByRole("button",{name:"New appointment",exact:true}).count(),0);
    mode="";release();
    await page.waitForTimeout(150);
    assert.equal(await page.getByText("A guest",{exact:true}).count(),0);
    cases.push("branch switch discards delayed old response and hides unauthorized actions and finance");
    await page.getByLabel("Dashboard branch").selectOption("A");
    await page.getByText("A guest",{exact:true}).waitFor();
    await page.getByLabel("Dashboard date").fill("2026-11-22");
    await page.waitForResponse(res=>res.url().includes("/dashboard/operations?")&&res.url().includes("2026-11-22"));
    await page.getByRole("button",{name:"New appointment",exact:true}).click();
    await page.getByRole("heading",{name:"New appointment",exact:true}).waitFor();
    assert(await page.getByText("Branch: Central salon",{exact:true}).count());
    assert(await page.locator('input[type="datetime-local"]').evaluateAll(items=>items.some(x=>x.value.startsWith("2026-11-22"))));
    cases.push("new appointment opens existing modal with chosen branch and date");
    await page.getByRole("button",{name:"Close appointment modal",exact:true}).click();
    await dashboard();
    await page.getByRole("button",{name:"Open APT-A",exact:true}).click();
    await page.getByText("Selected visit",{exact:true}).waitFor();
    await page.getByRole("heading",{name:"A guest",exact:true}).waitFor();
    assert(requests.some(x=>x.includes("/appointments?")&&x.includes("appointment_id=visit")&&x.includes("branch_id=A")));
    cases.push("visit opens beyond recent-list cap with branch-specific actions");
    await dashboard();
    await page.getByRole("button",{name:"Open BILL-OLD",exact:true}).click();
    await page.getByText("Invoice details",{exact:true}).waitFor();
    assert(requests.includes("/billing/invoices/old"));
    assert(requests.includes("/billing/context?branch_id=A"));
    cases.push("older outstanding invoice opens by identity at selected branch");
    await dashboard();
    await page.screenshot({path:path.join(root,".test-tmp/phase4-desktop.png"),fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await page.getByRole("complementary",{name:"Main navigation"}).waitFor({state:"hidden"});
    await page.getByRole("button",{name:"Open navigation",exact:true}).click();
    await page.getByRole("complementary",{name:"Main navigation"}).waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("complementary",{name:"Main navigation"}).waitFor({state:"hidden"});
    assert(await page.getByRole("button",{name:"Open navigation",exact:true}).evaluate(button=>button===document.activeElement));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
    assert(await visits().locator("table").evaluate(table=>table.parentElement.scrollWidth>table.parentElement.clientWidth));
    await page.screenshot({path:path.join(root,".test-tmp/phase4-mobile.png"),fullPage:true});
    cases.push("mobile navigation closes with Escape and restores focus; table scrolling stays contained");
    await page.setViewportSize({width:1440,height:1000});
    await login("reception");
    await page.getByText("A guest",{exact:true}).waitFor();
    assert.equal(await billing().count(),0);
    assert.equal(await page.getByRole("button",{name:"Check in",exact:true}).count(),0);
    cases.push("read-only receptionist has operational data without billing or mutation controls");
    mode="initialFail";
    await login("reception");
    await visits().getByRole("alert").waitFor();
    assert(!await visits().getByText("0",{exact:true}).count());
    assert.match(await visits().innerText(),/Data unavailable/);
    cases.push("initial failure shows unavailable data instead of zero activity");
    mode="";
    await login("cashier");
    await billing().waitFor();
    assert.equal(await visits().count(),0);
    cases.push("cashier sees finance independently of appointment permission");
    revoked=true;
    await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
    await billing().waitFor({state:"hidden"});
    assert.equal(await page.getByText("Earlier guest",{exact:true}).count(),0);
    cases.push("permission refresh clears revoked financial information");
    assert.deepEqual(errors,[]);
    const report={status:"pass",browser:browser.version(),cases_passed:cases.length,cases,scope:"Synthetic HTTP; production bundle; no live data"};
    fs.writeFileSync(path.join(root,"project-planning/evidence/phase4-browser.json"),JSON.stringify(report,null,2)+"\n");
    process.stdout.write(JSON.stringify(report,null,2)+"\n");
  } catch(error) {
    if(page)await page.screenshot({path:path.join(root,".test-tmp/phase4-failure.png"),fullPage:true});
    throw error;
  } finally { await browser.close(); }
}
run().catch(error=>{console.error(error);process.exitCode=1});
