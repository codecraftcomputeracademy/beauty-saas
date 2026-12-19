import { useState, type FormEvent } from 'react'
import { apiRequest, type Customer } from '../../lib/api'
import { useAuth } from '../auth/AuthContext'
import { CustomerPicker, Dialog, Feedback, Pager, input, primary, secondary, messageOf, usePage } from './customerUi'

type Lead = { id: string; lead_code: string; full_name: string; phone: string | null; email: string | null; source: string | null; service_interest: string | null; status: string; follow_up_date: string | null; notes: string | null; customer_id: string | null; updated_at: string; conversion_review_required: boolean }
type LeadForm = Omit<Lead, 'id' | 'customer_id' | 'updated_at' | 'conversion_review_required'>
const empty: LeadForm = { lead_code: '', full_name: '', phone: '', email: '', source: 'Walk-in', service_interest: '', status: 'NEW', follow_up_date: '', notes: '' }
const labels: Record<string, string> = { NEW: 'New', CONTACTED: 'Contacted', FOLLOW_UP_REQUIRED: 'Follow-up required', CONVERTED: 'Converted', LOST: 'Lost' }
export default function LeadsPage({ permissions = [], customerPermissions = [], onCustomer }: { permissions?: string[]; customerPermissions?: string[]; onCustomer?: (id: string) => void }) {
  const token = useAuth().session?.access_token || ''
  const canUpdate = permissions.includes('LEAD_UPDATE'), canCreate = permissions.includes('LEAD_CREATE')
  const canLink = customerPermissions.includes('CUSTOMER_VIEW'), canNewCustomer = customerPermissions.includes('CUSTOMER_CREATE')
  const [query, setQuery] = useState(''), [filter, setFilter] = useState('ALL'), [page, setPage] = useState(1), [refresh, setRefresh] = useState(0)
  const [form, setForm] = useState<LeadForm>(empty), [editing, setEditing] = useState<Lead | null>(null), [modal, setModal] = useState(false)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [convert, setConvert] = useState<Lead | null>(null), [mode, setMode] = useState<'EXISTING' | 'NEW'>('EXISTING')
  const [target, setTarget] = useState<Customer | null>(null), [code, setCode] = useState(''), [shared, setShared] = useState(false)
  const q = new URLSearchParams({ q: query, include_total: 'true', offset: String((page - 1) * 25), limit: '25' })
  if (filter !== 'ALL') q.set('status', filter)
  const { data, loading, error: loadError } = usePage<Lead>(token, '/leads?' + q, refresh)
  function edit(x: Lead) {
    setEditing(x); setForm({ lead_code: x.lead_code, full_name: x.full_name, phone: x.phone || '', email: x.email || '', source: x.source || '', service_interest: x.service_interest || '', status: x.status, follow_up_date: x.follow_up_date || '', notes: x.notes || '' }); setError(''); setModal(true)
  }
  async function save(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const body = { ...form, phone: form.phone || null, email: form.email || null, follow_up_date: form.follow_up_date || null, expected_updated_at: editing?.updated_at }
      await apiRequest(editing ? '/leads/' + editing.id : '/leads', { token, method: editing ? 'PATCH' : 'POST', body })
      setModal(false); setNotice('Lead saved.'); setRefresh(x => x + 1)
    } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  async function convertLead(e: FormEvent) {
    e.preventDefault(); if (!convert) return
    setBusy(true); setError('')
    try {
      await apiRequest('/leads/' + convert.id + '/convert', { token, method: 'POST', body: { expected_updated_at: convert.updated_at, ...(mode === 'EXISTING' ? { existing_customer_id: target?.id } : { customer_code: code, allow_shared_contact: shared }) } })
      setConvert(null); setNotice('Lead converted. The linked customer can be opened from the list.'); setRefresh(x => x + 1)
    } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  return <div className="space-y-4"><header className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold">Leads & Enquiries</h2><p className="text-sm text-slate-500">Review follow-ups and link qualified enquiries to customers.</p></div>{canCreate && <button className={primary} onClick={() => { setEditing(null); setForm({ ...empty, lead_code: 'LEAD-' + crypto.randomUUID().slice(0, 8).toUpperCase() }); setError(''); setModal(true) }}>+ Add Lead</button>}</header>
    {!modal && !convert && <Feedback error={error || loadError} notice={notice} />}
    <section className="overflow-hidden rounded-2xl border bg-white"><div className="flex flex-wrap gap-3 p-4"><input aria-label="Search leads" className={input + ' min-w-48 flex-1'} placeholder="Name, phone, source or service…" value={query} onChange={e => { setQuery(e.target.value); setPage(1) }} /><select aria-label="Filter lead status" className={input + ' sm:w-52'} value={filter} onChange={e => { setFilter(e.target.value); setPage(1) }}><option value="ALL">All statuses</option>{Object.entries(labels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
      <div className="max-h-[60vh] overflow-auto"><table className="w-full min-w-[820px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{['Lead', 'Contact', 'Interest / Source', 'Follow-up', 'Status', 'Actions'].map(x => <th className="p-3" key={x}>{x}</th>)}</tr></thead><tbody className="divide-y">
        {!loading && !loadError && data.items.map(x => <tr key={x.id}><td className="p-3 font-medium">{x.full_name}<p className="text-xs text-slate-500">{x.lead_code}</p></td><td className="p-3">{x.phone}<p>{x.email}</p></td><td className="p-3">{x.service_interest}<p className="text-xs">{x.source}</p></td><td className="p-3">{x.follow_up_date || '—'}</td><td className="p-3">{x.conversion_review_required ? 'Conversion needs review' : labels[x.status]}</td><td className="p-3"><div className="flex gap-2">
          {canUpdate && !x.customer_id && x.status !== 'CONVERTED' && <button className={secondary} onClick={() => edit(x)}>Edit</button>}
          {canUpdate && (canLink || canNewCustomer) && !x.customer_id && x.status !== 'LOST' && <button className={secondary} onClick={() => { setConvert(x); setMode(canLink ? 'EXISTING' : 'NEW'); setTarget(null); setCode('C-' + crypto.randomUUID().slice(0, 8).toUpperCase()); setShared(false); setError('') }}>{x.conversion_review_required ? 'Resolve conversion' : 'Convert'}</button>}
          {canLink && x.customer_id && onCustomer && <button className={secondary} onClick={() => onCustomer(x.customer_id!)}>Open customer</button>}
        </div></td></tr>)}
        {loading && <tr><td colSpan={6} className="p-8 text-center">Loading leads…</td></tr>}
        {!loading && !loadError && !data.total && <tr><td colSpan={6} className="p-8 text-center">No matching leads.</td></tr>}
      </tbody></table></div><Pager page={page} total={data.total} loading={loading} onChange={setPage} />{loadError && <button className={secondary} onClick={() => setRefresh(x => x + 1)}>Retry</button>}
    </section>
    {modal && <Dialog title={editing ? 'Edit Lead' : 'Add Lead'} close={() => setModal(false)} busy={busy}><Feedback error={error} />
      {editing && <p className="text-xs text-slate-500">If this lead changed elsewhere, close this draft and reload the list to review the current record before saving.</p>}
      <form className="space-y-4" onSubmit={save}><div className="grid gap-4 sm:grid-cols-2">{([['lead_code', 'Lead code', 50], ['full_name', 'Full name', 200], ['phone', 'Mobile number', 40], ['email', 'Email address', 255], ['source', 'Source', 80], ['service_interest', 'Service of interest', 200]] as const).map(([k, label, max]) => <label className="space-y-1 text-sm" key={k}>{label}<input className={input} maxLength={max} required={k === 'lead_code' || k === 'full_name'} type={k === 'email' ? 'email' : 'text'} value={form[k] || ''} onChange={e => setForm(f => ({ ...f, [k]: e.target.value }))} /></label>)}
        <label className="space-y-1 text-sm">Status<select aria-label="Status" className={input} value={form.status} onChange={e => setForm(f => ({ ...f, status: e.target.value }))}>{Object.entries(labels).filter(([k]) => k !== 'CONVERTED').map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="space-y-1 text-sm">Follow-up date<input className={input} type="date" required={form.status === 'FOLLOW_UP_REQUIRED'} value={form.follow_up_date || ''} onChange={e => setForm(f => ({ ...f, follow_up_date: e.target.value }))} /></label>
      </div><label className="block space-y-1 text-sm">Notes<textarea className={input} maxLength={4000} value={form.notes || ''} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))} /></label><button className={primary} disabled={busy}>Save lead</button></form>
    </Dialog>}
    {convert && <Dialog title="Convert lead to customer" close={() => setConvert(null)} busy={busy}><Feedback error={error} /><p className="text-sm">{convert.full_name} · {convert.phone || convert.email || 'No contact recorded'}</p><form className="space-y-4" onSubmit={convertLead}>
      <label className="block space-y-1 text-sm">Conversion mode<select aria-label="Conversion mode" className={input} value={mode} onChange={e => setMode(e.target.value as typeof mode)}>{canLink && <option value="EXISTING">Link an existing customer</option>}{canNewCustomer && <option value="NEW">Create a new customer</option>}</select></label>
      {mode === 'EXISTING' ? <><CustomerPicker token={token} selected={target} onSelect={setTarget} disabled={busy} /><p className="text-sm text-slate-500">Linkage preserves the existing customer's profile, contact preferences and history.</p></> : <>
        <label className="block space-y-1 text-sm">Customer code<input required maxLength={50} className={input} value={code} onChange={e => setCode(e.target.value.toUpperCase())} /></label>
        <p className="text-sm text-slate-500">Name and contact details will be copied from this lead. Existing matching contacts require review.</p>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={shared} onChange={e => setShared(e.target.checked)} />I reviewed the matching contact and confirm this is a separate person sharing it.</label>
      </>}
      <button className={primary} disabled={busy || (mode === 'EXISTING' && !target)}>{mode === 'EXISTING' ? 'Link customer and convert' : 'Create customer and convert'}</button>
    </form></Dialog>}
  </div>
}
