import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { apiRequest, ApiRequestError, type Customer } from '../../lib/api'
import { CustomerPicker, Pager, usePage } from './customerUi'
import { useAuth } from '../auth/AuthContext'

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
const messageOf = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'

type RelationshipType = { id: string; code: string; name: string; description: string | null; status: boolean }
type Relationship = { id: string; customer_id: string; customer_name: string; related_customer_id: string; related_customer_name: string; relationship_type_id: string; relationship_type_name: string; status: string }

export default function CustomerRelationshipsPage({ canManage = false, canViewCustomers = false }: { canManage?: boolean; canViewCustomers?: boolean }) {
  const { session } = useAuth()
  const token = session?.access_token || ''
  const [source, setSource] = useState<Customer | null>(null)
  const [target, setTarget] = useState<Customer | null>(null)
  const [types, setTypes] = useState<RelationshipType[]>([])
  const [page, setPage] = useState(1)
  const [refresh, setRefresh] = useState(0)
  const [typeForm, setTypeForm] = useState({ code: '', name: '', description: '' })
  const [relationForm, setRelationForm] = useState({ customer_id: '', related_customer_id: '', relationship_type_id: '' })
  const [editingType, setEditingType] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const { data: relationships, loading: relationshipsLoading, error: relationshipError } = usePage<Relationship>(token, '/customer-relationships?' + new URLSearchParams({ include_total: 'true', q: query, offset: String((page - 1) * 25), limit: '25' }), refresh)

  async function reload() {
    if (!token) return
    setLoading(true)
    try {
      const t = await apiRequest<RelationshipType[]>('/customer-relationships/types', { token })
      setTypes(t)
      setRefresh(x => x + 1)
      setError('')
    } catch (e) { setError(messageOf(e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void reload() }, [token])
  const activeTypes = useMemo(() => types.filter(t => t.status), [types])
  const visibleRelationships = relationshipsLoading || relationshipError ? [] : relationships.items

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
      setSource(null); setTarget(null); setRelationForm(f => ({ ...f, customer_id: '', related_customer_id: '' })); setNotice('Customer relationship added.'); await reload()
    } catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }
  async function toggleRelationship(r: Relationship) {
    setBusy(true); setError(''); setNotice('')
    try { await apiRequest(`/customer-relationships/${r.id}/status`, { method: 'PATCH', token, body: { status: r.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' } }); setNotice('Relationship status updated.'); await reload() }
    catch (e) { setError(messageOf(e)) }
    finally { setBusy(false) }
  }


  return <div className="space-y-5">
    <div><h2 className="text-lg font-bold text-slate-900">Customer Groups & Relationships</h2><p className="mt-1 text-sm text-slate-500">Define relationship types and connect related customer records, such as family members or partners.</p></div>
    {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}
    {(error || relationshipError) && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error || relationshipError}</div>}
    <div className="grid gap-5 xl:grid-cols-[minmax(300px,.85fr)_minmax(0,1.4fr)]">
      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="font-bold text-slate-900">Relationship Types</h3><p className="mt-1 text-xs leading-5 text-slate-500">Create organisation-specific labels. No default types are inserted automatically.</p>
        {canManage && <form onSubmit={saveType} className="mt-4 space-y-3"><label className="block text-sm font-medium">Code<input required maxLength={50} className={input} value={typeForm.code} onChange={e => setTypeForm(f => ({ ...f, code: e.target.value.toUpperCase() }))} placeholder="e.g. FAMILY" /></label><label className="block text-sm font-medium">Name<input required maxLength={100} className={input} value={typeForm.name} onChange={e => setTypeForm(f => ({ ...f, name: e.target.value }))} placeholder="e.g. Family member" /></label><label className="block text-sm font-medium">Description<input maxLength={1000} className={input} value={typeForm.description} onChange={e => setTypeForm(f => ({ ...f, description: e.target.value }))} /></label><div className="flex gap-2"><button className={primary} disabled={busy}>{editingType ? 'Update Type' : 'Add Type'}</button>{editingType && <button type="button" className={secondary} onClick={() => { setEditingType(null); setTypeForm({ code: '', name: '', description: '' }) }}>Cancel</button>}</div></form>}
        <div className="mt-5 space-y-2">{types.map(t => <div key={t.id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 p-3"><div className="min-w-0"><p className="text-sm font-semibold text-slate-800">{t.name} <span className="ml-1 font-mono text-xs text-slate-400">{t.code}</span></p>{t.description && <p className="mt-1 text-xs text-slate-500">{t.description}</p>}</div>{canManage && <button className={secondary} onClick={() => { setEditingType(t.id); setTypeForm({ code: t.code, name: t.name, description: t.description || '' }) }}>Edit</button>}</div>)}{!types.length && !loading && <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-500">No relationship types yet. Add one above to get started.</p>}</div>
      </section>
      <div className="space-y-5">
        {canManage && canViewCustomers && <section className="rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold">Link Customers</h3>
          <form onSubmit={addRelationship} className="mt-4 space-y-3">
            <CustomerPicker token={token} selected={source} excludeId={target?.id} onSelect={c => { setSource(c); setRelationForm(f => ({ ...f, customer_id: c?.id || '' })) }} />
            <CustomerPicker token={token} selected={target} excludeId={source?.id} label="Related customer" onSelect={c => { setTarget(c); setRelationForm(f => ({ ...f, related_customer_id: c?.id || '' })) }} />
            <label className="block text-sm">Relationship type<select required className={input} value={relationForm.relationship_type_id} onChange={e => setRelationForm(f => ({ ...f, relationship_type_id: e.target.value }))}><option value="">Select type</option>{activeTypes.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>
            <button className={primary} disabled={busy || !source || !target || !activeTypes.length}>Add Relationship</button>
          </form></section>}

        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(220px,320px)] sm:items-center"><div><h3 className="font-bold text-slate-900">Customer Relationships</h3><p className="mt-1 text-xs text-slate-500">Relationships are organisation-scoped.</p></div><input aria-label="Search relationships" className={`${input} mt-0 w-full min-w-0`} placeholder="Search names or type…" value={query} onChange={e => { setQuery(e.target.value); setPage(1) }} /></div><div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Relationship</th><th className="px-4 py-3">Related Customer</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Action</th></tr></thead><tbody className="divide-y divide-slate-100">{visibleRelationships.map(r => <tr key={r.id}><td className="px-4 py-3 font-medium">{r.customer_name}</td><td className="px-4 py-3">{r.relationship_type_name}</td><td className="px-4 py-3">{r.related_customer_name}</td><td className="px-4 py-3"><span className={r.status === 'ACTIVE' ? 'rounded-full bg-emerald-50 px-2 py-1 text-xs text-emerald-700' : 'rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-500'}>{r.status}</span></td><td className="px-4 py-3 text-right">{canManage && <button className={secondary} disabled={busy} onClick={() => void toggleRelationship(r)}>{r.status === 'ACTIVE' ? 'Deactivate' : 'Reactivate'}</button>}</td></tr>)}{!relationshipsLoading && !relationshipError && !visibleRelationships.length && <tr><td colSpan={5} className="px-4 py-10 text-center text-slate-500">No customer relationships found.</td></tr>}</tbody></table></div><Pager page={page} total={relationships.total} loading={relationshipsLoading} onChange={setPage} /></section>
      </div>
    </div>
  </div>
}
