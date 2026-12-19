import { useEffect, useState, type ReactNode } from 'react'
import { ApiRequestError } from '../../lib/api'
import { Feedback, input, primary, secondary, messageOf } from '../clients/customerUi'
import { portalRequest } from './api'

type Branch = { id: string; name: string; timezone: string; currency_code: string; booking_enabled: boolean }
type Service = { id: string; name: string; price: string; duration_minutes: number }
type Visit = { id: string; appointment_number: string; branch_id: string; branch_name: string; timezone: string; currency_code: string; status: string; scheduled_start: string; scheduled_end: string; revision: string; can_cancel: boolean; can_reschedule: boolean; estimated_total: string; cancellation_cutoff_minutes: number; reschedule_cutoff_minutes: number; services: { name: string; branch_service_id: string; quantity: number; unit_price: string; status: string }[] }
type Quote = { branch_id: string; currency_code: string; timezone: string; scheduled_start: string; scheduled_end: string; review: string; confirmation_mode: string; cancellation_cutoff_minutes: number; reschedule_cutoff_minutes: number; services: { name: string; quantity: number; unit_price: string }[] }
type Page<T> = { total: number; items: T[] }
type Balance = { branch_id: string; branch_name: string; currency_code: string; outstanding: string; deposit: string }
type Bill = { id: string; invoice_number: string; branch_name: string; timezone: string; currency_code: string; customer_name: string | null; created_at: string; status: string; subtotal: string; prepaid_amount: string; discount_amount: string; tax_amount: string; balance_carried_amount: string; total_amount: string; credited_amount: string; paid_amount: string; transferred_amount: string; balance_due: string }
type Receipt = Bill & { lines: { description: string; quantity: number; unit_price: string; discount_amount: string; prepaid_amount: string; line_total: string }[]; payments: { amount: string; method: string; received_at: string }[]; credits: { kind: string; amount: string; tax_amount: string; created_at: string }[]; payment_returns: { amount: string; method: string; created_at: string }[]; transfers: { amount: string; invoice_id: string; invoice_number: string }[] }
type Deposit = { id: string; branch_name: string; currency_code: string; amount: string; transaction_type: string; method: string | null; created_at: string }
type Benefit = { id: string; plan_name: string; kind: string; status: string; currency_code: string; expires_on: string | null; paused_until: string | null; discount_percent: string; eligible_branches: string[]; components: { service_name: string; remaining_quantity: number }[] }
type Pending = { key: string; path: string; body: Record<string, unknown> }
type Tab = 'appointments' | 'booking' | 'finances' | 'benefits' | 'security'
const panel = 'rounded-2xl border border-slate-200 bg-white p-4 sm:p-6'
const empty = <p className="py-6 text-sm text-slate-500">No records to display.</p>
const money = (value: string | number, currency: string) => new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(value))
const dateTime = (value: string, zone?: string) => new Date(value).toLocaleString(undefined, { timeZone: zone, dateStyle: 'medium', timeStyle: 'short' })

function Pager({ offset, total, change }: { offset: number; total: number; change: (n: number) => void }) {
  return total > 20 ? <div className="mt-4 flex items-center justify-between gap-3 text-sm"><button className={secondary} disabled={!offset} onClick={() => change(Math.max(0, offset - 20))}>Previous</button><span>{offset + 1}–{Math.min(offset + 20, total)} of {total}</span><button className={secondary} disabled={offset + 20 >= total} onClick={() => change(offset + 20)}>Next</button></div> : null
}

