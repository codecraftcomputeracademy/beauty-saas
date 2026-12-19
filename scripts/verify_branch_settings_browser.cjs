// Run after the frontend production build. All requests are intercepted locally.
const assert = require('node:assert/strict')
const path = require('node:path')
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || 'playwright-core')
const dist = path.resolve(__dirname, '../frontend/dist')
const origin = 'http://127.0.0.1:5173'
const week = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  page.setDefaultTimeout(6000)
  const failures = [], writes = [], checks = []
  const pass = name => { checks.push(name); console.log('OK', name) }
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: true })
  const tab = name => page.getByRole('tab', { name, exact: true }).click()
  const dialog = page.getByRole('dialog')
  const field = name => name === 'Date'
    ? dialog.getByLabel(name, { exact: true })
    : dialog.getByRole(name === 'Status' ? 'combobox' : 'textbox', { name, exact: true })
  const open = title => page.getByRole('dialog', { name: title, exact: true }).waitFor()
  const save = () => button('Save', dialog).click()
  const closed = () => dialog.waitFor({ state: 'detached' })
  const at = (label, value) => page.waitForFunction(([name, expected]) =>
    document.querySelector('input[aria-label="' + name + '"]')?.value === expected, [label, value])
  const mobile = async () => {
    await page.setViewportSize({ width: 375, height: 740 })
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    if (await dialog.count()) assert(await dialog.evaluate(e => e.scrollWidth <= e.clientWidth))
  }
  const desktop = () => page.setViewportSize({ width: 1440, height: 940 })
  const hours = week.map((_, day_of_week) => ({ day_of_week, opens_at: '08:00', closes_at: '17:00', is_closed: false }))
  const holidays = [{ id: 'one', name: 'New Year', holiday_date: '2027-01-01', reason: 'Closed all day', status: true }]
  const resources = [
    { id: 'one', branch_id: 'A', name: 'Room A', resource_type: 'ROOM', code: 'A1', description: null, status: 'ACTIVE' },
    { id: 'two', branch_id: 'A', name: 'Chair B', resource_type: 'CHAIR', code: 'B2', description: 'Styling', status: 'ACTIVE' },
  ]
  const availability = {
    one: [{ day_of_week: 0, starts_at: '08:00', ends_at: '16:00' }],
    two: [{ day_of_week: 0, starts_at: '11:00', ends_at: '19:00' }],
  }
  let delayed, release, actor = 'manager'
  page.on('pageerror', e => failures.push(e.message))
  try {
    await page.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname, method = req.method()
      if (url.origin === origin && (p === '/' || /^\/assets\/[\w.-]+$/.test(p))) {
        const file = path.join(dist, p === '/' ? 'index.html' : p)
        return route.fulfill({ path: file, contentType: { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' }[path.extname(file)] })
      }
      const headers = { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Headers': 'Content-Type, Authorization', 'Access-Control-Allow-Methods': 'GET,POST,PUT,PATCH,OPTIONS' }
      const send = (json, status = 200) => route.fulfill({ json, status, headers })
      if (method === 'OPTIONS') return route.fulfill({ status: 204, headers })
      if (p === '/favicon.svg') return route.fulfill({ status: 204 })
      if (p === '/health') return send({ status: 'ok' })
      if (p === '/auth/login') {
        actor = req.postDataJSON().username
        return send({ user_id: actor, organization_id: 'org', access_token: 'fixture', force_password_change: false })
      }
      if (p === '/users/me/access') {
        const codes = ['BRANCH_SCHEDULE_VIEW', 'RESOURCE_VIEW']
        if (actor === 'manager') codes.push('BRANCH_SCHEDULE_MANAGE', 'RESOURCE_MANAGE')
        return send({ permission_codes: codes, organization_grants: [], branch_grants: { A: codes }, shared_customer_permission_codes: [] })
      }
      if (p === '/dashboard/context') return send({ branches: [] })
      if (p === '/branch-operations/branches') return send([{ id: 'A', name: 'Central', code: 'A', timezone: 'Asia/Kolkata' }])
      const tail = p.replace('/branch-operations/branches/A/', '')
      const [kind, id, action] = tail.split('/')
      const body = method === 'GET' ? null : req.postDataJSON()
      if (body) writes.push({ method, tail, body })
      if (tail === 'business-hours') return send(body?.days ?? hours)
      if (kind === 'resources' && action === 'weekly-schedule') {
        if (method === 'PUT') availability[id] = body
        if (id === 'one' && delayed) await delayed
        return send(availability[id] ?? [])
      }
      if (kind === 'resources' || kind === 'holidays') {
        const list = kind === 'resources' ? resources : holidays
        if (method === 'GET' && !id) return send(list)
        if (body.code === 'DUP' || body.name === 'Duplicate') return send({ detail: 'Already exists' }, 409)
        if (method === 'POST' && !id) {
          const item = { id: 'new', ...(kind === 'resources' ? { branch_id: 'A' } : { status: true }), ...body }
          list.push(item)
          return send(item, 201)
        }
        const item = list.find(row => row.id === id)
        if (action === 'status') return send(Object.assign(item, { status: body.status === 'ACTIVE' }))
        if (item && method === (kind === 'resources' ? 'PATCH' : 'PUT')) return send(Object.assign(item, body))
      }
      failures.push(method + ' ' + p)
      return send({ detail: 'Unexpected fixture request' }, 404)
    })

    async function login(name) {
      await page.goto(origin)
      await page.evaluate(() => { localStorage.clear(); sessionStorage.clear() })
      await page.reload()
      await page.getByLabel('Username', { exact: true }).fill(name)
      await page.getByLabel('Password', { exact: true }).fill('fixture')
      await page.getByLabel('Password', { exact: true }).press('Enter')
      await button('Branch Settings').click()
      await button('Operating Hours & Weekly Offs').first().click()
      await page.getByRole('table', { name: 'Weekly schedule' }).waitFor()
    }
    await login('manager')
    const table = page.getByRole('table', { name: 'Weekly schedule' })
    assert.deepEqual(await table.getByRole('columnheader').allTextContents(), ['Day', 'Opens At', 'Closes At', 'Weekly Off'])
    assert.deepEqual(await table.getByRole('rowheader').allTextContents(), week)
    assert.equal(await table.locator('thead tr').count(), 1)
    assert.equal(await table.locator('input[type=time]').count(), 14)
    for (const label of ['Opens At', 'Closes At']) assert.equal(await page.getByText(label, { exact: true }).count(), 1)
    assert(await table.evaluate(el => [...el.tBodies[0].rows].every(row =>
      [1, 2].every(i => Math.abs(row.cells[i].offsetLeft - el.tHead.rows[0].cells[i].offsetLeft) <= 1))))
    await page.getByLabel('Monday weekly off').check()
    for (const field of ['opening', 'closing']) assert(await page.getByLabel('Monday ' + field + ' time').isDisabled())
    await page.getByLabel('Tuesday opening time').fill('10:15')
    await button('Save operating hours').click()
    await page.getByText('Operating hours saved successfully.').waitFor()
    assert.deepEqual(writes.at(-1).body.days[0], { day_of_week: 0, opens_at: null, closes_at: null, is_closed: true })
    assert.equal(writes.at(-1).body.days[1].opens_at, '10:15')
    await page.getByLabel('Monday weekly off').uncheck()
    await at('Monday opening time', '09:00')
    await at('Monday closing time', '18:00')
    await mobile()
    await desktop()
    pass('One aligned header, seven days, weekly off, reopening defaults and unchanged save payload')

    await tab('Rooms & Resources')
    const add = button('+ Add Resource')
    const room = page.getByRole('button', { name: /^Room A/ })
    const chair = page.getByRole('button', { name: /^Chair B/ })
    const opening = 'Monday resource opens'
    await at(opening, '08:00')
    assert.equal(await page.getByText('Operating hours saved successfully.').count(), 0)
    assert.equal(await page.locator('form').count(), 0)
    assert((await add.boundingBox()).y > (await chair.boundingBox()).y)
    assert((await room.boundingBox()).x < (await page.getByLabel(opening).boundingBox()).x)
    await chair.click()
    await at(opening, '11:00')
    assert.equal(await chair.getAttribute('aria-pressed'), 'true')
    delayed = new Promise(resolve => { release = resolve })
    const request = page.waitForRequest(r => r.url().endsWith('/one/weekly-schedule'))
    await room.click()
    await request
    await chair.click()
    await at(opening, '11:00')
    const finished = page.waitForResponse(r => r.url().endsWith('/one/weekly-schedule'))
    release()
    await (await finished).finished()
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
    assert.equal(await page.getByLabel(opening).inputValue(), '11:00')
    pass('Two panels, selected resource and correct availability even with out-of-order responses')

    let count = writes.length
    await add.click()
    await open('Add Resource')
    for (const [name, value] of Object.entries({ Code: '', Name: '', Type: 'ROOM', Status: 'ACTIVE', Description: '' })) {
      assert.equal(await field(name).inputValue(), value)
    }
    await save()
    assert(await field('Code').evaluate(el => el.validity.valueMissing))
    await field('Name').fill('Discard')
    await button('Cancel', dialog).click()
    await closed()
    assert.equal(writes.length, count)
    await add.click()
    assert.equal(await field('Name').inputValue(), '')
    await field('Name').fill('Spa room')
    await field('Code').fill('DUP')
    await save()
    await dialog.getByText('Already exists').waitFor()
    assert.equal(await field('Name').inputValue(), 'Spa room')
    await field('Code').fill('SPA')
    await save()
    await closed()
    await page.getByRole('button', { name: /^Spa room/, pressed: true }).waitFor()
    await at(opening, '')
    assert(await page.getByLabel(opening).isDisabled())
    assert.equal(writes.at(-1).method, 'POST')
    assert.equal(resources.length, 3)
    pass('Resource defaults, required validation, Cancel, API conflict and new selection')

    await page.getByRole('checkbox', { name: 'Off', exact: true }).first().uncheck()
    await at(opening, '09:00')
    await button('Save availability').click()
    await page.getByText('Resource availability saved.').waitFor()
    assert.deepEqual(writes.at(-1), { method: 'PUT', tail: 'resources/new/weekly-schedule', body: [{ day_of_week: 0, starts_at: '09:00', ends_at: '18:00' }] })
    await button('Edit', chair.locator('..')).click()
    await open('Edit Resource')
    for (const [name, value] of Object.entries({ Code: 'B2', Name: 'Chair B', Type: 'CHAIR', Status: 'ACTIVE', Description: 'Styling' })) {
      assert.equal(await field(name).inputValue(), value)
    }
    await mobile()
    await field('Name').fill('Salon chair')
    await field('Status').selectOption('INACTIVE')
    await save()
    await closed()
    await page.getByRole('button', { name: /^Salon chair/ }).waitFor()
    assert.equal(writes.at(-1).tail, 'resources/two')
    assert.equal(writes.at(-1).method, 'PATCH')
    assert.equal(resources.length, 3)
    await page.getByRole('button', { name: /^Spa room/, pressed: true }).waitFor()
    await at(opening, '09:00')
    await desktop()
    const selected = page.getByRole('button', { name: /^Spa room/, pressed: true })
    await button('Edit', selected.locator('..')).click()
    await field('Description').fill('Second floor')
    await save()
    await closed()
    await selected.waitFor()
    assert.equal(writes.at(-1).tail, 'resources/new')
    assert.equal(writes.at(-1).body.description, 'Second floor')
    await at(opening, '09:00')
    pass('Availability save, prefilled resource edit and preserved selection')

    await tab('Holidays & Closures')
    await page.getByText('New Year', { exact: true }).waitFor()
    assert.equal(await page.locator('form').count(), 0)
    const addHoliday = button('+ Add Holiday/Closure')
    count = writes.length
    await addHoliday.click()
    await open('Add Holiday/Closure')
    await save()
    assert(await field('Date').evaluate(el => el.validity.valueMissing))
    await field('Name').fill('Discard')
    await button('Cancel', dialog).click()
    await closed()
    assert.equal(writes.length, count)
    await addHoliday.click()
    assert.equal(await field('Name').inputValue(), '')
    await field('Date').fill('2027-02-01')
    await field('Name').fill('Duplicate')
    await field('Reason / notes').fill('Deep cleaning')
    await save()
    await dialog.getByText('Already exists').waitFor()
    assert.equal(await field('Reason / notes').inputValue(), 'Deep cleaning')
    await field('Name').fill('Maintenance')
    await save()
    await closed()
    await page.getByText('Maintenance', { exact: true }).waitFor()
    assert.equal(writes.at(-1).method, 'POST')
    assert.equal(holidays.length, 2)
    pass('Holiday list only, Add, Cancel, validation, preserved notes and immediate list update')

    await button('Edit').first().click()
    await open('Edit Holiday/Closure')
    assert.equal(await field('Date').inputValue(), '2027-01-01')
    assert.equal(await field('Name').inputValue(), 'New Year')
    assert.equal(await field('Reason / notes').inputValue(), 'Closed all day')
    await mobile()
    await page.keyboard.press('Escape')
    await closed()
    await button('Edit').first().click()
    await field('Name').fill('New Year closure')
    await save()
    await closed()
    await page.getByText('New Year closure', { exact: true }).waitFor()
    assert.equal(writes.at(-1).method, 'PUT')
    assert.equal(writes.at(-1).tail, 'holidays/one')
    assert.equal(holidays.length, 2)
    await button('Deactivate').first().click()
    await button('Activate').waitFor()
    assert.equal(writes.at(-1).method, 'PATCH')
    await desktop()
    pass('Holiday edit, Escape, status toggle and mobile layout')
    await login('viewer')
    await tab('Rooms & Resources')
    await at(opening, '08:00')
    assert.equal(await add.count(), 0)
    assert.equal(await button('Edit').count(), 0)
    assert(await page.getByLabel(opening).isDisabled())
    assert.deepEqual(failures, [])
    pass('Resource viewing without management access')
    console.log(checks.length + ' browser scenarios passed using synthetic data.')
  } catch (error) {
    console.error(failures)
    throw error
  } finally {
    await browser.close()
  }
}
run().catch(error => { console.error(error); process.exitCode = 1 })
