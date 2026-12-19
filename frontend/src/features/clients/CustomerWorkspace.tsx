import { CustomerAccessPanel } from '../customerPortal/CustomerAccessPanel'
import { CustomerBenefits } from '../memberships/CustomerBenefits'
import { useEffect, useState, type FormEvent } from 'react'
import { apiRequest, type Customer } from '../../lib/api'
import type { CustomerActions } from './ClientsPage'
import { CustomerPicker, Dialog, Feedback, Pager, customerName, input, primary, secondary, messageOf, usePage } from './customerUi'

type History = { id: string; reference: string; status?: string; occurred_at: string; branch_id?: string; branch_name?: string; currency_code?: string; total_amount?: string; balance_due?: string; reason?: string; source?: string; details?: { fields?: string[]; decision?: string; channel?: string; purpose?: string } }
type Consent = { id: string; contact_point_id: string; purpose: string; channel: string; decision: string; evidence: string; recorded_at: string; revision: number }
type ConsentData = { contacts: { id: string; type: string; value: string }[]; decisions: Consent[]; recent_history: Consent[] }
export function CustomerWorkspace({ id, token, canUpdate, canMerge, canViewBenefits = false, canManageAccess = false, canRecoverAccess = false, close, onEdit, onOpen, onChanged, allows, onRebook, onInvoice }: CustomerActions & {
  id: string; token: string; canUpdate: boolean; close: () => void; onEdit: (c: Customer) => void; onOpen: (id: string) => void; onChanged: () => void
}) {
  const [workspace, setWorkspace] = useState<{ customer: Customer; history_kinds: string[] } | null>(null)
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false), [retry, setRetry] = useState(0)
  const [tab, setTab] = useState('PROFILE'), [kind, setKind] = useState('CHANGES'), [page, setPage] = useState(1)
  const [consents, setConsents] = useState<ConsentData | null>(null), [consentRefresh, setConsentRefresh] = useState(0)
  const [point, setPoint] = useState(''), [purpose, setPurpose] = useState('APPOINTMENT'), [channel, setChannel] = useState('SMS')
  const [decision, setDecision] = useState('DENIED'), [evidence, setEvidence] = useState('')
  const [target, setTarget] = useState<Customer | null>(null), [reason, setReason] = useState(''), [confirmed, setConfirmed] = useState(false)
  const { data: history, loading, error: historyError } = usePage<History>(token, tab === 'HISTORY' ? '/customers/' + id + '/history?' + new URLSearchParams({ kind, offset: String((page - 1) * 25), limit: '25' }) : null)
  useEffect(() => {
    let current = true
    setError('')
    apiRequest<typeof workspace>('/customers/' + id + '/workspace', { token }).then(x => { if (current) setWorkspace(x) }).catch(e => { if (current) setError(messageOf(e)) })
    return () => { current = false }
  }, [id, token, retry])
  useEffect(() => {
    if (tab !== 'CONSENT') return
    let current = true; setConsents(null); setError('')
    apiRequest<ConsentData>('/customers/' + id + '/consents', { token }).then(x => { if (current) { setConsents(x); setPoint(''); setEvidence('') } }).catch(e => { if (current) setError(messageOf(e)) })
    return () => { current = false }
  }, [id, token, tab, consentRefresh])
  const c = workspace?.customer
  const selectedPoint = consents?.contacts.find(x => x.id === point)
  const latest = consents?.decisions.find(x => x.contact_point_id === point && x.purpose === purpose && x.channel === channel)
  async function saveConsent(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest('/customers/' + id + '/consents', { token, method: 'POST', body: { contact_point_id: point, purpose, channel, decision, evidence, expected_event_id: latest?.id || null } })
      setNotice('Contact preference recorded.'); setConsentRefresh(x => x + 1)
    } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }
  async function merge(e: FormEvent) {
    e.preventDefault(); if (!c || !target || !confirmed) return
    setBusy(true); setError('')
    try {
      await apiRequest('/customers/' + id + '/merge', { token, method: 'POST', body: { target_customer_id: target.id, expected_source_updated_at: c.updated_at, expected_target_updated_at: target.updated_at, reason } })
      onOpen(target.id); onChanged()
    } catch (e) { setError(messageOf(e)); setConfirmed(false) } finally { setBusy(false) }
  }
  return <Dialog title={c ? customerName(c) + ' · ' + c.customer_code : 'Customer workspace'} close={close} busy={busy}>
    <Feedback error={error} notice={notice} />
    {!c ? <><p role="status">{error ? 'Customer could not be loaded.' : 'Loading customer…'}</p>{error && <button className={secondary} onClick={() => setRetry(x => x + 1)}>Retry</button>}</> : <>
      {c.merged_into_customer_id && <div className="rounded-xl bg-amber-50 p-3 text-sm">This record is a retained duplicate. <button className={secondary} onClick={() => onOpen(c.merged_into_customer_id!)}>Open retained customer</button></div>}
      <div className="grid gap-4 md:grid-cols-[180px_minmax(0,1fr)]"><nav aria-label="Customer workspace" className="flex gap-2 overflow-x-auto md:flex-col">
        {['PROFILE', 'HISTORY', 'CONSENT', ...((canManageAccess || canRecoverAccess) && !c.merged_into_customer_id ? ['ACCESS'] : []), ...(canViewBenefits?['BENEFITS']:[]), ...(canMerge && !c.merged_into_customer_id ? ['MERGE'] : [])].map(x => <button key={x} className={tab === x ? primary : secondary} onClick={() => { setTab(x); setError(''); setNotice('') }}>{({ ACCESS: 'Customer access', PROFILE: 'Profile', BENEFITS: 'Memberships & packages', HISTORY: 'History', CONSENT: 'Contact preferences', MERGE: 'Resolve duplicate' } as Record<string, string>)[x]}</button>)}
      </nav><section className="min-w-0 space-y-4">
        {tab === 'ACCESS' && <CustomerAccessPanel customerId={c.id} token={token} canManage={canManageAccess} canRecover={canRecoverAccess} />}
        {tab === 'BENEFITS' && canViewBenefits && <CustomerBenefits customer={c} token={token} allows={allows || (()=>false)} onInvoice={onInvoice}/> }
        {tab === 'PROFILE' && <><div className="flex items-center justify-between"><h4 className="font-bold">Customer profile</h4>{canUpdate && !c.merged_into_customer_id && <button className={secondary} onClick={() => onEdit(c)}>Edit profile</button>}</div>
          <dl className="grid gap-4 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-2">{[['Name', [c.first_name, c.last_name].filter(Boolean).join(' ')], ['Display name', c.display_name], ['Mobile', c.phone], ['Email', c.email], ['Date of birth', c.date_of_birth], ['Gender', c.gender], ['Status', c.status]].map(([label, value]) => <div key={label}><dt className="text-slate-500">{label}</dt><dd className="mt-1 break-words font-medium">{value || '—'}</dd></div>)}</dl><p className="whitespace-pre-wrap text-sm">{c.notes || 'No notes recorded.'}</p>
        </>}
        {tab === 'HISTORY' && <><label className="block space-y-1 text-sm">History type<select aria-label="History type" className={input} value={kind} onChange={e => { setKind(e.target.value); setPage(1) }}>{workspace?.history_kinds.map(x => <option key={x}>{x}</option>)}</select></label>
          <p className="text-xs text-slate-500">Visit and invoice history is limited to your permitted branches. Amounts retain their original currency.</p><Feedback error={historyError} />
          {loading ? <p role="status">Loading history…</p> : !historyError && <div className="max-h-[48vh] overflow-auto"><table className="w-full min-w-[560px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{['When / Reference', 'Details', 'Action'].map(x => <th className="p-3" key={x}>{x}</th>)}</tr></thead><tbody className="divide-y">{history.items.map(x => <tr key={x.id}><td className="p-3">{new Date(x.occurred_at).toLocaleString()}<p className="text-xs">{x.reference}</p></td><td className="p-3">{x.branch_name || x.source || x.reason || x.details?.fields?.join(', ')}<p>{x.status || [x.details?.channel, x.details?.purpose, x.details?.decision].filter(Boolean).join(' · ')}</p>{kind === 'INVOICES' && <p>{x.currency_code} {x.total_amount} · Due {x.balance_due}</p>}</td><td className="p-3">
            {kind === 'VISITS' && c.status === 'ACTIVE' && !c.merged_into_customer_id && x.branch_id && allows?.('APPOINTMENT_CREATE', x.branch_id) && onRebook && <button className={secondary} onClick={() => onRebook(c.id, x.branch_id!, x.id)}>Rebook</button>}
            {kind === 'INVOICES' && x.branch_id && onInvoice && <button className={secondary} onClick={() => onInvoice(x.id, x.branch_id!)}>Open invoice</button>}
          </td></tr>)}{!history.total && <tr><td colSpan={3} className="p-6">No recorded history in your permitted scope.</td></tr>}</tbody></table></div>}
          <Pager page={page} total={history.total} loading={loading} onChange={setPage} />
        </>}
        {tab === 'CONSENT' && <><h4 className="font-bold">Contact preferences</h4><p className="text-sm text-slate-500">No recorded decision means permission has not been granted. Decisions apply only to this customer, contact, purpose and channel.</p>
          <button className={secondary} disabled={busy} onClick={() => setConsentRefresh(x => x + 1)}>Reload decisions</button>
          {!consents ? <p>{error ? 'Unable to load preferences.' : 'Loading preferences…'}</p> : <>
            <div className="overflow-x-auto"><table className="w-full min-w-[500px] text-left text-sm"><thead className="bg-slate-50"><tr>{['Contact', 'Purpose', 'Channel', 'Decision'].map(x => <th key={x} className="p-2">{x}</th>)}</tr></thead><tbody>{consents.contacts.flatMap(p => ['APPOINTMENT', 'MARKETING'].flatMap(purpose => (p.type === 'EMAIL' ? ['EMAIL'] : ['SMS', 'WHATSAPP', 'CALL']).map(channel => <tr key={p.id + purpose + channel}><td className="p-2">{p.value}</td><td className="p-2">{purpose}</td><td className="p-2">{channel}</td><td className="p-2 font-medium">{consents.decisions.find(d => d.contact_point_id === p.id && d.purpose === purpose && d.channel === channel)?.decision || 'NOT RECORDED'}</td></tr>)))}</tbody></table></div>
            {!consents.contacts.length && <p className="text-sm">Add a phone or email in the profile before recording preferences.</p>}
            {canUpdate && !c.merged_into_customer_id && consents.contacts.length > 0 && <form className="space-y-3 rounded-xl border p-4" onSubmit={saveConsent}><h5 className="font-semibold">Record a decision</h5><div className="grid gap-3 sm:grid-cols-2">
              <label className="space-y-1 text-sm">Contact<select aria-label="Contact" required className={input} value={point} onChange={e => { setPoint(e.target.value); setChannel(consents.contacts.find(p => p.id === e.target.value)?.type === 'EMAIL' ? 'EMAIL' : 'SMS'); setEvidence('') }}><option value="">Choose current contact</option>{consents.contacts.map(x => <option key={x.id} value={x.id}>{x.value}</option>)}</select></label>
              <label className="space-y-1 text-sm">Purpose<select aria-label="Purpose" className={input} value={purpose} onChange={e => { setPurpose(e.target.value); setEvidence('') }}><option value="APPOINTMENT">Appointment communication</option><option value="MARKETING">Marketing</option></select></label>
              <label className="space-y-1 text-sm">Channel<select aria-label="Channel" className={input} value={channel} onChange={e => { setChannel(e.target.value); setEvidence('') }}>{(selectedPoint?.type === 'EMAIL' ? ['EMAIL'] : ['SMS', 'WHATSAPP', 'CALL']).map(x => <option key={x}>{x}</option>)}</select></label>
              <label className="space-y-1 text-sm">Decision<select aria-label="Decision" className={input} value={decision} onChange={e => setDecision(e.target.value)}><option value="DENIED">Declined / Withdrawn</option><option value="GRANTED" disabled={c.status !== 'ACTIVE'}>Granted</option></select></label>
            </div><p className="text-xs">Current: {latest?.decision || 'NOT RECORDED'}</p><label className="block space-y-1 text-sm">Evidence / reason<textarea className={input} required minLength={5} maxLength={500} value={evidence} onChange={e => setEvidence(e.target.value)} placeholder="How and when the customer provided this decision" /></label><button className={primary} disabled={busy || !point}>Record preference</button></form>}
            <details className="rounded-xl border p-3"><summary className="cursor-pointer font-medium">Recent decision history (up to 50)</summary><ul className="mt-3 space-y-2 text-sm">{consents.recent_history.map(x => <li key={x.id}>{new Date(x.recorded_at).toLocaleString()} · {x.purpose} / {x.channel} · {x.decision}<p className="text-slate-500">{x.evidence}</p></li>)}</ul></details>
          </>}
        </>}
        {tab === 'MERGE' && canMerge && <form onSubmit={merge} className="space-y-4"><h4 className="font-bold">Resolve an unused duplicate</h4><p className="rounded-xl bg-amber-50 p-3 text-sm">The source must have no booking, financial, relationship or prior merge history. It will remain as an inactive alias. The retained profile stays intact; only missing contacts are copied. Consent is never copied.</p>
          <p className="text-sm"><strong>Source:</strong> {customerName(c)} · {c.customer_code} · {c.phone || 'No phone'}</p>
          <CustomerPicker token={token} selected={target} excludeId={c.id} onSelect={x => { setTarget(x); setConfirmed(false) }} label="Retained customer" disabled={busy} />
          <label className="block space-y-1 text-sm">Reason<textarea required minLength={5} maxLength={500} className={input} value={reason} onChange={e => setReason(e.target.value)} /></label>
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />I verified these records represent the same person and reviewed which record will be retained.</label>
          <button className={primary} disabled={busy || !target || !confirmed}>Retain selected customer and archive duplicate</button>
        </form>}
      </section></div>
    </>}
  </Dialog>
}
