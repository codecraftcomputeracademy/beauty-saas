import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import { apiRequest } from '../../lib/api'

type View = 'POS' | 'HISTORY' | 'PAYMENTS'
type Branch = { id: string; name: string; currency_code: string }
type Service = { id: string; service_name: string; price: string; duration_minutes: number }
type Product = { id: string; product_code: string; name: string; unit_of_measure: string; price: string; quantity_on_hand: string }
type Staff = { id: string; name: string }
type Context = { branches: Branch[]; branch_id: string | null; currency_code: string; services: Service[]; products: Product[]; employees: Staff[] }
type Customer = { id: string; first_name: string; last_name?: string | null; display_name?: string | null; phone?: string | null; status: string }
type CustomerAccountSummary = { customer_id: string; branch_id: string; outstanding_balance: string; deposit_balance: string; open_invoices: { id: string; invoice_number: string; balance_due: string; created_at: string | null }[] }
type Payment = { id: string; amount: string; method: string; reference: string | null; received_at: string | null }
type InvoiceLine = { id: string; service_name: string; quantity: number; unit_price: string; line_total: string; discount_amount?: string; notes?: string | null }
type Invoice = { id: string; invoice_number: string; branch_id: string; customer_name: string; currency_code: string; subtotal: string; discount_amount?: string; tax_amount?: string; balance_carried_amount?: string; transferred_amount?: string; total_amount: string; paid_amount: string; balance_due: string; status: string; created_at: string | null; lines: InvoiceLine[]; payments: Payment[] }
type AppointmentCheckout = { appointment_id: string; appointment_number: string; branch_id: string; customer_id: string; customer_name: string; already_invoiced: boolean; invoice_id: string | null; services: { appointment_service_id: string; branch_service_id: string; service_name: string; quantity: number; unit_price: string }[] }
type CartSettings = { price: string; discountType: 'NONE' | 'FIXED' | 'PERCENT'; discountValue: string; employeeId: string; notes: string }
type BillLine = { id: string; branchServiceId?: string; itemName: string; price: string; duration_minutes?: number; quantity_on_hand?: string; quantity: number; setting: CartSettings; gross: number; discount: number; total: number; product: boolean; fixed: boolean }
type Tender = { id: string; amount: string; method: string; reference: string }
const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const button = 'inline-flex items-center justify-center rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50'
const secondary = 'inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
const methods = ['CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER']
const money = (value: string | number, currency: string) => new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(value) || 0)
const cents = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100

