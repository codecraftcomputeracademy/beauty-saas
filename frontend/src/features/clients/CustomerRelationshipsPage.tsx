import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { apiRequest, ApiRequestError, getCustomers, type Customer } from '../../lib/api'
import { useAuth } from '../auth/AuthContext'

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
const messageOf = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'

type RelationshipType = { id: string; code: string; name: string; description: string | null; status: boolean }
type Relationship = { id: string; customer_id: string; customer_name: string; related_customer_id: string; related_customer_name: string; relationship_type_id: string; relationship_type_name: string; status: string }

export default function CustomerRelationshipsPage() {
  const { session } = useAuth()
  const token = session?.access_token || ''
  const [customers, setCustomers] = useState<Customer[]>([])
  const [types, setTypes] = useState<RelationshipType[]>([])
  const [relationships, setRelationships] = useState<Relationship[]>([])
  const [typeForm, setTypeForm] = useState({ code: '', name: '', description: '' })
  const [relationForm, setRelationForm] = useState({ customer_id: '', related_customer_id: '', relationship_type_id: '' })
  const [editingType, setEditingType] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function reload() {
    if (!token) return
    setLoading(true)
    try {
      const [c, t, r] = await Promise.all([
        getCustomers(token),
        apiRequest<RelationshipType[]>('/customer-relationships/types', { token }),
        apiRequest<Relationship[]>('/customer-relationships', { token }),
      ])
      setCustomers(c.filter(x => x.status === 'ACTIVE'))
      setTypes(t)
      setRelationships(r)
      setError('')
    } catch (e) { setError(messageOf(e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void reload() }, [token])
  const activeTypes = useMemo(() => types.filter(t => t.status), [types])
  const visibleRelationships = useMemo(() => relationships.filter(r => `${r.customer_name} ${r.related_customer_name} ${r.relationship_type_name}`.toLowerCase().includes(query.toLowerCase().trim())), [relationships, query])

  async function saveType(e: FormEvent) {
    e.preventDefault(); if (!token) return
    setBusy(true); setError(''); setNotice('')
    try {
      const payload = { ...typeForm, code: typeForm.code.trim().toUpperCase(), name: typeForm.name.trim(), description: typeForm.description.trim() || null }
      if (editingType) await apiRequest(`/customer-relationships/types/${editingType}`, { method: 'PATCH', token, body: payload })
      else await apiRequest('/customer-relationships/types', { method: 'POST', token, body: payload })
      setTypeForm({ code: '', name: '', description: '' }); setEditingType(null); setNotice(`Relationship type ${editingType ? 'updated' : 'created'}.`); await reload()
    } catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }
  async function addRelationship(e: FormEvent) {
    e.preventDefault(); if (!token) return
    if (relationForm.customer_id === relationForm.related_customer_id) { setError('Choose two different customers.'); return }
    setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest('/customer-relationships', { method: 'POST', token, body: relationForm })
      setRelationForm(f => ({ ...f, customer_id: '', related_customer_id: '' })); setNotice('Customer relationship added.'); await reload()
    } catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }
  async function toggleRelationship(r: Relationship) {
    setBusy(true); setError(''); setNotice('')
    try { await apiRequest(`/customer-relationships/${r.id}/status`, { method: 'PATCH', token, body: { status: r.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' } }); setNotice('Relationship status updated.'); await reload() }
    catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }
  function customerName(c: Customer) { return c.display_name || `${c.first_name} ${c.last_name || ''}`.trim() }

  return <div className="space-y-5">
    <div><h2 className="text-lg font-bold text-slate-900">Customer Groups & Relationships</h2><p className="mt-1 text-sm text-slate-500">Define relationship types and connect related customer records, such as family members or partners.</p></div>
    {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}
    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
    <div className="grid gap-5 xl:grid-cols-[minmax(300px,.85fr)_minmax(0,1.4fr)]">
      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="font-bold text-slate-900">Relationship Types</h3><p className="mt-1 text-xs leading-5 text-slate-500">Create organisation-specific labels. No default types are inserted automatically.</p>
        <form onSubmit={saveType} className="mt-4 space-y-3"><label className="block text-sm font-medium">Code<input required maxLength={50} className={input} value={typeForm.code} onChange={e => setTypeForm(f => ({ ...f, code: e.target.value.toUpperCase() }))} placeholder="e.g. FAMILY" /></label><label className="block text-sm font-medium">Name<input required maxLength={100} className={input} value={typeForm.name} onChange={e => setTypeForm(f => ({ ...f, name: e.target.value }))} placeholder="e.g. Family member" /></label><label className="block text-sm font-medium">Description<input maxLength={1000} className={input} value={typeForm.description} onChange={e => setTypeForm(f => ({ ...f, description: e.target.value }))} /></label><div className="flex gap-2"><button className={primary} disabled={busy}>{editingType ? 'Update Type' : 'Add Type'}</button>{editingType && <button type="button" className={secondary} onClick={() => { setEditingType(null); setTypeForm({ code: '', name: '', description: '' }) }}>Cancel</button>}</div></form>
        <div className="mt-5 space-y-2">{types.map(t => <div key={t.id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 p-3"><div className="min-w-0"><p className="text-sm font-semibold text-slate-800">{t.name} <span className="ml-1 font-mono text-xs text-slate-400">{t.code}</span></p>{t.description && <p className="mt-1 text-xs text-slate-500">{t.description}</p>}</div><button className={secondary} onClick={() => { setEditingType(t.id); setTypeForm({ code: t.code, name: t.name, description: t.description || '' }) }}>Edit</button></div>)}{!types.length && !loading && <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-500">No relationship types yet. Add one above to get started.</p>}</div>
      </section>
      <div className="space-y-5">
        <section className="rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">Link Customers</h3><form onSubmit={addRelationship} className="mt-4 grid gap-3 sm:grid-cols-2"><label className="block text-sm font-medium">Customer<select required className={input} value={relationForm.customer_id} onChange={e => setRelationForm(f => ({ ...f, customer_id: e.target.value }))}><option value="">Select customer</option>{customers.map(c => <option key={c.id} value={c.id}>{customerName(c)} · {c.customer_code}</option>)}</select></label><label className="block text-sm font-medium">Related Customer<select required className={input} value={relationForm.related_customer_id} onChange={e => setRelationForm(f => ({ ...f, related_customer_id: e.target.value }))}><option value="">Select related customer</option>{customers.map(c => <option key={c.id} value={c.id}>{customerName(c)} · {c.customer_code}</option>)}</select></label><label className="block text-sm font-medium sm:col-span-2">Relationship Type<select required className={input} value={relationForm.relationship_type_id} onChange={e => setRelationForm(f => ({ ...f, relationship_type_id: e.target.value }))}><option value="">Select relationship type</option>{activeTypes.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label><div className="sm:col-span-2"><button className={primary} disabled={busy || !customers.length || !activeTypes.length}>Add Relationship</button></div></form>{!customers.length && <p className="mt-3 text-xs text-amber-700">Add active customer records before creating relationships.</p>}</section>
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(220px,320px)] sm:items-center"><div><h3 className="font-bold text-slate-900">Customer Relationships</h3><p className="mt-1 text-xs text-slate-500">Relationships are organisation-scoped.</p></div><input aria-label="Search relationships" className={`${input} mt-0 w-full min-w-0`} placeholder="Search names or type…" value={query} onChange={e => setQuery(e.target.value)} /></div><div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Relationship</th><th className="px-4 py-3">Related Customer</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Action</th></tr></thead><tbody className="divide-y divide-slate-100">{visibleRelationships.map(r => <tr key={r.id}><td className="px-4 py-3 font-medium">{r.customer_name}</td><td className="px-4 py-3">{r.relationship_type_name}</td><td className="px-4 py-3">{r.related_customer_name}</td><td className="px-4 py-3"><span className={r.status === 'ACTIVE' ? 'rounded-full bg-emerald-50 px-2 py-1 text-xs text-emerald-700' : 'rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-500'}>{r.status}</span></td><td className="px-4 py-3 text-right"><button className={secondary} disabled={busy} onClick={() => void toggleRelationship(r)}>{r.status === 'ACTIVE' ? 'Deactivate' : 'Reactivate'}</button></td></tr>)}{!loading && !visibleRelationships.length && <tr><td colSpan={5} className="px-4 py-10 text-center text-slate-500">No customer relationships found.</td></tr>}</tbody></table></div></section>
      </div>
    </div>
  </div>
}
