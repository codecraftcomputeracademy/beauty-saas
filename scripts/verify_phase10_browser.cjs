// Two synthetic tenant origins; production bundle, no external network or real accounts.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||'playwright-core');
const root=path.resolve(__dirname,'..'),dist=path.join(root,'frontend/dist');
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1280,height:900}});page.setDefaultTimeout(12000);
 const hosts=['alpha.salon.invalid','beta.salon.invalid'],calls=[],errors=[],cases=[];
 page.on('pageerror',error=>errors.push(error.message));
 try{
  await page.route('**/*',async route=>{
   const request=route.request(),url=new URL(request.url()),p=url.pathname;
   if(!hosts.includes(url.hostname))throw new Error('Production bundle attempted another host: '+url.hostname);
   if(p==='/'||p==='/customer'||p.startsWith('/assets/')){
    const file=path.resolve(dist,p.startsWith('/assets/')?'.'+p:'index.html');
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{'.js':'text/javascript','.css':'text/css','.html':'text/html'}[path.extname(file)]});
   }
   calls.push({host:url.hostname,path:p,method:request.method(),authorization:request.headers().authorization});
   const send=(json,status=200)=>route.fulfill({json,status,headers:{'Cache-Control':'no-store'}});
   if(p==='/health')return send({status:'ok'});
   if(p==='/auth/login'){
    assert.equal(request.postDataJSON().hostname,url.hostname);
    return send({access_token:'staff-'+url.hostname,user_id:'staff',organization_id:url.hostname,force_password_change:false});
   }
   if(p==='/users/me/access')return send({permission_codes:['CUSTOMER_VIEW'],organization_grants:['CUSTOMER_VIEW'],branch_grants:{},shared_customer_permission_codes:['CUSTOMER_VIEW']});
   if(p==='/dashboard/context')return send({branches:[]});
   if(p==='/portal/context')return send({organization_name:url.hostname});
   if(p==='/portal/login')return send({access_token:'customer-'+url.hostname,expires_at:'2027-01-01T00:00:00Z'});
   if(p==='/portal/me')return send({account_id:url.hostname,display_name:'Own customer',username:'member',recovery_email_verified:false});
   if(p==='/portal/branches')return send([]);
   if(p==='/portal/appointments')return send({total:0,items:[]});
   return send({detail:'Unexpected synthetic request '+p},404);
  });
  for(const host of hosts){
   await page.goto('https://'+host+'/');
   await page.getByLabel('Username',{exact:true}).fill('operator');
   await page.getByLabel('Password',{exact:true}).fill('fixture');
   await page.getByRole('button',{name:'Sign in',exact:true}).click();
   await page.getByRole('button',{name:'Customers & CRM',exact:true}).waitFor();
   assert(calls.some(c=>c.host===host&&c.path==='/users/me/access'&&c.authorization==='Bearer staff-'+host));
   cases.push('staff sign-in and scoped access remain on '+host);
   await page.goto('https://'+host+'/customer');
   await page.getByLabel('Mobile number or unique username',{exact:true}).fill('member');
   await page.getByLabel('Password',{exact:true}).fill('fixture');
   await page.getByRole('button',{name:'Sign in',exact:true}).click();
   await page.getByRole('heading',{name:'My appointments',exact:true}).waitFor();
   assert(calls.some(c=>c.host===host&&c.path==='/portal/me'&&c.authorization==='Bearer customer-'+host));
   cases.push('customer self service uses the same tenant origin on '+host);
  }
  assert(!calls.some(c=>c.authorization&&(c.path.startsWith('/portal')?c.authorization.includes('staff-'):c.authorization.includes('customer-'))));
  cases.push('staff and customer browser credentials remain separate');
  await page.goto('https://'+hosts[0]+'/');
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>Object.values(localStorage).concat(Object.values(sessionStorage)).some(v=>v.includes('Bearer')||v.includes('staff-')||v.includes('customer-'))),false);
  cases.push('switching tenant origins requires sign-in and does not persist credentials');
  assert.deepEqual(errors,[]);
  const report={scope:'phase10_tenant_browser',status:'pass',cases_passed:cases.length,cases,environment:'Production same-origin bundle; synthetic HTTPS hosts and API; no live data'};
  fs.writeFileSync(path.join(root,'project-planning/evidence/phase10-browser.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
 }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
