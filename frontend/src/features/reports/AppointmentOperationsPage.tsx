import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { apiRequest } from '../../lib/api'

type BranchChoice = { id: string; name: string }
type DailyCounts = { business_date: string; status_counts: Record<string, number>; appointment_count: number }
type BranchReport = {
  branch_id: string
  branch_name: string
  timezone: string
  status_counts: Record<string, number>
  appointment_count: number
  cancelled_count: number
  no_show_count: number
  daily_counts: DailyCounts[]
}
type Report = { available_branches: BranchChoice[]; results: BranchReport[]; limitations: string[] }

const button = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50'
const field = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm'
const today = () => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
const monthStart = () => `${today().slice(0, 7)}-01`
const statuses = ['BOOKED', 'CONFIRMED', 'CHECKED_IN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED', 'NO_SHOW']

export default function AppointmentOperationsPage() {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [fromDate, setFromDate] = useState(monthStart)
  const [toDate, setToDate] = useState(today)
  const [branchId, setBranchId] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const loadReport = useCallback(async () => {
    if (!token || !fromDate || !toDate) return
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({ from_date: fromDate, to_date: toDate })
      if (branchId) params.set('branch_id', branchId)
      setReport(await apiRequest<Report>(`/reports/appointment-operations?${params.toString()}`, { token }))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load appointment report')
    } finally {
      setLoading(false)
    }
  }, [token, fromDate, toDate, branchId])

  useEffect(() => { void loadReport() }, [loadReport])

  return <div className="space-y-6">
    <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Reports &amp; Analytics</p><h2 className="mt-1 text-2xl font-bold text-slate-900">Appointments &amp; Cancellations</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Review appointment volume and current status by branch-local scheduled date.</p></header>
    <section className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1.5fr_auto] xl:items-end">
      <label className="text-sm font-medium text-slate-700">From date<input className={field} type="date" value={fromDate} onChange={event => setFromDate(event.target.value)}/></label>
      <label className="text-sm font-medium text-slate-700">To date<input className={field} type="date" value={toDate} onChange={event => setToDate(event.target.value)}/></label>
      <label className="text-sm font-medium text-slate-700">Branch<select className={field} value={branchId} onChange={event => setBranchId(event.target.value)}><option value="">All accessible branches</option>{report?.available_branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>
      <button className={button} onClick={() => void loadReport()} disabled={loading || !fromDate || !toDate || toDate < fromDate}>{loading ? 'Loading…' : 'Refresh report'}</button>
    </section>
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}
    {loading && !report ? <div role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Loading appointment report…</div> : !report?.results.length ? <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">No appointment data is available for this date range and branch scope.</div> : <div className="space-y-5">{report.results.map(branch => <section key={branch.branch_id} className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 p-5"><div><h3 className="text-lg font-bold text-slate-900">{branch.branch_name}</h3><p className="mt-1 text-sm text-slate-500">{branch.timezone} · {fromDate} to {toDate} (branch-local scheduled dates)</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800">{branch.appointment_count} appointments</span></header>
      <div className="grid gap-3 p-5 sm:grid-cols-3">{[['Cancelled', branch.cancelled_count], ['No-show', branch.no_show_count], ['Completed', branch.status_counts.COMPLETED ?? 0]].map(([label, count]) => <article key={label} className="rounded-xl bg-slate-50 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p><p className="mt-2 text-xl font-bold text-slate-900">{count}</p></article>)}</div>
      <div className="border-t border-slate-100 p-5"><h4 className="font-semibold text-slate-800">Daily appointment status</h4>{branch.daily_counts.length ? <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">Business date</th>{statuses.map(status => <th key={status} className="px-2 py-2 text-right">{status.replace('_', ' ')}</th>)}<th className="py-2 text-right">Total</th></tr></thead><tbody className="divide-y divide-slate-100">{branch.daily_counts.map(day => <tr key={day.business_date}><td className="py-2.5 font-medium">{day.business_date}</td>{statuses.map(status => <td key={status} className="px-2 py-2.5 text-right">{day.status_counts[status] ?? 0}</td>)}<td className="py-2.5 text-right font-semibold">{day.appointment_count}</td></tr>)}</tbody></table></div> : <p className="mt-3 text-sm text-slate-500">No appointments in this period.</p>}</div>
    </section>)}<aside className="rounded-xl bg-amber-50 p-4"><h4 className="text-sm font-semibold text-amber-900">Report scope</h4><ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-amber-900">{report.limitations.map(item => <li key={item}>{item}</li>)}</ul></aside></div>}
  </div>
}