export default function BillingPage({ initialView = 'POS', initialAppointmentId }: { initialView?: View; initialAppointmentId?: string | null }) {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [view, setView] = useState<View>(initialView)
  const [context, setContext] = useState<Context | null>(null)
  const [branchId, setBranchId] = useState('')
  const [customerId, setCustomerId] = useState('')
  const [customers, setCustomers] = useState<Customer[]>([])
  const [customerQuery, setCustomerQuery] = useState('')
  const [customerResults, setCustomerResults] = useState<Customer[]>([])
  const [customerSummary, setCustomerSummary] = useState<CustomerAccountSummary | null>(null)
  const [carryForwardBalance, setCarryForwardBalance] = useState(false)
  const [depositToApply, setDepositToApply] = useState('0')
  const [depositAdjustmentAmount, setDepositAdjustmentAmount] = useState('')
  const [depositAdjustmentReason, setDepositAdjustmentReason] = useState('')
  const [services, setServices] = useState<Record<string, number>>({})
  const [products, setProducts] = useState<Record<string, number>>({})
  const [settings, setSettings] = useState<Record<string, CartSettings>>({})
  const [discountType, setDiscountType] = useState<'NONE' | 'FIXED' | 'PERCENT'>('NONE')
  const [discountValue, setDiscountValue] = useState('0')
  const [taxRate, setTaxRate] = useState('0')
  const [search, setSearch] = useState('')
  const [tenders, setTenders] = useState<Tender[]>([{ id: crypto.randomUUID(), amount: '', method: 'CASH', reference: '' }])
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [checkoutKey, setCheckoutKey] = useState(() => crypto.randomUUID())
  const [checkout, setCheckout] = useState<AppointmentCheckout | null>(null)
  const [collectAmount, setCollectAmount] = useState('')
  const [collectMethod, setCollectMethod] = useState('CASH')
  const [collectReference, setCollectReference] = useState('')

  const loadContext = useCallback(async (selectedBranch?: string) => {
    const query = selectedBranch ? `?branch_id=${encodeURIComponent(selectedBranch)}` : ''
    const result = await apiRequest<Context>(`/billing/context${query}`, { token })
    setContext(result); setBranchId(result.branch_id || '')
    return result
  }, [token])
  const loadInvoices = useCallback(async () => {
    const q = branchId ? `?branch_id=${encodeURIComponent(branchId)}&limit=100` : '?limit=100'
    setInvoices(await apiRequest<Invoice[]>(`/billing/invoices${q}`, { token }))
  }, [token, branchId])

  useEffect(() => {
    let active = true
    apiRequest<Context>('/billing/context', { token })
      .then(async ctx => { if (!active) return; setContext(ctx); setBranchId(ctx.branch_id || ''); if (initialAppointmentId) { const visit = await apiRequest<AppointmentCheckout>(`/billing/appointments/${initialAppointmentId}/checkout-context`, { token }); if (!active) return; if (visit.already_invoiced) { setView('HISTORY'); setSelectedId(visit.invoice_id || '') } else { const branchContext = await apiRequest<Context>(`/billing/context?branch_id=${encodeURIComponent(visit.branch_id)}`, { token }); if (!active) return; setContext(branchContext); setBranchId(visit.branch_id); setCustomerId(visit.customer_id); setCheckout(visit) } } })
      .catch((e: Error) => { if (active) setError(e.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, initialAppointmentId])
  useEffect(() => { if (view !== 'POS') void loadInvoices().catch((e: Error) => setError(e.message)) }, [view, loadInvoices])
  useEffect(() => {
    if (customerId || customerQuery.trim().length < 2 || !token) { setCustomerResults([]); return }
    let active = true
    const timer = window.setTimeout(() => {
      apiRequest<Customer[]>(`/customers?q=${encodeURIComponent(customerQuery.trim())}&status=ACTIVE&limit=20`, { token })
        .then(rows => { if (active) setCustomerResults(rows) })
        .catch((e: Error) => { if (active) setError(e.message) })
    }, 250)
    return () => { active = false; window.clearTimeout(timer) }
  }, [customerId, customerQuery, token])
  useEffect(() => {
    if (!customerId || !branchId || !token || view !== 'POS') { setCustomerSummary(null); return }
    let active = true
    apiRequest<CustomerAccountSummary>(`/billing/customers/${customerId}/account-summary?branch_id=${encodeURIComponent(branchId)}`, { token })
      .then(summary => { if (active) setCustomerSummary(summary) })
      .catch((e: Error) => { if (active) setError(e.message) })
    return () => { active = false }
  }, [customerId, branchId, token, view])

  const availableServices = useMemo(() => (context?.services ?? []).filter(item => item.service_name.toLowerCase().includes(search.toLowerCase())), [context, search])
  const availableProducts = useMemo(() => (context?.products ?? []).filter(item => item.name.toLowerCase().includes(search.toLowerCase()) || item.product_code.toLowerCase().includes(search.toLowerCase())), [context, search])
  function setting(id: string, base: string): CartSettings { return settings[id] ?? { price: base, discountType: 'NONE', discountValue: '0', employeeId: '', notes: '' } }
  function setSetting(id: string, base: string, patch: Partial<CartSettings>) { setCheckoutKey(crypto.randomUUID()); setSettings(current => ({ ...current, [id]: { ...setting(id, base), ...patch } })) }
  const serviceLines = checkout ? checkout.services.map(item => { const row = { price: item.unit_price, discountType: 'NONE' as const, discountValue: '0', employeeId: '', notes: '' }; const gross = Number(item.unit_price) * item.quantity; return { id: item.appointment_service_id, branchServiceId: item.branch_service_id, itemName: item.service_name, price: item.unit_price, duration_minutes: 0, quantity: item.quantity, setting: row, gross, discount: 0, total: gross, product: false as const, fixed: true } }) : (context?.services ?? []).filter(item => services[item.id]).map(item => {
    const row = setting(item.id, item.price); const gross = Number(row.price || 0) * services[item.id]
    const off = row.discountType === 'PERCENT' ? gross * Math.min(100, Number(row.discountValue) || 0) / 100 : row.discountType === 'FIXED' ? Math.min(gross, Number(row.discountValue) || 0) : 0
    return { ...item, branchServiceId: item.id, itemName: item.service_name, quantity: services[item.id], setting: row, gross, discount: cents(off), total: cents(gross - off), product: false as const, fixed: false }
  })
  const productLines = (context?.products ?? []).filter(item => products[item.id]).map(item => {
    const row = setting(item.id, item.price); const gross = Number(row.price || 0) * products[item.id]
    const off = row.discountType === 'PERCENT' ? gross * Math.min(100, Number(row.discountValue) || 0) / 100 : row.discountType === 'FIXED' ? Math.min(gross, Number(row.discountValue) || 0) : 0
    return { ...item, itemName: item.name, quantity: products[item.id], setting: row, gross, discount: cents(off), total: cents(gross - off), product: true as const, fixed: false }
  })
  const subtotal = cents([...serviceLines, ...productLines].reduce((n, line) => n + line.gross, 0))
  const itemDiscount = cents([...serviceLines, ...productLines].reduce((n, line) => n + line.discount, 0))
  const remaining = Math.max(0, subtotal - itemDiscount)
  const billDiscount = cents(discountType === 'PERCENT' ? remaining * Math.min(100, Number(discountValue) || 0) / 100 : discountType === 'FIXED' ? Math.min(remaining, Number(discountValue) || 0) : 0)
  const discountAmount = cents(itemDiscount + billDiscount)
  const taxAmount = cents(Math.max(0, subtotal - discountAmount) * Math.min(100, Number(taxRate) || 0) / 100)
  const total = cents(subtotal - discountAmount + taxAmount)
  const balanceCarried = carryForwardBalance ? Number(customerSummary?.outstanding_balance || 0) : 0
  const depositApplied = Math.max(0, Number(depositToApply) || 0)
  const grandTotal = cents(total + balanceCarried)
  const invalidItemDiscount = [...serviceLines, ...productLines].some(line => line.setting.discountType === 'PERCENT' ? Number(line.setting.discountValue) > 100 : line.setting.discountType === 'FIXED' && Number(line.setting.discountValue) > line.gross)
  const invalidBillDiscount = discountType === 'PERCENT' ? Number(discountValue) > 100 : discountType === 'FIXED' && Number(discountValue) > remaining
  const invalidFinancialInput = invalidItemDiscount || invalidBillDiscount || Number(taxRate) > 100
  const invalidAccountPayment = depositApplied > Number(customerSummary?.deposit_balance || 0) || (carryForwardBalance && !customerSummary)
  const received = cents(tenders.reduce((n, item) => n + (Number(item.amount) || 0), 0) + depositApplied)
  const currency = context?.currency_code ?? 'INR'
  const selectedInvoice = invoices.find(invoice => invoice.id === selectedId)

  function addService(item: Service) { setCheckoutKey(crypto.randomUUID()); setServices(current => ({ ...current, [item.id]: (current[item.id] || 0) + 1 })); if (!settings[item.id]) setSettings(current => ({ ...current, [item.id]: { price: item.price, discountType: 'NONE', discountValue: '0', employeeId: '', notes: '' } })) }
  function addProduct(item: Product) { setCheckoutKey(crypto.randomUUID()); setProducts(current => ({ ...current, [item.id]: Math.min(Math.floor(Number(item.quantity_on_hand)), (current[item.id] || 0) + 1) })); if (!settings[item.id]) setSettings(current => ({ ...current, [item.id]: { price: item.price, discountType: 'NONE', discountValue: '0', employeeId: '', notes: '' } })) }
  function updateTender(id: string, patch: Partial<Tender>) { setCheckoutKey(crypto.randomUUID()); setTenders(rows => rows.map(row => row.id === id ? { ...row, ...patch } : row)) }
  async function changeBranch(id: string) {
    setError(''); setServices({}); setProducts({}); setSettings({}); setDiscountType('NONE'); setDiscountValue('0'); setTaxRate('0'); setCustomerId(''); setCustomerQuery(''); setCustomerSummary(null); setCarryForwardBalance(false); setDepositToApply('0'); setCheckoutKey(crypto.randomUUID())
    try { await loadContext(id) } catch (e) { setError(e instanceof Error ? e.message : 'Unable to change branch') }
  }

  async function submitBill(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      const payload = {
        branch_id: branchId, customer_id: customerId || null, discount_type: discountType, discount_value: discountValue, tax_rate_percent: taxRate,
        carry_forward_balance: carryForwardBalance, deposit_amount: depositApplied,
        appointment_id: checkout?.appointment_id || null,
        lines: serviceLines.map(line => ({ branch_service_id: line.branchServiceId, appointment_service_id: line.fixed ? line.id : null, quantity: line.quantity, ...(line.fixed ? {} : { unit_price: line.setting.price, discount_type: line.setting.discountType, discount_value: line.setting.discountValue, employee_id: line.setting.employeeId || null, notes: line.setting.notes || null }) })),
        product_lines: productLines.map(line => ({ product_id: line.id, quantity: line.quantity, unit_price: line.setting.price, discount_type: line.setting.discountType, discount_value: line.setting.discountValue, notes: line.setting.notes || null })),
        payments: tenders.filter(row => Number(row.amount) > 0).map(row => ({ amount: row.amount, method: row.method, reference: row.reference || null })), idempotency_key: checkoutKey,
      }
      const invoice = await apiRequest<Invoice>('/billing/invoices', { method: 'POST', token, body: payload })
      setServices({}); setProducts({}); setSettings({}); setCheckout(null); setDiscountType('NONE'); setDiscountValue('0'); setTaxRate('0'); setCarryForwardBalance(false); setDepositToApply('0'); setCheckoutKey(crypto.randomUUID()); setTenders([{ id: crypto.randomUUID(), amount: '', method: 'CASH', reference: '' }]); setNotice(`Invoice ${invoice.invoice_number} created.`); setCustomerQuery(customerId ? (customers.find(row => row.id === customerId)?.display_name || '') : '');
      if (customerId) setCustomerSummary(current => current ? {
        ...current,
        outstanding_balance: cents(Math.max(0, Number(current.outstanding_balance) - balanceCarried)).toFixed(2),
        deposit_balance: cents(Math.max(0, Number(current.deposit_balance) - depositApplied)).toFixed(2),
        open_invoices: carryForwardBalance ? [] : current.open_invoices,
      } : current)
      setView('POS')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to create bill') }
    finally { setBusy(false) }
  }

  async function adjustDeposit(event: FormEvent) {
    event.preventDefault()
    if (!customerId || !branchId) return
    setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest(`/billing/customers/${customerId}/deposits/adjustment?branch_id=${encodeURIComponent(branchId)}`, {
        method: 'POST', token, body: { amount: depositAdjustmentAmount, reason: depositAdjustmentReason },
      })
      const summary = await apiRequest<CustomerAccountSummary>(`/billing/customers/${customerId}/account-summary?branch_id=${encodeURIComponent(branchId)}`, { token })
      setCustomerSummary(summary); setDepositAdjustmentAmount(''); setDepositAdjustmentReason(''); setNotice('Customer deposit adjusted.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to adjust the customer deposit') }
    finally { setBusy(false) }
  }

  async function collectPayment(event: FormEvent) {
    event.preventDefault()
    if (!selectedInvoice) return
    setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest(`/billing/invoices/${selectedInvoice.id}/payments`, { method: 'POST', token, body: { amount: collectAmount, method: collectMethod, reference: collectReference || null } })
      setCollectAmount(''); setCollectReference(''); await loadInvoices(); setNotice('Payment recorded.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record payment') }
    finally { setBusy(false) }
  }

  function renderCartRow(line: BillLine) {
    return <tr key={`${line.product ? 'product' : 'service'}-${line.id}`} className="border-t border-slate-100 align-top">
      <td className="min-w-40 px-3 py-3"><strong className="block text-sm text-slate-900">{line.itemName}</strong><span className="text-xs text-slate-500">{line.product ? 'Retail' : line.fixed ? `Appointment ${checkout?.appointment_number ?? ''}` : `${line.duration_minutes ?? 0} min`}</span></td>
      <td className="min-w-36 px-2 py-3">{line.product ? <span className="text-xs text-slate-400">—</span> : <select aria-label={`${line.itemName} staff`} className={input} disabled={line.fixed} value={line.setting.employeeId} onChange={event => setSetting(line.id, line.price, { employeeId: event.target.value })}><option value="">Unassigned</option>{(context?.employees || []).map(employee => <option key={employee.id} value={employee.id}>{employee.name}</option>)}</select>}</td>
      <td className="w-20 px-2 py-3"><input aria-label={`${line.itemName} quantity`} className={`${input} min-w-16`} type="number" min="1" max={line.product ? Math.floor(Number(line.quantity_on_hand)) : 99} value={line.quantity} disabled={line.fixed} onChange={event => { const quantity = Math.max(1, Number(event.target.value) || 1); setCheckoutKey(crypto.randomUUID()); (line.product ? setProducts : setServices)(rows => ({ ...rows, [line.id]: quantity })) }}/></td>
      <td className="w-32 px-2 py-3"><input aria-label={`${line.itemName} price`} className={input} type="number" min="0" step="0.01" value={line.setting.price} disabled={line.fixed} onChange={event => setSetting(line.id, line.price, { price: event.target.value })}/></td>
      <td className="min-w-52 px-2 py-3"><div className="grid grid-cols-[1fr_1fr] gap-1"><select aria-label={`${line.itemName} discount type`} className={input} disabled={line.fixed} value={line.setting.discountType} onChange={event => setSetting(line.id, line.price, { discountType: event.target.value as CartSettings['discountType'] })}><option value="NONE">None</option><option value="FIXED">Amount</option><option value="PERCENT">Percent</option></select><input aria-label={`${line.itemName} discount value`} className={input} type="number" min="0" max={line.setting.discountType === 'PERCENT' ? 100 : undefined} step="0.01" value={line.setting.discountValue} disabled={line.fixed || line.setting.discountType === 'NONE'} onChange={event => setSetting(line.id, line.price, { discountValue: event.target.value })}/></div></td>
      <td className="min-w-40 px-2 py-3"><input aria-label={`${line.itemName} notes`} className={input} maxLength={500} value={line.setting.notes} disabled={line.fixed} onChange={event => setSetting(line.id, line.price, { notes: event.target.value })} placeholder="Notes"/></td>
      <td className="whitespace-nowrap px-3 py-3 text-right text-sm font-bold">{money(line.total, currency)}</td>
      <td className="px-2 py-3">{!line.fixed && <button type="button" className={secondary} aria-label={`Remove ${line.itemName}`} onClick={() => { setCheckoutKey(crypto.randomUUID()); (line.product ? setProducts : setServices)(rows => { const next = { ...rows }; delete next[line.id]; return next }) }}>Remove</button>}</td>
    </tr>
  }

  return <main className="space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Sales &amp; Billing</p><h2 className="mt-1 text-2xl font-bold text-slate-900">{view === 'POS' ? 'New bill / POS' : view === 'PAYMENTS' ? 'Payments & balances' : 'Invoices & sales history'}</h2><p className="mt-2 text-sm text-slate-500">{view === 'POS' ? 'Create an invoice for walk-in customers or completed appointments.' : view === 'PAYMENTS' ? 'Review open balances and collect payments.' : 'Review invoices and itemized sales history.'}</p></div></header>
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}{notice && <p role="status" className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</p>}
    {loading ? <p className="rounded-xl bg-white p-8 text-slate-500">Loading billing workspace…</p> : view === 'POS' ? <form onSubmit={submitBill} className="grid items-start gap-5 xl:grid-cols-[minmax(0,2.3fr)_minmax(300px,1fr)]">
      <section className="order-1 space-y-4 rounded-2xl border border-slate-200 bg-white p-4 sm:p-6 xl:col-start-1 xl:row-start-1">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-lg font-bold">Billing items</h3><p className="text-sm text-slate-500">Adjust quantities, prices, discounts, staff and notes in place.</p></div><label className="min-w-48 text-sm">Branch<select className={input} value={branchId} disabled={Boolean(checkout)} onChange={event => void changeBranch(event.target.value)}>{context?.branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label></div>
        <div className="space-y-3"><div className="relative max-w-xl"><label className="block text-sm font-medium text-slate-700">Customer (optional){!customerId && <input className={input} autoComplete="off" placeholder="Search by name, display name or phone" value={customerQuery} disabled={Boolean(checkout)} onChange={event => setCustomerQuery(event.target.value)}/>}</label>{!customerId && customerQuery.trim().length >= 2 && <div className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg">{customerResults.map(customer => <button key={customer.id} type="button" className="block w-full border-b border-slate-100 px-4 py-3 text-left last:border-0 hover:bg-indigo-50" onClick={() => { setCheckoutKey(crypto.randomUUID()); setCustomers(rows => [customer, ...rows.filter(row => row.id !== customer.id)]); setCustomerId(customer.id); setCustomerQuery(''); setCustomerResults([]) }}><strong className="block text-sm">{customer.display_name || `${customer.first_name} ${customer.last_name || ''}`.trim()}</strong><span className="text-xs text-slate-500">{customer.phone || 'No phone on file'}</span></button>)}{customerResults.length === 0 && <p className="p-4 text-sm text-slate-500">No customers found.</p>}</div>}</div>{customerId && <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3"><div><strong className="block text-sm">{customers.find(row => row.id === customerId)?.display_name || `${customers.find(row => row.id === customerId)?.first_name || checkout?.customer_name || 'Selected customer'} ${customers.find(row => row.id === customerId)?.last_name || ''}`.trim()}</strong><span className="text-xs text-slate-500">{customers.find(row => row.id === customerId)?.phone || ''}</span></div>{!checkout && <button type="button" className={secondary} onClick={() => { setCustomerId(''); setCustomerSummary(null); setCustomerQuery(''); setCarryForwardBalance(false); setDepositToApply('0') }}>Change customer</button>}</div>}
          {customerId && customerSummary && <section className="space-y-3 rounded-xl border border-slate-200 p-4"><div className="grid gap-3 sm:grid-cols-2"><div className="rounded-lg bg-amber-50 p-3"><p className="text-xs font-semibold uppercase text-amber-800">Previous outstanding</p><p className="mt-1 text-lg font-bold text-amber-950">{money(customerSummary.outstanding_balance, currency)}</p></div><div className="rounded-lg bg-emerald-50 p-3"><p className="text-xs font-semibold uppercase text-emerald-800">Available deposit</p><p className="mt-1 text-lg font-bold text-emerald-950">{money(customerSummary.deposit_balance, currency)}</p></div></div>{Number(customerSummary.outstanding_balance) > 0 && <><label className="flex items-start gap-2 text-sm"><input className="mt-1" type="checkbox" checked={carryForwardBalance} onChange={event => { setCheckoutKey(crypto.randomUUID()); setCarryForwardBalance(event.target.checked) }}/><span><strong>Add previous balance to this bill</strong><span className="block text-xs text-slate-500">Open invoices at this branch will be transferred to this invoice and marked settled.</span></span></label>{customerSummary.open_invoices.length > 0 && <p className="text-xs text-slate-500">{customerSummary.open_invoices.map(invoice => `${invoice.invoice_number}: ${money(invoice.balance_due, currency)}`).join(' · ')}</p>}</>}{Number(customerSummary.deposit_balance) > 0 && <label className="block max-w-xs text-sm">Apply deposit to this bill<input className={input} type="number" min="0" max={customerSummary.deposit_balance} step="0.01" value={depositToApply} onChange={event => { setCheckoutKey(crypto.randomUUID()); setDepositToApply(event.target.value) }}/></label>}
            {!checkout && <details className="border-t border-slate-100 pt-3"><summary className="cursor-pointer text-sm font-semibold text-indigo-800">Adjust customer deposit</summary><form onSubmit={adjustDeposit} className="mt-3 grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto]"><label className="text-xs">Amount (+ add, − reduce)<input className={input} type="number" step="0.01" required value={depositAdjustmentAmount} onChange={event => setDepositAdjustmentAmount(event.target.value)}/></label><label className="text-xs">Reason<input className={input} minLength={3} maxLength={250} required value={depositAdjustmentReason} onChange={event => setDepositAdjustmentReason(event.target.value)} placeholder="Required for the deposit audit trail"/></label><button className={`${secondary} self-end`} disabled={busy}>Save adjustment</button></form></details>}
          </section>}
        </div>
        <div className="overflow-x-auto rounded-xl border border-slate-200"><table className="w-full min-w-[1080px] text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-3">Bill item</th><th className="px-2 py-3">Staff</th><th className="px-2 py-3">Qty</th><th className="px-2 py-3">Price</th><th className="px-2 py-3">Discount</th><th className="px-2 py-3">Notes</th><th className="px-3 py-3 text-right">Total</th><th className="px-2 py-3"></th></tr></thead><tbody>{[...serviceLines, ...productLines].map(line => renderCartRow(line))}</tbody></table>{serviceLines.length + productLines.length === 0 && <p className="p-8 text-center text-sm text-slate-500">Search the catalogue and tap an item to add it as a bill row.</p>}</div>
        <section className="space-y-3 rounded-xl bg-slate-50 p-4"><div className="flex justify-between text-sm"><span>Subtotal</span><strong>{money(subtotal, currency)}</strong></div><div className="grid gap-3 sm:grid-cols-3"><label className="text-xs font-semibold">Bill discount<select className={input} value={discountType} onChange={event => { setCheckoutKey(crypto.randomUUID()); setDiscountType(event.target.value as typeof discountType) }}><option value="NONE">None</option><option value="FIXED">Fixed amount</option><option value="PERCENT">Percentage</option></select></label><label className="text-xs font-semibold">Discount value<input className={input} type="number" min="0" max={discountType === 'PERCENT' ? 100 : undefined} step="0.01" value={discountValue} disabled={discountType === 'NONE'} onChange={event => { setCheckoutKey(crypto.randomUUID()); setDiscountValue(event.target.value) }}/></label><label className="text-xs font-semibold">Tax rate (%)<input className={input} type="number" min="0" max="100" step="0.01" value={taxRate} onChange={event => { setCheckoutKey(crypto.randomUUID()); setTaxRate(event.target.value) }}/></label></div>{invalidFinancialInput && <p role="alert" className="text-sm text-rose-700">Discounts cannot exceed the applicable amount, and percentage and tax rates must be at most 100%.</p>}<div className="flex justify-between text-sm"><span>Discount</span><strong>− {money(discountAmount, currency)}</strong></div><div className="flex justify-between text-sm"><span>Tax</span><strong>{money(taxAmount, currency)}</strong></div>{balanceCarried > 0 && <div className="flex justify-between text-sm"><span>Previous balance added</span><strong>{money(balanceCarried, currency)}</strong></div>}<div className="flex justify-between border-t pt-3 text-lg font-bold"><span>Grand total</span><span>{money(grandTotal, currency)}</span></div>{depositApplied > 0 && <div className="flex justify-between text-sm text-emerald-800"><span>Deposit applied</span><strong>− {money(depositApplied, currency)}</strong></div>}<div className="flex justify-between text-base font-bold"><span>Remaining to collect</span><span>{money(grandTotal - depositApplied, currency)}</span></div></section>
        <section className="space-y-3"><div className="flex items-center justify-between"><h4 className="font-semibold">Payments / split tender</h4><button type="button" className={secondary} disabled={tenders.length >= 10} onClick={() => { setCheckoutKey(crypto.randomUUID()); setTenders(rows => [...rows, { id: crypto.randomUUID(), amount: '', method: 'CASH', reference: '' }]) }}>＋ Add payment</button></div>{tenders.map((row, index) => <div key={row.id} className="grid gap-2 rounded-xl border p-3 sm:grid-cols-[1fr_1fr_1fr_auto]"><label className="text-xs">Amount<input aria-label={`Payment ${index + 1} amount`} className={input} type="number" min="0" max={grandTotal - depositApplied} step="0.01" value={row.amount} onChange={event => updateTender(row.id, { amount: event.target.value })}/></label><label className="text-xs">Method<select className={input} value={row.method} onChange={event => updateTender(row.id, { method: event.target.value })}>{methods.map(method => <option key={method}>{method.replace('_', ' ')}</option>)}</select></label><label className="text-xs">Reference<input className={input} value={row.reference} maxLength={100} onChange={event => updateTender(row.id, { reference: event.target.value })}/></label><button type="button" className={secondary} onClick={() => { setCheckoutKey(crypto.randomUUID()); setTenders(rows => rows.length > 1 ? rows.filter(item => item.id !== row.id) : [{ id: crypto.randomUUID(), amount: '', method: 'CASH', reference: '' }]) }}>Remove</button></div>)}<div className="flex justify-between text-sm"><span>Received</span><strong>{money(received, currency)}</strong></div>{received > grandTotal && <p role="alert" className="text-sm text-rose-700">Payment cannot exceed the grand total.</p>}{invalidAccountPayment && <p role="alert" className="text-sm text-rose-700">Deposit exceeds the available customer credit or customer account is loading.</p>}<button className={`${button} w-full`} disabled={busy || !branchId || (!serviceLines.length && !productLines.length && !(carryForwardBalance && balanceCarried > 0)) || received > grandTotal || invalidFinancialInput || invalidAccountPayment}>{busy ? 'Saving bill…' : 'Create invoice'}</button></section>
      </section>
      <aside className="order-2 space-y-4 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 xl:col-start-2 xl:row-start-1"><div><h3 className="text-lg font-bold">{checkout ? 'Appointment checkout' : 'Service search'}</h3><p className="text-sm text-slate-500">{checkout ? `Completed services from ${checkout.appointment_number}.` : 'Select once to add directly to the bill.'}</p></div>{!checkout && <input className={input} aria-label="Search services and products" placeholder="Search services or products…" value={search} onChange={event => setSearch(event.target.value)}/>}<div className="max-h-[42vh] space-y-2 overflow-y-auto pr-1">{!checkout && availableServices.map(item => <button key={item.id} type="button" onClick={() => addService(item)} className="flex w-full items-center justify-between rounded-xl border p-3 text-left hover:border-indigo-300 hover:bg-indigo-50"><span><strong className="block text-sm">{item.service_name}</strong><span className="text-xs text-slate-500">{item.duration_minutes} min</span></span><strong className="text-indigo-800">{money(item.price, currency)} ＋</strong></button>)}{availableProducts.map(item => <button key={item.id} type="button" disabled={Number(item.quantity_on_hand) <= (products[item.id] || 0)} onClick={() => addProduct(item)} className="flex w-full items-center justify-between rounded-xl border p-3 text-left hover:border-indigo-300 disabled:opacity-40"><span><strong className="block text-sm">{item.name}</strong><span className="text-xs text-slate-500">Retail · {Math.floor(Number(item.quantity_on_hand))} available</span></span><strong className="text-indigo-800">{money(item.price, currency)} ＋</strong></button>)}{!availableServices.length && !availableProducts.length && <p className="p-5 text-center text-sm text-slate-500">No matches found.</p>}</div></aside>
    </form> : <section className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(300px,.8fr)]"><div className="overflow-hidden rounded-2xl border bg-white"><div className="overflow-x-auto"><table className="w-full min-w-[600px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="p-3">Invoice</th><th className="p-3">Customer</th><th className="p-3">Total</th><th className="p-3">Balance</th><th className="p-3">Status</th></tr></thead><tbody className="divide-y">{invoices.map(invoice => <tr key={invoice.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setSelectedId(invoice.id)}><td className="p-3 font-semibold">{invoice.invoice_number}</td><td className="p-3">{invoice.customer_name}</td><td className="p-3">{money(invoice.total_amount, invoice.currency_code)}</td><td className="p-3">{money(invoice.balance_due, invoice.currency_code)}</td><td className="p-3">{invoice.status.replace('_', ' ')}</td></tr>)}</tbody></table></div>{!invoices.length && <p className="p-8 text-center text-sm text-slate-500">No invoices available.</p>}</div><div className="space-y-3 rounded-2xl border bg-white p-5">{selectedInvoice ? <><div><p className="text-xs uppercase text-indigo-700">Invoice details</p><h3 className="text-lg font-bold">{selectedInvoice.invoice_number}</h3><p className="text-sm text-slate-500">{selectedInvoice.customer_name}</p></div>{selectedInvoice.lines.map(line => <div key={line.id} className="flex justify-between text-sm"><span>{line.service_name} × {line.quantity}</span><strong>{money(line.line_total, selectedInvoice.currency_code)}</strong></div>)}<hr/><div className="flex justify-between text-sm"><span>Subtotal</span><span>{money(selectedInvoice.subtotal, selectedInvoice.currency_code)}</span></div>{Number(selectedInvoice.balance_carried_amount || 0) > 0 && <div className="flex justify-between text-sm"><span>Previous balance carried</span><span>{money(selectedInvoice.balance_carried_amount || '0', selectedInvoice.currency_code)}</span></div>}<div className="flex justify-between text-sm"><span>Discount</span><span>− {money(selectedInvoice.discount_amount || '0', selectedInvoice.currency_code)}</span></div><div className="flex justify-between text-sm"><span>Tax</span><span>{money(selectedInvoice.tax_amount || '0', selectedInvoice.currency_code)}</span></div><div className="flex justify-between font-bold"><span>Total</span><span>{money(selectedInvoice.total_amount, selectedInvoice.currency_code)}</span></div><div className="flex justify-between text-sm"><span>Paid</span><span>{money(selectedInvoice.paid_amount, selectedInvoice.currency_code)}</span></div><div className="flex justify-between font-bold"><span>Balance due</span><span>{money(selectedInvoice.balance_due, selectedInvoice.currency_code)}</span></div>{selectedInvoice.balance_due !== '0.00' && Number(selectedInvoice.balance_due) > 0 && <form onSubmit={collectPayment} className="space-y-2 border-t pt-3"><h4 className="font-semibold">Record payment</h4><input className={input} aria-label="Payment amount" type="number" min="0.01" max={selectedInvoice.balance_due} step="0.01" required value={collectAmount} onChange={event => setCollectAmount(event.target.value)}/><select className={input} aria-label="Payment method" value={collectMethod} onChange={event => setCollectMethod(event.target.value)}>{methods.map(method => <option key={method}>{method.replace('_', ' ')}</option>)}</select><input className={input} aria-label="Payment reference" value={collectReference} maxLength={100} placeholder="Reference (optional)" onChange={event => setCollectReference(event.target.value)}/><button className={`${button} w-full`} disabled={busy}>{busy ? 'Saving…' : 'Save payment'}</button></form>}</> : <p className="text-sm text-slate-500">Select an invoice to inspect its totals.</p>}</div></section>}
  </main>
}
