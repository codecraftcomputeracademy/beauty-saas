import { useEffect, useState, type FormEvent } from 'react'
import { ApiRequestError } from '../../lib/api'
import { Feedback, input, primary, secondary, messageOf } from '../clients/customerUi'
import CustomerWorkspace from './CustomerWorkspace'
import { parseProof, portalRequest, type IssuedProof, type Proof } from './api'

type Mode = 'login' | 'activate' | 'recover' | 'reset'
type Profile = { account_id: string; display_name: string; username: string; recovery_email: string | null; recovery_email_verified: boolean }
type Session = { access_token: string; expires_at: string }

function entryProof(): { mode: Mode; proof: Proof | null; error: string } {
  const values = new URLSearchParams(window.location.hash.slice(1))
  const value = values.get('activate') || values.get('reset')
  const mode = values.has('activate') ? 'activate' : 'reset'
  if (!value) return { mode: 'login', proof: null, error: '' }
  // Proofs are fragments, never query parameters, and are immediately removed.
  history.replaceState(null, '', window.location.pathname)
  try { return { mode, proof: parseProof(value), error: '' } }
  catch (e) { return { mode: 'login', proof: null, error: messageOf(e) } }
}
let entry = entryProof()

export default function CustomerPortal() {
  const [mode, setMode] = useState<Mode>(entry.mode), [proof, setProof] = useState<Proof | null>(entry.proof)
  const [error, setError] = useState(entry.error), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false)
  const [organization, setOrganization] = useState(''), [username, setUsername] = useState(''), [inviteName, setInviteName] = useState('')
  const [password, setPassword] = useState(''), [confirm, setConfirm] = useState(''), [savedCode, setSavedCode] = useState('')
  const [recoveryCode, setRecoveryCode] = useState(''), [pending, setPending] = useState<IssuedProof | null>(null)
  const [session, setSession] = useState<Session | null>(null), [profile, setProfile] = useState<Profile | null>(null)
  const [email, setEmail] = useState(''), [verification, setVerification] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const token = session?.access_token || ''
  useEffect(() => {
    entry = { mode: 'login', proof: null, error: '' }
    document.title = 'Customer access'
    const meta = document.createElement('meta'); meta.name = 'referrer'; meta.content = 'no-referrer'; document.head.append(meta)
    let active = true
    portalRequest<{ organization_name: string }>('/context').then(x => { if (active) setOrganization(x.organization_name) }).catch(e => { if (active) setError(messageOf(e)) })
    return () => { active = false; meta.remove() }
  }, [])
  useEffect(() => {
    if (mode !== 'activate' || !proof) return
    let active = true
    portalRequest<{ display_name: string; suggested_username: string }>('/invitation/preview', '', proof)
      .then(x => { if (active) { setInviteName(x.display_name); setUsername(x.suggested_username) } })
      .catch(e => { if (active) setError(messageOf(e)) })
    return () => { active = false }
  }, [mode, proof])
  useEffect(() => {
    if (!session) return
    let active = true
    portalRequest<Profile>('/me', session.access_token).then(x => { if (active) setProfile(x) }).catch(e => {
      if (active) { setSession(null); setProfile(null); setError(messageOf(e)) }
    })
    const timer = window.setTimeout(() => { setSession(null); setProfile(null); setNotice('Session expired. Sign in again.'); setPassword('') }, Math.max(0, Date.parse(session.expires_at) - Date.now()))
    return () => { active = false; window.clearTimeout(timer) }
  }, [session])

  async function run(action: () => Promise<void>) {
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try { await action() } catch (e) {
      setError(messageOf(e))
      if (e instanceof ApiRequestError && e.status === 401) { setSession(null); setProfile(null) }
    } finally { setBusy(false); setPassword(''); setNewPassword(''); setConfirm(''); setSavedCode('') }
  }
  function showCode(result: { recovery_code: string; message: string }) {
    setRecoveryCode(result.recovery_code); setNotice(result.message)
    setSession(null); setProfile(null); setProof(null); setPending(null); setVerification(''); setMode('login')
  }
  function switchMode(next: Mode) {
    setMode(next); setError(''); setNotice(''); setPassword(''); setConfirm(''); setSavedCode(''); setVerification('')
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    await run(async () => {
      if (mode === 'login') {
        setSession(await portalRequest<Session>('/login', '', { username, password }))
      } else if (mode === 'activate' || mode === 'reset') {
        if (password !== confirm) throw new Error('Passwords must match.')
        const selected = proof || parseProof(verification)
        showCode(await portalRequest('/' + (mode === 'activate' ? 'activate' : 'recovery/complete'), '', {
          ...selected, password, ...(mode === 'activate' ? { username } : {}),
        }))
      } else {
        const result = await portalRequest<IssuedProof>('/recovery/request', '', { username, recovery_code: savedCode })
        setPending(result); setProof(result); setMode('reset')
        setNotice('Your saved code was verified. Contact an authorized manager to approve this request, then set your password here. Keep this page open.')
      }
    })
  }

  return <main className="min-h-screen px-4 py-6 text-slate-900 sm:py-12">
    <div className={"mx-auto space-y-5 " + (profile ? "max-w-6xl" : "max-w-xl")}>
      <header><p className="text-sm font-semibold text-indigo-700">{organization || 'Salon customer access'}</p><h1 className="mt-1 text-2xl font-bold">{profile ? 'Hello, ' + profile.display_name : mode === 'activate' ? 'Activate your access' : mode === 'login' ? 'Welcome back' : 'Recover your access'}</h1><p className="mt-2 text-sm text-slate-600">Your own account. Payments are made at the salon.</p></header>
      <Feedback error={error} notice={notice} />
      {recoveryCode ? <section className="space-y-4 rounded-2xl border border-indigo-200 bg-white p-6"><h2 className="text-lg font-bold">Save your recovery code</h2><p className="text-sm">This code is shown once. Store it privately in a password manager or another safe place. It enables remote recovery with manager approval. Do not send it to staff.</p><code className="block break-all rounded-xl bg-indigo-50 p-4 text-lg font-semibold" data-testid="recovery-code">{recoveryCode}</code><p className="text-sm">If you lose the code and have no verified recovery email, visit the salon for identity verification.</p><button className={primary} onClick={() => { setRecoveryCode(''); setNotice('Sign in with your chosen password.'); setMode('login') }}>I saved it — continue to sign in</button></section>
      : profile ? <CustomerWorkspace token={token} accountId={profile.account_id} onSessionExpired={() => { setSession(null); setProfile(null); setNotice("Your session ended. Sign in again.") }}><section className="space-y-5 rounded-2xl border bg-white p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-bold">Account security</h2><button className={secondary} disabled={busy} onClick={() => void run(async () => { try { await portalRequest('/logout', token, {}) } finally { setSession(null); setProfile(null) } })}>Sign out</button></div>
        <dl className="space-y-3 text-sm"><div><dt className="text-slate-500">Login</dt><dd className="break-all font-semibold">{profile.username}</dd></div><div><dt className="text-slate-500">Verified recovery email</dt><dd className="break-all">{profile.recovery_email_verified ? profile.recovery_email : 'Not set — optional'}</dd></div></dl>
        <p className="text-sm text-slate-600">Changing contact details at reception does not change your login or verified recovery email.</p>
        <label className="block space-y-1 text-sm">Current password<input type="password" autoComplete="current-password" className={input} value={password} onChange={e => setPassword(e.target.value)} /></label>
        <button className={secondary} disabled={busy || !password} onClick={() => void run(async () => showCode(await portalRequest('/recovery-code', token, { password })))}>Replace recovery code & sign out other sessions</button>
        <details className="rounded-xl border p-3"><summary className="cursor-pointer font-semibold">Change password</summary><div className="mt-3 space-y-3">
          <label className="block text-sm">New password<input type="password" autoComplete="new-password" minLength={12} maxLength={128} className={input} value={newPassword} onChange={e => setNewPassword(e.target.value)} /></label>
          <label className="block text-sm">Confirm new password<input type="password" autoComplete="new-password" className={input} value={confirm} onChange={e => setConfirm(e.target.value)} /></label>
          <button className={secondary} disabled={busy || !password || newPassword.length < 12} onClick={() => void run(async () => { if (newPassword !== confirm) throw new Error('Passwords must match.'); showCode(await portalRequest('/password', token, { password, new_password: newPassword })) })}>Change password & revoke sessions</button>
        </div></details>
        <div className="space-y-3 border-t pt-4"><h3 className="font-semibold">Optional recovery email</h3><label className="block space-y-1 text-sm">Recovery email<input type="email" autoComplete="email" className={input} value={email} onChange={e => setEmail(e.target.value)} /></label>
          <button className={secondary} disabled={busy || !email || !password} onClick={() => void run(async () => { const result = await portalRequest<{ message: string }>('/recovery-email', token, { email, password }); setNotice(result.message) })}>Send verification</button>
          <label className="block space-y-1 text-sm">Verification text from your email<textarea autoComplete="off" className={input} value={verification} onChange={e => setVerification(e.target.value)} /></label>
          <button className={secondary} disabled={busy || !verification} onClick={() => void run(async () => { const result = await portalRequest<{ message: string }>('/recovery-email/verify', token, parseProof(verification)); setNotice(result.message); setSession(null); setProfile(null); setVerification('') })}>Verify email & sign in again</button>
        </div>
      </section></CustomerWorkspace>
      : <section className="space-y-5 rounded-2xl border bg-white p-5 sm:p-6">
        {inviteName && mode === 'activate' && <p className="rounded-xl bg-indigo-50 p-3 text-sm">Invitation for <strong>{inviteName}</strong>. If this is not you, contact the salon before continuing.</p>}
        {pending && mode === 'reset' && <p className="rounded-xl bg-amber-50 p-3 text-sm">Manager approval required. Request expires {new Date(pending.expires_at).toLocaleTimeString()}. Do not share this page or its private verification text.</p>}
        <form className="space-y-4" onSubmit={e => void submit(e)}>
          {mode !== 'reset' && <label className="block space-y-1 text-sm">Mobile number or unique username<input className={input} autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required maxLength={80} autoCapitalize="none" spellCheck={false} /></label>}
          {mode === 'activate' && <p className="text-xs text-slate-500">Use your mobile number, including its saved country code. If it is shared or already used, choose a unique username starting with a letter. Each family member activates their own invitation.</p>}
          {mode === 'recover' ? <label className="block space-y-1 text-sm">Saved recovery code<input className={input} autoComplete="off" value={savedCode} onChange={e => setSavedCode(e.target.value)} required maxLength={80} /></label> : <>
            {mode === 'reset' && !proof && <label className="block space-y-1 text-sm">Private verification text<textarea className={input} autoComplete="off" value={verification} onChange={e => setVerification(e.target.value)} required /></label>}
            <label className="block space-y-1 text-sm">{mode === 'login' ? 'Password' : 'Choose a new password'}<input className={input} type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={e => setPassword(e.target.value)} required minLength={mode === 'login' ? 1 : 12} maxLength={128} /></label>
            {mode !== 'login' && <label className="block space-y-1 text-sm">Confirm password<input className={input} type="password" autoComplete="new-password" value={confirm} onChange={e => setConfirm(e.target.value)} required minLength={12} maxLength={128} /></label>}
          </>}
          <button className={primary + ' w-full'} disabled={busy || !organization}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : mode === 'activate' ? 'Activate my access' : mode === 'recover' ? 'Verify code & request approval' : 'Set password after verification'}</button>
        </form>
        {mode === 'login' ? <><button className={secondary + ' w-full'} onClick={() => switchMode('recover')}>Forgot password?</button><p className="text-center text-sm text-slate-500">New here? Ask reception for an invitation to your existing customer record.</p></> : <div className="space-y-3">
          {mode === 'recover' && <><p className="text-sm text-slate-600">Without a saved code, you can use an email you previously verified here. Otherwise, visit the salon for identity verification.</p><button className={secondary} disabled={busy || !username} onClick={() => void run(async () => { const result = await portalRequest<{ message: string }>('/recovery/email', '', { username }); setNotice(result.message) })}>Use verified email</button></>}
          {!proof && <button className={secondary + ' ml-2'} onClick={() => switchMode('reset')}>I have verification text</button>}
          <button className={secondary + ' w-full'} disabled={busy} onClick={() => { setProof(null); setPending(null); switchMode('login') }}>Back to sign in</button>
        </div>}
      </section>}
      <p className="text-center text-xs text-slate-500">Sign out when finished on a shared device. Access is kept only in this page and expires automatically.</p>
    </div>
  </main>
}
