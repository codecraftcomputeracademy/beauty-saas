// Exercise the production frontend against intercepted API requests only.
const assert = require('node:assert/strict')
const path = require('node:path')
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || 'playwright-core')
const dist = path.resolve(__dirname, '../frontend/dist')
const origin = 'http://127.0.0.1:5173'

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
  page.setDefaultTimeout(7000)
  const failures = [], writes = []
  const records = {
    designations: [{ id: 'd', code: 'LEAD', name: 'Lead', description: null, status: 'ACTIVE' }],
    skills: [{ id: 's', code: 'HAIR', name: 'Hair', description: 'Styling', status: 'ACTIVE' }],
  }
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: true })
  const dialog = page.getByRole('dialog')
  const field = name => dialog.getByRole('textbox', { name, exact: true })
  const nav = page.getByRole('navigation', { name: 'Organization settings sections' })
  const table = name => page.getByRole('table', { name, exact: true })
  let manager = true
  page.on('pageerror', e => failures.push(e.message))
  try {
    await page.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname, method = req.method()
      if (url.origin === origin && (p === '/' || /^\/assets\/[\w.-]+$/.test(p))) {
        const file = path.join(dist, p === '/' ? 'index.html' : p)
        return route.fulfill({ path: file, contentType: { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' }[path.extname(file)] })
      }
      const headers = { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Headers': 'Content-Type, Authorization', 'Access-Control-Allow-Methods': 'GET,POST,PATCH,OPTIONS' }
      const send = (json, status = 200) => route.fulfill({ json, status, headers })
      if (method === 'OPTIONS' || p === '/favicon.svg') return route.fulfill({ status: 204, headers })
      if (p === '/health') return send({ status: 'ok' })
      if (p === '/auth/login') {
        manager = req.postDataJSON().username === 'manager'
        return send({ user_id: 'fixture', organization_id: 'org', access_token: 'fixture' })
      }
      if (p === '/users/me/access') {
        const codes = ['EMPLOYEE_VIEW', 'EMPLOYEE_UPDATE']
        return send({ permission_codes: codes, organization_grants: manager ? codes : ['EMPLOYEE_VIEW'],
          branch_grants: { A: codes }, shared_customer_permission_codes: [] })
      }
      if (p === '/dashboard/context') return send({ branches: [] })
      const match = p.match(/^\/configuration\/(designations|skills)(?:\/([\w-]+)\/status)?$/)
      if (match) {
        const [, kind, id] = match
        const rows = records[kind]
        if (method === 'GET' && !id) return send(rows)
        const body = req.postDataJSON()
        writes.push({ method, p, body })
        if (method === 'POST' && !id) {
          if (rows.some(item => item.code === body.code)) return send({ detail: 'Duplicate code' }, 409)
          const row = { ...body, id: 'added', status: 'ACTIVE' }
          rows.push(row)
          return send(row, 201)
        }
        if (method === 'PATCH' && id) return send(Object.assign(rows.find(r => r.id === id), body))
      }
      failures.push(method + ' ' + p)
      return send({ detail: 'Unexpected fixture request' }, 404)
    })

    async function login(actor, section) {
      await page.goto(origin)
      await page.evaluate(() => { localStorage.clear(); sessionStorage.clear() })
      await page.reload()
      await page.getByLabel('Username', { exact: true }).fill(actor)
      await page.getByLabel('Password', { exact: true }).fill('fixture')
      await page.getByLabel('Password', { exact: true }).press('Enter')
      await button('Organization Settings').click()
      await button(section).click()
      await table(section).waitFor()
    }

    await login('manager', 'Designations')
    for (const [title, label, kind, name] of [
      ['Designations', 'Designation', 'designations', 'Assistant Stylist'],
      ['Skills & Qualifications', 'Skill', 'skills', 'Color Theory'],
    ]) {
      if (kind === 'skills') {
        await page.setViewportSize({ width: 375, height: 740 })
        await button(title, nav).click()
      }
      const list = table(title)
      await list.waitFor()
      assert.equal(await page.locator('form').count(), 0)
      assert.equal(await list.getByRole('columnheader').count(), 4)
      assert.equal(await button('Edit').count(), 0)
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      const count = writes.length
      const add = button('+ Add ' + label)
      await add.click()
      await page.getByRole('dialog', { name: 'Add ' + label }).waitFor()
      assert(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth))
      await button('Save', dialog).click()
      assert(await field('Code').evaluate(el => el.validity.valueMissing))
      await field('Name').fill('Discard')
      await button('Cancel', dialog).click()
      await dialog.waitFor({ state: 'detached' })
      assert.equal(writes.length, count)
      await add.click()
      for (const key of ['Code', 'Name', 'Description']) assert.equal(await field(key).inputValue(), '')
      await field('Code').fill(records[kind][0].code)
      await field('Name').fill(name)
      await field('Description').fill('Front desk')
      await button('Save', dialog).click()
      await dialog.getByText('Duplicate code').waitFor()
      assert.equal(await field('Name').inputValue(), name)
      assert.equal(await field('Description').inputValue(), 'Front desk')
      await field('Code').fill('new code')
      await button('Save', dialog).click()
      await dialog.waitFor({ state: 'detached' })
      assert.deepEqual(writes.at(-1), { method: 'POST', p: '/configuration/' + kind, body: { code: 'NEW_CODE', name, description: 'Front desk' } })
      const row = list.getByRole('row').filter({ hasText: name })
      await row.getByText('Front desk').waitFor()
      assert.equal(await list.locator('tbody tr').count(), 2)
      await button('Deactivate', row).click()
      await button('Activate', row).waitFor()
      assert.deepEqual(writes.at(-1), { method: 'PATCH', p: '/configuration/' + kind + '/added/status', body: { status: 'INACTIVE' } })
      await button('Activate', row).click()
      await button('Deactivate', row).waitFor()
      assert.equal(writes.at(-1).body.status, 'ACTIVE')
      assert.equal(writes.length, count + 4)
      await add.click()
      await page.keyboard.press('Escape')
      await dialog.waitFor({ state: 'detached' })
      console.log('PASS', title, 'list, validation, Cancel, duplicate, Save, status changes, Escape')
    }
    await page.setViewportSize({ width: 1366, height: 900 })
    await login('branch-manager', 'Skills & Qualifications')
    for (const title of ['Skills & Qualifications', 'Designations']) {
      await button(title, nav).click()
      await table(title).waitFor()
      assert.equal(await table(title).getByRole('columnheader').count(), 3)
      assert.equal(await page.getByRole('button', { name: /^\+ Add |^(Dea|A)ctivate$/ }).count(), 0)
    }
    assert.deepEqual(failures, [])
    console.log('PASS Branch-only updates leave organization catalogs read-only')
  } finally {
    await browser.close()
  }
}
run().catch(error => { console.error(error); process.exitCode = 1 })
