// Exercise the production bundle with synthetic API responses. No salon endpoint is contacted.
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || "playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const dist = path.resolve(__dirname, "../frontend/dist");
const results = [];
const personas = {
  viewer: { org: ["USER_VIEW"] },
  roles: { org: ["ROLE_VIEW", "ROLE_PERMISSION_MANAGE"] },
  reception: { branch: ["CUSTOMER_VIEW", "APPOINTMENT_VIEW"], customers: ["CUSTOMER_VIEW"] },
  cashier: { branch: ["BILLING_VIEW", "BILLING_CREATE"] },
  practitioner: { branch: ["APPOINTMENT_VIEW", "APPOINTMENT_UPDATE"] },
  manager: { branch: ["BRANCH_SCHEDULE_VIEW", "BILLING_VIEW"] },
  owner: { org: ["USER_VIEW", "ROLE_VIEW", "ROLE_MANAGE", "ROLE_PERMISSION_MANAGE", "USER_PASSWORD_RESET"] },
};

async function run() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
    let mode = "forced";
    let stale = false;
    let releaseRole;
    let slowRole = false;
    let logoutCount = 0;
    let adminLookups = 0;
    const jsErrors = [];
    page.on("pageerror", e => jsErrors.push(e.message));
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      const endpoint = url.pathname;
      if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))) {
        const file = path.resolve(dist, "." + (endpoint === "/" ? "/index.html" : endpoint));
        if (file.startsWith(dist + path.sep) && fs.existsSync(file)) {
          const mime = { ".html":"text/html", ".css":"text/css", ".js":"text/javascript" };
          return route.fulfill({ path:file, contentType:mime[path.extname(file)] || "application/octet-stream" });
        }
        return route.fulfill({ status:404 });
      }
      const headers = { "Access-Control-Allow-Origin":"http://127.0.0.1:5173",
        "Access-Control-Allow-Methods":"GET,POST,PATCH,OPTIONS", "Access-Control-Allow-Headers":"Content-Type, Authorization" };
      if (route.request().method() === "OPTIONS") return route.fulfill({status:204, headers});
      const send = (json, status=200) => route.fulfill({status, headers, json});
      if (endpoint === "/auth/login") return send({ access_token:"browser-fixture", user_id:"viewer", force_password_change:mode === "forced" });
      if (endpoint === "/users/me/password") { mode = "viewer"; return send({}); }
      if (endpoint === "/auth/logout") { logoutCount++; return route.fulfill({status:204, headers}); }
      if (endpoint === "/users/me/access") {
        if (stale) return send({detail:"Fixture outage"},503);
        if (mode === "expired") return send({detail:"Session expired"},401);
        const { org = [], branch = [], customers = [] } = personas[mode] || {};
        return send({ permission_codes:[...new Set([...org, ...branch])], organization_grants:org,
          shared_customer_permission_codes:customers, branch_grants:branch.length ? { fixture:branch } : {} });
      }
      if (mode === "roles" && endpoint === "/role-assignments/roles") {
        return send(["one","two"].map(id => ({id,code:id,name:"Role " + id,status:"ACTIVE",role_type:"CUSTOM"})));
      }
      if (mode === "roles" && endpoint === "/configuration/permissions") return send([]);
      if (mode === "roles" && endpoint.endsWith("/permissions")) {
        if (endpoint.includes("/two/")) { slowRole = true; await new Promise(resolve => { releaseRole = resolve; }); }
        return send([]);
      }
      if (endpoint === "/role-assignments/roles") { adminLookups++; return send({detail:"denied"},403); }
      if (endpoint === "/appointments/context") return send({branches:[], default_branch_id:null});
      if (endpoint === "/reports/sales-revenue") return send({results:[], available_branches:[]});
      if (endpoint === "/health") return send({status:"ok"});
      return send([]);
    });
    async function login() {
      await page.getByLabel("Username", {exact:true}).fill("fixture");
      await page.getByLabel("Password", {exact:true}).fill("fixture-password");
      await page.getByLabel("Password", {exact:true}).press("Enter");
    }
    await page.goto("http://127.0.0.1:5173");
    await login();
    await page.getByLabel("Temporary password", {exact:true}).fill("fixture-password");
    await page.getByLabel("New password", {exact:true}).fill("new-fixture-password");
    await page.getByLabel("Confirm new password", {exact:true}).fill("new-fixture-password");
    await page.getByRole("button", {name:"Change password", exact:true}).click();
    await page.getByText("Password changed. Sign in with your new password.").waitFor();
    results.push("Forced change returns to sign-in with confirmation");
    await login();
    await page.getByRole("button", {name:"User Management & Security"}).click();
    assert.equal(await page.getByRole("button", {name:"Roles & Permissions", exact:true}).count(),0);
    await page.getByRole("button", {name:"Users", exact:true}).click();
    await page.getByRole("heading", {name:"User Management", exact:true}).waitFor();
    assert.equal(adminLookups,0);
    results.push("User viewer can open Users without loading role administration");
    const search = page.getByPlaceholder("Search username");
    await search.fill("retained query");
    stale = true;
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await page.getByText(/access information could not be refreshed/i).waitFor();
    assert.equal(await search.inputValue(),"retained query");
    results.push("Transient refresh failure preserves the active search");
    stale = false;
    await page.getByRole("button", {name:"Sign out", exact:true}).click();
    await page.getByLabel("Username", {exact:true}).waitFor();
    assert.equal(logoutCount,1);
    results.push("Sign-out calls the server and returns to login");
    await page.setViewportSize({width:390, height:844});
    mode = "reception";
    await login();
    await page.getByRole("button", {name:"Open navigation"}).click();
    await page.getByRole("button", {name:"Customers & CRM"}).click();
    await page.getByRole("button", {name:"Customers", exact:true}).waitFor();
    assert.equal(await page.getByRole("button", {name:"User Management & Security"}).count(),0);
    results.push("Branch receptionist has customer access on mobile without administration menus");
    await page.setViewportSize({width:1360,height:900});
    await page.getByRole("button", {name:"Sign out",exact:true}).click();
    mode = "roles";
    await login();
    await page.getByRole("button", {name:"User Management & Security"}).click();
    await page.getByRole("button", {name:"Roles & Permissions",exact:true}).click();
    await page.getByRole("button", {name:/Role two/i}).click();
    await page.waitForTimeout(50);
    const save = page.getByRole("button", {name:"Save permissions",exact:true});
    assert.equal(await save.isDisabled(),true);
    await new Promise((resolve,reject) => {
      const deadline=Date.now()+3000;
      const poll=()=>slowRole ? resolve() : Date.now()>deadline ? reject(new Error("Role request missing")) : setTimeout(poll,25);
      poll();
    });
    releaseRole();
    await save.click({trial:true});
    assert.equal(await page.getByRole("button",{name:/Create custom role/}).count(),0);
    results.push("Composition waits for the selected role and does not grant role management");
    await page.getByRole("button",{name:"Change your password",exact:true}).click();
    await page.getByLabel("Current password",{exact:true}).waitFor();
    await page.getByRole("button",{name:"Cancel",exact:true}).click();
    await page.getByRole("button",{name:"Change your password",exact:true}).waitFor();
    results.push("Signed-in user can open and cancel a voluntary password change");
    for (const [persona, group, entry, forbiddenGroup] of [
      ["cashier", "Sales & Billing", "New Bill / POS", "User Management & Security"],
      ["practitioner", "Appointments & Operations", "Service Delivery", "Sales & Billing"],
      ["manager", "Branch Settings", "Operating Hours & Weekly Offs", "Organization Settings"],
      ["owner", "User Management & Security", "Roles & Permissions", null],
    ]) {
      await page.getByRole("button",{name:"Sign out",exact:true}).click();
      await page.getByLabel("Username", {exact:true}).waitFor();
      mode = persona;
      await login();
      await page.getByRole("button", {name:group,exact:true}).click();
      await page.getByRole("button", {name:entry,exact:true}).waitFor();
      if (forbiddenGroup) {
        assert.equal(await page.getByRole("button",{name:forbiddenGroup,exact:true}).count(),0);
      }
      results.push(persona + " navigation exposes " + entry + " for its assigned scope");
    }
    mode = "expired";
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await page.getByLabel("Username", {exact:true}).waitFor();
    results.push("An authoritative expired-session response returns the operator to sign-in");
    assert.deepEqual(jsErrors,[]);
    const evidence = {status:"pass", browser:browser.version(), scope:"production bundle against synthetic API", cases:results};
    fs.writeFileSync(path.resolve(__dirname, "../project-planning/evidence/phase1-browser.json"), JSON.stringify(evidence,null,2) + "\n");
    console.log(JSON.stringify(evidence,null,2));
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error.message); process.exitCode=1; });
