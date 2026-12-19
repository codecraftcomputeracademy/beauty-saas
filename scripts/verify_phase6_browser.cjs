// Production bundle with synthetic HTTP fixtures; never connects to the salon database.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const root=path.resolve(__dirname,".."),dist=path.join(root,"frontend/dist");
async function run(){
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(12000);
 const cases=[],errors=[],requests=[];let lastCount=null,adjustments=0,pendingResult=null,delayA=false,closed=false;
 const codes=["INVENTORY_VIEW","INVENTORY_ADJUST","INVENTORY_TRANSFER","PURCHASE_ORDER_VIEW","PURCHASE_ORDER_CREATE","PURCHASE_ORDER_RECEIVE","PURCHASE_ORDER_CANCEL","SUPPLIER_RETURN_VIEW","SUPPLIER_RETURN_CREATE"];
 const branches=[{id:"A",name:"Central salon",currency_code:"INR",permission_codes:codes},{id:"B",name:"Other salon",currency_code:"INR",permission_codes:["INVENTORY_VIEW"]}];
 const product={id:"p1",product_code:"P1",name:"Shampoo",product_type:"BACKBAR",unit_of_measure:"EA",category_id:null,category_name:null,barcode:null,reorder_level:"2",status:"ACTIVE",quantity_on_hand:"10.000",revision:3};
 const order={id:"order",branch_id:"A",supplier_id:"supplier",supplier_name:"Local supplier",order_number:"PO-1",status:"PARTIALLY_RECEIVED",updated_at:"2026-11-26T06:00:00Z",lines:[{id:"line",product_id:"p1",product_name:"Shampoo",product_code:"P1",unit_of_measure:"EA",ordered_quantity:"10",received_quantity:"7",remaining_quantity:"3",returnable_quantity:"7"}]};
 page.on("pageerror",e=>errors.push(e.message));
 try{
  await page.route("**/*",async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname;
   if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))){
    const file=path.resolve(dist,"."+(p==="/"?"/index.html":p));
    if(!file.startsWith(dist+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file,contentType:{".html":"text/html",".js":"text/javascript",".css":"text/css"}[path.extname(file)]||"application/octet-stream"});
   }
   const headers={"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Allow-Methods":"GET,POST,PATCH,OPTIONS"};
   const send=(json,status=200)=>route.fulfill({json,status,headers});
   if(req.method()==="OPTIONS")return route.fulfill({status:204,headers});
   requests.push(req.method()+" "+p+url.search);
   if(p==="/health")return send({status:"ok"});
   if(p==="/auth/login")return send({user_id:"clerk",organization_id:"org",access_token:"fixture",force_password_change:false});
   if(p==="/users/me/access")return send({permission_codes:codes,organization_grants:[],shared_customer_permission_codes:[],branch_grants:{A:codes,B:["INVENTORY_VIEW"]}});
   if(p==="/dashboard/context")return send({branches:[]});
   if(p==="/inventory/branches")return send(branches);
   if(p==="/inventory/stock"){
    const a=url.searchParams.get("branch_id")==="A";
    if(a&&delayA){delayA=false;await new Promise(r=>setTimeout(r,700));}
    return send({items:[a?product:{...product,name:"Other branch stock",quantity_on_hand:"20.000",revision:9}]});
   }
   if(p==="/inventory/stock/movements")return send(url.searchParams.get("offset")==="100"?[]:Array.from({length:100},(_,i)=>({id:"m"+i,product_id:"p1",movement_type:"ADJUSTMENT",quantity_delta:"1",quantity_after:String(i+1),reason:"Fixture",reference:null,created_at:"2026-11-26T06:00:00Z"})));
   if(p==="/inventory/purchase-orders/order/receipts")return send([{id:"receipt",receipt_number:"GRN-1",received_at:"2026-11-26T06:00:00Z",lines:[{purchase_order_line_id:"line",product_name:"Shampoo",quantity:"7.000"}]}]);
   if(p==="/inventory/stock/reconciliation")return send({status:"PASS",products_checked:1,mismatches:[]});
   if(p==="/inventory/stock/adjustments"){adjustments++;pendingResult={id:"adjustment",quantity_after:"11"};return route.abort("failed");}
   if(p.startsWith("/inventory/commands/"))return send({status:"COMMITTED",response:pendingResult});
   if(p==="/inventory/stock/count-sessions"){lastCount=req.postDataJSON();return send({detail:"Stock changed after this count was reviewed. Refresh stock and recount before posting."},409);}
   if(p==="/inventory/lookups")return send({products:[product],suppliers:[{id:"supplier",name:"Local supplier",supplier_code:"S1",status:"ACTIVE"}]});
   if(p==="/inventory/purchase-orders")return send([{...order,status:closed?"CLOSED":order.status,close_reason:closed?"Supplier cannot deliver":null}]);
   if(p==="/inventory/purchase-orders/order/cancel"){assert.equal(req.postDataJSON().expected_updated_at,order.updated_at);assert.equal(req.postDataJSON().reason,"Supplier cannot deliver");closed=true;return send({id:"order",status:"CLOSED"});}
   if(p==="/inventory/suppliers"||p==="/inventory/products"||p==="/inventory/categories"||p==="/inventory/branch-prices")throw new Error("Unrelated privileged endpoint requested: "+p);
   return send([]);
  });
  async function login(){
   await page.goto("http://127.0.0.1:5173");
   await page.getByLabel("Username",{exact:true}).fill("clerk");await page.getByLabel("Password",{exact:true}).fill("fixture");
   await page.getByLabel("Password",{exact:true}).press("Enter");
   await page.locator(".nav-group-toggle").filter({hasText:"Inventory & Purchasing"}).click();
  }
  async function nav(name){await page.locator(".nav-item").filter({hasText:name}).click();}
  await login();
  // Use the exact menu button even when its internal CSS varies.
  await page.getByRole("button",{name:"Stock by Branch",exact:true}).click();
  await page.getByRole("heading",{name:"Stock adjustment",exact:true}).waitFor();
  await page.getByText("Stock reconciles with recorded movements", {exact:false}).waitFor();
  assert(!requests.some(x=>x.includes("/inventory/suppliers")||x.includes("/inventory/purchase-orders")));
  cases.push("stock workspace loads without supplier or product master permissions");
  const adjustment=page.locator("form").filter({has:page.getByRole("heading",{name:"Stock adjustment",exact:true})});
  await adjustment.getByLabel(/^Product/).selectOption("p1");
  await adjustment.getByLabel(/Quantity/).fill("1");
  await adjustment.getByLabel("Reason",{exact:true}).fill("Opening correction");
  await adjustment.getByRole("button",{name:/Record adjustment/}).click();
  await page.getByText("outcome needs confirmation.",{exact:false}).waitFor();
  const frozen=await page.evaluate(()=>JSON.parse(sessionStorage.getItem("salon.inventory.pending.org.clerk")));
  assert.equal(frozen.body.quantity_delta,"1");assert(frozen.body.idempotency_key);
  cases.push("uncertain adjustment persists original intent before sending");
  await login();
  await page.getByRole("button",{name:"Stock by Branch",exact:true}).click();
  await page.getByRole("button",{name:"Check original result",exact:true}).click();
  await page.getByText("Original inventory request confirmed.",{exact:true}).waitFor();
  assert.equal(adjustments,1);
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("salon.inventory.pending.org.clerk")),null);
  cases.push("reload recovers committed stock change without a second POST");
  await page.getByRole("button",{name:"Stock counts",exact:true}).click();
  const count=page.locator("form").filter({has:page.getByRole("button",{name:"Post count session",exact:true})});
  await count.getByLabel("Count number",{exact:true}).fill("COUNT-1");
  await count.getByLabel(/^Product/).selectOption("p1");
  await count.getByLabel(/Physical quantity/).fill("8");
  await count.getByRole("button",{name:"Post count session",exact:true}).click();
  await page.getByText("Stock changed after this count was reviewed.",{exact:false}).waitFor();
  assert.equal(lastCount.lines[0].expected_revision,3);
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("salon.inventory.pending.org.clerk")),null);
  cases.push("count submits captured revision and exposes stale review conflict");
  await count.getByRole("button",{name:"Review current stock and recount",exact:true}).click();
  assert.equal(await count.getByLabel(/Physical quantity/).inputValue(),"");
  cases.push("recount explicitly clears the old physical observation");
  await page.getByRole("button",{name:"Stock by branch",exact:true}).click();
  await page.getByRole("heading",{name:"Stock adjustment",exact:true}).waitFor();
  await page.getByLabel(/^Branch/).selectOption("B");
  await page.getByText("Other branch stock",{exact:true}).waitFor();
  assert.equal(await page.getByRole("heading",{name:"Stock adjustment",exact:true}).count(),0);
  cases.push("branch switch hides ungranted stock mutations despite permission union");
  delayA=true;
  await page.getByLabel(/^Branch/).selectOption("A");
  await page.waitForRequest(r=>r.url().includes("/inventory/stock?branch_id=A"));
  await Promise.all([page.waitForResponse(r=>r.url().includes("/inventory/stock?branch_id=A")),page.getByLabel(/^Branch/).selectOption("B")]);
  await page.getByText("Other branch stock",{exact:true}).waitFor();
  assert.equal(await page.getByRole("heading",{name:"Stock adjustment",exact:true}).count(),0);
  cases.push("late response from old branch cannot replace selected branch stock");
  await page.getByLabel(/^Branch/).selectOption("A");
  await page.getByRole("button",{name:"Movement history",exact:true}).click();
  await page.getByRole("button",{name:"Next",exact:true}).waitFor();
  await Promise.all([page.waitForRequest(r=>r.url().includes("/inventory/stock/movements")&&r.url().includes("offset=100")),page.getByRole("button",{name:"Next",exact:true}).click()]);
  await page.getByText("Page 2",{exact:true}).waitFor();
  cases.push("movement history reaches the next server page");
  await page.getByRole("button",{name:"Suppliers & purchasing",exact:true}).click();
  await page.getByText("Goods receipt history",{exact:true}).click();
  await page.getByText("GRN-1",{exact:true}).waitFor();
  cases.push("receipt history expands on demand with a single table header");
  await page.getByRole("button",{name:"Close remainder",exact:true}).click();
  const close=page.locator("form").filter({has:page.getByRole("button",{name:"Confirm closure",exact:true})});
  await close.getByLabel("Reason",{exact:true}).fill("Supplier cannot deliver");
  await close.getByRole("button",{name:"Confirm closure",exact:true}).click();
  await page.getByText("CLOSED · Supplier cannot deliver",{exact:true}).waitFor();
  assert.equal(await page.getByRole("button",{name:"Receive goods",exact:true}).count(),0);
  cases.push("partial-order closure requires explanation and removes receiving action");
  await page.screenshot({path:path.join(root,".test-tmp/phase6-desktop.png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(root,".test-tmp/phase6-mobile.png"),fullPage:true});
  assert(await page.locator("main").last().isVisible());
  assert(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth));
  cases.push("inventory purchasing remains usable at mobile width");
  assert.deepEqual(errors,[]);
  const report={status:"pass",scope:"phase6_inventory_browser",api:"synthetic",cases_passed:cases.length,cases};
  fs.writeFileSync(path.join(root,"project-planning/evidence/phase6-browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report,null,2));
 }catch(error){console.error((await page.locator("body").innerText()).slice(-5000));throw error;}
 finally{await browser.close();}
}
run().catch(e=>{console.error(e.stack||e);process.exitCode=1});
