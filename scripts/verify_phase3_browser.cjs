// Synthetic HTTP only: production UI recovery of uncertain financial responses.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_CORE_PATH || "playwright-core");
const root=path.resolve(__dirname,".."), dist=path.join(root,"frontend/dist");
async function run(){
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||"chrome",headless:true});
  const cases=[];
  let page;
  try{
    page=await browser.newPage({viewport:{width:1360,height:950}});
    page.setDefaultTimeout(10000);
    const errors=[]; page.on("pageerror",e=>{errors.push(e.message);process.stderr.write("Browser error: "+e.message+"\n");});
    let closeRecord=null, correctionPosts=[], policy={default_tax_rate_percent:"0",allow_credit_sales:true};
    let actor="cashier", invoiceMode="COMMIT_LOST", invoicePosts=[], paymentPosts=[];
    const outcomes=new Map();
    const baseInvoice={id:"old",invoice_number:"BILL-OLD",branch_id:"A",customer_name:"Test Guest",currency_code:"INR",
      subtotal:"1000",discount_amount:"0",tax_amount:"0",total_amount:"1000",paid_amount:"0",balance_due:"1000",
      balance_carried_amount:"0",transferred_amount:"0",credited_amount:"0",credited_tax_amount:"0",credits:[],returns:[],
      status:"UNPAID",created_at:new Date().toISOString(),lines:[{id:"line",service_name:"Haircut",quantity:1,unit_price:"1000",line_total:"1000"}],payments:[]};
    await page.route("**/*",async route=>{
      const req=route.request(),url=new URL(req.url());
      if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
        const file=path.resolve(dist,"."+(url.pathname==="/" ? "/index.html":url.pathname));
        if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
        return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
      }
      const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization",
        "Access-Control-Allow-Methods":"GET,POST,OPTIONS"};
      const send=(json,status=200)=>route.fulfill({status,headers,json});
      if(req.method()==="OPTIONS")return route.fulfill({status:204,headers});
      const endpoint=url.pathname;
      if(endpoint==="/auth/login"){actor=req.postDataJSON().username;return send({user_id:actor,organization_id:"org",access_token:"fixture",force_password_change:false});}
      if(endpoint==="/health")return send({status:"ok"});
      if(endpoint==="/reports/sales-revenue")return send({available_branches:[{id:"A",name:"Branch A",currency_code:"INR"}],results:[]});
      if(endpoint==="/users/me/access"){
        const codes=actor==="viewer"?["BILLING_VIEW"]:actor==="manager"?["BILLING_CREATE","BILLING_VIEW","BILLING_REFUND","BILLING_CLOSE","BILLING_POLICY_MANAGE"]:["BILLING_CREATE","BILLING_VIEW"];
        return send({permission_codes:codes,organization_grants:[],shared_customer_permission_codes:[],branch_grants:{A:codes}});
      }
      if(endpoint==="/billing/context")return send({policy,branches:[{id:"A",name:"Branch A",currency_code:"INR",timezone:"Asia/Kolkata"}],branch_id:"A",currency_code:"INR",
        services:actor==="viewer"?[]:[{id:"cut",service_name:"Haircut",service_code:"CUT",category_name:"Hair",price:"1000",duration_minutes:30}],products:[],employees:[]});
      if(endpoint==="/branch-operations/branches")return send([{id:"A",name:"Branch A",code:"A",timezone:"Asia/Kolkata"}]);
      if(endpoint==="/billing/branches/A/settings"){
        if(req.method()==="POST"){const body=req.postDataJSON();policy={default_tax_rate_percent:body.default_tax_rate_percent,allow_credit_sales:body.allow_credit_sales};outcomes.set(body.idempotency_key,policy)}
        return send(policy);
      }
      const snapshot={fingerprint:"a".repeat(64),currency_code:"INR",expected_tenders:{CASH:"100",CARD:"0",UPI:"0",BANK_TRANSFER:"0",OTHER:"0"},invoice_count:1,invoiced_sales:"100",credits:"0",payment_returns:"0",deposit_receipts:"0",deposit_refunds:"0"};
      if(endpoint==="/billing/branches/A/reconciliation")return send({snapshot,closes:closeRecord?[closeRecord]:[]});
      if(endpoint.startsWith("/billing/branches/A/close/")){
        const body=req.postDataJSON();closeRecord={id:"close",revision:1,business_date:endpoint.split("/").pop(),closed_at:new Date().toISOString(),reopened_at:null,reopen_reason:null,reason:body.reason,
          opening_float:body.opening_float,counted:body.counted,variance:{CASH:"0",CARD:"0",UPI:"0",BANK_TRANSFER:"0",OTHER:"0"},snapshot};
        outcomes.set(body.idempotency_key,closeRecord);return send(closeRecord,201);
      }
      if(endpoint==="/billing/invoices/old"&&req.method()==="GET")return send(baseInvoice);
      if(endpoint==="/billing/invoices/old/credits"&&req.method()==="POST"){
        const body=req.postDataJSON();correctionPosts.push(body);
        Object.assign(baseInvoice,{credited_amount:body.amount,balance_due:String(1000-Number(body.amount)),credits:[{id:"credit",kind:body.kind,amount:body.amount,tax_amount:"0",reason:body.reason,created_at:new Date().toISOString(),stock_returned:false}]});
        outcomes.set(body.idempotency_key,{id:"credit",amount:body.amount,currency_code:"INR",method:"CREDIT",invoice:baseInvoice});
        return route.abort("connectionreset");
      }
      if(endpoint.startsWith("/billing/commands/")){
        const found=outcomes.get(endpoint.split("/").pop());
        return send(found?{status:"COMMITTED",response:found}:{status:"NOT_COMMITTED"});
      }
      if(endpoint==="/billing/invoices"&&req.method()==="GET")return send([baseInvoice]);
      if(endpoint==="/billing/invoices"&&req.method()==="POST"){
        const body=req.postDataJSON();invoicePosts.push(body);
        if(invoiceMode==="VALIDATION")return send({detail:"Service price changed. Review the bill."},422);
        if(invoiceMode==="BEFORE_COMMIT_LOST"){invoiceMode="NORMAL";return route.abort("connectionreset");}
        const result={...baseInvoice,id:"new-"+body.idempotency_key,invoice_number:"BILL-NEW",paid_amount:"200",balance_due:"800",
          payments:[{id:"cash",amount:"200",method:"CASH",reference:null,received_at:new Date().toISOString()}]};
        outcomes.set(body.idempotency_key,result);
        if(invoiceMode==="COMMIT_LOST"){invoiceMode="NORMAL";return route.abort("connectionreset");}
        return send(result,201);
      }
      if(endpoint==="/billing/invoices/old/payments"&&req.method()==="POST"){
        const body=req.postDataJSON();paymentPosts.push(body);
        outcomes.set(body.idempotency_key,{id:"collection",invoice_id:"old",amount:"200.00",method:"CASH",
          currency_code:"INR",reference:null,paid_amount:"200.00",balance_due:"800.00",status:"PARTIALLY_PAID"});
        return route.abort("connectionreset");
      }
      return send([]);
    });
    async function login(name="cashier"){
      await page.goto("http://127.0.0.1:5173");
      await page.getByLabel("Username",{exact:true}).fill(name);
      await page.getByLabel("Password",{exact:true}).fill("fixture");
      await page.getByLabel("Password",{exact:true}).press("Enter");
      await page.getByRole("button",{name:"Sales & Billing",exact:true}).click();
    }
    async function openBill(){
      if(!await page.getByRole("button",{name:"New Bill / POS",exact:true}).isVisible())await page.getByRole("button",{name:"Sales & Billing",exact:true}).click();
      await page.getByRole("button",{name:"New Bill / POS",exact:true}).click();
      const newBill=page.getByRole("button",{name:"New bill",exact:true});
      if(await newBill.count())await newBill.click();
      const search=page.getByRole("combobox",{name:"Service selection",exact:true});
      await search.fill("Haircut");await search.press("Enter");
    }
    async function paymentStep(){
      await page.getByRole("button",{name:"Proceed to Payment →",exact:true}).click();
      await page.getByLabel("Amount",{exact:true}).fill("200");
      await page.getByRole("button",{name:"＋ Add",exact:true}).click();
    }
    await login();await openBill();
    assert(await page.getByLabel("Haircut price",{exact:true}).isDisabled());
    assert(await page.getByLabel("Haircut discount type",{exact:true}).isDisabled());
    await page.getByText("Bill discount & tax settings",{exact:true}).click();
    assert(await page.getByLabel("Tax rate (%)",{exact:true}).isDisabled());
    cases.push("Cashier cannot edit prices, discounts or tax controls");
    await paymentStep();
    await page.getByRole("button",{name:"Complete bill",exact:true}).click();
    await page.getByRole("button",{name:"Retry pending transaction",exact:true}).waitFor();
    assert(await page.getByRole("button",{name:"Complete bill",exact:true}).isDisabled());
    assert.equal(invoicePosts.length,1);
    const original=invoicePosts[0].idempotency_key;
    await login();await page.getByRole("button",{name:"New Bill / POS",exact:true}).click();
    await page.getByRole("button",{name:"Retry pending transaction",exact:true}).click();
    await page.getByRole("heading",{name:"Invoice & payment record",exact:true}).waitFor();
    assert.equal(invoicePosts.length,1);assert(outcomes.has(original));
    cases.push("Lost committed invoice response survives reload and recovers original receipt without a new POST");
    await page.getByRole("button",{name:"Payments & Balances",exact:true}).click();
    await page.getByText("BILL-OLD",{exact:true}).click();
    await page.getByLabel("Payment amount",{exact:true}).fill("200");
    await page.getByRole("button",{name:"Save payment",exact:true}).click();
    await page.getByRole("button",{name:"Retry pending transaction",exact:true}).click();
    await page.getByRole("heading",{name:"Recorded transaction",exact:true}).waitFor();
    assert.equal(paymentPosts.length,1);
    cases.push("Lost balance collection response recovers the original payment");
    await openBill();invoiceMode="BEFORE_COMMIT_LOST";await paymentStep();
    await page.getByRole("button",{name:"Complete bill",exact:true}).click();
    await page.getByRole("button",{name:"Retry pending transaction",exact:true}).click();
    await page.getByRole("heading",{name:"Invoice & payment record",exact:true}).waitFor();
    assert.deepEqual(invoicePosts[1],invoicePosts[2]);
    cases.push("Uncommitted uncertain request retries the identical payload and key");
    await openBill();invoiceMode="VALIDATION";await paymentStep();
    await page.getByRole("button",{name:"Complete bill",exact:true}).click();
    await page.getByRole("alert").filter({hasText:"Service price changed"}).waitFor();
    assert.equal(await page.getByRole("button",{name:"Retry pending transaction",exact:true}).count(),0);
    assert(await page.getByRole("button",{name:"← Back to bill",exact:true}).isEnabled());
    cases.push("Definitive validation rejection preserves editable bill");
    await login("viewer");await page.getByRole("button",{name:"Invoices & Sales History",exact:true}).click();
    await page.getByText("BILL-OLD",{exact:true}).click();
    assert.equal(await page.getByRole("button",{name:"Save payment",exact:true}).count(),0);
    cases.push("View-only history loads with no collection action");
    await login("manager");await page.getByRole("button",{name:"Invoices & Sales History",exact:true}).click();
    await page.getByText("BILL-OLD",{exact:true}).click();
    await page.getByText("Correct this invoice",{exact:true}).click();
    await page.getByLabel("Credit amount",{exact:true}).fill("100");
    await page.getByLabel("Reason",{exact:true}).fill("Service adjustment");
    await page.getByRole("button",{name:"Record correction",exact:true}).click();
    await page.getByRole("button",{name:"Retry pending transaction",exact:true}).click();
    await page.getByText("CREDIT ₹100.00",{exact:true}).waitFor();
    assert.equal(correctionPosts.length,1);
    cases.push("Lost credit response recovers one immutable correction and refreshes invoice history");
    await page.getByRole("button",{name:"Payments & Balances",exact:true}).click();
    for(const method of ["CASH","CARD","UPI","BANK_TRANSFER","OTHER"])await page.getByLabel("Counted "+method,{exact:true}).fill(method==="CASH"?"100":"0");
    await page.getByRole("button",{name:"Close day",exact:true}).click();
    await page.getByRole("button",{name:"Reopen day",exact:true}).waitFor();
    await page.screenshot({path:path.join(root,".test-tmp/phase3-close.png"),fullPage:true});
    cases.push("Manager counts tender and closes the day from Payments & Balances");
    await page.getByRole("button",{name:"Branch Settings",exact:true}).click();
    await page.getByRole("button",{name:"Branch Billing Policies",exact:true}).click();
    await page.getByLabel("Default bill tax (%)",{exact:true}).fill("18");
    await page.getByLabel("Allow bills with an unpaid balance",{exact:true}).uncheck();
    await page.getByRole("button",{name:"Save billing policy",exact:true}).click();
    await page.getByRole("status").filter({hasText:"Billing policy saved"}).waitFor();
    assert.deepEqual(policy,{default_tax_rate_percent:"18",allow_credit_sales:false});
    cases.push("Manager sets branch tax and credit-sale policy within Branch Settings");
    await page.screenshot({path:path.join(root,".test-tmp/phase3-policy.png"),fullPage:true});
    await openBill();
    await page.getByText("Bill discount & tax settings",{exact:true}).click();
    assert.equal(await page.getByLabel("Tax rate (%)",{exact:true}).inputValue(),"18");
    assert(await page.getByLabel("Tax rate (%)",{exact:true}).isDisabled());
    await page.setViewportSize({width:390,height:844});
    assert(await page.locator("main").last().isVisible());
    await page.getByRole("heading",{name:"Billing items",exact:true}).scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(root,".test-tmp/phase3-mobile.png"),fullPage:true});
    cases.push("New bill inherits branch tax without override permission and renders at mobile width");
    assert.deepEqual(errors,[]);
    const report={status:"pass",browser:await browser.version(),scope:"phase3_financial_recovery_and_controls",api:"synthetic",cases_passed:cases.length,cases};
    fs.writeFileSync(path.join(root,"project-planning/evidence/phase3-browser.json"),JSON.stringify(report,null,2)+"\n");
    process.stdout.write(JSON.stringify(report,null,2));
  }catch(error){if(page)process.stderr.write((await page.locator("body").innerText()).slice(0,2500)+"\n");throw error;}finally{await browser.close();}
}
run().catch(error=>{process.stderr.write(String(error.stack||error));process.exitCode=1;});
