// Test the built application with synthetic responses. Every request is intercepted.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || "playwright-core");
const root = path.resolve(__dirname, "..");
const dist = path.join(root, "frontend/dist");
const cases = [];

async function run() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome", headless: true });
  try {
    const page = await browser.newPage({ timezoneId: "America/New_York", viewport: {width: 1360, height: 900} });
    page.setDefaultTimeout(9000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const branches = ["A", "B"].map(id => ({ id, name: id === "A" ? "7th Avenue, Gaur City 1" : "Branch B", timezone: "Asia/Kolkata" }));
    const staff = ["Anna", "Ben", "Cara"].map(id => ({id, first_name:id, status:"ACTIVE"}));
    const rooms = ["East", "West"].map(id => ({id, code:id, name:id, resource_type:"ROOM"}));
    const customer = {id:"guest", first_name:"Test", display_name:"Test Guest", customer_code:"TEST", status:"ACTIVE"};
    const grant = ["APPOINTMENT_VIEW","APPOINTMENT_CREATE","APPOINTMENT_UPDATE","APPOINTMENT_POLICY_MANAGE","CUSTOMER_CREATE"];
    let customerWrites = 0;
    const bookingWrites = [];
    const teamWrites = [];
    const walkWrites = [];
    const walkTeamWrites = [];
    let queue = null;
    let visit = null;
    let delaySchedule = false;
    let delayed, release, finishDelay;
    const delayedFulfilled = new Promise(resolve => { finishDelay = resolve; });
    const hasDelayed = new Promise(resolve => { delayed = resolve; });
    const gate = new Promise(resolve => { release = resolve; });
    await page.route("**/*", async route => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.host === '127.0.0.1:5173' && (url.pathname === '/' || url.pathname.startsWith('/assets/'))) {
        const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
        if (!file.startsWith(dist + path.sep) || !fs.existsSync(file)) return route.fulfill({status:404});
        const mime = {".html":"text/html",".css":"text/css",".js":"text/javascript"};
        return route.fulfill({path:file, contentType:mime[path.extname(file)] || "application/octet-stream"});
      }
      const headers = {"Access-Control-Allow-Origin":"http://127.0.0.1:5173","Access-Control-Allow-Headers":"Content-Type, Authorization",
        "Access-Control-Allow-Methods":"GET,POST,PATCH,PUT,OPTIONS"};
      const send = (json, status=200) => route.fulfill({status,headers,json});
      if (req.method() === "OPTIONS") return route.fulfill({status:204,headers});
      const endpoint = url.pathname;
      if (endpoint === "/auth/login") return send({user_id:"desk",access_token:"fixture",force_password_change:false});
      if (endpoint === "/health") return send({status:"ok"});
      if (endpoint === "/users/me/access") return send({permission_codes:grant,organization_grants:[],
        shared_customer_permission_codes:["CUSTOMER_CREATE"],branch_grants:{A:grant,B:["APPOINTMENT_VIEW"]}});
      if (endpoint === "/appointments/context") return send({branches,default_branch_id:"A"});
      if (endpoint === "/appointment-services") return send([{id:"cut",service_name:"Haircut",service_audience:"Unisex",price:"100",duration_minutes:30}]);
      if (endpoint === "/appointment-staff") return send(staff);
      if (endpoint === "/appointment-resources") return send(rooms);
      if (endpoint === "/appointment-settings") return send({effective_settings:{walk_ins_enabled:true},branch_overrides_allowed:true});
      if (endpoint === "/appointments/customer-search") return send([customer]);
      if (endpoint === "/customers" && req.method()==="POST") { customerWrites++; return send(customer,201); }
      if (endpoint === "/appointments" && req.method()==="POST") {
        const input = req.postDataJSON();
        bookingWrites.push(input);
        if (bookingWrites.length === 1) return send({detail:"That employee already has a booking at this time."},409);
        visit = {id:"visit",appointment_number:"APT-FIXTURE",branch_id:"A",branch_name:"Branch A",customer_name:"Test Guest",
          customer_id:"guest",service_name:"Haircut",status:"CONFIRMED",booking_source:"APPOINTMENT",
          scheduled_start:input.scheduled_start,scheduled_end:new Date(Date.parse(input.scheduled_start)+1800000).toISOString(),
          duration_minutes:30,price:"100.00",notes:input.notes,employees:[],services:[]};
        visit.services.push({id:"line",branch_service_id:"cut",service_name:"Haircut",price:"100.00",duration_minutes:30,
          status:"PENDING",employees:input.services[0].employee_ids.map(id=>({id})),resources:rooms.filter(room=>input.services[0].resource_ids.includes(room.id)),
          scheduled_start:visit.scheduled_start,scheduled_end:visit.scheduled_end});
        return send(visit,201);
      }
      if (endpoint === "/appointments" && req.method()==="GET") {
        const branch = url.searchParams.get("branch_id");
        if (delaySchedule && branch==="A") {
          delaySchedule=false;
          delayed();
          await gate;
          const result = await send(visit ? [visit] : []);
          finishDelay();
          return result;
        }
        if (branch === "B" && visit) {
          const date = new Date(Date.parse(url.searchParams.get("start")) + 8 * 3600000).toISOString();
          return send([{...visit, id:"read-only-visit", branch_id:"B", branch_name:"Branch B", customer_name:"Read only guest", scheduled_start:date}]);
        }
        return send(branch==="A" && visit ? [visit] : []);
      }
      if (endpoint === "/appointments/visit/services/line/employees") {
        const ids = req.postDataJSON().employee_ids;
        teamWrites.push(ids);
        visit.services[0].employees = ids.map(id=>({id}));
        return send(visit);
      }
      if (endpoint === "/walk-ins" && req.method()==="POST") {
        const input = req.postDataJSON();
        walkWrites.push(input);
        const line = {...visit.services[0],id:"walk-line",employees:input.services[0].employee_ids.map(id=>({id})),resources:[]};
        queue = {id:"queue",branch_id:"A",customer_name:"Test Guest",queue_number:1,status:"WAITING",priority:0,
          arrived_at:new Date().toISOString(),appointment_id:"walk-visit",appointment:{...visit,id:"walk-visit",
            services:[line,{...line,id:"done",service_name:"Color",status:"SKIPPED"}]}};
        return send(queue,201);
      }
      if (endpoint === "/walk-ins") return send(queue ? [queue] : []);
      if (endpoint === "/appointments/walk-visit/services/walk-line/employees") {
        const ids = req.postDataJSON().employee_ids;
        walkTeamWrites.push(ids);
        queue.appointment.services[0].employees = ids.map(id=>({id}));
        return send(queue.appointment);
      }
      return send([]);
    });
    const dropdown = (scope, name) => scope.getByRole("button", {name, exact:true});
    async function choose(scope, label, names) {
      const trigger = dropdown(scope,label);
      assert.equal(await trigger.getAttribute("aria-expanded"), "false");
      await trigger.click();
      const menu = scope.getByRole("group", {name:label+" options", exact:true});
      await menu.waitFor();
      assert(await menu.evaluate(el=>{
        const rect = el.getBoundingClientRect();
        return rect.left>=0 && rect.right<=innerWidth+1 && rect.top>=0 && rect.bottom<=innerHeight+1;
      }));
      for (const name of names) await menu.getByRole("checkbox", {name,exact:true}).click();
      await page.keyboard.press("Escape");
      await menu.waitFor({state:"hidden"});
      assert.equal(await trigger.getAttribute("aria-expanded"), "false");
    }
    await page.goto("http://127.0.0.1:5173");
    await page.getByLabel("Username",{exact:true}).fill("desk");
    await page.getByLabel("Password",{exact:true}).fill("fixture");
    await page.getByLabel("Password",{exact:true}).press("Enter");
    await page.getByRole("button",{name:"Appointments & Operations",exact:true}).click();
    await page.getByRole("button",{name:"Appointment List",exact:true}).click();
    assert.equal(await page.getByRole("tab",{name:"All Appointments"}).getAttribute("aria-selected"),"true");
    const branch = page.getByLabel("Branch",{exact:true});
    const day = page.getByLabel("Date",{exact:true});
    const newAppointment = page.getByRole("button",{name:"＋ New appointment",exact:true});
    await newAppointment.waitFor();
    const calendar = page.getByRole("group", {name:"Appointment calendar controls"});
    async function checkCalendarRow(narrow = false) {
      const layout = await calendar.evaluate(el => {
        const boxes = [...el.querySelectorAll("select, input, button")].map(node => node.getBoundingClientRect());
        return {
          controls: boxes.length,
          aligned: boxes.every(box => box.height > 0 && Math.abs(box.top - boxes[0].top) < 1 && box.height === boxes[0].height),
          pageFits: document.documentElement.scrollWidth <= innerWidth,
          width: el.clientWidth,
          content: el.scrollWidth,
        };
      });
      assert.equal(layout.controls, 7);
      assert(layout.aligned && layout.pageFits, JSON.stringify(layout));
      assert.equal(layout.content > layout.width, narrow, JSON.stringify(layout));
    }
    await checkCalendarRow();
    const today = await day.inputValue();
    await day.fill("2027-05-03");
    await calendar.getByRole("button",{name:"Today",exact:true}).click();
    assert.equal(await day.inputValue(), today);
    const selected = "2027-05-04";
    await day.fill(selected);
    await newAppointment.click();
    const dialog = page.getByRole("dialog",{name:"New appointment"});
    assert.equal((await dialog.getByLabel("Appointment date & time").inputValue()).slice(0,10), selected);
    cases.push("Appointment List opens the list and booking uses its selected date");
    await dialog.getByRole("button",{name:/Add New Customer/}).click();
    await dialog.getByLabel("First name").fill("Test");
    await dialog.getByLabel("Mobile number",{exact:true}).fill("0000000000");
    await dialog.getByLabel("Appointment date & time").fill(selected+"T10:00");
    await dialog.getByLabel("Service",{exact:true}).selectOption("cut");
    const employees = "Employees (optional)";
    assert.equal(await dialog.locator("select[multiple]").count(),0);
    await dropdown(dialog,employees).press("Enter");
    const first = dialog.getByRole("checkbox",{name:"Anna",exact:true});
    await first.waitFor();
    await page.keyboard.press("Tab");
    assert(await first.evaluate(el=>el===document.activeElement));
    await page.keyboard.press("Space");
    assert(await first.isChecked());
    await page.keyboard.press("Space");
    await page.keyboard.press("Escape");
    await first.waitFor({state:"hidden"});
    assert.equal(await dropdown(dialog,employees).innerText(),"Select employees");
    cases.push("Keyboard selection and deselection leave the booking open and can return to unassigned");
    await choose(dialog,employees,["Anna","Ben"]);
    await choose(dialog,"Room / resource (optional)",["East · ROOM","West · ROOM"]);
    await dialog.getByLabel("Notes (optional)").fill("Prefer the quiet room");
    await dialog.getByRole("button",{name:"Book appointment",exact:true}).click();
    await dialog.getByRole("alert").filter({hasText:"already has a booking"}).waitFor();
    assert.equal(await dialog.getByLabel("Notes (optional)").inputValue(),"Prefer the quiet room");
    assert.equal(await dropdown(dialog,employees).innerText(),"Anna, Ben");
    assert.deepEqual(bookingWrites[0].services[0].employee_ids,["Anna","Ben"]);
    assert.deepEqual(bookingWrites[0].services[0].resource_ids,["East","West"]);
    await dialog.getByRole("button",{name:"Book appointment",exact:true}).click();
    await dialog.waitFor({state:"hidden"});
    assert.equal(customerWrites,1);
    assert.equal(bookingWrites.length,2);
    assert.equal(bookingWrites[1].scheduled_start,selected+"T04:30:00.000Z");
    assert.equal(bookingWrites[1].customer_id,customer.id);
    cases.push("Conflict is visible in the form; retry retains team, customer and notes and creates the customer once");
    cases.push("Branch-local booking time is correct from a browser in another time zone");
    await page.getByRole("button",{name:"Edit",exact:true}).click();
    const edit = page.getByRole("dialog",{name:"Edit appointment"});
    assert.equal(await edit.getByLabel("Appointment date & time").inputValue(),selected+"T10:00");
    assert.equal(await dropdown(edit,employees).innerText(),"Anna, Ben");
    await dropdown(edit,employees).click();
    assert(await edit.getByRole("checkbox",{name:"Ben"}).isChecked());
    await edit.getByRole("heading",{name:"Edit appointment"}).click();
    await edit.getByRole("checkbox",{name:"Ben"}).waitFor({state:"hidden"});
    await edit.getByRole("button",{name:"Cancel",exact:true}).click();
    cases.push("Editing the visit preserves both employees and the branch-local start");
    const team = "Assign staff to Haircut";
    await choose(page,team,["Anna","Cara"]);
    assert.equal(teamWrites.length,0);
    await page.getByRole("button",{name:"Apply team",exact:true}).click();
    await page.getByRole("button",{name:"Apply team",exact:true}).waitFor({state:"hidden"});
    assert.deepEqual(teamWrites,[["Ben","Cara"]]);
    cases.push("Team replacement sends one complete proposed assignment");
    await page.getByRole("button",{name:"＋ New walk-in",exact:true}).first().click();
    const walk = page.getByRole("dialog",{name:"Register walk-in"});
    await walk.getByPlaceholder("Search mobile number, customer name or code").fill("Test");
    await walk.getByRole("button",{name:/Test Guest/}).click();
    await walk.getByLabel("Service",{exact:true}).selectOption("cut");
    await page.setViewportSize({width:390,height:844});
    await choose(walk,employees,["Cara","Anna"]);
    assert.equal(await dropdown(walk,employees).innerText(),"Anna, Cara");
    await walk.getByRole("button",{name:"Add to queue",exact:true}).click();
    await walk.waitFor({state:"hidden"});
    assert.equal(walkWrites[0].customer_id,"guest");
    assert.equal(walkWrites[0].branch_id,"A");
    assert.deepEqual([...walkWrites[0].services[0].employee_ids].sort(),["Anna","Cara"]);
    cases.push("Walk-in uses appointment-authorized customer search and submits to the selected branch");
    await page.getByRole("tab",{name:/Walk-in Queue/}).click();
    await checkCalendarRow(true);
    assert.equal(await page.locator("select[multiple]").count(),0);
    assert(await dropdown(page,"Assign staff to Color").isDisabled());
    await choose(page,team,["Anna","Ben"]);
    assert.equal(walkTeamWrites.length,0);
    await page.getByRole("button",{name:"Apply team",exact:true}).click();
    await page.getByRole("button",{name:"Apply team",exact:true}).waitFor({state:"hidden"});
    assert.equal(walkTeamWrites.length,1);
    assert.deepEqual([...walkTeamWrites[0]].sort(),["Ben","Cara"]);
    cases.push("Compact staff dropdowns preserve multi-selection in registration and the queue, with skipped services locked");
    for (const width of [1280, 1440, 1536, 1360]) {
      await page.setViewportSize({width,height:900});
      await checkCalendarRow();
    }
    cases.push("Calendar controls stay aligned with a queue count, scroll locally on mobile and reset to today");
    await page.getByRole("tab",{name:"All Appointments"}).click();
    await page.getByRole("button",{name:"⚙ Branch Settings",exact:true}).click();
    await page.getByRole("dialog",{name:"Branch settings"}).getByText("Confirmation policy").waitFor();
    await page.getByRole("button",{name:"Back to appointments"}).click();
    cases.push("Branch workflow policies open in the shared Branch Settings form");
    delaySchedule=true;
    await day.fill("2027-05-05");
    await hasDelayed;
    await branch.selectOption("B");
    await newAppointment.waitFor({state:"hidden"});
    await page.getByRole("heading",{name:"Read only guest",exact:true}).waitFor();
    release();
    await delayedFulfilled;
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await page.getByRole("heading",{name:"Read only guest",exact:true}).count(),1);
    assert.equal(await page.getByLabel("Assign staff to Haircut").count(),0);
    cases.push("View-only branch shows the existing visit without team, edit or booking controls");
    assert.equal(await day.inputValue(),"2027-05-05");
    assert.equal(await branch.inputValue(),"B");
    assert.equal(await page.getByRole("button",{name:"⚙ Branch Settings",exact:true}).count(),0);
    assert.equal(await page.getByRole("button",{name:"Edit",exact:true}).count(),0);
    await branch.selectOption("");
    await page.getByText("Select a branch to book or update a visit.").waitFor();
    await checkCalendarRow();
    assert.equal(await branch.inputValue(),"");
    cases.push("Branch-specific grants, selected date and all-branches selection survive a delayed response");
    assert.deepEqual(errors,[]);
    const report = {status:"pass", browser:browser.version(), scope:"production frontend, synthetic HTTP responses", cases};
    fs.writeFileSync(path.join(root,"project-planning/evidence/phase2-browser.json"),JSON.stringify(report,null,2)+"\n");
    console.log(JSON.stringify(report,null,2));
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode=1; });
