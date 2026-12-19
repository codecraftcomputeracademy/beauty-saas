// Synthetic production-bundle journeys; no salon database or accounts.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {spawnSync}=require("node:child_process");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
const fixture=spawnSync(path.join(root,"backend/.venv/Scripts/python.exe"),["-c","import json;from app.modules.membership.services.policies import PolicyValues,CATALOG,INVARIANTS;print(json.dumps({'values':PolicyValues().model_dump(mode='json'),'catalog':CATALOG,'invariants':INVARIANTS}))"],{cwd:path.join(root,"backend"),encoding:"utf8"});
if(fixture.status!==0)throw Error(fixture.stderr);
const config=JSON.parse(fixture.stdout);
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(12000);
 const cases=[],errors=[],requests=[];let actor="reader",conflict=false,failRead=false;
 let org={revision:1,organization_revision:1,values:{...config.values},organization_values:{...config.values},overrides:{},overridable_keys:["package_activation"],suppressed_overrides:[],catalog:config.catalog,invariants:config.invariants};
 let branch={...org,revision:0,overrides:{},values:{...org.values},branch_id:"A"};
 let writes=[];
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
    const codes=actor==="reader"?["MEMBERSHIP_POLICY_VIEW"]:["MEMBERSHIP_POLICY_VIEW","MEMBERSHIP_POLICY_MANAGE"];
    return send({permission_codes:codes,organization_grants:actor==="branch"?[]:codes,shared_customer_permission_codes:[],branch_grants:actor==="branch"?{A:codes}:{}});
   }
   if(p==="/dashboard/context")return send({branches:[]});
   if(p==="/memberships/policies/context")return send({organization_access:actor!=="branch",organization_can_edit:actor==="manager",branches:[{id:"A",name:"Central salon",currency_code:"INR"}]});
   if(p==="/memberships/policies/history")return send({has_more:false,items:writes.map((body,index)=>({id:String(index),revision:index+2,organization_revision:org.revision,values:body.values,override_grants:{},reason:body.reason,actor_user_id:"operator",created_at:"2026-11-29T06:00:00Z"})).reverse()});
   if(p==="/memberships/policies"){
    const isBranch=url.searchParams.has("branch_id");
    if(method==="GET"){
     if(failRead){failRead=false;return send({detail:"Policy service temporarily unavailable"},503);}
     return send({...isBranch?branch:org,can_edit:actor!=="reader"});
    }
    if(method==="PUT"){
     const body=req.postDataJSON();
     if(conflict){conflict=false;org.revision++;org.organization_revision++;return send({detail:"Policies changed since your review. Reload and review before saving."},409);}
     writes.push(body);
     if(isBranch){
      assert.equal(body.overridable_keys,undefined);
      assert(Object.keys(body.values).every(key=>org.overridable_keys.includes(key)));
      branch={...branch,revision:branch.revision+1,organization_revision:org.revision,organization_values:org.values,overrides:body.values,values:{...org.values,...body.values},overridable_keys:org.overridable_keys};
      return send({...branch,can_edit:true});
     }
     assert.equal(body.expected_revision,org.revision);
     org={...org,revision:org.revision+1,organization_revision:org.revision+1,values:body.values,organization_values:body.values,overridable_keys:body.overridable_keys};
     branch={...branch,organization_revision:org.revision,organization_values:org.values,values:{...org.values,...branch.overrides},overridable_keys:org.overridable_keys};
     return send({...org,can_edit:true});
    }
   }
   return send([]);
  });
  async function login(){
   await page.goto("http://127.0.0.1:5173");
   await page.getByLabel("Username",{exact:true}).fill("operator");await page.getByLabel("Password",{exact:true}).fill("fixture");
   await page.getByLabel("Password",{exact:true}).press("Enter");
   const group=page.locator(".nav-group-toggle").filter({hasText:actor==="branch"?"Branch Settings":"Organization Settings"});
   await group.click();
   await page.getByRole("button",{name:actor==="branch"?"Branch Membership Policies":"Membership & Package Policies",exact:true}).click();
   await page.getByRole("heading",{name:actor==="branch"?"Branch membership policies":"Membership & package policies",exact:true}).waitFor();
   await page.getByText(/Organization revision/).waitFor();
  }
  const open=async name=>{const summary=page.locator("summary").filter({hasText:name});if(!await summary.evaluate(el=>el.parentElement.open))await summary.click();};
  await login();
  assert.equal(await page.getByRole("button",{name:"Save policies",exact:true}).count(),0);
  assert(await page.locator("#policy-member_branch_override_allowed").isDisabled());
  assert(!requests.some(r=>r.startsWith("PUT ")));
  cases.push("read-only organization policy page loads without write controls or forbidden calls");
  actor="manager";await login();await open("Payments & activation");
  await page.locator("#policy-package_activation").selectOption("PAID_VALUE");
  await page.getByLabel("Reason for change",{exact:true}).fill("Approve paid-value packages");
  await page.getByRole("button",{name:"Save policies",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert.equal(writes.at(-1).values.package_activation,"PAID_VALUE");
  assert.equal(writes.at(-1).expected_revision,1);
  cases.push("organization save sends complete values reviewed revisions and reason");
  await open("Pauses & validity");
  await page.getByLabel("Allow branch override: Allow package pauses",{exact:true}).check();
  await page.getByLabel("Reason for change",{exact:true}).fill("Delegate package pause decisions");
  await page.getByRole("button",{name:"Save policies",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert(writes.at(-1).overridable_keys.includes("package_pause_allowed"));
  cases.push("organization delegates override authority separately for each setting");
  conflict=true;
  await page.locator("#policy-package_pause_days_limit").fill("45");
  await page.getByLabel("Reason for change",{exact:true}).fill("Review longer pause allowance");
  await page.getByRole("button",{name:"Save policies",exact:true}).click();
  await page.getByRole("alert").filter({hasText:"Policies changed"}).waitFor();
  assert.equal(await page.locator("#policy-package_pause_days_limit").inputValue(),"45");
  cases.push("stale save preserves draft and requires explicit reload");
  await page.getByRole("button",{name:"Reload policies",exact:true}).click();
  await page.getByText(/Organization revision/).waitFor();
  assert.equal(await page.locator("#policy-package_pause_days_limit").inputValue(),"30");
  cases.push("reviewed reload discards stale changes and loads current terms");
  await page.getByRole("button",{name:"View history",exact:true}).click();
  await page.locator("summary").filter({hasText:"Delegate package pause decisions"}).waitFor();
  cases.push("policy history retains saved reasons and revisions");
  await page.screenshot({path:path.join(root,".test-tmp/phase8-policy-desktop.png"),fullPage:true});
  actor="branch";await login();
  assert.equal(await page.getByRole("button",{name:"Membership & Package Policies",exact:true}).count(),0);
  await open("Payments & activation");
  assert(await page.locator("#policy-membership_full_payment_required").isDisabled());
  assert(await page.getByLabel("Override at branch: Require full membership payment",{exact:true}).isDisabled());
  cases.push("branch administrator sees inherited locked settings and no organization navigation");
  await page.getByLabel("Override at branch: Package activation",{exact:true}).check();
  await page.locator("#policy-package_activation").selectOption("FULL_PAYMENT");
  await page.getByLabel("Reason for change",{exact:true}).fill("Require full settlement at this branch");
  await page.getByRole("button",{name:"Save policies",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert.deepEqual(writes.at(-1).values,{package_activation:"FULL_PAYMENT"});
  cases.push("branch sends only permitted overrides with the reviewed organization revision");
  await page.getByLabel("Override at branch: Package activation",{exact:true}).uncheck();
  assert.equal(await page.locator("#policy-package_activation").inputValue(),"PAID_VALUE");
  await page.getByLabel("Reason for change",{exact:true}).fill("Return to organization policy");
  await page.getByRole("button",{name:"Save policies",exact:true}).click();
  await page.getByRole("status").filter({hasText:"saved"}).waitFor();
  assert.deepEqual(writes.at(-1).values,{});
  cases.push("clearing an override restores organization inheritance");
  failRead=true;await page.getByRole("button",{name:"Reload policies",exact:true}).click();
  await page.getByRole("alert").filter({hasText:"temporarily unavailable"}).waitFor();
  assert.equal(await page.getByRole("button",{name:"Save policies",exact:true}).count(),0);
  cases.push("failed read cannot expose an empty writable replacement form");
  await page.getByRole("button",{name:"Reload policies",exact:true}).click();await page.getByText(/Organization revision/).waitFor();
  await page.setViewportSize({width:390,height:844});await open("Payments & activation");
  await page.screenshot({path:path.join(root,".test-tmp/phase8-policy-mobile.png"),fullPage:true});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
  cases.push("mobile categorized settings fit the viewport without horizontal page overflow");
  assert.deepEqual(errors,[]);
  const result={status:"pass",cases_passed:cases.length,cases,scope:"Phase 8A policies only; synthetic HTTP and production frontend bundle"};
  fs.writeFileSync(path.join(root,"project-planning/evidence/phase8-policy-browser.json"),JSON.stringify(result,null,2)+"\n");
  console.log(JSON.stringify(result,null,2));
 }catch(e){await page.screenshot({path:path.join(root,".test-tmp/phase8-policy-failure.png")}).catch(()=>{});throw e;}
 finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1});
