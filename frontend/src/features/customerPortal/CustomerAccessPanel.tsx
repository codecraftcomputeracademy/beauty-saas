import { useEffect, useState } from 'react'
import { apiRequest } from '../../lib/api'
import { Feedback, input, primary, secondary, messageOf } from '../clients/customerUi'
import { accessLink, type IssuedProof } from './api'

type Access = { status: string; generation: number | null; username: string | null; customer_updated_at: string }
type Pending = { generation: number; items: { id: string; created_at: string; expires_at: string; proof: string }[] }

export function CustomerAccessPanel({ customerId, token, canManage, canRecover }: {
  customerId: string; token: string; canManage: boolean; canRecover: boolean
}) {
  const base = '/customers/' + customerId + '/portal-account'
  const [access, setAccess] = useState<Access | null>(null), [pending, setPending] = useState<Pending | null>(null)
  const [reason, setReason] = useState(''), [password, setPassword] = useState(''), [inPerson, setInPerson] = useState(false)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [issued, setIssued] = useState<{ url: string; expires: string } | null>(null), [revision, setRevision] = useState(0)
  useEffect(() => {
    let active = true
    setAccess(null); setPending(null); setError('')
    apiRequest<Access>(base, { token, cache: 'no-store' }).then(x => { if (active) setAccess(x) }).catch(e => { if (active) setError(messageOf(e)) })
    if (canRecover) apiRequest<Pending>(base + '/recovery', { token, cache: 'no-store' }).then(x => { if (active) setPending(x) }).catch(e => { if (active) setError(messageOf(e)) })
    return () => { active = false }
  }, [base, token, canRecover, revision])

  async function act(action: 'invite' | 'in-person' | 'status' | 'approve', challengeId?: string) {
    if (!access || busy || reason.trim().length < 3 || (action !== 'invite' && !password)) return
    setBusy(true); setError(''); setNotice(''); setIssued(null)
    const reviewed = { expected_generation: access.generation, reason: reason.trim(), actor_password: password }
    try {
      if (action === 'invite') {
        const result = await apiRequest<IssuedProof>(base + '/invitation', { token, method: 'POST', body: { expected_customer_updated_at: access.customer_updated_at, reason: reason.trim() } })
        setIssued({ url: accessLink(result, 'activate'), expires: result.expires_at })
      } else if (action === 'in-person') {
        const result = await apiRequest<IssuedProof>(base + '/recovery-in-person', { token, method: 'POST', body: { ...reviewed, identity_verified_in_person: inPerson } })
        setIssued({ url: accessLink(result, 'reset'), expires: result.expires_at })
      } else if (action === 'approve') {
        await apiRequest(base + '/recovery/' + challengeId + '/approve', { token, method: 'POST', body: reviewed })
        setNotice('Approved. Ask the customer to complete recovery in their own pending screen. No password or private reset link is shared with staff.')
      } else {
        await apiRequest(base + '/status', { token, method: 'PATCH', body: { ...reviewed, status: access.status === 'DISABLED' ? 'ACTIVE' : 'DISABLED' } })
        setNotice('Access status updated. Earlier sessions remain revoked.')
      }
      setRevision(x => x + 1); setInPerson(false); setReason('')
    } catch (e) { setError(messageOf(e)) } finally { setBusy(false); setPassword('') }
  }

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h4 className="font-bold">Customer access</h4><button className={secondary} disabled={busy} onClick={() => { setIssued(null); setRevision(x => x + 1) }}>Reload access</button></div>
    <p className="text-sm text-slate-600">Access belongs to this person. Shared family contact details do not share an account. A CRM contact edit never changes the login or recovery email.</p>
    <Feedback error={error} notice={notice} />
    {!access ? <p role="status">{error ? 'Access information is unavailable.' : 'Loading access…'}</p> : <>
      <dl className="flex flex-wrap gap-6 rounded-xl bg-slate-50 p-4 text-sm"><div><dt>Status</dt><dd className="font-semibold">{access.status.replaceAll('_', ' ')}</dd></div><div><dt>Login</dt><dd className="font-semibold">{access.username || 'Chosen by customer at activation'}</dd></div></dl>
      <label className="block text-sm">Reason for this action<textarea className={input} value={reason} onChange={e => setReason(e.target.value)} maxLength={500} placeholder="Record the reason. Do not record passwords, recovery codes or identity document numbers." /></label>
      {canManage && ['INVITED', 'NOT_INVITED'].includes(access.status) && <button className={primary} disabled={busy || reason.trim().length < 3} onClick={() => void act('invite')}>{access.status === 'INVITED' ? 'Replace invitation' : 'Create invitation'}</button>}
      {canRecover && access.generation !== null && <section className="space-y-3 rounded-xl border p-4"><h5 className="font-semibold">Controlled recovery & access</h5>
        <label className="block text-sm">Your staff password<input type="password" autoComplete="current-password" className={input} value={password} onChange={e => setPassword(e.target.value)} /></label>
        {!!pending?.items.length && <div className="space-y-2"><h6 className="font-semibold">Remote requests with a valid saved recovery code</h6>{pending.items.map(item => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm"><span>Expires {new Date(item.expires_at).toLocaleString()}</span><button className={secondary} disabled={busy || !password || reason.trim().length < 3} onClick={() => void act('approve', item.id)}>Approve remote recovery</button></div>)}</div>}
        {access.status === 'ACTIVE' && <><label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={inPerson} onChange={e => setInPerson(e.target.checked)} /><span>I verified this person in person. This is not remote verification based on their name, phone number or appointment history.</span></label><button className={secondary} disabled={busy || !inPerson || !password || reason.trim().length < 3} onClick={() => void act('in-person')}>Issue in-person reset</button></>}
        <button className={secondary + ' ml-2'} disabled={busy || !password || reason.trim().length < 3} onClick={() => void act('status')}>{access.status === 'DISABLED' ? 'Restore access after review' : 'Disable access'}</button>
      </section>}
    </>}
    {issued && <section className="space-y-2 rounded-xl border border-indigo-200 bg-indigo-50 p-4"><h5 className="font-semibold">Private one-time link</h5><p className="text-sm">Give this only to the verified customer. It expires {new Date(issued.expires).toLocaleString()}. The customer chooses their password privately.</p><input aria-label="Private customer link" className={input} readOnly value={issued.url} onFocus={e => e.currentTarget.select()} /><button className={secondary} onClick={() => { void navigator.clipboard.writeText(issued.url).then(() => setNotice('Private link copied.')).catch(() => setError('Select and copy the link manually.')) }}>Copy link</button><button className={secondary + ' ml-2'} onClick={() => setIssued(null)}>Hide link</button></section>}
  </div>
}
