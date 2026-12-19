// Production bundle against synthetic HTTP only. No salon account, mail or database.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||'playwright-core');
const root=path.resolve(__dirname,'..'),dist=path.join(root,'frontend/dist');
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1280,height:900}});
 page.setDefaultTimeout(12000);
 const account='11111111-1111-4111-8111-111111111111',challenge='22222222-2222-4222-8222-222222222222',nonce='a'.repeat(43);
 const proof={account_id:account,challenge_id:challenge,token:nonce};
 const expiry=()=>new Date(Date.now()+15*60000).toISOString();
 const issued=()=>({...proof,expires_at:expiry(),status:'APPROVED'});
 const cases=[],requests=[],errors=[],writes=[];
 let conflict=true,approved=false,actor='manager',disabled=false;
 const customer={id:'guest',customer_code:'C-1',first_name:'Amit',display_name:'Amit',phone:'9876543210',
   status:'ACTIVE',updated_at:'2026-12-09T00:00:00Z',notes:'Staff notes'};
 let access={status:'NOT_INVITED',generation:null,username:null,customer_updated_at:customer.updated_at};
 page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.route('**/*',async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname,method=req.method();
   if(url.host==='127.0.0.1:5173' && (p==='/'||p==='/customer'||p.startsWith('/assets/'))){
    const file=path.resolve(dist,(p==='/'||p==='/customer')?'index.html':'.'+p);
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{'.html':'text/html','.js':'text/javascript','.css':'text/css'}[path.extname(file)]||'application/octet-stream'});
   }
   const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:5173','Access-Control-Allow-Headers':'Content-Type, Authorization',
    'Access-Control-Allow-Methods':'GET,POST,PATCH,OPTIONS','Cache-Control':'no-store'};
   const send=(json,status=200)=>route.fulfill({json,status,headers});
   if(method==='OPTIONS')return route.fulfill({status:204,headers});
   requests.push(method+' '+p);
   if(p==='/portal/context')return send({organization_name:'Central Salon'});
   if(p==='/portal/invitation/preview')return send({display_name:'Amit',suggested_username:'9876543210'});
   if(p==='/portal/activate'){
    writes.push(req.postDataJSON());
    if(conflict){conflict=false;return send({detail:'That login is unavailable. Choose a unique username.'},409);}
    return send({recovery_code:'AAAA-BBBB-CCCC-DDDD-EEEE-FFFF-GGGG-HHHH',message:'Save privately, then sign in.'});
   }
   if(p==='/portal/login')return send({access_token:'CUSTOMER_FIXTURE_ONLY',expires_at:expiry()});
   if(p==='/portal/branches')return send([]);
   if(p==='/portal/appointments')return send({items:[],total:0});
   if(p==='/portal/me')return send({account_id:account,display_name:'Amit',username:'amit.family',recovery_email:null,recovery_email_verified:false});
   if(p==='/portal/logout')return route.fulfill({status:204,headers});
   if(p==='/portal/recovery/request')return send({...issued(),status:'PENDING_APPROVAL'});
   if(p==='/portal/recovery/complete'){
    writes.push(req.postDataJSON());
    if(!approved)return send({detail:'This link is still awaiting approval'},400);
    return send({recovery_code:'NEWX-CODE-AAAA-BBBB-CCCC-DDDD-EEEE-FFFF',message:'Password reset. Previous sessions revoked.'});
   }
   if(p==='/portal/recovery-email')return send({detail:'Email delivery is not configured. Use saved-code recovery.'},503);
   if(p==='/portal/password')return send({recovery_code:'PASS-CODE-AAAA-BBBB-CCCC-DDDD-EEEE-FFFF',message:'Password changed.'});
   if(p==='/health')return send({status:'ok'});
   if(p==='/auth/login')return send({access_token:'STAFF_FIXTURE_ONLY',user_id:'staff',organization_id:'org',force_password_change:false});
   if(p==='/users/me/access'){
    const shared=['CUSTOMER_VIEW','CUSTOMER_UPDATE'];
    const own=actor==='manager'?[...shared,'CUSTOMER_ACCESS_MANAGE','CUSTOMER_ACCESS_RECOVER']:shared;
    return send({permission_codes:own,organization_grants:own,shared_customer_permission_codes:shared,branch_grants:{}});
   }
   if(p==='/dashboard/context')return send({branches:[]});
   if(p==='/customers')return send({items:[customer],total:1,offset:0,limit:25});
   if(p==='/customers/guest/workspace')return send({customer,history_kinds:['CHANGES']});
   if(p==='/customers/guest/portal-account')return send(access);
   if(p==='/customers/guest/portal-account/recovery')return send({generation:access.generation,items:access.status==='ACTIVE'?[{id:challenge,proof:'SAVED_RECOVERY_CODE',expires_at:expiry()}]:[]});
   if(p==='/customers/guest/portal-account/invitation'){
    const body=req.postDataJSON();assert.equal(body.expected_customer_updated_at,customer.updated_at);assert(body.reason);writes.push(body);
    access={...access,status:'INVITED',generation:1};
    return send(issued());
   }
   if(p.endsWith('/approve')){
    const body=req.postDataJSON();assert.equal(body.actor_password,'staff-password');assert.equal(body.expected_generation,2);writes.push(body);
    return send({status:'APPROVED'});
   }
   if(p==='/customers/guest/portal-account/recovery-in-person'){
    const body=req.postDataJSON();assert.equal(body.identity_verified_in_person,true);assert(body.reason);writes.push(body);
    return send(issued());
   }
   if(p==='/customers/guest/portal-account/status'){
    disabled=true;const body=req.postDataJSON();assert.equal(body.status,'DISABLED');writes.push(body);
    access={...access,status:'DISABLED',generation:3};return send(access);
   }
   return send({detail:'Unexpected synthetic endpoint: '+p},404);
  });
  await page.goto('http://127.0.0.1:5173/customer#activate='+encodeURIComponent([account,challenge,nonce].join('.')));
  await page.getByText('Invitation for',{exact:false}).waitFor();
  assert.equal(new URL(page.url()).hash,'');
  assert.equal(await page.getByLabel('Mobile number or unique username',{exact:true}).inputValue(),'9876543210');
  assert(!requests.some(x=>x.includes('/users/')||x.includes('/auth/')));
  cases.push('private invitation is removed from history and customer entry never requests staff access');
  async function choosePassword(){
    await page.getByLabel('Choose a new password',{exact:true}).fill('a private long password');
    await page.getByLabel('Confirm password',{exact:true}).fill('a private long password');
  }
  await choosePassword();await page.getByRole('button',{name:'Activate my access',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'unavailable'}).waitFor();
  await page.getByLabel('Mobile number or unique username',{exact:true}).fill('amit.family');
  await choosePassword();await page.getByRole('button',{name:'Activate my access',exact:true}).click();
  await page.getByRole('heading',{name:'Save your recovery code',exact:true}).waitFor();
  assert.equal(writes[0].account_id,writes[1].account_id);assert.equal(writes[1].username,'amit.family');
  assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
  cases.push('duplicate family login preserves invitation for a unique username and shows recovery code privately');
  await page.getByRole('button',{name:'I saved it — continue to sign in',exact:true}).click();
  assert.equal(await page.getByTestId('recovery-code').count(),0);
  async function customerLogin(){
    await page.getByLabel('Mobile number or unique username',{exact:true}).fill('amit.family');
    await page.getByLabel('Password',{exact:true}).fill('a private long password');
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await page.getByRole('button',{name:'Account security',exact:true}).click();
    await page.getByRole('heading',{name:'Account security',exact:true}).waitFor();
  }
  await customerLogin();
  assert.equal(await page.locator('.nav-group-toggle').count(),0);
  await page.reload();await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  cases.push('customer session stays in memory and reload does not restore credentials');
  await page.getByRole('button',{name:'Forgot password?',exact:true}).click();
  await page.getByLabel('Mobile number or unique username',{exact:true}).fill('amit.family');
  await page.getByLabel('Saved recovery code',{exact:true}).fill('AAAA-BBBB-CCCC-DDDD-EEEE-FFFF-GGGG-HHHH');
  await page.getByRole('button',{name:'Verify code & request approval',exact:true}).click();
  await page.getByText('Manager approval required.',{exact:false}).waitFor();
  await choosePassword();await page.getByRole('button',{name:'Set password after verification',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'awaiting approval'}).waitFor();
  approved=true;await choosePassword();await page.getByRole('button',{name:'Set password after verification',exact:true}).click();
  await page.getByRole('heading',{name:'Save your recovery code',exact:true}).waitFor();
  cases.push('remote recovery retains pending proof across approval denial and rotates code after completion');
  await page.getByRole('button',{name:'I saved it — continue to sign in',exact:true}).click();
  await customerLogin();await page.getByLabel('Current password',{exact:true}).fill('a private long password');
  await page.getByLabel('Recovery email',{exact:true}).fill('optional@example.invalid');
  await page.getByRole('button',{name:'Send verification',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'not configured'}).waitFor();
  await page.getByText('Not set — optional',{exact:true}).waitFor();
  cases.push('unavailable email delivery cannot appear as a verified recovery address');
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  const shot=path.join(root,'.test-tmp/phase9-customer-mobile.png');
  await page.screenshot({path:shot,fullPage:true});
  cases.push('customer account layout fits a mobile viewport without horizontal overflow');
  await page.getByLabel('Current password',{exact:true}).fill('a private long password');
  await page.getByText('Change password',{exact:true}).click();
  await page.getByLabel('New password',{exact:true}).fill('a different long password');
  await page.getByLabel('Confirm new password',{exact:true}).fill('a different long password');
  await page.getByRole('button',{name:'Change password & revoke sessions',exact:true}).click();
  await page.getByTestId('recovery-code').waitFor();
  cases.push('self password change shows replacement recovery code and clears active customer session');

  await page.setViewportSize({width:1440,height:1000});
  async function staffLogin(){
    await page.goto('http://127.0.0.1:5173/');
    await page.getByLabel('Username',{exact:true}).fill('operator');await page.getByLabel('Password',{exact:true}).fill('fixture');
    await page.getByLabel('Password',{exact:true}).press('Enter');
    await page.locator('.nav-group-toggle').filter({hasText:'Customers & CRM'}).click();
    await page.getByRole('button',{name:'Customers',exact:true}).click();
    await page.getByRole('button',{name:'Open customer',exact:true}).click();
  }
  await staffLogin();await page.getByRole('button',{name:'Customer access',exact:true}).click();
  await page.getByLabel('Reason for this action',{exact:true}).fill('Reviewed the intended family member');
  await page.getByRole('button',{name:'Create invitation',exact:true}).click();
  await page.getByLabel('Private customer link',{exact:true}).waitFor();
  assert((await page.getByLabel('Private customer link',{exact:true}).inputValue()).includes('/customer#activate='));
  cases.push('staff issues a private invitation from the existing customer workspace with a reviewed version');
  access={...access,status:'ACTIVE',username:'amit.family',generation:2};
  await page.getByRole('button',{name:'Reload access',exact:true}).click();
  await page.getByRole('button',{name:'Approve remote recovery',exact:true}).waitFor();
  assert(await page.getByRole('button',{name:'Approve remote recovery',exact:true}).isDisabled());
  await page.getByLabel('Reason for this action',{exact:true}).fill('Remote saved-code proof reviewed');
  await page.getByLabel('Your staff password',{exact:true}).fill('staff-password');
  await page.getByRole('button',{name:'Approve remote recovery',exact:true}).click();
  await page.getByText('Approved. Ask the customer',{exact:false}).waitFor();
  assert.equal(await page.getByLabel('Private customer link',{exact:true}).count(),0);
  assert.equal(await page.getByLabel('Your staff password',{exact:true}).inputValue(),'');
  cases.push('staff approval requires reauthentication and never returns the customer private reset proof');
  await page.getByLabel('Reason for this action',{exact:true}).fill('In-person verification completed');
  await page.getByLabel('Your staff password',{exact:true}).fill('staff-password');
  assert(await page.getByRole('button',{name:'Issue in-person reset',exact:true}).isDisabled());
  await page.getByRole('checkbox').check();
  await page.getByRole('button',{name:'Issue in-person reset',exact:true}).click();
  await page.getByLabel('Private customer link',{exact:true}).waitFor();
  cases.push('in-person recovery cannot be issued without explicit identity verification');
  await page.getByLabel('Reason for this action',{exact:true}).fill('Customer requested access closure');
  await page.getByLabel('Your staff password',{exact:true}).fill('staff-password');
  await page.getByRole('button',{name:'Disable access',exact:true}).click();
  await page.getByRole('button',{name:'Restore access after review',exact:true}).waitFor();
  assert(disabled);cases.push('staff access status changes retain a separate reviewed restoration action');
  actor='reader';await staffLogin();
  assert.equal(await page.getByRole('button',{name:'Customer access',exact:true}).count(),0);
  cases.push('ordinary customer profile permissions do not reveal account administration');
  assert.deepEqual(errors,[]);
  const report={scope:'phase9A_customer_access_browser',status:'pass',cases_passed:cases.length,cases,
    environment:'Production bundle with synthetic HTTP; no live salon data',screenshots:[shot]};
  fs.writeFileSync(path.join(root,'project-planning/evidence/phase9-customer-browser.json'),JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify(report,null,2));
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
