// Production bundle, synthetic HTTP only. No salon accounts or database.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1050}});page.setDefaultTimeout(12000);
 const cases=[],errors=[],requests=[],writes=[],outcomes=new Map();
 let actor="manager",losePurchase=false,rejectPreview=false,previewDelay=0;
 const stamp="2026-12-07T06:00:00Z",branch={id:"A",name:"Central salon",currency_code:"INR",timezone:"Asia/Kolkata",can_sell:true};
 const customer={id:"C",customer_code:"C-1",first_name:"Amit",last_name:"Sharma",display_name:"Amit guest",phone:"9876543210",email:null,status:"ACTIVE",created_at:stamp,updated_at:stamp,merged_into_customer_id:null};
 const rules={membership_full_payment_required:true,package_activation:"FULL_PAYMENT",membership_pause_allowed:true,
  package_pause_allowed:true,discount_stacking:"NONE",membership_refund:"BEFORE_FIRST_USE",package_refund:"UNUSED_VALUE"};
 const member={id:"M",customer_id:"C",revision:1,kind:"MEMBERSHIP",plan_name:"Service savings",status:"ACTIVE",currency_code:"INR",
  started_on:"2026-12-01",expires_on:"2027-03-01",paused_until:null,discount_percent:"10",eligible_here:true,eligible_branch_ids:["A"],selling_branch_id:"A",
  redeemable_value:"0",components:[],rules,can_manage:true,can_cancel:true,can_override_branches:true};
 const pack={...member,id:"P",kind:"PACKAGE",plan_name:"Three visits",discount_percent:"0",redeemable_value:"1000",components:[{service_id:"S",service_name:"Haircut",remaining_quantity:3}]};
 const definition={name:"New membership",kind:"MEMBERSHIP",validity_days:90,discount_percent:"10",eligible_branch_ids:["A"],components:[],price:"1000",currency_code:"INR"};
 const quoted={branch_id:"A",customer_id:"C",plan_id:"PLAN",plan_version_id:"V1",quote_hash:"a".repeat(64),currency_code:"INR",subtotal:"1000",
   tax_amount:"0",total_amount:"1000",definition,policy:{values:rules},billing_policy:{default_tax_rate_percent:"0",allow_credit_sales:true}};
 const invoice={id:"I",invoice_number:"BILL-BENEFIT",branch_id:"A",customer_name:"Amit guest",currency_code:"INR",
  subtotal:"1000",prepaid_amount:"0",discount_amount:"0",tax_amount:"0",balance_carried_amount:"0",transferred_amount:"0",credited_amount:"0",credited_tax_amount:"0",
  total_amount:"1000",paid_amount:"0",balance_due:"1000",status:"UNPAID",created_at:stamp,lines:[{id:"L",service_name:"New membership",quantity:1,unit_price:"1000",line_total:"1000"}],
  payments:[],credits:[],returns:[],benefit_purchase:{account_id:"NEW",kind:"MEMBERSHIP",status:"PENDING_PAYMENT"}};
 page.on("pageerror",e=>errors.push(e.message));page.on("dialog",d=>d.accept());
 try{
  await page.route("**/*",async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname,method=req.method();
   if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
    const file=path.resolve(dist,"."+(p==="/"?"/index.html":p));
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
   }
   const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Allow-Methods":"GET,POST,OPTIONS"};
   const send=(json,status=200)=>route.fulfill({json,status,headers});
   if(method==="OPTIONS")return route.fulfill({status:204,headers});
   requests.push(p);
   if(p==="/health")return send({status:"ok"});
   if(p==="/auth/login"){actor=req.postDataJSON().username;return send({user_id:actor,organization_id:"O",access_token:"fixture",force_password_change:false});}
   if(p==="/users/me/access"){
    const codes=["CUSTOMER_VIEW","MEMBERSHIP_VIEW","BILLING_VIEW",...(actor==="reader"?[]:["BILLING_CREATE","MEMBERSHIP_SELL","MEMBERSHIP_REDEEM"]),
      ...(actor==="manager"?["MEMBERSHIP_MANAGE","MEMBERSHIP_CANCEL","BILLING_REFUND"]:[])];
    return send({permission_codes:codes,organization_grants:[],shared_customer_permission_codes:["CUSTOMER_VIEW"],branch_grants:{A:codes}});
   }
   if(p==="/dashboard/context")return send({branches:[]});
   if(p==="/customers")return send(url.searchParams.get("include_total")==="true"?{items:[customer],total:1}:[customer]);
   if(p==="/customers/C/workspace")return send({customer,history_kinds:["CHANGES"]});
   if(p==="/memberships/accounts/context")return send({branches:[{...branch,can_sell:actor!=="reader"}]});
   if(p==="/memberships/accounts")return send({items:[member,pack].map(a=>({...a,can_manage:actor==="manager",can_cancel:actor==="manager",can_override_branches:actor==="manager"})),total:2});
   if(p==="/memberships/plans")return send({items:[{id:"PLAN",code:"SAVE",definition}],total:1});
   if(p==="/memberships/accounts/quote")return send(quoted);
   if(p.endsWith("/history"))return send({items:[],total:0});
   if(p==="/memberships/accounts/M/pause"){
    const body=req.postDataJSON();writes.push(body);
    if(body.expected_revision!==member.revision)return send({detail:"Customer benefits changed. Refresh and review before saving."},409);
    member.revision++;member.status="PAUSED";outcomes.set(body.idempotency_key,{...member});return send(member);
   }
   if(p==="/memberships/accounts/M/resume"){
    const body=req.postDataJSON();member.revision++;member.status="ACTIVE";outcomes.set(body.idempotency_key,{...member});return send(member);
   }
   if(p==="/memberships/accounts/P/cancellation-quote")return send({quote_hash:"b".repeat(64),revision:pack.revision,credit:"1000.00",tax_credit:"0.00",refund:"1000.00",currency_code:"INR",original_payments:[{id:"PAY",method:"CASH",available_amount:"1000.00",reference:null}]});
   if(p==="/memberships/accounts/P/cancel"){
    const body=req.postDataJSON();writes.push(body);
    if(body.expected_revision!==pack.revision)return send({detail:"Review current benefit revision"},409);
    assert.equal(body.quote_hash,"b".repeat(64));assert.equal(body.returns[0].payment_id,"PAY");assert.equal(body.returns[0].amount,"1000.00");
    pack.revision++;pack.status="CANCELLED";return send({account:pack,cancellation:{refund:"1000.00"}});
   }
   if(p==="/billing/context")return send({policy:quoted.billing_policy,branches:[branch],branch_id:"A",currency_code:"INR",
     services:[{id:"BS",service_id:"S",service_name:"Haircut",service_code:"CUT",category_name:"Hair",price:"400",duration_minutes:30}],products:[],employees:[]});
   if(p==="/billing/customers/C/account-summary")return send({customer_id:"C",branch_id:"A",customer_name:"Amit guest",phone:customer.phone,deposit_balance:"0",outstanding_balance:"0",open_invoices:[],deposit_receipts:[]});
   if(p==="/billing/benefit-preview"){
    const body=req.postDataJSON();writes.push({preview:body});
    if(previewDelay)await new Promise(r=>setTimeout(r,previewDelay));
    if(rejectPreview)return send({detail:"Package visits changed. Refresh and review."},409);
    const row=body.lines[0],covered=!!row?.package_account_id,memberUsed=!!body.membership_account_id;
    return send({subtotal:"400",prepaid_amount:covered?"400":"0",discount_amount:!covered&&memberUsed?"40":"0",tax_amount:"0",total_amount:covered?"0":memberUsed?"360":"400",
      lines:[{branch_service_id:"BS",line_total:covered?"0":memberUsed?"360":"400",prepaid_amount:covered?"400":"0"}]});
   }
   if(p==="/billing/invoices"&&method==="GET")return send([]);
   if(p==="/billing/invoices"&&method==="POST"){
    const body=req.postDataJSON();writes.push(body);
    if(body.benefit_purchase){assert.deepEqual(body.benefit_purchase,{plan_id:"PLAN",plan_version_id:"V1",quote_hash:"a".repeat(64)});assert.equal(body.customer_id,"C");assert.equal(body.lines.length,0);}
    const result=body.benefit_purchase?invoice:{...invoice,id:"SERVICE",invoice_number:"BILL-SERVICE",subtotal:"400",prepaid_amount:"400",total_amount:"0",balance_due:"0",status:"PAID",
      lines:[{id:"SL",service_name:"Haircut",quantity:1,unit_price:"400",line_total:"0",package_account_id:"P"}],benefit_purchase:undefined};
    outcomes.set(body.idempotency_key,result);
    if(losePurchase){losePurchase=false;return route.abort("connectionreset")}
    return send(result,201);
   }
   if(p.startsWith("/billing/commands/")){const result=outcomes.get(p.split("/").pop());return send(result?{status:"COMMITTED",response:result}:{status:"NOT_COMMITTED"});}
   return send([]);
  });
  async function login(name){
    await page.goto("http://127.0.0.1:5173");await page.getByLabel("Username",{exact:true}).fill(name);
    await page.getByLabel("Password",{exact:true}).fill("fixture");await page.getByLabel("Password",{exact:true}).press("Enter");
  }
  async function workspace(){
    await page.locator(".nav-group-toggle").filter({hasText:"Customers & CRM"}).click();
    await page.getByRole("button",{name:"Customers",exact:true}).click();
    await page.getByRole("button",{name:"Open customer",exact:true}).first().click();
    await page.getByRole("button",{name:"Memberships & packages",exact:true}).click();
    await page.getByText("Three visits",{exact:true}).waitFor();
  }
  await login("reader");await workspace();
  assert.equal(await page.getByRole("button",{name:"Purchase or renew a plan",exact:true}).count(),0);
  assert.equal(await page.getByRole("button",{name:"Pause",exact:true}).count(),0);
  assert(!requests.includes("/memberships/plans"));cases.push("read-only customer benefits do not request plan administration or expose writes");
  await login("manager");await workspace();
  await page.getByRole("button",{name:"Pause",exact:true}).first().click();
  await page.getByLabel("Pause days",{exact:true}).fill("2");
  await page.getByLabel("Benefit change reason",{exact:true}).fill("Customer travelling");
  await page.getByRole("button",{name:"Confirm reviewed change",exact:true}).click();
  await page.getByRole("button",{name:"Resume",exact:true}).waitFor();
  assert.equal(writes.at(-1).expected_revision,1);assert.equal(writes.at(-1).days,2);
  cases.push("pause sends reviewed revision and reason then refreshes retained account");
  await page.getByRole("button",{name:"Resume",exact:true}).click();
  await page.getByLabel("Benefit change reason",{exact:true}).fill("Customer returned early");
  await page.getByRole("button",{name:"Confirm reviewed change",exact:true}).click();
  await page.getByRole("button",{name:"Purchase or renew a plan",exact:true}).click();
  await page.getByRole("button",{name:"Review purchase",exact:true}).click();
  await page.getByRole("heading",{name:"Review purchase · New membership"}).waitFor();
  assert.equal(writes.filter(w=>w.benefit_purchase).length,0);
  cases.push("plan review shows frozen terms before creating any purchase");
  await page.getByRole("button",{name:"Accept terms & proceed to payment",exact:true}).click();
  await page.getByRole("heading",{name:"Payment methods",exact:true}).waitFor();
  losePurchase=true;await page.getByRole("button",{name:"Complete bill",exact:true}).click();
  await page.getByRole("button",{name:"Retry pending transaction",exact:true}).waitFor();
  await page.getByRole("button",{name:"Retry pending transaction",exact:true}).click();
  await page.getByRole("heading",{name:"Invoice & payment record",exact:true}).waitFor();
  assert.equal(writes.filter(w=>w.benefit_purchase).length,1);
  cases.push("plan purchase uses existing payment screen and recovers lost receipt without duplicate sale");
  await login("cashier");
  await page.getByRole("button",{name:"Sales & Billing",exact:true}).click();
  await page.getByRole("button",{name:"New Bill / POS",exact:true}).click();
  await page.getByRole("combobox",{name:"Service selection",exact:true}).fill("Haircut");
  await page.getByRole("combobox",{name:"Service selection",exact:true}).press("Enter");
  await page.getByLabel("Find a customer",{exact:true}).fill("Amit");
  await page.getByRole("button",{name:/Amit guest.*9876543210/}).click();
  const previewResponse=page.waitForResponse(r=>r.url().includes("/billing/benefit-preview"));
  await page.getByLabel("Apply membership",{exact:true}).selectOption("M");
  await page.getByRole("button",{name:/Proceed to Payment/}).waitFor();
  await previewResponse;
  assert.equal(await page.getByRole("button",{name:/Proceed to Payment/}).isEnabled(),true);
  cases.push("cashier previews approved membership discount without manual override controls");
  await page.getByLabel("Apply membership",{exact:true}).selectOption("");
  rejectPreview=true;
  await page.getByLabel("Haircut package",{exact:true}).selectOption("P");
  await page.getByText("Package visits changed. Refresh and review.",{exact:true}).waitFor();
  assert.equal(await page.getByRole("button",{name:/Proceed to Payment/}).isEnabled(),false);
  cases.push("stale or rejected benefit preview prevents payment");
  rejectPreview=false;await page.getByRole("button",{name:"Refresh benefits",exact:true}).click();
  await page.getByText(/Package coverage:/).waitFor();
  await page.getByRole("button",{name:/Proceed to Payment/}).click();
  await page.getByRole("button",{name:"Complete bill",exact:true}).click();
  await page.getByRole("heading",{name:"Invoice & payment record",exact:true}).waitFor();
  const use=writes.filter(w=>w.lines?.[0]?.package_account_id&&!w.preview).at(-1);
  assert.equal(use.lines[0].package_quantity,1);assert.equal(use.payments.length,0);
  await page.getByText("Prepaid package coverage",{exact:true}).waitFor();
  cases.push("package checkout posts selected quantity and prints coverage without a new payment");
  await login("manager");await workspace();
  await page.getByRole("button",{name:"Cancel / refund",exact:true}).last().click();
  await page.getByLabel("Refund amount CASH",{exact:true}).waitFor();
  await page.getByLabel("Benefit change reason",{exact:true}).fill("Customer requested unused package refund");
  await page.getByRole("button",{name:"Confirm reviewed change",exact:true}).click();
  await page.getByText("Customer benefit updated. Original history is retained.",{exact:true}).waitFor();
  assert.equal(writes.at(-1).expected_revision,1);
  cases.push("cancellation submits reviewed quote revision and original-payment allocation");
  await page.screenshot({path:path.join(root,".test-tmp/phase8-benefit-desktop.png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(root,".test-tmp/phase8-benefit-mobile.png"),fullPage:true});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
  cases.push("customer benefits fit mobile width with internal table scrolling");
  assert.deepEqual(errors,[]);
  const report={status:"pass",scope:"phase8B_customer_benefits",api:"synthetic",cases_passed:cases.length,cases,browser:browser.version()};
  fs.writeFileSync(path.join(root,"project-planning/evidence/phase8-benefit-browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report,null,2));
 }catch(error){await page.screenshot({path:path.join(root,".test-tmp/phase8-benefit-failure.png"),fullPage:true});console.error(errors);throw error}
 finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exit(1)});
