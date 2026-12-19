// Production bundle, intercepted synthetic HTTP only; no salon accounts or database.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(12000);
 const cases=[],errors=[],requests=[];let reader=true,conflict=false,failDetails=false,tick=1;
 let shifts=Array.from({length:7},(_,day_of_week)=>({
  id:"shift-"+day_of_week,branch_id:"A",day_of_week,starts_at:"09:00:00",ends_at:"18:00:00",
  break_starts_at:"13:00:00",break_ends_at:"14:00:00",
 }));
 const services=["Beard Color / Dye","Sugaring - Full Arms","Sugaring - Upper Lip"].map((name,i)=>({
  id:"service-"+i,code:"S"+i,name,duration_minutes:30,
 }));
 let assignments=services.map((service,i)=>({
  branch_id:"A",service_id:service.id,skill_level:i===0?"INTERMEDIATE":"SENIOR",
 }));
 const full=["EMPLOYEE_VIEW","EMPLOYEE_CREATE","EMPLOYEE_UPDATE","EMPLOYEE_DELETE","USER_CREATE","EMPLOYEE_COMPENSATION_VIEW","EMPLOYEE_COMPENSATION_MANAGE"];
 const person={id:"e1",employee_code:"E1",first_name:"Asha",last_name:"Rao",display_name:"Asha Rao",phone:"9876543210",email:"asha@example.invalid",status:"ACTIVE",joined_on:"2026-10-01",country_code:"IN",user_id:null,created_at:"2026-10-01T00:00:00Z",updated_at:"2026-11-27T06:00:01+00:00"};
 const manager={...person,id:"manager",employee_code:"MANAGER-105",first_name:"Remote",last_name:"Manager",display_name:"Remote Manager"};
 let periods=[{id:"period1",started_on:"2026-10-01",ended_on:null,status:"ACTIVE",department:"Services"}];
 page.on("pageerror",e=>errors.push(e.message));page.on("dialog",d=>d.accept());
 try{
  await page.route("**/*",async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname,method=req.method();
   if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
    const file=path.resolve(dist,"."+(p==="/" ? "/index.html":p));
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
   }
   const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization, If-Match","Access-Control-Allow-Methods":"GET,POST,PUT,PATCH,DELETE,OPTIONS","Access-Control-Expose-Headers":"X-Employee-Revision"};
   const send=(json,status=200,revision)=>route.fulfill({json,status,headers:{...headers,...(revision?{"X-Employee-Revision":revision}:{})}});
   if(method==="OPTIONS")return route.fulfill({status:204,headers});
   requests.push(method+" "+p+url.search);
   if(p==="/health")return send({status:"ok"});
   if(p==="/auth/login")return send({user_id:"operator",organization_id:"org",access_token:"fixture",force_password_change:false});
   if(p==="/users/me/access"){const codes=reader?["EMPLOYEE_VIEW"]:full;return send({permission_codes:codes,organization_grants:codes,shared_customer_permission_codes:[],branch_grants:{}});}
   if(p==="/dashboard/context")return send({branches:[]});
   if(p==="/employees/directory"){
    const q=url.searchParams.get("search")||"",offset=Number(url.searchParams.get("offset")||0);
    return send({items:q.includes("MANAGER")?[manager]:q?[{...person,employee_code:"SEARCH-105",first_name:"Found beyond page one"}]:offset?[{...person,id:"e2",first_name:"Second page"}]:[person],total:q?1:26});
   }
   if(p==="/employees/manager")return send(manager);
   if(p==="/employees/e1" && method==="GET")return send(person);
   if(p==="/employees/e1" && method==="PATCH"){
    if(conflict){conflict=false;person.updated_at="2026-11-27T06:01:00+00:00";person.first_name="Updated by HR";return send({detail:"This employee changed since you opened it. Reload and review before saving."},409);}
    assert.equal(req.headers()["if-match"],person.updated_at);
    Object.assign(person,req.postDataJSON());person.updated_at="2026-11-27T06:02:"+String(++tick).padStart(2,"0")+"+00:00";
    return send(person,200,person.updated_at);
   }
   if(p==="/employees/lookups/branches")return send([{id:"A",code:"A",name:"Central salon"}]);
   if(p==="/employees/lookups/services")return send(services);
   if(p==="/employees/lookups/workspace")return send({compensation_available:false});
   if(p.startsWith("/employees/lookups/"))return send([]);
   if(p==="/employees/e1/history")return send({updated_at:person.updated_at,employment_records:periods,branch_history:[{id:"assignment",branch_name:"Central salon",from_date:"2026-10-01",to_date:null,status:"ACTIVE"}],open_work_total:1,open_work:[{appointment_id:"visit",branch_name:"Central salon",branch_timezone:"UTC",scheduled_start:"2026-11-28T10:00:00Z",status:"PENDING"}],events:[{id:"event",created_at:"2026-11-27T06:00:00Z",section:"branches",action:"WORKFORCE_UPDATED"}]});
   if(p==="/employees/e1/picture")return send({detail:"No picture"},404);
   if(p==="/employees/e1/designation"||p==="/employees/e1/emergency-contact")return send(null);
   if(p==="/employees/e1/user-account")return send({user_id:person.user_id,username:null,roles:[]});
   if(p==="/employees/e1/branches"){
    if(failDetails){failDetails=false;return send({detail:"Temporary connection problem"},503);}
    if(method==="PUT"){assert.equal(req.headers()["if-match"],person.updated_at);person.updated_at="2026-11-27T06:03:00+00:00";}
    return send(person.status==="ACTIVE"?[{id:"assignment",branch_id:"A",branch_name:"Central salon",from_date:"2026-10-01",to_date:null,status:"ACTIVE"}]:[],200,method==="PUT"?person.updated_at:undefined);
   }
   if(p==="/employees/e1/services"){
    if(method==="PUT"){
     assert.equal(req.headers()["if-match"],person.updated_at);
     assignments=req.postDataJSON();
     person.updated_at="2026-11-27T06:03:40+00:00";
     return send(assignments,200,person.updated_at);
    }
    return send(assignments);
   }
   if(p==="/employees/e1/schedules"){
    if(method==="PUT"){
     assert.equal(req.headers()["if-match"],person.updated_at);
     shifts=req.postDataJSON();
     person.updated_at="2026-11-27T06:03:30+00:00";
     return send(shifts,200,person.updated_at);
    }
    return send(shifts);
   }
   if(p==="/employees/e1/rehire"){
    assert.equal(req.headers()["if-match"],person.updated_at);
    person.status="ACTIVE";person.user_id="new-login";person.updated_at="2026-11-27T06:04:00+00:00";
    periods.push({id:"period2",started_on:"2026-11-27",ended_on:null,status:"ACTIVE",department:"Services"});
    return send(person,201,person.updated_at);
   }
   if(p.endsWith("/compensation")||p.endsWith("/documents"))throw new Error("Forbidden eager sensitive read: "+p);
   if(p.startsWith("/employees/e1/"))return send([]);
   return send([]);
  });
  async function login(){
   await page.goto("http://127.0.0.1:5173");
   await page.getByLabel("Username",{exact:true}).fill("operator");await page.getByLabel("Password",{exact:true}).fill("fixture");
   await page.getByLabel("Password",{exact:true}).press("Enter");
   const group=page.locator(".nav-group-toggle").filter({hasText:"Staff & HR"});
   await group.click();await page.getByRole("button",{name:"Employees",exact:true}).click();
   await page.getByRole("heading",{name:"Employee directory",exact:true}).waitFor();
   await page.getByRole("button",{name:"Manage profile",exact:true}).first().waitFor();
  }
  async function open(){
   await page.getByRole("button",{name:"Manage profile",exact:true}).first().click();
   const dialog=page.getByRole("dialog");await dialog.getByRole("button",{name:"Reload employee",exact:true}).waitFor();
   await page.waitForFunction(()=>!document.body.textContent.includes("Loading saved employee details"));
   return dialog;
  }
  await login();
  assert(await page.getByRole("button",{name:"+ Add employee",exact:true}).isDisabled());
  let dialog=await open();
  assert(await dialog.getByRole("button",{name:"Save personal details",exact:true}).isDisabled());
  assert.equal(await dialog.getByRole("button",{name:"Documents",exact:true}).count(),0);
  await dialog.getByRole("button",{name:"Working schedule",exact:true}).click();
  assert(await dialog.getByLabel("Starts for shift 1",{exact:true}).isDisabled());
  assert(await dialog.getByRole("button",{name:"+ Add shift",exact:true}).isDisabled());
  assert(await dialog.getByRole("button",{name:"Remove shift 1",exact:true}).isDisabled());
  await dialog.getByRole("button",{name:"Services & skills",exact:true}).click();
  assert(await dialog.getByLabel("Service for assignment 1",{exact:true}).isDisabled());
  assert(await dialog.getByRole("button",{name:"Remove service assignment 1",exact:true}).isDisabled());
  assert(await dialog.getByRole("button",{name:"+ Add service assignment",exact:true}).isDisabled());
  await dialog.getByRole("button",{name:"Pay & emergency contact",exact:true}).click();
  assert.equal(await dialog.getByRole("heading",{name:"Salary & incentives",exact:true}).count(),0);
  assert(!requests.some(r=>r.includes("/compensation")||r.includes("/documents")||r.includes("/lookups/roles")));
  cases.push("read-only employee workspace excludes privileged requests and prevents writes");
  await dialog.getByRole("button",{name:"Employment history",exact:true}).click();
  await dialog.getByText("Open booked services · 1",{exact:true}).waitFor();
  cases.push("employment branch and open-work history are visible together");
  await page.screenshot({path:path.join(root,".test-tmp/phase7-desktop.png")});
  await dialog.getByRole("button",{name:"Close",exact:true}).click();
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await page.getByText("Second page",{exact:false}).first().waitFor();
  await page.getByLabel("Search employees").fill("SEARCH-105");
  await page.getByText("Found beyond page one",{exact:false}).first().waitFor();
  assert(requests.some(r=>r.includes("search=SEARCH-105")&&r.includes("offset=0")));
  cases.push("employee search and pagination use server records beyond the first page");
  reader=false;await login();dialog=await open();
  assert(!requests.some(r=>r.includes("/compensation")));cases.push("uncommissioned compensation does not block the employee workspace");
  conflict=true;
  await dialog.getByLabel("First name",{exact:false}).fill("Stale edit");
  await dialog.getByRole("button",{name:"Save personal details",exact:true}).click();
  await dialog.getByRole("alert").filter({hasText:"changed since"}).waitFor();
  assert.equal(await dialog.getByLabel("First name",{exact:false}).inputValue(),"Stale edit");
  await dialog.getByRole("button",{name:"Reload employee",exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('input[value="Updated by HR"]'));
  cases.push("stale edit retains draft and requires an explicit reload");
  await dialog.getByLabel("First name",{exact:false}).fill("Reviewed name");
  await dialog.getByRole("button",{name:"Save personal details",exact:true}).click();
  await dialog.getByRole("status").filter({hasText:"profile saved"}).waitFor();
  await dialog.getByRole("button",{name:"Branches",exact:true}).click();
  await dialog.getByRole("button",{name:"Save branch assignments",exact:true}).click();
  await dialog.getByRole("status").filter({hasText:"Branch assignments saved"}).waitFor();
  cases.push("section saves carry the latest successful revision without silently refreshing review");
  await dialog.getByRole("button",{name:"Working schedule",exact:true}).click();
  const grid=dialog.getByRole("table",{name:"Working days, shifts & breaks"});
  const shiftField=name=>grid.getByLabel(name,{exact:true});
  await grid.waitFor();
  assert.deepEqual(await grid.getByRole("columnheader").allTextContents(),
    ["Branch","Day","Starts","Ends","Break starts","Break ends","Action"]);
  assert.equal(await grid.locator("thead tr").count(),1);
  assert.equal(await grid.locator("tbody tr").count(),7);
  assert.equal(await grid.locator('input[type="time"]').count(),28);
  assert(await grid.evaluate(table=>Array.from(table.tBodies[0].rows).every(row=>
    Array.from(row.cells).every((cell,i)=>cell.offsetLeft===table.tHead.rows[0].cells[i].offsetLeft))));
  assert.equal(await shiftField("Break starts for shift 1").inputValue(),"13:00");
  await page.screenshot({path:path.join(root,".test-tmp/phase7-shifts.png")});
  await page.setViewportSize({width:390,height:844});
  assert(await grid.evaluate(el=>el.parentElement.scrollWidth>el.parentElement.clientWidth &&
    el.closest("main").scrollWidth<=el.closest("main").clientWidth+1 &&
    document.documentElement.scrollWidth<=innerWidth+1));
  await page.setViewportSize({width:1440,height:1000});
  cases.push("a full week of shifts shares one aligned header and scrolls within the grid on mobile");
  await shiftField("Remove shift 7").click();
  assert.equal(await grid.locator("tbody tr").count(),6);
  await dialog.getByRole("button",{name:"+ Add shift",exact:true}).click();
  assert.equal(await shiftField("Branch for shift 7").inputValue(),"A");
  assert.equal(await shiftField("Day for shift 7").inputValue(),"0");
  assert.equal(await shiftField("Starts for shift 7").inputValue(),"09:00");
  assert.equal(await shiftField("Break ends for shift 7").inputValue(),"14:00");
  await shiftField("Day for shift 7").selectOption("6");
  await shiftField("Starts for shift 7").fill("10:30");
  await shiftField("Ends for shift 7").fill("15:30");
  await shiftField("Break starts for shift 7").fill("");
  await shiftField("Break ends for shift 7").fill("");
  await dialog.getByRole("button",{name:"Save working schedule",exact:true}).click();
  await dialog.getByRole("status").filter({hasText:"Working schedule saved."}).waitFor();
  assert.equal(shifts.length,7);
  assert(shifts.every(shift=>!("id" in shift)));
  assert.deepEqual(shifts[6],{branch_id:"A",day_of_week:6,starts_at:"10:30",ends_at:"15:30",break_starts_at:null,break_ends_at:null});
  cases.push("shift removal, defaults, day, hours and optional breaks preserve the reviewed save payload");
  await dialog.getByRole("button",{name:"Services & skills",exact:true}).click();
  const serviceGrid=dialog.getByRole("table",{name:"Services the employee can perform"});
  const cell=name=>serviceGrid.getByLabel(name,{exact:true});
  await serviceGrid.waitFor();
  assert.deepEqual(await serviceGrid.getByRole("columnheader").allTextContents(),["Branch","Service","Skill level","Action"]);
  assert.equal(await serviceGrid.locator("thead tr").count(),1);
  assert.equal(await serviceGrid.locator("tbody tr").count(),3);
  assert.equal(await serviceGrid.locator("tbody select").count(),9);
  assert.equal(await cell("Skill level for assignment 1").inputValue(),"INTERMEDIATE");
  assert(await serviceGrid.evaluate(table=>Array.from(table.tBodies[0].rows).every(row=>
    Array.from(row.cells).every((td,i)=>td.offsetLeft===table.tHead.rows[0].cells[i].offsetLeft))));
  await serviceGrid.scrollIntoViewIfNeeded();
  await serviceGrid.screenshot({path:path.join(root,".test-tmp/phase7-service-grid.png")});
  await page.setViewportSize({width:390,height:844});
  assert(await serviceGrid.evaluate(el=>el.parentElement.scrollWidth>el.parentElement.clientWidth &&
    el.closest("main").scrollWidth<=el.closest("main").clientWidth+1 &&
    document.documentElement.scrollWidth<=innerWidth+1));
  await page.setViewportSize({width:1440,height:1000});
  cases.push("employee services share one aligned header with horizontal scrolling contained on mobile");
  await cell("Remove service assignment 2").click();
  assert.equal(await cell("Service for assignment 2").inputValue(),"service-2");
  await dialog.getByRole("button",{name:"+ Add service assignment",exact:true}).click();
  assert.equal(await cell("Branch for assignment 3").inputValue(),"A");
  assert.equal(await cell("Service for assignment 3").inputValue(),"");
  assert.equal(await cell("Skill level for assignment 3").inputValue(),"");
  await cell("Service for assignment 3").selectOption("service-1");
  await cell("Skill level for assignment 1").selectOption("EXPERT");
  await dialog.getByRole("button",{name:"Save services",exact:true}).click();
  await dialog.getByRole("status").filter({hasText:"Employee services saved."}).waitFor();
  assert.deepEqual(assignments,[
   {branch_id:"A",service_id:"service-0",skill_level:"EXPERT"},
   {branch_id:"A",service_id:"service-2",skill_level:"SENIOR"},
   {branch_id:"A",service_id:"service-1",skill_level:null},
  ]);
  cases.push("service changes preserve row identity, default branch, optional skill level and reviewed save");
  await dialog.getByRole("button",{name:"Employment",exact:true}).click();
  await dialog.getByLabel("Find reporting manager").fill("MANAGER-105");
  await dialog.getByRole("option",{name:/Remote Manager/}).waitFor({state:"attached"});
  cases.push("reporting-manager search reaches employees outside the directory page");
  await dialog.getByRole("button",{name:"Close",exact:true}).click();
  failDetails=true;dialog=await open();
  await dialog.getByRole("alert").filter({hasText:"could not be loaded"}).waitFor();
  await dialog.getByRole("button",{name:"Branches",exact:true}).click();
  assert(await dialog.getByRole("button",{name:"Save branch assignments",exact:true}).isDisabled());
  cases.push("failed details load cannot replace existing assignments with empty state");
  await dialog.getByRole("button",{name:"Close",exact:true}).click();
  person.status="INACTIVE";periods[0].status="ENDED";periods[0].ended_on="2026-11-27";
  dialog=await open();await dialog.getByRole("button",{name:"Login & roles",exact:true}).click();
  await dialog.getByLabel("New joining date").fill("2026-11-27");
  await dialog.getByLabel("Username for new account").fill("rehired-staff");
  await dialog.getByLabel("Temporary password",{exact:true}).fill("Disposable-password-only");
  await dialog.getByRole("button",{name:"Create employment & login",exact:true}).click();
  await dialog.getByRole("status").filter({hasText:"New employment period"}).waitFor();
  assert.equal(await page.evaluate(()=>JSON.stringify({...sessionStorage,...localStorage})).then(v=>v.includes("Disposable-password-only")),false);
  cases.push("rehire creates a new account and keeps temporary passwords out of browser storage");
  await page.setViewportSize({width:390,height:844});
  await dialog.getByRole("button",{name:"Employment history",exact:true}).click();
  await page.screenshot({path:path.join(root,".test-tmp/phase7-mobile.png")});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
  cases.push("mobile employee workspace contains scrolling without page overflow");
  assert.deepEqual(errors,[]);
  const report={status:"pass",cases_passed:cases.length,cases,scope:"Synthetic browser fixtures; actual database checks are separate"};
  fs.writeFileSync(path.join(root,"project-planning/evidence/phase7-browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report,null,2));
 }catch(error){await page.screenshot({path:path.join(root,".test-tmp/phase7-failure.png")}).catch(()=>{});throw error;}
 finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1});
