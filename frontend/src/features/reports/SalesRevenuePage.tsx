import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { apiRequest } from '../../lib/api'

type BranchChoice = { id: string; name: string; currency_code: string }
type DailySale = { credits?:string; net_invoiced_total?:string; business_date: string; invoice_count: number; invoiced_total: string; discounts_applied: string; taxes_charged: string }
type TenderSummary = { method: string; payment_count: number; amount: string }
type BranchSales = {
  package_delivered_net_value?:string
  package_delivered_original_tax?:string
  unused_package_allocation_as_of_now?:string
  unspent_package_funding_as_of_now?:string
  membership_service_discounts?:string
  branch_id: string
  branch_name: string
  timezone: string
  currency_code: string
  invoice_count: number
  invoiced_total: string
  net_sales_excluding_tax: string
  discounts_applied: string
  taxes_charged: string
  current_balance_on_period_invoices: string
  outstanding_balance_as_of_now: string
  deposit_receipts: string
  deposit_corrections: string
  deposit_liability_as_of_now: string
  total_recorded_collections: string
  credits_issued:string
  tax_credited:string
  net_invoiced_total:string
  net_sales_after_credits:string
  payment_returns:string
  deposit_refunds:string
  payments_received: string
  deposits_applied: string
  payment_count: number
  payments_by_method: TenderSummary[]
  daily_sales: DailySale[]
}
type SalesReport = {
  from_date: string
  to_date: string
  date_basis: string
  available_branches: BranchChoice[]
  results: BranchSales[]
  limitations: string[]
}

const button = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50'
const field = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm'
const today = () => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
const monthStart = () => `${today().slice(0, 7)}-01`
const money = (amount: string, currency: string) => new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(amount) || 0)

