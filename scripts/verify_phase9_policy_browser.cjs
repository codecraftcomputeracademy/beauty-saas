const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||'playwright-core');
const root=path.resolve(__dirname,'..'),dist=path.join(root,'frontend/dist');
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1366,height:960}});page.setDefaultTimeout(12000);
 let actor='manager',org={branch_overrides_allowed:true,customer_booking_enabled:false},branch={};const writes=[],errors=[],cases=[];
 page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.route('**/*',async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname;
   if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){const file=path.resolve(dist,p==='/'?'index.html':'.'+p);if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});return route.fulfill({path:file,contentType:{'.html':'text/html','.js':'text/javascript','.css':'text/css'}[path.extname(file)]});}
   const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:5173','Access-Control-Allow-Headers':'Content-Type, Authorization','Access-Control-Allow-Methods':'GET,POST,PUT,OPTIONS'};
   const send=(json,status=200)=>route.fulfill({json,status,headers});if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
   if(p==='/health')return send({status:'ok'});
   if(p==='/auth/login'){actor=req.postDataJSON().username;return send({user_id:actor,organization_id:'org',access_token:'fixture',force_password_change:false});}
   if(p==='/users/me/access'){const codes=['APPOINTMENT_VIEW','APPOINTMENT_UPDATE',...(actor==='desk'?[]:['APPOINTMENT_POLICY_MANAGE'])];return send({permission_codes:codes,organization_grants:actor==='branch'?[]:codes,branch_grants:actor==='branch'?{A:codes}:{},shared_customer_permission_codes:[]});}
   if(p==='/dashboard/context')return send({branches:[]});
   if(p==='/branch-operations/branches')return send([{id:'A',name:'Central',code:'A',timezone:'Asia/Kolkata'}]);
   if(p==='/appointment-settings'){
    let isBranch=!!url.searchParams.get('branch_id');if(req.method()==='PUT'){const body=req.postDataJSON();writes.push(body);isBranch=!!body.branch_id;if(isBranch)branch={...branch,...body.settings};else org={...org,...body.settings};}
    return send({organization_settings:org,branch_settings:isBranch?branch:{},effective_settings:{...org,...(isBranch&&org.branch_overrides_allowed?branch:{})},branch_overrides_allowed:org.branch_overrides_allowed,scope:isBranch?'BRANCH':'ORGANIZATION'});
   }
   return send({detail:'Unexpected fixture request '+p},404);
  });
  async function login(name){await page.goto('http://127.0.0.1:5173/');await page.evaluate(()=>{localStorage.clear();sessionStorage.clear()});await page.reload();await page.getByLabel('Username',{exact:true}).fill(name);await page.getByLabel('Password',{exact:true}).fill('fixture');await page.getByLabel('Password',{exact:true}).press('Enter');await page.getByRole('button',{name:'Branch Settings',exact:true}).click();await page.getByRole('button',{name:'Appointment Settings',exact:true}).first().click();await page.getByRole('heading',{name:'Appointment Settings',exact:true}).waitFor();}
  await login('manager');await page.locator('summary').filter({hasText:'Organization appointment defaults'}).click();
  const organization=page.locator('section').filter({has:page.getByRole('heading',{name:'Organization appointment defaults',exact:true})}).last();
  await organization.getByLabel('Allow new customer bookings',{exact:true}).check();await organization.getByRole('button',{name:'Save organization defaults',exact:true}).click();await page.getByRole('status').filter({hasText:'Organization appointment defaults saved.'}).waitFor();
  assert.equal(writes[0].branch_id,null);assert.equal(writes[0].settings.customer_booking_enabled,true);cases.push('organization policy administrator can publish defaults from the existing settings workspace');
  await organization.getByLabel('Allow branch overrides',{exact:true}).uncheck();await organization.getByRole('button',{name:'Save organization defaults',exact:true}).click();await page.getByText('The organization has disabled branch overrides.',{exact:false}).waitFor();
  const branchSection=page.locator('section').filter({has:page.getByRole('heading',{name:'Appointment Settings',exact:true})}).last();assert(await branchSection.getByLabel('Allow new customer bookings',{exact:true}).isDisabled());cases.push('organization override revocation immediately reloads and locks the branch form');
  org.branch_overrides_allowed=true;await login('branch');assert.equal(await page.locator('summary').filter({hasText:'Organization appointment defaults'}).count(),0);await page.getByLabel('Allow new customer bookings',{exact:true}).uncheck();await page.getByRole('button',{name:'Save branch settings',exact:true}).click();await page.getByRole('status').filter({hasText:'Branch appointment settings saved.'}).waitFor();assert.equal(writes.at(-1).branch_id,'A');cases.push('branch policy administrator can edit only delegated branch values');
  await login('desk');assert.equal(await page.locator('summary').filter({hasText:'Organization appointment defaults'}).count(),0);assert(await page.getByLabel('Allow new customer bookings',{exact:true}).isDisabled());cases.push('ordinary appointment update permission renders policy form read-only');
  assert.deepEqual(errors,[]);const report={scope:'phase9_booking_policy_browser',status:'pass',cases_passed:cases.length,cases,api:'synthetic',live_database_used:false};fs.writeFileSync(path.join(root,'project-planning/evidence/phase9-policy-browser.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
 }catch(e){await page.screenshot({path:path.join(root,'.test-tmp/phase9-policy-failure.png'),fullPage:true});throw e;}finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
