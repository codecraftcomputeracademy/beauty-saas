// Production UI, synthetic HTTP fixtures only. No salon account or database.
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
async function run(){
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||"chrome",headless:true});
 const cases=[],errors=[],requests=[]; let actor="owner",stale=false,grant=null,mergeFail=true,lastConversion;
 const timestamp="2026-11-24T07:00:00Z";
 const guest={id:"guest",customer_code:"C-501",first_name:"Amit",last_name:"Sharma",display_name:"Amit guest",phone:"9876543210",email:"amit@example.com",status:"ACTIVE",created_at:timestamp,updated_at:timestamp,date_of_birth:null,gender:null,notes:"Original",merged_into_customer_id:null};
 const target={...guest,id:"target",customer_code:"C-502",first_name:"Retained",display_name:"Retained guest",phone:"9876500000"};
 const lead={id:"lead",lead_code:"L-1",full_name:"Enquiry guest",phone:"9876500000",email:null,source:"Phone",service_interest:"Haircut",status:"NEW",follow_up_date:null,notes:null,customer_id:null,updated_at:timestamp};
 const branch={id:"A",name:"Central salon",timezone:"Asia/Kolkata",currency_code:"INR",today:"2026-11-24"};
 const visit={id:"visit",branch_id:"A",branch_name:branch.name,customer_id:"guest",customer_name:"Amit guest",appointment_number:"APT-OLD",status:"COMPLETED",booking_source:"APPOINTMENT",scheduled_start:timestamp,scheduled_end:timestamp,notes:null,services:[{id:"line",branch_service_id:"svc",service_name:"Haircut",price:"100",duration_minutes:30,status:"COMPLETED",employees:[],resources:[],scheduled_start:timestamp,scheduled_end:timestamp}]};
 const customerCodes=["CUSTOMER_VIEW","CUSTOMER_CREATE","CUSTOMER_UPDATE","CUSTOMER_RELATIONSHIP_VIEW","CUSTOMER_RELATIONSHIP_MANAGE"];
 const orgCodes=["LEAD_VIEW","LEAD_CREATE","LEAD_UPDATE","CUSTOMER_MERGE"];
 const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(10000);
 page.on("pageerror",e=>errors.push(e.message));
 try{
 await page.route("**/*",async route=>{
  const req=route.request(),url=new URL(req.url()),p=url.pathname;
  if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
   const file=path.resolve(dist,"."+(p==="/" ? "/index.html":p));
   if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
   return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
  }
  const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Allow-Methods":"GET,POST,PATCH,OPTIONS"};
  const send=(json,status=200)=>route.fulfill({json,status,headers});
  if(req.method()==="OPTIONS")return route.fulfill({status:204,headers});
  requests.push(p+url.search);
  if(p==="/health")return send({status:"ok"});
  if(p==="/auth/login"){actor=req.postDataJSON().username;return send({user_id:actor,organization_id:"org",access_token:"fixture",force_password_change:false});}
  if(p==="/users/me/access"){
   const own=actor==="reader"?[]:orgCodes,shared=actor==="reader"?["CUSTOMER_VIEW","CUSTOMER_RELATIONSHIP_VIEW"]:customerCodes;
   return send({permission_codes:[...own,...shared,"APPOINTMENT_VIEW","APPOINTMENT_CREATE"],organization_grants:own,shared_customer_permission_codes:shared,branch_grants:{A:["APPOINTMENT_VIEW","APPOINTMENT_CREATE"]}});
  }
  if(p==="/dashboard/context")return send({branches:[]});
  if(p==="/customers/matches")return send([]);
  if(p==="/customers"){
   const found=url.searchParams.get("q")?.includes("Retained")?[target]:[guest];
   return send(url.searchParams.get("include_total")==="true"?{items:found,total:url.searchParams.get("q")?found.length:526,offset:Number(url.searchParams.get("offset")||0),limit:25}:found);
  }
  if(p==="/customers/guest/workspace")return send({customer:guest,history_kinds:["CHANGES","VISITS"]});
  if(p==="/customers/target/workspace")return send({customer:target,history_kinds:["CHANGES"]});
  if(p.endsWith("/history")){
   return send({items:url.searchParams.get("kind")==="VISITS"?[{id:"visit",reference:"APT-OLD",status:"COMPLETED",occurred_at:timestamp,branch_id:"A",branch_name:branch.name}]:[],total:url.searchParams.get("kind")==="VISITS"?1:0,offset:0,limit:25});
  }
  if(p==="/customers/guest/consents"){
   if(req.method()==="POST"){const body=req.postDataJSON();assert.equal(body.expected_event_id,null);grant={...body,id:"event",revision:1,recorded_at:timestamp};return send(grant);}
   return send({contacts:[{id:"phone",type:"PHONE",value:guest.phone}],decisions:grant?[grant]:[],recent_history:grant?[grant]:[]});
  }
  if(p==="/customers/guest/merge"){const body=req.postDataJSON();assert.equal(body.expected_source_updated_at,timestamp);assert.equal(body.expected_target_updated_at,timestamp);return mergeFail?send({detail:"This source has booking history. Keep it separate."},409):send({source_id:"guest",customer_id:"target",status:"MERGED"});}
  if(p==="/customers/guest"){
   if(req.method()==="PATCH"){assert.equal(req.postDataJSON().expected_updated_at,timestamp);if(stale)return send({detail:"This record changed. Reload it before saving."},409);return send({...guest,...req.postDataJSON()});}
   return send(guest);
  }
  if(p==="/leads"){return send({items:[lead],total:1,offset:0,limit:25});}
  if(p==="/leads/lead/convert"){lastConversion=req.postDataJSON();lead.customer_id="target";lead.status="CONVERTED";return send({id:"lead",customer_id:"target",status:"CONVERTED"});}
  if(p==="/customer-relationships")return send({items:[],total:0,offset:0,limit:25});
  if(p==="/customer-relationships/types")return send([]);
  if(p==="/appointments/context")return send({default_branch_id:"A",branches:[branch],branch_selection_required:false,can_manage_organization_settings:false});
  if(p==="/appointments")return send(url.searchParams.has("appointment_id")?[visit]:[]);
  if(p==="/appointment-services")return send([{id:"svc",service_name:"Haircut",service_id:"service",price:"150",duration_minutes:30}]);
  if(p==="/appointment-settings")return send({effective_settings:{walk_ins_enabled:true}});
  return send([]);
 });
 async function login(name){
  await page.goto("http://127.0.0.1:5173");await page.evaluate(()=>{localStorage.clear();sessionStorage.clear()});await page.reload();
  await page.getByLabel("Username",{exact:true}).fill(name);await page.getByLabel("Password",{exact:true}).fill("fixture");await page.getByLabel("Password",{exact:true}).press("Enter");
  await page.locator(".nav-group-toggle").filter({hasText:"Customers & CRM"}).click();
 }
 async function customers(){await page.getByRole("button",{name:"Customers",exact:true}).click();await page.getByRole("button",{name:"Open customer",exact:true}).first().waitFor();}
 async function open(){await page.getByRole("button",{name:"Open customer",exact:true}).first().click();await page.getByRole("button",{name:"Edit profile",exact:true}).waitFor();}
 await login("owner");await customers();
 await Promise.all([page.waitForResponse(r=>r.url().includes("/customers?")&&r.url().includes("offset=25")),page.getByRole("button",{name:"Next",exact:true}).click()]);
 await page.getByText("Page 2 of 22",{exact:false}).waitFor();
 assert(requests.some(x=>x.includes("/customers?")&&x.includes("offset=25")));cases.push("customer list uses server count and pagination");
 await page.getByLabel("Search customers",{exact:true}).fill("98765 43210");
 await page.waitForResponse(r=>r.url().includes("/customers?")&&r.url().includes("q=98765+43210"));
 cases.push("formatted phone search is sent to server");
 await open();await page.getByRole("button",{name:"Edit profile",exact:true}).click();stale=true;
 await page.getByLabel("First name",{exact:true}).fill("Draft name");await page.getByRole("button",{name:"Save customer",exact:true}).click();
 await page.getByRole("alert").filter({hasText:"This record changed"}).waitFor();
 assert.equal(await page.getByLabel("First name",{exact:true}).inputValue(),"Draft name");cases.push("stale edit preserves draft and offers explicit reload");
 await page.getByRole("button",{name:"Close",exact:true}).click();stale=false;
 await page.getByRole("button",{name:"Contact preferences",exact:true}).click();
 await page.getByText("NOT RECORDED",{exact:true}).first().waitFor();
 const dialog=page.getByRole("dialog");
 await dialog.getByLabel("Contact",{exact:true}).selectOption("phone");await dialog.getByLabel("Purpose",{exact:true}).selectOption("MARKETING");
 await dialog.getByLabel("Decision",{exact:true}).selectOption("GRANTED");await dialog.getByLabel("Evidence / reason",{exact:true}).fill("Customer explicitly agreed at reception");
 await dialog.getByRole("button",{name:"Record preference",exact:true}).click();await dialog.getByText("GRANTED",{exact:true}).first().waitFor();
 assert.equal(grant.purpose,"MARKETING");cases.push("unknown preferences require contact purpose channel and evidence");
 await page.getByRole("button",{name:"Resolve duplicate",exact:true}).click();
 await dialog.getByPlaceholder("Name, code, phone or email",{exact:true}).fill("Retained");
 await dialog.getByRole("button",{name:/Retained guest · C-502/}).click();
 await dialog.getByLabel("Reason",{exact:true}).fill("Reviewed the same-person duplicate");
 await dialog.getByRole("checkbox").check();await dialog.getByRole("button",{name:"Retain selected customer and archive duplicate"}).click();
 await dialog.getByRole("alert").filter({hasText:"booking history"}).waitFor();
 assert.equal(await dialog.getByRole("checkbox").isChecked(),false);cases.push("refused merge keeps both identities and requires renewed confirmation");
 await dialog.getByRole("button",{name:"History",exact:true}).click();await dialog.getByLabel("History type").selectOption("VISITS");
 await dialog.getByRole("button",{name:"Rebook",exact:true}).click();
 await page.getByRole("heading",{name:"New appointment",exact:true}).waitFor();
 assert.equal(await page.getByLabel("Find customer by mobile number or name",{exact:true}).inputValue(),"Amit guest");
 await page.getByText("Selected ✓",{exact:true}).waitFor();
 await page.getByText("Haircut",{exact:true}).first().waitFor();
 assert(requests.some(x=>x.includes("appointment_id=visit")));cases.push("customer history rebooks through existing appointment workflow");
 // Start a fresh login to close the appointment draft without saving.
 await login("owner");await page.getByRole("button",{name:"Leads & Enquiries",exact:true}).click();
 await page.getByRole("button",{name:"Edit",exact:true}).click();
 const choices=await page.getByLabel("Status",{exact:true}).locator("option").allTextContents();assert(!choices.includes("Converted"));
 await page.getByRole("button",{name:"Close",exact:true}).click();await page.getByRole("button",{name:"Convert",exact:true}).click();
 await page.getByPlaceholder("Name, code, phone or email",{exact:true}).fill("Retained");
 await page.getByRole("button",{name:/Retained guest · C-502/}).click();
 await page.getByRole("button",{name:"Link customer and convert",exact:true}).click();
 await page.getByRole("button",{name:"Open customer",exact:true}).waitFor();assert.equal(lastConversion.existing_customer_id,"target");assert.equal(lastConversion.expected_updated_at,timestamp);
 cases.push("lead conversion links reviewed customer and cannot be fabricated through status");
 await login("reader");await customers();
 assert.equal(await page.getByRole("button",{name:"+ Add Customer",exact:true}).count(),0);assert.equal(await page.getByRole("button",{name:"Deactivate",exact:true}).count(),0);
 await page.getByRole("button",{name:"Open customer",exact:true}).first().click();
 assert.equal(await page.getByRole("button",{name:"Edit profile",exact:true}).count(),0);
 assert.equal(await page.getByRole("button",{name:"Resolve duplicate",exact:true}).count(),0);
 await page.getByRole("button",{name:"Contact preferences",exact:true}).click();
 await page.getByText("GRANTED",{exact:true}).first().waitFor();assert.equal(await page.getByRole("button",{name:"Record preference",exact:true}).count(),0);
 cases.push("read-only user can view customer and preferences without mutation controls");
 await page.getByRole("button",{name:"Close",exact:true}).click();
 await page.getByRole("button",{name:"Customer Groups & Relationships",exact:true}).click();
 assert.equal(await page.getByRole("button",{name:"Add Type",exact:true}).count(),0);assert.equal(await page.getByRole("button",{name:"Add Relationship",exact:true}).count(),0);
 cases.push("relationship reader does not require customer mutation or lookup permissions");
 await customers();await page.getByRole("button",{name:"Open customer",exact:true}).first().click();
 await page.screenshot({path:path.join(root,".test-tmp/phase5-desktop.png"),fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(root,".test-tmp/phase5-mobile.png"),fullPage:true});
 const sizes=await page.getByRole("dialog").evaluate(e=>({width:e.getBoundingClientRect().width,screen:innerWidth}));
 assert(sizes.width<=sizes.screen);await page.keyboard.press("Escape");assert.equal(await page.getByRole("dialog").count(),0);
 cases.push("mobile workspace fits viewport and Escape closes modal");
 assert.deepEqual(errors,[]);
 const report={status:"pass",cases_passed:cases.length,cases,console_errors:errors,live_database_used:false};
 fs.writeFileSync(path.join(root,"project-planning/evidence/phase5-browser.json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report,null,2));
 }catch(e){await page.screenshot({path:path.join(root,".test-tmp/phase5-failure.png"),fullPage:true});throw e;}finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1});
