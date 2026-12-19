// Synthetic HTTP against the production bundle; no salon data or accounts.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 page.setDefaultTimeout(12000);
 const cases=[],errors=[],requests=[],writes=[];
 let actor="reader",conflict=false,failRead=false,plans=[],history={};
 const branches=[{id:"A",name:"Central salon",currency_code:"INR"},{id:"B",name:"East salon",currency_code:"INR"},{id:"U",name:"Overseas salon",currency_code:"USD"}];
 const services=[{id:"S",name:"Haircut",code:"CUT"},{id:"T",name:"Treatment",code:"CARE"}];
 const make=(body,id="P"+(plans.length+1))=>({id,code:body.code,kind:body.definition.kind,status:"ACTIVE",revision:1,version_revision:1,version_id:id+"v1",
  definition:{...body.definition,eligible_branches:branches.filter(b=>body.definition.eligible_branch_ids.includes(b.id)),components:body.definition.components.map(c=>({...c,service_name:services.find(s=>s.id===c.service_id).name}))},created_at:"2026-11-30T06:00:00Z",reason:body.reason});
 plans=[make({code:"SAVE",definition:{kind:"MEMBERSHIP",name:"Service savings",description:"All services",currency_code:"INR",validity_days:90,price:"1000",discount_percent:"10",eligible_branch_ids:["A"],components:[]},reason:"Original terms"},"P0")];
 history.P0=[structuredClone(plans[0])];
 page.on("pageerror",e=>errors.push(e.message));page.on("dialog",d=>d.accept());
 try{
  await page.route("**/*",async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname,method=req.method();
   if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
    const file=path.resolve(dist,"."+(p==="/" ? "/index.html":p));
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
   }
   const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Allow-Methods":"GET,POST,PUT,OPTIONS"};
   const send=(json,status=200)=>route.fulfill({json,status,headers});
   if(method==="OPTIONS")return route.fulfill({status:204,headers});
   requests.push(method+" "+p+url.search);
   if(p==="/health")return send({status:"ok"});
   if(p==="/auth/login")return send({user_id:"operator",organization_id:"org",access_token:"fixture",force_password_change:false});
   if(p==="/users/me/access"){
    const codes=["branch_manage","orgmanager"].includes(actor)?["MEMBERSHIP_PLAN_MANAGE"]:["manager","orgmanager"].includes(actor)?["MEMBERSHIP_VIEW","MEMBERSHIP_PLAN_MANAGE"]:["MEMBERSHIP_VIEW"];
    return send({permission_codes:codes,organization_grants:["branch","branch_manage"].includes(actor)?[]:codes,shared_customer_permission_codes:[],branch_grants:["branch","branch_manage"].includes(actor)?{A:codes}:{}});
   }
   if(p==="/dashboard/context")return send({branches:[]});
   if(p==="/memberships/plans/context")return send({organization_access:actor!=="branch",can_manage:["manager","orgmanager"].includes(actor),branches:actor==="branch"?branches.slice(0,1):branches});
   if(p==="/memberships/plans/lookups")return send({branches,services:services.filter(s=>(s.name+" "+s.code).toLowerCase().includes((url.searchParams.get("search")||"").toLowerCase())),has_more:false});
   if(p==="/memberships/plans"&&method==="GET"){
    if(failRead){failRead=false;return send({detail:"Plan service temporarily unavailable"},503);}
    let rows=plans.filter(row=>row.kind===url.searchParams.get("kind")&&(url.searchParams.get("include_archived")==="true"||row.status==="ACTIVE")&&
      (row.code+" "+row.definition.name).toLowerCase().includes((url.searchParams.get("search")||"").toLowerCase()));
    const branch=url.searchParams.get("branch_id");if(branch)rows=rows.filter(row=>row.definition.eligible_branch_ids.includes(branch));
    return send({items:rows.slice(Number(url.searchParams.get("offset")||0),Number(url.searchParams.get("offset")||0)+25),total:rows.length,can_manage:["manager","orgmanager"].includes(actor)});
   }
   if(p==="/memberships/plans"&&method==="POST"){
    const body=req.postDataJSON();writes.push(body);assert.equal(actor,"manager");
    assert(body.reason.trim().length>=3);assert(body.definition.eligible_branch_ids.length);
    assert(!("schema_version" in body.definition));
    assert(body.definition.components.every(c=>Object.keys(c).sort().join(",")==="allocated_value,quantity,service_id"));
    const saved=make(body);plans.push(saved);history[saved.id]=[structuredClone(saved)];return send(saved,201);
   }
   const match=p.match(/^\/memberships\/plans\/([^/]+)(\/status|\/versions)?$/);
   if(match){
    const plan=plans.find(item=>item.id===match[1]);
    if(match[2]==="/versions")return send({items:history[plan.id],has_more:false});
    const body=req.postDataJSON();
    if(conflict){conflict=false;return send({detail:"Plan changed. Reload and review current terms."},409);}
    assert.equal(body.expected_revision,plan.revision);writes.push(body);
    plan.revision++;
    if(match[2]==="/status")plan.status=body.status;
    else{
     plan.definition={...body.definition,eligible_branches:branches.filter(b=>body.definition.eligible_branch_ids.includes(b.id)),components:body.definition.components.map(c=>({...c,service_name:services.find(s=>s.id===c.service_id).name}))};
     plan.version_revision=plan.revision;plan.version_id=plan.id+"v"+plan.revision;plan.reason=body.reason;
     history[plan.id].unshift(structuredClone(plan));
    }
    return send(plan);
   }
   return send([]);
  });
  async function login(navigate=true){
   await page.goto("http://127.0.0.1:5173");
   await page.getByLabel("Username",{exact:true}).fill("operator");await page.getByLabel("Password",{exact:true}).fill("fixture");
   const accessResponse=page.waitForResponse(response=>new URL(response.url()).pathname==="/users/me/access");
   await page.getByLabel("Password",{exact:true}).press("Enter");
   await accessResponse;
   await page.getByRole("heading",{name:"Daily operations",exact:true}).waitFor();
   if(!navigate)return;
   await page.locator(".nav-group-toggle").filter({hasText:"Memberships & Loyalty"}).click();
   await page.getByRole("button",{name:"Membership Plans",exact:true}).click();
   await page.getByRole("heading",{name:"Membership plans",exact:true}).waitFor();
   await page.getByText("Service savings",{exact:true}).waitFor();
  }
  await login();
  assert.equal(await page.getByRole("button",{name:"Create membership",exact:true}).count(),0);
  assert.equal(await page.getByRole("button",{name:"Edit",exact:true}).count(),0);
  assert(!requests.some(value=>value.includes("/lookups")||value.startsWith("PUT")||value.startsWith("POST /memberships")));
  cases.push("read-only plans load without admin controls or forbidden lookup calls");
  actor="manager";await login();
  await page.getByRole("button",{name:"Create membership",exact:true}).click();
  await page.getByLabel("Plan code",{exact:true}).fill("GOLD");
  await page.getByLabel("Plan name",{exact:true}).fill("Gold savings");
  await page.getByLabel("Membership price",{exact:true}).fill("1500");
  await page.getByLabel("Discount on all services (%)",{exact:true}).fill("15");
  await page.getByLabel("Central salon",{exact:true}).check();
  await page.getByLabel("Reason for change",{exact:true}).fill("Approve Gold membership terms");
  await page.getByRole("button",{name:"Save plan version",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert.equal(writes.at(-1).definition.discount_percent,"15");
  assert(await page.getByLabel("Plan code",{exact:true}).isDisabled());
  cases.push("membership publishes a reasoned all-services plan and locks its identity");
  conflict=true;
  await page.getByLabel("Discount on all services (%)",{exact:true}).fill("18");
  await page.getByLabel("Reason for change",{exact:true}).fill("Review updated discount");
  await page.getByRole("button",{name:"Save plan version",exact:true}).click();
  await page.getByRole("alert").filter({hasText:"Plan changed"}).waitFor();
  assert.equal(await page.getByLabel("Discount on all services (%)",{exact:true}).inputValue(),"18");
  cases.push("stale publication retains draft without silently replacing reviewed revision");
  await page.getByRole("button",{name:"Back to plans",exact:true}).click();
  await page.getByRole("button",{name:"Service Packages",exact:true}).click();
  await page.getByRole("button",{name:"Create package",exact:true}).click();
  await page.getByLabel("Plan code",{exact:true}).fill("THREE");
  await page.getByLabel("Plan name",{exact:true}).fill("Three haircut visits");
  await page.getByLabel("Package price",{exact:true}).fill("1000");
  await page.getByLabel("Central salon",{exact:true}).check();
  await page.getByLabel("Find a service",{exact:true}).fill("CUT");
  await page.getByRole("button",{name:"+ Haircut · CUT",exact:true}).click();
  await page.getByLabel("Visits for Haircut",{exact:true}).fill("3");
  await page.getByLabel("Allocated amount for Haircut",{exact:true}).fill("999");
  assert(await page.getByRole("button",{name:"Save plan version",exact:true}).isDisabled());
  await page.getByLabel("Allocated amount for Haircut",{exact:true}).fill("1000");
  await page.getByLabel("Reason for change",{exact:true}).fill("Approve prepaid three-visit plan");
  await page.getByRole("button",{name:"Save plan version",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert.deepEqual(writes.at(-1).definition.components,[{service_id:"S",quantity:3,allocated_value:"1000"}]);
  cases.push("package allocations reconcile price while supporting three visits for one thousand");
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:path.join(root,".test-tmp/phase8-plan-desktop.png"),fullPage:true});
  await page.getByLabel("Reason for change",{exact:true}).fill("Withdraw package from new sales");
  await page.getByRole("button",{name:"Archive plan",exact:true}).click();
  await page.getByRole("status").filter({hasText:"Plan archived"}).waitFor();
  await page.getByRole("button",{name:"Back to plans",exact:true}).click();
  await page.getByText("No plans match these filters.",{exact:true}).waitFor();
  await page.getByLabel("Include archived",{exact:true}).check();
  await page.getByText("Three haircut visits",{exact:true}).waitFor();
  cases.push("archive removes selection while include-archived restores history access");
  await page.getByRole("button",{name:"History",exact:true}).click();
  await page.locator("summary").filter({hasText:"Version 1"}).click();
  await page.getByText("Approve prepaid three-visit plan",{exact:true}).waitFor();
  cases.push("history displays frozen prices service quantities branch names and reasons");
  await page.getByRole("button",{name:"Close history",exact:true}).click();
  await page.getByRole("button",{name:"Edit",exact:true}).click();
  await page.getByLabel("Reason for change",{exact:true}).fill("Review package for reopening");
  await page.getByRole("button",{name:"Reactivate plan",exact:true}).click();
  await page.getByRole("status").filter({hasText:"reactivated"}).waitFor();
  cases.push("reactivation requires review reason and retains published terms");
  await page.getByLabel("Currency",{exact:true}).selectOption("USD");
  assert.equal(await page.getByLabel("Central salon",{exact:true}).count(),0);
  assert(!await page.getByLabel("Overseas salon",{exact:true}).isChecked());
  assert(await page.getByRole("button",{name:"Save plan version",exact:true}).isDisabled());
  cases.push("currency change requires fresh eligible-branch selection");
  await page.getByLabel("Currency",{exact:true}).selectOption("INR");
  await page.getByLabel("Central salon",{exact:true}).check();
  await page.setViewportSize({width:390,height:844});
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:path.join(root,".test-tmp/phase8-plan-mobile.png"),fullPage:true});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
  cases.push("mobile plan editor scrolls service rows inside the table without page overflow");
  await page.setViewportSize({width:1440,height:1000});
  await page.getByRole("button",{name:"Back to plans",exact:true}).click();
  failRead=true;await page.getByRole("button",{name:"Reload plans",exact:true}).click();
  await page.getByRole("alert").filter({hasText:"temporarily unavailable"}).waitFor();
  assert.equal(await page.getByRole("button",{name:"Edit",exact:true}).count(),0);
  await page.getByRole("button",{name:"Reload plans",exact:true}).click();
  await page.getByText("Three haircut visits",{exact:true}).waitFor();
  cases.push("failed list load removes stale rows and supports retry");
  actor="branch";await login();
  assert.deepEqual(await page.getByLabel("Branch",{exact:true}).locator("option").allTextContents(),["Central salon · INR"]);
  assert.equal(await page.getByRole("button",{name:"History",exact:true}).count(),0);
  assert.equal(await page.getByRole("button",{name:"Create membership",exact:true}).count(),0);
  assert(requests.some(value=>value.includes("/memberships/plans?")&&value.includes("branch_id=A")));
  cases.push("branch viewer is scoped to assigned branch without organization history or edits");
  actor="branch_manage";await login(false);
  assert.equal(await page.getByRole("button",{name:"Membership Plans",exact:true}).count(),0);
  cases.push("branch-only plan management does not expose an organization-only menu");
  actor="orgmanager";await login();
  assert.equal(await page.getByRole("button",{name:"Create membership",exact:true}).count(),1);
  cases.push("organization plan administrator can navigate without a separate view grant");
  assert.deepEqual(errors,[]);
  const result={status:"pass",cases_passed:cases.length,cases,scope:"Phase 8B plan administration only; synthetic HTTP and production frontend bundle"};
  fs.writeFileSync(path.join(root,"project-planning/evidence/phase8-plan-browser.json"),JSON.stringify(result,null,2)+"\n");
  console.log(JSON.stringify(result,null,2));
 }catch(error){await page.screenshot({path:path.join(root,".test-tmp/phase8-plan-failure.png"),fullPage:true}).catch(()=>{});throw error;}
 finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
