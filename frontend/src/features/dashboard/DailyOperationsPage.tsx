import { useState } from 'react'
import { apiRequest } from '../../lib/api'
import { useDashboardSnapshot } from './useDashboardSnapshot'

export type DashboardHandoff = {
  branchId?: string; date?: string; appointmentId?: string; invoiceId?: string; customerId?: string; rebookAppointmentId?: string
  action?: 'APPOINTMENT' | 'WALK_IN'
}
type Props = {
  token: string; organizationPermissions: string[]; customerPermissions: string[]
  branchGrants: Record<string, string[]>; onNavigate: (page: string, context?: DashboardHandoff) => void
}
type Branch = { id: string; name: string; timezone: string; currency_code: string; today: string | null }
type Work = { id: string; appointment_number: string; customer_name: string; status: string; scheduled_start: string; checkout_ready: boolean }
type Operations = {
  generated_at: string; metrics: Record<string, number>; work: Work[]; work_total: number; list_limit: number
  current_queue: { waiting: number; average_wait_minutes: number | null; oldest_arrival: string | null }
}
type Finance = {
  generated_at: string; summary: Record<string, string>; day_closed: boolean; outstanding_count: number; list_limit: number
  outstanding: { id: string; invoice_number: string; customer_name_snapshot: string | null; balance_due: string; currency_code: string; created_at: string }[]
}
const button = 'rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:opacity-50'
const primary = 'rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:opacity-50'
const card = 'rounded-2xl border border-slate-200 bg-white p-4 sm:p-5'
const money = (value: string | undefined, currency: string) => value === undefined ? '—' : new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(value))
const title = (value: string) => value.toLowerCase().replaceAll('_', ' ')
function Freshness({ state }: { state: { data?: unknown; error: string; loading: boolean; updatedAt?: string; refresh: () => void } }) {
  return <div className="mt-2 text-xs text-slate-500" aria-live="polite">
    {state.error ? <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-amber-50 p-3 text-amber-900">
      <span>{state.data ? 'Stale data. ' : 'Data unavailable. '}{state.error}</span>
      <button type="button" className={button} onClick={state.refresh} disabled={state.loading}>Retry</button>
    </div> : state.loading ? <span>{state.data ? 'Refreshing…' : 'Loading…'}</span> : null}
    {state.updatedAt && <p className="mt-1">Last successful refresh: {new Date(state.updatedAt).toLocaleTimeString()}. Refreshes every minute while visible.</p>}
  </div>
}
function Metric({ label, value, hint }: { label: string; value: string | number | undefined; hint: string }) {
  return <div className="min-w-0 rounded-xl bg-slate-50 p-3"><dt className="text-xs font-semibold text-slate-600">{label}</dt><dd className="mt-1 break-words text-xl font-bold text-slate-900">{value ?? '—'}</dd><p className="mt-1 text-xs text-slate-500">{hint}</p></div>
}