export default function SalesRevenuePage() {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [fromDate, setFromDate] = useState(monthStart)
  const [toDate, setToDate] = useState(today)
  const [branchId, setBranchId] = useState('')
  const [report, setReport] = useState<SalesReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const loadReport = useCallback(async () => {
    if (!token || !fromDate || !toDate) return
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({ from_date: fromDate, to_date: toDate })
      if (branchId) params.set('branch_id', branchId)
      setReport(await apiRequest<SalesReport>(`/reports/sales-revenue?${params.toString()}`, { token }))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load the sales report')
    } finally {
      setLoading(false)
    }
  }, [token, fromDate, toDate, branchId])

  useEffect(() => { void loadReport() }, [loadReport])

  return <div className="space-y-6">
    <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Reports &amp; Analytics</p><h2 className="mt-1 text-2xl font-bold text-slate-900">Sales &amp; Revenue</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Review invoiced sales and recorded payments by branch-local business date.</p></header>
    <section className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1.5fr_auto] xl:items-end">
      <label className="text-sm font-medium text-slate-700">From date<input className={field} type="date" value={fromDate} onChange={event => setFromDate(event.target.value)}/></label>
      <label className="text-sm font-medium text-slate-700">To date<input className={field} type="date" value={toDate} onChange={event => setToDate(event.target.value)}/></label>
      <label className="text-sm font-medium text-slate-700">Branch<select className={field} value={branchId} onChange={event => setBranchId(event.target.value)}><option value="">All accessible branches</option>{report?.available_branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>
      <button className={button} onClick={() => void loadReport()} disabled={loading || !fromDate || !toDate || toDate < fromDate}>{loading ? 'Loading…' : 'Refresh report'}</button>
    </section>
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}
    {loading && !report ? <div role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Loading sales report…</div> : !report?.results.length ? <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">No billing data is available for this date range and branch scope.</div> : <div className="space-y-5">{report.results.map(branch => <section key={branch.branch_id} className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 p-5"><div><h3 className="text-lg font-bold text-slate-900">{branch.branch_name}</h3><p className="mt-1 text-sm text-slate-500">{branch.timezone} · {fromDate} to {toDate} (branch-local dates)</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800">{branch.currency_code}</span></header>
      <div className="grid gap-3 p-5 sm:grid-cols-2 xl:grid-cols-4">{[
        ['Total billed', money(branch.invoiced_total, branch.currency_code), `${branch.invoice_count} invoices issued, after discounts and including tax`],
        ['Net sales (before tax)', money(branch.net_sales_after_credits ?? branch.net_sales_excluding_tax, branch.currency_code), 'Issued sales less credits posted in this period, excluding tax'],
        ['Credits issued', money(branch.credits_issued || '0', branch.currency_code), 'Bill reductions posted in this period'],
        ['Tax credited', money(branch.tax_credited || '0', branch.currency_code), 'Original invoice tax returned with credits'],
        ['Net billed', money(branch.net_invoiced_total ?? branch.invoiced_total, branch.currency_code), 'Issued bills less credits posted in this period'],
        ['Payment returns', money(branch.payment_returns || '0', branch.currency_code), 'Tender returned against original payments'],
        ['Deposit refunds', money(branch.deposit_refunds || '0', branch.currency_code), 'Funds returned against original deposit receipts'],
        ['Discounts applied', money(branch.discounts_applied, branch.currency_code), 'Item and bill level discounts'],
        ['Tax charged', money(branch.taxes_charged, branch.currency_code), 'Tax added after discounts'],
        ['Prepaid services delivered', money(branch.package_delivered_net_value || '0', branch.currency_code), 'Original allocation excluding tax, net of restorations at this branch'],
        ['Unused package allocation', money(branch.unused_package_allocation_as_of_now || '0', branch.currency_code), 'Current unused purchased value including original tax; expired open contracts retained'],
        ['Unspent package funding', money(branch.unspent_package_funding_as_of_now || '0', branch.currency_code), 'Paid value remaining after use for packages sold at this branch'],
        ['Invoice collections', money(branch.payments_received, branch.currency_code), `${branch.payment_count} payments received in the selected period`],
        ['Deposit receipts', money(branch.deposit_receipts || '0', branch.currency_code), 'New deposits backed by recorded tender'],
        ['Deposit corrections', money(branch.deposit_corrections || '0', branch.currency_code), 'Non-tender corrections, including legacy adjustments'],
        ['Current deposit liability', money(branch.deposit_liability_as_of_now || '0', branch.currency_code), 'Customer funds held at this branch'],
        ['Total recorded collections', money(branch.total_recorded_collections || '0', branch.currency_code), 'Invoice collections plus deposits, less payment returns and deposit refunds'],
        ['Customer deposits applied', money(branch.deposits_applied || '0', branch.currency_code), 'Previously held customer credit applied to invoices'],
        ['Current balance on period invoices', money(branch.current_balance_on_period_invoices, branch.currency_code), 'Balance due now for invoices issued in this period'],
        ['Outstanding balance', money(branch.outstanding_balance_as_of_now, branch.currency_code), 'All open invoices as of now'],
      ].map(([title, value, hint]) => <article key={title} className="rounded-xl bg-slate-50 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</p><p className="mt-2 text-xl font-bold text-slate-900">{value}</p><p className="mt-1 text-xs leading-5 text-slate-500">{hint}</p></article>)}</div>
      <div className="grid gap-5 border-t border-slate-100 p-5 lg:grid-cols-[1.3fr_1fr]">
        <div><h4 className="font-semibold text-slate-800">Daily invoiced sales</h4>{branch.daily_sales.length ? <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm"><thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">Business date</th><th className="py-2 text-right">Invoices</th><th className="py-2 text-right">Discounts</th><th className="py-2 text-right">Tax</th><th className="py-2 text-right">Issued total</th><th className="py-2 text-right">Credits</th><th className="py-2 text-right">Net billed</th></tr></thead><tbody className="divide-y divide-slate-100">{branch.daily_sales.map(day => <tr key={day.business_date}><td className="py-2.5">{day.business_date}</td><td className="py-2.5 text-right">{day.invoice_count}</td><td className="py-2.5 text-right">{money(day.discounts_applied, branch.currency_code)}</td><td className="py-2.5 text-right">{money(day.taxes_charged, branch.currency_code)}</td><td className="py-2.5 text-right font-semibold">{money(day.invoiced_total, branch.currency_code)}</td><td className="py-2.5 text-right">{money(day.credits||"0",branch.currency_code)}</td><td className="py-2.5 text-right font-semibold">{money(day.net_invoiced_total??day.invoiced_total,branch.currency_code)}</td></tr>)}</tbody></table></div> : <p className="mt-3 text-sm text-slate-500">No invoices in this period.</p>}</div>
        <div><h4 className="font-semibold text-slate-800">Payments by method</h4>{branch.payments_by_method.length ? <div className="mt-3 divide-y divide-slate-100">{branch.payments_by_method.map(item => <div key={item.method} className="flex items-center justify-between gap-3 py-2.5 text-sm"><span className="text-slate-600">{item.method.replace('_', ' ')} · {item.payment_count}</span><strong>{money(item.amount, branch.currency_code)}</strong></div>)}</div> : <p className="mt-3 text-sm text-slate-500">No recorded payments in this period.</p>}</div>
      </div>
    </section>)}<aside className="rounded-xl bg-amber-50 p-4"><h4 className="text-sm font-semibold text-amber-900">Report scope</h4><ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-amber-900">{report.limitations.map(item => <li key={item}>{item}</li>)}</ul></aside></div>}
  </div>
}
