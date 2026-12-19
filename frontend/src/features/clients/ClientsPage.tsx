import { useEffect, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import { apiRequest, createCustomer, setCustomerStatus, updateCustomer, type Customer, type CustomerInput } from '../../lib/api'
import { CustomerWorkspace } from './CustomerWorkspace'
import { Dialog, Feedback, Pager, customerName, input, primary, secondary, messageOf, usePage } from './customerUi'

const empty: CustomerInput = { customer_code: '', first_name: '', last_name: '', display_name: '', phone: '', email: '', date_of_birth: '', gender: '', notes: '', allow_shared_contact: false }
export type CustomerActions = {
  canManageAccess?: boolean; canRecoverAccess?: boolean;
  canViewBenefits?: boolean; permissions?: string[]; canMerge?: boolean; initialCustomerId?: string;
  allows?: (code: string, branch: string) => boolean;
  onRebook?: (customer: string, branch: string, visit: string) => void;
  onInvoice?: (invoice: string, branch: string) => void;
}
export default function ClientsPage({ permissions = [], canMerge = false, canViewBenefits = false, canManageAccess = false, canRecoverAccess = false, initialCustomerId, allows, onRebook, onInvoice }: CustomerActions) {
  const { session } = useAuth(); const token = session?.access_token || ''
  const canCreate = permissions.includes('CUSTOMER_CREATE'), canUpdate = permissions.includes('CUSTOMER_UPDATE')
  const [query, setQuery] = useState(''), [status, setStatus] = useState('ALL'), [sort, setSort] = useState('name')
  const [page, setPage] = useState(1), [refresh, setRefresh] = useState(0)
  const [workspace, setWorkspace] = useState<string | null>(initialCustomerId || null)
  const [editing, setEditing] = useState<Customer | null>(null), [modal, setModal] = useState(false)
  const [form, setForm] = useState<CustomerInput>(empty), [busy, setBusy] = useState(false)
  const [error, setError] = useState(''), [notice, setNotice] = useState('')
  const params = new URLSearchParams({ include_total: 'true', offset: String((page - 1) * 25), limit: '25', sort, q: query })
  if (status !== 'ALL') params.set('status', status)
  const { data, loading, error: loadError } = usePage<Customer>(token, '/customers?' + params, refresh)
  const [matches, setMatches] = useState<{ id: string; customer_code: string; display_name: string }[]>([])
  useEffect(() => {
    let active = true
    setMatches([])
    if (!modal || (!form.phone && !form.email)) return
    const timer = window.setTimeout(() => {
      const q = new URLSearchParams({ phone: form.phone || '', email: form.email || '' })
      if (editing) q.set('exclude_id', editing.id)
      apiRequest<typeof matches>('/customers/matches?' + q, { token }).then(x => { if (active) setMatches(x) }).catch(() => { /* Save performs authoritative validation. */ })
    }, 350)
    return () => { active = false; window.clearTimeout(timer) }
  }, [modal, form.phone, form.email, editing?.id, token])
  function edit(c: Customer) {
    setEditing(c); setForm({ ...c, allow_shared_contact: false, expected_updated_at: c.updated_at }); setError(''); setModal(true)
  }
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    const payload: CustomerInput = { ...form, customer_code: form.customer_code.trim().toUpperCase(), first_name: form.first_name.trim(),
      date_of_birth: form.date_of_birth || null, gender: form.gender || null, phone: form.phone || null, email: form.email || null }
    try {
      const saved = editing ? await updateCustomer(token, editing.id, payload) : await createCustomer(token, payload)
      setModal(false); setWorkspace(saved.id); setNotice(editing ? 'Customer updated.' : 'Customer created.'); setRefresh(x => x + 1)
    } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  async function statusChange(c: Customer) {
    setBusy(true); setError('')
    try { await setCustomerStatus(token, c.id, c.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE', c.updated_at); setRefresh(x => x + 1); setNotice('Customer status updated.') }
    catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  return <div className="space-y-4">
    <header className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold">Customers</h2><p className="text-sm text-slate-500">Profiles, visit history and contact preferences.</p></div>
      {canCreate && <button className={primary} onClick={() => { setEditing(null); setForm({ ...empty, customer_code: 'C-' + crypto.randomUUID().slice(0, 8).toUpperCase() }); setError(''); setModal(true) }}>+ Add Customer</button>}
    </header>
    {!modal && !workspace && <Feedback error={error || loadError} notice={notice} />}
    <section className="overflow-hidden rounded-2xl border bg-white">
      <div className="flex flex-wrap gap-3 p-4">
        <input aria-label="Search customers" className={input + ' min-w-48 flex-1'} placeholder="Name, code, phone or email…" value={query} onChange={e => { setQuery(e.target.value); setPage(1) }} />
        <select aria-label="Filter customer status" className={input + ' sm:w-40'} value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}><option value="ALL">All statuses</option><option>ACTIVE</option><option>INACTIVE</option></select>
        <select aria-label="Sort customers" className={input + ' sm:w-40'} value={sort} onChange={e => { setSort(e.target.value); setPage(1) }}><option value="name">Name</option><option value="code">Code</option><option value="status">Status</option><option value="created_at">Newest</option></select>
      </div>
      <div className="max-h-[60vh] overflow-auto"><table className="w-full min-w-[680px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{['Customer', 'Contact', 'Status', 'Actions'].map(x => <th className="p-3" key={x}>{x}</th>)}</tr></thead>
        <tbody className="divide-y">{!loading && !loadError && data.items.map(c => <tr key={c.id}><td className="p-3"><p className="font-semibold">{customerName(c)}</p><small>{c.customer_code}</small></td><td className="p-3">{c.phone || '—'}<p>{c.email}</p></td><td className="p-3">{c.merged_into_customer_id ? 'Merged · retained alias' : c.status}</td><td className="p-3"><div className="flex gap-2">
          <button className={secondary} onClick={() => { setError(''); setWorkspace(c.id) }}>Open customer</button>
          {canUpdate && !c.merged_into_customer_id && <button className={secondary} disabled={busy} onClick={() => void statusChange(c)}>{c.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button>}
        </div></td></tr>)}
        {loading && <tr><td colSpan={4} className="p-8 text-center">Loading customers…</td></tr>}
        {!loading && !loadError && !data.total && <tr><td colSpan={4} className="p-8 text-center">No matching customers.</td></tr>}
        {loadError && <tr><td colSpan={4} className="p-4"><Feedback error={loadError} /><button className={secondary} onClick={() => setRefresh(x => x + 1)}>Retry</button></td></tr>}
        </tbody></table></div><Pager page={page} total={data.total} loading={loading} onChange={setPage} />
    </section>
    {workspace && !modal && <CustomerWorkspace key={workspace + ':' + refresh} id={workspace} token={token} canManageAccess={canManageAccess} canRecoverAccess={canRecoverAccess} canViewBenefits={canViewBenefits} canUpdate={canUpdate} canMerge={canMerge} allows={allows} onRebook={onRebook} onInvoice={onInvoice}
      close={() => setWorkspace(null)} onEdit={edit} onOpen={setWorkspace} onChanged={() => setRefresh(x => x + 1)} />}
    {modal && <Dialog title={editing ? 'Edit Customer' : 'Add Customer'} close={() => setModal(false)} busy={busy}><Feedback error={error} />
      {editing && <button className={secondary} disabled={busy} onClick={() => void apiRequest<Customer>('/customers/' + editing.id, { token }).then(edit).catch(e => setError(messageOf(e)))}>Reload latest profile (replace this draft)</button>}
      <form onSubmit={submit} className="space-y-4"><div className="grid gap-4 sm:grid-cols-2">
        {([['customer_code', 'Customer code', 50], ['first_name', 'First name', 100], ['last_name', 'Last name', 100], ['display_name', 'Display name', 200], ['phone', 'Mobile number', 50], ['email', 'Email address', 200]] as const).map(([key, label, max]) => <label key={key} className="space-y-1 text-sm"><span>{label}</span><input className={input} required={key === 'first_name' || key === 'customer_code'} type={key === 'email' ? 'email' : key === 'phone' ? 'tel' : 'text'} maxLength={max} value={form[key] || ''} onChange={e => setForm(f => ({ ...f, [key]: e.target.value, ...(key === 'phone' || key === 'email' ? { allow_shared_contact: false } : {}) }))} /></label>)}
        <label className="space-y-1 text-sm">Date of birth<input type="date" className={input} value={form.date_of_birth || ''} onChange={e => setForm(f => ({ ...f, date_of_birth: e.target.value }))} /></label>
        <label className="space-y-1 text-sm">Gender<select className={input} value={form.gender || ''} onChange={e => setForm(f => ({ ...f, gender: e.target.value }))}><option value="">Not specified</option><option>MALE</option><option>FEMALE</option><option>OTHER</option></select></label>
      </div><label className="block space-y-1 text-sm">Notes<textarea className={input} maxLength={2000} value={form.notes || ''} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))} /></label>
      {matches.length > 0 && <div className="space-y-2 rounded-xl bg-amber-50 p-3 text-sm"><p>This contact is already linked. Review the existing customer before creating another person.</p>{matches.map(m => <button type="button" key={m.id} className={secondary} onClick={() => { setModal(false); setWorkspace(m.id) }}>{m.display_name || m.customer_code} · {m.customer_code}</button>)}</div>}
      <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={!!form.allow_shared_contact} onChange={e => setForm(f => ({ ...f, allow_shared_contact: e.target.checked }))} /><span>I reviewed any matching contacts and confirm this is a separate person sharing the contact (for example, a family member).</span></label>
      <div className="flex justify-end"><button className={primary} disabled={busy}>{busy ? 'Saving…' : 'Save customer'}</button></div>
      </form>
    </Dialog>}
  </div>
}