export default function DailyOperationsPage({ token, organizationPermissions, customerPermissions, branchGrants, onNavigate }: Props) {
  const accessKey = JSON.stringify([organizationPermissions, branchGrants])
  const context = useDashboardSnapshot<{ branches: Branch[] }>('/dashboard/context', token, accessKey)
  const [chosenBranch, setChosenBranch] = useState('')
  const [chosenDay, setChosenDay] = useState('')
  const branches = context.data?.branches ?? []
  const branch = branches.find(item => item.id === chosenBranch) ?? branches[0]
  const branchId = branch?.id ?? ''
  const day = chosenDay || branch?.today || ''
  const allows = (code: string) => Boolean(branchId && (organizationPermissions.includes(code) || branchGrants[branchId]?.includes(code)))
  const canView = allows('APPOINTMENT_VIEW')
  const canFinance = allows('BILLING_VIEW')
  const query = branchId && day ? new URLSearchParams({ branch_id: branchId, business_date: day }).toString() : ''
  const ops = useDashboardSnapshot<Operations>(canView && query ? '/dashboard/operations?' + query : null, token, accessKey)
  const finance = useDashboardSnapshot<Finance>(canFinance && query ? '/dashboard/finance?' + query : null, token, accessKey)
  const [action, setAction] = useState<{ scope: string; id?: string; error?: string }>({ scope: '' })
  const scope = branchId + ':' + day
  const busy = action.scope === scope ? action.id : undefined
  const navigate = (page: string, details: DashboardHandoff = {}) => onNavigate(page, { branchId, date: day, ...details })
  async function checkIn(item: Work) {
    if (busy || !allows('APPOINTMENT_UPDATE')) return
    setAction({ scope, id: item.id })
    try {
      await apiRequest('/appointments/' + item.id + '/status', { token, method: 'PATCH', body: { status: 'CHECKED_IN' } })
      setAction({ scope })
      ops.refresh()
    } catch (error) { setAction({ scope, error: error instanceof Error ? error.message : 'Check-in failed. Refresh the visit and try again.' }) }
  }
  return <div className="space-y-4">
    <section className={card}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div><h2 className="text-xl font-bold text-slate-900">Daily operations</h2><p className="mt-1 text-sm text-slate-500">Manage visits and collections for one branch at a time.</p></div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs font-semibold text-slate-600">Branch<select aria-label="Dashboard branch" className="mt-1 block max-w-full rounded-xl border border-slate-200 bg-white p-2 text-sm" value={branchId} onChange={e => { setChosenBranch(e.target.value); setChosenDay('') }} disabled={!branches.length}>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label className="text-xs font-semibold text-slate-600">Business date<input aria-label="Dashboard date" type="date" className="mt-1 block rounded-xl border border-slate-200 p-2 text-sm" value={day} onChange={e => setChosenDay(e.target.value)} disabled={!branch}/></label>
          <button className={button} onClick={() => setChosenDay('')} disabled={!branch}>Today</button>
          <button className={button} onClick={() => { context.refresh(); ops.refresh(); finance.refresh() }} disabled={ops.loading || finance.loading || context.loading}>Refresh</button>
        </div>
      </div>
      {context.error || !context.data ? <Freshness state={context}/> : null}
      {branch && <p className="mt-2 text-xs text-slate-500">{branch.timezone} · {branch.currency_code} · Actions follow your permissions at this branch.</p>}
      {branch && !branch.today && <p role="alert" className="mt-2 text-sm text-amber-800">The branch time zone needs correction in Branch Settings.</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        {canView && allows('APPOINTMENT_CREATE') && <><button className={primary} onClick={() => navigate('Appointment List', { action: 'APPOINTMENT' })}>New appointment</button><button className={button} onClick={() => navigate('Walk-ins & Waiting List', { action: 'WALK_IN' })}>New walk-in</button></>}
        {allows('BILLING_CREATE') && <button className={primary} onClick={() => navigate('New Bill / POS')}>New bill</button>}
        {customerPermissions.includes('CUSTOMER_VIEW') && <button className={button} onClick={() => onNavigate('Customers')}>Find customer</button>}
        {canFinance && <button className={button} onClick={() => navigate('Payments & Balances')}>Deposits & daily close</button>}
      </div>
      {!context.loading && context.data && !branches.length && <p className="mt-4 text-sm text-slate-600">No operational branch is available for your current permissions. Use your authorized menu sections.</p>}
    </section>
    {canView && <section className={card} aria-label="Visit operations" aria-busy={ops.loading}>
      <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-bold text-slate-900">Visits · {day}</h3><p className="text-xs text-slate-500">Current status of visits scheduled on this branch-local date. Walk-ins are included once.</p></div><button className={button} onClick={() => navigate('Appointment List')}>Open appointments</button></div>
      <Freshness state={ops}/>
      <dl className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        {[['visits', 'Visits', 'Excludes drafts, cancellations and no-shows'], ['expected', 'Expected', 'Booked or confirmed'], ['checked_in', 'Checked in', 'Arrived, not started'], ['in_progress', 'In progress', 'Visits, not individual services'], ['completed', 'Completed', 'Resolved visits'], ['walk_ins', 'Walk-in visits', 'Included in visits']].map(([key, label, hint]) => <Metric key={key} label={label} value={ops.data?.metrics[key]} hint={hint}/>)}
      </dl>
      {ops.data && <>
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-indigo-50 p-3 text-sm text-indigo-950">
          <span><strong>{ops.data.current_queue.waiting}</strong> waiting now, including earlier arrivals</span>
          <span>Average walk-in wait: <strong>{ops.data.current_queue.average_wait_minutes === null ? '—' : ops.data.current_queue.average_wait_minutes + ' min'}</strong></span>
          <button className={button} onClick={() => navigate('Walk-ins & Waiting List')}>Open queue</button>
        </div>
        <p className="mt-3 text-sm text-slate-600">Past scheduled start: {ops.data.metrics.past_due} · Awaiting checkout: {ops.data.metrics.awaiting_checkout} · Cancelled: {ops.data.metrics.cancelled} · No-show: {ops.data.metrics.no_show}</p>
        {action.scope === scope && action.error && <p role="alert" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{action.error}</p>}
        <div className="mt-4 max-h-[28rem] overflow-auto rounded-xl border border-slate-200">
          <table className="w-full min-w-[620px] text-left text-sm"><caption className="p-3 text-left text-xs text-slate-500">Current work first · Showing {ops.data.work.length} of {ops.data.work_total} actionable visits. Open appointments for more visit details and actions.</caption>
            <thead className="sticky top-0 bg-slate-50 text-xs text-slate-600"><tr>{['Time', 'Customer / visit', 'Status', 'Actions'].map(label => <th key={label} className="p-3">{label}</th>)}</tr></thead>
            <tbody>{ops.data.work.map(item => <tr key={item.id} className="border-t border-slate-100"><td className="whitespace-nowrap p-3">{new Date(item.scheduled_start).toLocaleTimeString(undefined, { timeZone: branch?.timezone, hour: '2-digit', minute: '2-digit' })}</td><td className="p-3"><strong>{item.customer_name}</strong><span className="block text-xs text-slate-500">{item.appointment_number}</span></td><td className="p-3 capitalize">{title(item.status)}</td><td className="p-3"><div className="flex gap-2">
              <button className={button} onClick={() => navigate('Appointment List', { appointmentId: item.id })} aria-label={'Open ' + item.appointment_number}>Open</button>
              {allows('APPOINTMENT_UPDATE') && ['BOOKED', 'CONFIRMED'].includes(item.status) && <button className={primary} onClick={() => void checkIn(item)} disabled={Boolean(busy) || Boolean(ops.error)}>Check in</button>}
              {allows('BILLING_CREATE') && item.checkout_ready && <button className={primary} onClick={() => navigate('New Bill / POS', { appointmentId: item.id })}>Checkout</button>}
            </div></td></tr>)}</tbody></table>
          {!ops.data.work.length && <p className="p-6 text-center text-sm text-slate-500">No actionable visits on this date.</p>}
        </div>
      </>}
    </section>}
    {canFinance && <section className={card} aria-label="Billing overview" aria-busy={finance.loading}>
      <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-bold text-slate-900">Billing · {day}</h3><p className="text-xs text-slate-500">{branch?.currency_code} only. Manual receipts are recorded collections, not provider settlement.</p></div>{finance.data && <span className="rounded-lg bg-slate-100 px-3 py-2 text-sm">Day {finance.data.day_closed ? 'closed' : 'open'}</span>}</div>
      <Freshness state={finance}/>
      <dl className="mt-4 grid grid-cols-2 gap-2 xl:grid-cols-4">
        <Metric label="Net invoiced sales" value={money(finance.data?.summary.net_invoiced_total, branch?.currency_code || 'INR')} hint="Tax included; less credits posted on this date"/>
        <Metric label="Net recorded collections" value={money(finance.data?.summary.total_recorded_collections, branch?.currency_code || 'INR')} hint="Includes deposits; less tender returns and refunds"/>
        <Metric label="Outstanding now" value={money(finance.data?.summary.outstanding_balance_as_of_now, branch?.currency_code || 'INR')} hint="All invoice dates; after credits and transfers"/>
        <Metric label="Deposit liability now" value={money(finance.data?.summary.deposit_liability_as_of_now, branch?.currency_code || 'INR')} hint="Available branch wallet liability"/>
      </dl>
      {finance.data && <div className="mt-4 max-h-80 overflow-auto rounded-xl border border-slate-200"><table className="w-full min-w-[520px] text-left text-sm"><caption className="p-3 text-left text-xs text-slate-500">Outstanding invoices, oldest first · Showing {finance.data.outstanding.length} of {finance.data.outstanding_count}, across all dates.</caption><thead className="sticky top-0 bg-slate-50 text-xs text-slate-600"><tr>{['Invoice / customer', 'Issued', 'Due', 'Action'].map(label => <th className="p-3" key={label}>{label}</th>)}</tr></thead><tbody>{finance.data.outstanding.map(item => <tr key={item.id} className="border-t border-slate-100"><td className="p-3">{item.invoice_number}<span className="block text-xs text-slate-500">{item.customer_name_snapshot || 'Customer details in invoice'}</span></td><td className="p-3">{new Date(item.created_at).toLocaleDateString(undefined, { timeZone: branch?.timezone })}</td><td className="whitespace-nowrap p-3 font-semibold">{money(item.balance_due, item.currency_code)}</td><td className="p-3"><button className={button} onClick={() => navigate('Invoices & Sales History', { invoiceId: item.id })} aria-label={'Open ' + item.invoice_number}>Open invoice</button></td></tr>)}</tbody></table>{!finance.data.outstanding.length && <p className="p-5 text-center text-sm text-slate-500">No outstanding invoices.</p>}</div>}
    </section>}
  </div>
}
