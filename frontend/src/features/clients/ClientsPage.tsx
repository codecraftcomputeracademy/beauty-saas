import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import {
  ApiRequestError,
  createCustomer,
  getCustomers,
  setCustomerStatus,
  updateCustomer,
  type Customer,
  type CustomerInput,
} from '../../lib/api'

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
const messageOf = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'
const emptyForm: CustomerInput = { customer_code: '', first_name: '', last_name: '', display_name: '', phone: '', email: '', date_of_birth: '', gender: '', notes: '' }

export default function ClientsPage() {
  const { session } = useAuth()
  const token = session?.access_token || ''
  const [customers, setCustomers] = useState<Customer[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [sort, setSort] = useState<'name' | 'code' | 'status' | 'created_at'>('name')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [modal, setModal] = useState(false)
  const [editing, setEditing] = useState<Customer | null>(null)
  const [form, setForm] = useState<CustomerInput>(emptyForm)

  async function reload() {
    if (!token) return
    setLoading(true)
    try { setCustomers(await getCustomers(token)); setError('') }
    catch (e) { setError(messageOf(e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void reload() }, [token])

  const filtered = useMemo(() => customers.filter(c => {
    const text = `${c.customer_code} ${c.first_name} ${c.last_name || ''} ${c.display_name || ''} ${c.phone || ''} ${c.email || ''}`.toLowerCase()
    return (statusFilter === 'ALL' || c.status === statusFilter) && text.includes(query.trim().toLowerCase())
  }).sort((a, b) => {
    if (sort === 'code') return a.customer_code.localeCompare(b.customer_code)
    if (sort === 'status') return a.status.localeCompare(b.status)
    if (sort === 'created_at') return b.created_at.localeCompare(a.created_at)
    return (a.display_name || `${a.first_name} ${a.last_name || ''}`).localeCompare(b.display_name || `${b.first_name} ${b.last_name || ''}`)
  }), [customers, query, statusFilter, sort])
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const visible = filtered.slice((page - 1) * pageSize, page * pageSize)

  function openNew() { setEditing(null); setForm(emptyForm); setError(''); setModal(true) }
  function openEdit(customer: Customer) {
    setEditing(customer)
    setForm({ customer_code: customer.customer_code, first_name: customer.first_name, last_name: customer.last_name || '', display_name: customer.display_name || '', phone: customer.phone || '', email: customer.email || '', date_of_birth: customer.date_of_birth || '', gender: customer.gender || '', notes: customer.notes || '' })
    setError(''); setModal(true)
  }
  async function submit(e: FormEvent) {
    e.preventDefault(); if (!token) return
    setBusy(true); setError(''); setNotice('')
    try {
      const payload: CustomerInput = { ...form, customer_code: form.customer_code.trim().toUpperCase(), first_name: form.first_name.trim(), last_name: form.last_name?.trim() || null, display_name: form.display_name?.trim() || null, phone: form.phone?.trim() || null, email: form.email?.trim().toLowerCase() || null, date_of_birth: form.date_of_birth || null, gender: form.gender || null, notes: form.notes?.trim() || null }
      if (editing) await updateCustomer(token, editing.id, payload)
      else await createCustomer(token, payload)
      setModal(false); setNotice(`Customer ${editing ? 'updated' : 'created'} successfully.`); await reload()
    } catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }
  async function toggleStatus(customer: Customer) {
    if (!token) return
    setBusy(true); setError(''); setNotice('')
    try { await setCustomerStatus(token, customer.id, customer.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'); setNotice(`Customer ${customer.status === 'ACTIVE' ? 'deactivated' : 'activated'}.`); await reload() }
    catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }

  return <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold text-slate-900">Customers</h2><p className="mt-1 text-sm text-slate-500">Maintain customer profiles and contact information.</p></div><button className={primary} onClick={openNew}>+ Add Customer</button></div>
    {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}
    {error && !modal && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-[minmax(280px,1fr)_160px_160px]"><input aria-label="Search customers" className={`${input} mt-0 w-full min-w-0`} placeholder="Search name, code, phone or email…" value={query} onChange={e => { setQuery(e.target.value); setPage(1) }}/><select aria-label="Filter customer status" className={`${input} mt-0 w-full min-w-0`} value={statusFilter} onChange={e => { setStatusFilter(e.target.value); setPage(1) }}><option value="ALL">All statuses</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option></select><select aria-label="Sort customers" className={`${input} mt-0 w-full min-w-0`} value={sort} onChange={e => setSort(e.target.value as typeof sort)}><option value="name">Sort: Name</option><option value="code">Sort: Code</option><option value="status">Sort: Status</option><option value="created_at">Sort: Newest</option></select></div>
      <div className="overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Code</th><th className="px-4 py-3">Contact</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{visible.map(c => <tr key={c.id} className="hover:bg-slate-50"><td className="px-4 py-4"><p className="font-semibold text-slate-900">{c.display_name || `${c.first_name} ${c.last_name || ''}`}</p><p className="mt-1 text-xs text-slate-500">{c.gender || 'Gender not specified'}{c.date_of_birth ? ` · DOB ${c.date_of_birth}` : ''}</p></td><td className="px-4 py-4 font-mono text-xs">{c.customer_code}</td><td className="px-4 py-4"><p>{c.phone || '—'}</p><p className="mt-1 text-xs text-slate-500">{c.email || '—'}</p></td><td className="px-4 py-4"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${c.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{c.status}</span></td><td className="px-4 py-4"><div className="flex justify-end gap-2"><button className={secondary} onClick={() => openEdit(c)}>View / Edit</button><button className={secondary} disabled={busy} onClick={() => void toggleStatus(c)}>{c.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button></div></td></tr>)}{!loading && !visible.length && <tr><td colSpan={5} className="px-4 py-12 text-center text-slate-500">No customers found. Try changing your search or add a customer.</td></tr>}</tbody></table></div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 text-sm text-slate-500"><span>{loading ? 'Loading customers…' : `${filtered.length ? (page - 1) * pageSize + 1 : 0}–${Math.min(page * pageSize, filtered.length)} of ${filtered.length} customers`}</span><div className="flex items-center gap-2"><label htmlFor="customer-page-size">Rows</label><select id="customer-page-size" className="rounded-lg border border-slate-200 px-2 py-1" value={pageSize} onChange={e => { setPageSize(Number(e.target.value)); setPage(1) }}><option value={10}>10</option><option value={25}>25</option><option value={50}>50</option></select><button className={secondary} disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page} of {totalPages}</span><button className={secondary} disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}>Next</button></div></div>
    </section>
    {modal && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 sm:p-6" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget && !busy) setModal(false) }}><section role="dialog" aria-modal="true" aria-labelledby="customer-modal-title" className="flex max-h-[94vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"><header className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><div><h3 id="customer-modal-title" className="text-lg font-bold text-slate-900">{editing ? 'Edit Customer' : 'Add Customer'}</h3><p className="mt-1 text-sm text-slate-500">Customer details and contact information.</p></div><button type="button" className={secondary} onClick={() => setModal(false)} disabled={busy}>Close</button></header><form onSubmit={submit} className="grid min-h-0 flex-1 md:grid-cols-[175px_minmax(0,1fr)]"><nav aria-label="Customer form sections" className="flex gap-2 overflow-x-auto border-b border-slate-100 bg-slate-50 p-3 md:flex-col md:border-b-0 md:border-r"><span className="rounded-lg bg-white px-3 py-2 text-sm font-semibold text-indigo-700">General Information</span><span className="rounded-lg px-3 py-2 text-sm text-slate-600">Contact Information</span><span className="rounded-lg px-3 py-2 text-sm text-slate-600">Notes</span></nav><div className="min-h-0 space-y-5 overflow-y-auto p-5">{error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}<div className="grid gap-4 sm:grid-cols-2"><label className="block text-sm font-medium">Customer Code<input required maxLength={50} className={input} value={form.customer_code} onChange={e => setForm(f => ({ ...f, customer_code: e.target.value.toUpperCase() }))} placeholder="e.g. CUST-0001"/></label><label className="block text-sm font-medium">Display Name<input maxLength={200} className={input} value={form.display_name || ''} onChange={e => setForm(f => ({ ...f, display_name: e.target.value }))} placeholder="Optional preferred name"/></label><label className="block text-sm font-medium">First Name<input required maxLength={100} className={input} value={form.first_name} onChange={e => setForm(f => ({ ...f, first_name: e.target.value }))}/></label><label className="block text-sm font-medium">Last Name<input maxLength={100} className={input} value={form.last_name || ''} onChange={e => setForm(f => ({ ...f, last_name: e.target.value }))}/></label><label className="block text-sm font-medium">Date of Birth<input type="date" className={input} value={form.date_of_birth || ''} onChange={e => setForm(f => ({ ...f, date_of_birth: e.target.value }))}/></label><label className="block text-sm font-medium">Gender<select className={input} value={form.gender || ''} onChange={e => setForm(f => ({ ...f, gender: e.target.value }))}><option value="">Not specified</option><option>Female</option><option>Male</option><option>Non-binary</option><option>Prefer not to say</option></select></label></div><div className="grid gap-4 sm:grid-cols-2"><label className="block text-sm font-medium">Phone<input type="tel" maxLength={40} className={input} value={form.phone || ''} onChange={e => setForm(f => ({ ...f, phone: e.target.value }))}/></label><label className="block text-sm font-medium">Email<input type="email" maxLength={255} className={input} value={form.email || ''} onChange={e => setForm(f => ({ ...f, email: e.target.value }))}/></label></div><label className="block text-sm font-medium">Customer Notes<textarea rows={4} maxLength={4000} className={input} value={form.notes || ''} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))}/></label><div className="flex justify-end gap-2 border-t border-slate-100 pt-4"><button type="button" className={secondary} onClick={() => setModal(false)} disabled={busy}>Cancel</button><button className={primary} disabled={busy}>{busy ? 'Saving…' : 'Save Customer'}</button></div></div></form></section></div>}
  </div>
}