export default function CustomerWorkspace({ token, accountId, onSessionExpired, children }: { token: string; accountId: string; onSessionExpired: () => void; children: ReactNode }) {
  const [tab, setTab] = useState<Tab>('appointments'), [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false), [loading, setLoading] = useState(false), [refresh, setRefresh] = useState(0), [offset, setOffset] = useState(0)
  const [branches, setBranches] = useState<Branch[]>([]), [branchId, setBranchId] = useState(''), [search, setSearch] = useState('')
  const [services, setServices] = useState<Page<Service>>({ total: 0, items: [] }), [selection, setSelection] = useState<Service[]>([])
  const [localStart, setLocalStart] = useState(''), [quotes, setQuotes] = useState<Quote[]>([]), [editing, setEditing] = useState<Visit | null>(null)
  const [visits, setVisits] = useState<Page<Visit>>({ total: 0, items: [] }), [cancelling, setCancelling] = useState<Visit | null>(null)
  const [bills, setBills] = useState<Page<Bill>>({ total: 0, items: [] }), [balances, setBalances] = useState<Balance[]>([])
  const [deposits, setDeposits] = useState<Page<Deposit>>({ total: 0, items: [] }), [depositOffset, setDepositOffset] = useState(0)
  const [benefits, setBenefits] = useState<Page<Benefit>>({ total: 0, items: [] }), [receipt, setReceipt] = useState<Receipt | null>(null)
  const storageKey = 'customer-booking-command:' + accountId
  const [pending, setPending] = useState<Pending | null>(() => {
    try { const item = JSON.parse(sessionStorage.getItem(storageKey) || 'null') as Pending | null; return item?.key && item.path.startsWith('/appointments') ? item : null } catch { return null }
  })
  const branch = branches.find(item => item.id === branchId)
  function failure(e: unknown) {
    if (e instanceof ApiRequestError && e.status === 401) onSessionExpired()
    else setError(messageOf(e))
  }

  useEffect(() => { let active = true; portalRequest<Branch[]>('/branches', token).then(rows => { if (active) { setBranches(rows); setBranchId(rows.find(row => row.booking_enabled)?.id || rows[0]?.id || '') } }).catch(e => { if (active) failure(e) }); return () => { active = false } }, [token])
  useEffect(() => {
    if (tab !== 'booking' || !branchId || editing) return
    let active = true
    const timer = window.setTimeout(() => { portalRequest<Page<Service>>('/services?' + new URLSearchParams({ branch_id: branchId, q: search }), token).then(rows => { if (active) setServices(rows) }).catch(e => { if (active) failure(e) }) }, 180)
    return () => { active = false; window.clearTimeout(timer) }
  }, [tab, branchId, search, token, editing])
  useEffect(() => {
    let active = true
    setLoading(true)
    const work = tab === 'appointments' ? portalRequest<Page<Visit>>('/appointments?offset=' + offset, token).then(x => { if (active) setVisits(x) })
      : tab === 'benefits' ? portalRequest<Page<Benefit>>('/benefits?offset=' + offset, token).then(x => { if (active) setBenefits(x) })
      : tab === 'finances' ? Promise.all([portalRequest<Page<Bill>>('/invoices?offset=' + offset, token), portalRequest<{ items: Balance[] }>('/balances', token), portalRequest<Page<Deposit>>('/deposits?offset=' + depositOffset, token)]).then(([a, b, c]) => { if (active) { setBills(a); setBalances(b.items); setDeposits(c) } }) : Promise.resolve()
    work.catch(e => { if (active) failure(e) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [tab, token, offset, depositOffset, refresh])

  function navigate(next: Tab) { setTab(next); setOffset(0); setError(''); setReceipt(null); setCancelling(null) }
  function remember(value: Pending | null) {
    // Only scheduling intent is retained for safe retries in this tab. No token, password or recovery proof.
    if (value) sessionStorage.setItem(storageKey, JSON.stringify(value)); else sessionStorage.removeItem(storageKey)
    setPending(value)
  }
  async function run(action: () => Promise<void>) { if (busy) return; setBusy(true); setError(''); setNotice(''); try { await action() } catch (e) { failure(e) } finally { setBusy(false) } }
  function completed(result: Visit) { remember(null); setNotice(result.appointment_number + ' — ' + result.status.replaceAll('_', ' ')); setQuotes([]); setSelection([]); setEditing(null); navigate('appointments'); setRefresh(x => x + 1) }
  async function submitCommand(command: Pending) {
    remember(command)
    try { completed(await portalRequest<Visit>(command.path, token, command.body)) }
    catch (e) {
      if (e instanceof ApiRequestError && e.status >= 400 && e.status < 500 && ![401, 408, 429].includes(e.status)) { remember(null); setQuotes([]); setRefresh(x => x + 1) }
      throw e
    }
  }
  async function confirm(quote: Quote) {
    const key = crypto.randomUUID()
    await submitCommand({ key, path: editing ? '/appointments/' + editing.id + '/reschedule' : '/appointments', body: {
      operation_key: key, branch_id: quote.branch_id, service_ids: editing ? editing.services.map(row => row.branch_service_id) : selection.map(row => row.id),
      scheduled_start: quote.scheduled_start, quote_review: quote.review, ...(editing ? { expected_revision: editing.revision } : {}),
    } })
  }
  function newBooking() { setEditing(null); setSelection([]); setQuotes([]); setSearch(''); setLocalStart(''); navigate('booking') }
  function edit(visit: Visit) { setEditing(visit); setBranchId(visit.branch_id); setSelection([]); setQuotes([]); setLocalStart(''); navigate('booking') }

  return <div className="space-y-5">
    <nav aria-label="Customer sections" className="flex flex-wrap gap-2 print:hidden">{(['appointments', 'booking', 'finances', 'benefits', 'security'] as Tab[]).map(value => <button key={value} className={tab === value ? primary : secondary} onClick={() => value === 'booking' ? newBooking() : navigate(value)}>{({ appointments: 'My appointments', booking: 'Book a visit', finances: 'Bills & balances', benefits: 'Memberships & packages', security: 'Account security' })[value]}</button>)}</nav>
    <Feedback error={error} notice={notice} />
    {pending && <section className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 print:hidden" role="status"><h2 className="font-bold">Check your last request before booking again</h2><p className="text-sm">The response was interrupted. Recover its result or retry the same request safely.</p><div className="flex flex-wrap gap-2"><button className={primary} disabled={busy} onClick={() => void run(async () => completed(await portalRequest('/commands/' + pending.key, token)))}>Check saved result</button><button className={secondary} disabled={busy} onClick={() => void run(() => submitCommand(pending))}>Retry same request</button></div><p className="break-all text-xs">Reference: {pending.key}</p></section>}
    {loading ? <p role="status">Loading your records…</p> : tab === 'appointments' ? <section className={panel}>
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-bold">My appointments</h2><button className={primary} disabled={!!pending} onClick={newBooking}>Book a visit</button></div>
      {!visits.items.length ? empty : <ul className="mt-4 space-y-3">{visits.items.map(visit => <li className="rounded-xl border p-4" key={visit.id}><div className="flex flex-wrap justify-between gap-2"><h3 className="font-bold">{visit.services.map(x => x.name).join(', ')}</h3><span className="rounded-lg bg-indigo-50 px-2 py-1 text-xs font-semibold">{visit.status.replaceAll('_', ' ')}</span></div><p className="mt-2 text-sm">{dateTime(visit.scheduled_start, visit.timezone)} · {visit.branch_name}</p><p className="mt-1 text-xs text-slate-500">{visit.appointment_number} · {visit.timezone} · Service estimate {money(visit.estimated_total, visit.currency_code)}</p>{visit.status === 'BOOKED' && <p className="mt-2 text-sm text-amber-800">Awaiting salon confirmation.</p>}<div className="mt-3 flex flex-wrap gap-2">{visit.can_reschedule && <button className={secondary} disabled={busy || !!pending} onClick={() => edit(visit)}>Reschedule</button>}{visit.can_cancel && <button className={secondary} disabled={busy || !!pending} onClick={() => setCancelling(visit)}>Cancel appointment</button>}</div>{!visit.can_cancel && !visit.can_reschedule && <p className="mt-2 text-xs text-slate-500">Contact reception if you need assistance with this visit.</p>}{cancelling?.id === visit.id && <div className="mt-3 rounded-xl bg-amber-50 p-3"><p className="text-sm">Cancel this appointment? Your reserved time will be released.</p><div className="mt-2 flex gap-2"><button className={primary} disabled={busy} onClick={() => void run(async () => { const key = crypto.randomUUID(); await submitCommand({ key, path: '/appointments/' + visit.id + '/cancel', body: { operation_key: key, expected_revision: visit.revision, reason: 'Cancelled by customer through self service' } }) })}>Confirm cancellation</button><button className={secondary} onClick={() => setCancelling(null)}>Keep appointment</button></div></div>}</li>)}</ul>}
      <Pager offset={offset} total={visits.total} change={setOffset} />
    </section> : tab === 'booking' ? <section className={panel + ' space-y-4'}>
      <h2 className="text-lg font-bold">{editing ? 'Reschedule your visit' : 'Book a visit'}</h2>
      <p className="text-sm text-slate-600">Choose a branch and time. Staff and any required room are reserved when you confirm. Final discounts and taxes are calculated at the salon.</p>
      <fieldset disabled={busy || !!pending} className="space-y-4">
        <label className="block text-sm font-semibold">Branch<select className={input} value={branchId} disabled={!!editing} onChange={e => { setBranchId(e.target.value); setSelection([]); setServices({ total: 0, items: [] }); setQuotes([]) }}><option value="">Select branch</option>{branches.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        {branch && !branch.booking_enabled && !editing ? <p className="rounded-xl bg-amber-50 p-3 text-sm">This branch is not taking new online bookings. Contact reception.</p> : <>
          {editing ? <p className="rounded-xl bg-indigo-50 p-3 text-sm">{editing.services.map(row => row.name).join(', ')}. Your original service prices are retained. Contact reception to change services.</p> : <>
            <label className="block text-sm font-semibold">Find a service<input type="search" className={input} value={search} onChange={e => setSearch(e.target.value)} placeholder="Search service names" /></label>
            <div className="grid max-h-64 gap-2 overflow-auto sm:grid-cols-2">{services.items.map(row => <button key={row.id} className={secondary + ' text-left'} disabled={selection.length >= 10} onClick={() => { setSelection(old => [...old, row]); setQuotes([]) }}><span className="block font-semibold">{row.name}</span><span className="text-xs">{row.duration_minutes} min · {money(row.price, branch?.currency_code || 'INR')} · Add</span></button>)}</div>
            {services.total > services.items.length && <p className="text-xs text-slate-500">Showing {services.items.length} of {services.total} services. Refine your search.</p>}
            <ul className="space-y-2">{selection.map((row, index) => <li key={index} className="flex items-center justify-between gap-2 rounded-xl bg-indigo-50 p-3 text-sm"><span>{index + 1}. {row.name}</span><button className={secondary} aria-label={'Remove ' + row.name} onClick={() => { setSelection(old => old.filter((_, i) => i !== index)); setQuotes([]) }}>Remove</button></li>)}</ul>
          </>}
          <label className="block text-sm font-semibold">Date and time at the branch{branch && <span className="ml-2 text-xs font-normal">({branch.timezone})</span>}<input type="datetime-local" className={input} value={localStart} onChange={e => { setLocalStart(e.target.value); setQuotes([]) }} /></label>
          <button className={primary} disabled={!branchId || !localStart || (!editing && !selection.length)} onClick={() => void run(async () => {
            setQuotes([]); const result = await portalRequest<{ options: Quote[] }>('/availability', token, { branch_id: branchId, service_ids: selection.map(row => row.id), local_start: localStart,
              ...(editing ? { appointment_id: editing.id, expected_revision: editing.revision } : {}) }); setQuotes(result.options)
          })}>Check this time</button>
          {quotes.map(quote => <div key={quote.scheduled_start} className="space-y-3 rounded-xl border border-indigo-200 bg-indigo-50 p-4"><h3 className="font-bold">Review your {editing ? 'new time' : 'visit'}</h3><p>{dateTime(quote.scheduled_start, quote.timezone)} · {quote.timezone} <span className="text-xs">({new Date(quote.scheduled_start).toLocaleTimeString(undefined, { timeZone: quote.timezone, timeZoneName: 'shortOffset' })})</span></p><p className="text-sm">{quote.services.map(row => row.name).join(', ')} · {money(quote.services.reduce((sum, row) => sum + Number(row.unit_price) * row.quantity, 0), quote.currency_code)} before any final discounts/taxes</p><p className="text-xs">Cancel at least {quote.cancellation_cutoff_minutes} minutes before your visit; reschedule at least {quote.reschedule_cutoff_minutes} minutes before. {quote.confirmation_mode === 'AUTO_CONFIRM' ? 'Confirmed after availability validation.' : 'Salon confirmation is required.'}</p><button className={primary} onClick={() => void run(() => confirm(quote))}>{editing ? 'Confirm reschedule' : 'Confirm booking'}</button></div>)}
        </>}
      </fieldset>
    </section> : tab === 'finances' ? <div className="space-y-5">
      <section className={panel + ' print:hidden'}><h2 className="text-lg font-bold">Balances by branch</h2><p className="mt-1 text-sm text-slate-600">Pay at the salon. Deposits stay with their receiving branch and currency.</p><div className="mt-4 grid gap-3 sm:grid-cols-2">{balances.map(row => <div key={row.branch_id + row.currency_code} className="rounded-xl border p-4"><h3 className="font-semibold">{row.branch_name} · {row.currency_code}</h3><p className="mt-2 text-sm">Outstanding <strong>{money(row.outstanding, row.currency_code)}</strong></p><p className="text-sm">Available deposit <strong>{money(row.deposit, row.currency_code)}</strong></p></div>)}</div>{!balances.length && empty}</section>
      {receipt ? <ReceiptView receipt={receipt} close={() => setReceipt(null)} /> : <section className={panel}><h2 className="text-lg font-bold">Bills & receipts</h2>{!bills.items.length ? empty : <ul className="mt-4 divide-y">{bills.items.map(row => <li key={row.id} className="flex flex-wrap items-center justify-between gap-3 py-4"><div><h3 className="font-semibold">{row.invoice_number}</h3><p className="text-xs text-slate-500">{row.branch_name} · {dateTime(row.created_at, row.timezone)}</p><p className="mt-1 text-sm">Original total {money(row.total_amount, row.currency_code)} · Due {money(row.balance_due, row.currency_code)} · {row.status}</p></div><button className={secondary} disabled={busy} onClick={() => void run(async () => setReceipt(await portalRequest('/invoices/' + row.id, token)))}>View receipt</button></li>)}</ul>}<Pager offset={offset} total={bills.total} change={setOffset} /></section>}
      <section className={panel + ' print:hidden'}><h2 className="text-lg font-bold">Deposit activity</h2>{!deposits.items.length ? empty : <ul className="mt-3 divide-y">{deposits.items.map(row => <li key={row.id} className="flex flex-wrap justify-between gap-2 py-3 text-sm"><span>{row.branch_name} · {row.transaction_type} · {new Date(row.created_at).toLocaleDateString()}</span><strong>{money(row.amount, row.currency_code)}</strong></li>)}</ul>}<Pager offset={depositOffset} total={deposits.total} change={setDepositOffset} /></section>
    </div> : tab === 'benefits' ? <section className={panel}><h2 className="text-lg font-bold">My memberships & packages</h2><p className="mt-1 text-sm text-slate-600">Present your membership at reception. Benefits are applied according to your purchased terms.</p>{!benefits.items.length ? empty : <ul className="mt-4 grid gap-4 sm:grid-cols-2">{benefits.items.map(row => <li key={row.id} className="space-y-2 rounded-xl border p-4"><h3 className="font-bold">{row.plan_name}</h3><p className="text-sm">{row.kind} · {row.status.replaceAll('_', ' ')}</p>{row.expires_on && <p className="text-sm">Expires {row.expires_on}</p>}{row.paused_until && <p className="text-sm">Paused until {row.paused_until}</p>}{row.kind === 'MEMBERSHIP' && <p className="text-sm">Discount: {row.discount_percent}% on eligible services</p>}<p className="text-xs">Eligible branches: {row.eligible_branches.join(', ')}</p><ul>{row.components.map(item => <li key={item.service_name} className="text-sm">{item.service_name}: <strong>{item.remaining_quantity} remaining</strong></li>)}</ul></li>)}</ul>}<Pager offset={offset} total={benefits.total} change={setOffset} /></section> : children}
  </div>
}

function ReceiptView({ receipt: r, close }: { receipt: Receipt; close: () => void }) {
  return <section className={panel + ' space-y-4'} aria-label="Customer receipt"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold">{r.invoice_number}</h2><p className="text-sm">{r.branch_name} · {dateTime(r.created_at, r.timezone)}</p>{r.customer_name && <p className="text-sm">{r.customer_name}</p>}</div><div className="flex gap-2 print:hidden"><button className={secondary} onClick={() => window.print()}>Print receipt</button><button className={secondary} onClick={close}>Back to bills</button></div></div>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b"><th className="p-2">Item</th><th className="p-2">Qty</th><th className="p-2">Price</th><th className="p-2">Discount</th><th className="p-2">Prepaid</th><th className="p-2">Total</th></tr></thead><tbody>{r.lines.map((line, i) => <tr key={i} className="border-b"><td className="p-2">{line.description}</td><td className="p-2">{line.quantity}</td>{[line.unit_price, line.discount_amount, line.prepaid_amount, line.line_total].map((n, j) => <td key={j} className="whitespace-nowrap p-2">{money(n, r.currency_code)}</td>)}</tr>)}</tbody></table></div>
    <dl className="ml-auto grid max-w-lg grid-cols-2 gap-2 text-sm">{([
      ['Subtotal', r.subtotal], ['Package value applied', r.prepaid_amount], ['Discount', r.discount_amount], ['Tax', r.tax_amount], ['Prior balance included', r.balance_carried_amount], ['Original bill total', r.total_amount], ['Credits / voids', r.credited_amount], ['Net paid after returns', r.paid_amount], ['Balance moved to another bill', r.transferred_amount], ['Current amount due', r.balance_due],
    ] as [string, string][]).map(([label, value]) => <div key={label} className="contents"><dt>{label}</dt><dd className="text-right font-semibold">{money(value, r.currency_code)}</dd></div>)}</dl>
    <h3 className="font-bold">Payment history</h3><ul className="space-y-1 text-sm">{r.payments.map((p, i) => <li key={i}>{p.method} · {money(p.amount, r.currency_code)} · {dateTime(p.received_at, r.timezone)}</li>)}{r.payment_returns.map((p, i) => <li key={'return' + i}>Returned / reversed: {p.method} · {money(p.amount, r.currency_code)} · {dateTime(p.created_at, r.timezone)}</li>)}</ul>
    {r.credits.map((c, i) => <p key={i} className="text-sm">{c.kind}: {money(c.amount, r.currency_code)} including {money(c.tax_amount, r.currency_code)} tax · {dateTime(c.created_at, r.timezone)}</p>)}
    {r.transfers.map(t => <p key={t.invoice_id} className="text-sm">{money(t.amount, r.currency_code)} moved to {t.invoice_number}.</p>)}
    <p className="text-sm text-slate-600">Payments and any corrections are handled at the salon. Original charges and subsequent changes are shown separately.</p>
  </section>
}
