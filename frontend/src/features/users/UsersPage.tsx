import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import { apiRequest, type ConfigRole } from '../../lib/api'

type User = {
  id: string; username: string; principal_type: 'EMPLOYEE' | 'EXTERNAL'
  status: string; force_password_change: boolean; last_login_at: string | null; created_at: string
}
type Assignment = {
  id: string; role_id: string; role_name: string; role_code: string; role_type: string
  branch_id: string | null; branch_name: string; status: string
}
type EffectiveRole = {
  assignment_id: string; role_id: string; role_name: string; role_code: string
  branch_id: string | null; branch_name: string
  permissions: { code: string; name: string; module: string }[]
}
type BranchReference = { id: string; code: string; name: string; status: string }
type AccessProps = { organizationGrants: string[]; branchGrants: Record<string, string[]> }

type WorkspaceSection = 'profile' | 'security' | 'roles' | 'branches'
const input = 'w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const blankProfile = { username: '', first_name: '', last_name: '', display_name: '', email: '', phone: '' }
const workspaceSections: { id: WorkspaceSection; label: string; icon: string }[] = [
  { id: 'profile', label: 'Profile', icon: '♙' },
  { id: 'security', label: 'Account & Security', icon: '⚿' },
  { id: 'roles', label: 'Roles & Permissions', icon: '♧' },
  { id: 'branches', label: 'Branch Access', icon: '⌂' },
]

export default function UsersPage({ organizationGrants, branchGrants }: AccessProps) {
  const canCreate = organizationGrants.includes('USER_CREATE')
  const canReset = organizationGrants.includes('USER_PASSWORD_RESET')
  const canUpdate = organizationGrants.includes('USER_UPDATE')
  const canManageStatus = organizationGrants.includes('USER_STATUS_MANAGE')
  const canAssignOrganization = organizationGrants.includes('ROLE_ASSIGN')
  const canAssign = canAssignOrganization || Object.values(branchGrants).some(codes => codes.includes('ROLE_ASSIGN'))
  const canAssignAtBranch = (id: string | null) => canAssignOrganization || Boolean(id && branchGrants[id]?.includes('ROLE_ASSIGN'))
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [users, setUsers] = useState<User[]>([])
  const [roles, setRoles] = useState<ConfigRole[]>([])
  const [branches, setBranches] = useState<BranchReference[]>([])
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [effective, setEffective] = useState<EffectiveRole[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [lookupError, setLookupError] = useState('')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<User | null>(null)
  const [section, setSection] = useState<WorkspaceSection>('profile')
  const [profile, setProfile] = useState(blankProfile)
  const [newUser, setNewUser] = useState(false)
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [securityPassword, setSecurityPassword] = useState('')
  const [securityPasswordConfirmation, setSecurityPasswordConfirmation] = useState('')
  const [actorPassword, setActorPassword] = useState('')
  const [roleId, setRoleId] = useState('')
  const [branchId, setBranchId] = useState('')
  const [editingAssignment, setEditingAssignment] = useState<string | null>(null)
  const [viewAssignmentId, setViewAssignmentId] = useState('')
  const [openPermissionModules, setOpenPermissionModules] = useState<string[]>([])

  const load = useCallback(async () => {
    if (!token) return
    setLoading(true); setError('')
    try {
      const [userResult, roleResult, branchResult] = await Promise.allSettled([
        apiRequest<User[]>('/users', { token }),
        canAssign ? apiRequest<ConfigRole[]>('/role-assignments/roles', { token }) : Promise.resolve([] as ConfigRole[]),
        apiRequest<BranchReference[]>('/role-assignments/branches', { token }),
      ])
      if (userResult.status === 'rejected') throw userResult.reason
      setUsers(userResult.value)
      setRoles(roleResult.status === 'fulfilled' ? roleResult.value : [])
      setBranches(branchResult.status === 'fulfilled' ? branchResult.value : [])
      setLookupError(roleResult.status === 'rejected' || branchResult.status === 'rejected'
        ? 'Some access options could not be loaded. User records remain available.' : '')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to load users') }
    finally { setLoading(false) }
  }, [token, canAssign])
  useEffect(() => { void load() }, [load])

  const filtered = useMemo(() => users.filter(user =>
    user.username.toLowerCase().includes(search.toLowerCase())), [users, search])
  const selectedEffectiveRole = effective.find(item => item.assignment_id === viewAssignmentId) ?? null
  const groupedEffectivePermissions = useMemo(() => {
    const groups = new Map<string, EffectiveRole['permissions']>()
    for (const permission of selectedEffectiveRole?.permissions ?? []) {
      const module = permission.module?.trim() || 'Other permissions'
      groups.set(module, [...(groups.get(module) ?? []), permission])
    }
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [selectedEffectiveRole])

  async function loadAccess(user: User, preferredAssignmentId?: string) {
    const [assignmentRows, effectiveRows] = await Promise.all([
      apiRequest<Assignment[]>(`/role-assignments/users/${user.id}`, { token }),
      apiRequest<EffectiveRole[]>(`/role-assignments/users/${user.id}/effective-access`, { token }),
    ])
    setAssignments(assignmentRows); setEffective(effectiveRows)
    const preferred = preferredAssignmentId && effectiveRows.some(item => item.assignment_id === preferredAssignmentId) ? preferredAssignmentId : ''
    setViewAssignmentId(preferred || effectiveRows[0]?.assignment_id || '')
  }
  async function openDetails(user: User, initialSection: WorkspaceSection = 'profile') {
    setSelected(user); setNewUser(false); setSection(initialSection); setError(''); setNotice('')
    setProfile({ ...blankProfile, username: user.username })
    setPassword(''); setConfirmPassword(''); setSecurityPassword(''); setSecurityPasswordConfirmation(''); setActorPassword(''); setRoleId(''); setBranchId(''); setEditingAssignment(null)
    try {
      const [, externalProfile] = await Promise.all([
        loadAccess(user),
        user.principal_type === 'EXTERNAL'
          ? apiRequest<{display_name?: string | null; email?: string | null; phone?: string | null}>(`/users/${user.id}/external-profile`, { token }).catch(() => null)
          : Promise.resolve(null),
      ])
      if (externalProfile) setProfile(current => ({ ...current, display_name: externalProfile.display_name ?? '', email: externalProfile.email ?? '', phone: externalProfile.phone ?? '' }))
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to load user access') }
  }
  function openCreate() {
    setSelected(null); setNewUser(true); setSection('profile'); setProfile(blankProfile)
    setPassword(''); setConfirmPassword(''); setSecurityPassword(''); setSecurityPasswordConfirmation(''); setActorPassword(''); setAssignments([]); setEffective([]); setViewAssignmentId('')
    setError(''); setNotice('')
  }
  function closeWorkspace() { setSelected(null); setNewUser(false); setError(''); setNotice('') }

  async function saveProfile(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      if (password || confirmPassword) {
        if (password.length < 8) throw new Error('Password must contain at least 8 characters')
        if (password !== confirmPassword) throw new Error('Password and confirmation do not match')
      }
      if (newUser) {
        if (!password) throw new Error('Password is required for a new user')
        const created = await apiRequest<User>('/users', { method: 'POST', token, body: { username: profile.username, password, external_profile: { display_name: profile.display_name || null, email: profile.email || null, phone: profile.phone || null } } })
        setSelected(created); setNewUser(false); setPassword(''); setConfirmPassword('')
        await load(); await loadAccess(created); setNotice('User created. Continue configuring the account and access in this workspace.')
      } else if (selected) {
        const updated = await apiRequest<User>(`/users/${selected.id}`, { method: 'PATCH', token, body: { username: profile.username } })
        setSelected(updated)
        if (selected.principal_type === 'EXTERNAL') await apiRequest(`/users/${selected.id}/external-profile`, { method: 'PUT', token, body: { display_name: profile.display_name || null, email: profile.email || null, phone: profile.phone || null, affiliation: null, relationship_type: null } })
        setNotice('Profile updated.')
        setPassword(''); setConfirmPassword(''); await load()
      }
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to save profile') }
    finally { setBusy(false) }
  }
  async function setStatus(user: User) {
    const next = user.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'
    if (!window.confirm(`${next === 'INACTIVE' ? 'Deactivate' : 'Activate'} ${user.username}?`)) return
    setBusy(true); setError('')
    try {
      await apiRequest(`/users/${user.id}/status`, { method: 'PATCH', token, body: { status: next } })
      setSelected(current => current?.id === user.id ? { ...current, status: next } : current)
      await load(); setNotice(`User ${next.toLowerCase()}.`)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to update user status') }
    finally { setBusy(false) }
  }
  async function resetPassword(event: FormEvent) {
    event.preventDefault(); if (!selected) return
    setBusy(true); setError(''); setNotice('')
    try {
      if (securityPassword.length < 8) throw new Error('Password must contain at least 8 characters')
      if (securityPassword !== securityPasswordConfirmation) throw new Error('Password and confirmation do not match')
      const updated = await apiRequest<User>(`/users/${selected.id}/password-reset`, { method: 'POST', token, body: { temporary_password: securityPassword, actor_password: actorPassword } })
      setSelected(updated); setSecurityPassword(''); setSecurityPasswordConfirmation(''); await load()
      setNotice('Temporary password set. The user must change it at next sign-in.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Password reset failed') }
    finally { setActorPassword(''); setBusy(false) }
  }
  async function assignRole(event: FormEvent) {
    event.preventDefault(); if (!selected || !roleId) return
    setBusy(true); setError('')
    try {
      const created = await apiRequest<Assignment>('/role-assignments', { method: 'POST', token, body: { target_user_id: selected.id, role_id: roleId, branch_id: branchId || null } })
      await loadAccess(selected, created.id); setRoleId(''); setBranchId(''); setNotice('Role assigned.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Role assignment failed') }
    finally { setBusy(false) }
  }
  async function toggleAssignment(item: Assignment) {
    const next = item.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'
    setBusy(true); setError('')
    try {
      await apiRequest(`/role-assignments/${item.id}`, { method: 'PATCH', token, body: { status: next } })
      if (selected) await loadAccess(selected, next === 'ACTIVE' ? item.id : undefined)
      setNotice(next === 'INACTIVE' ? 'Role assignment revoked.' : 'Role assignment restored.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to update assignment') }
    finally { setBusy(false) }
  }
  async function saveAssignmentEdit(event: FormEvent, item: Assignment) {
    event.preventDefault(); if (!selected || !roleId) return
    setBusy(true); setError('')
    try {
      await apiRequest(`/role-assignments/${item.id}`, { method: 'PUT', token, body: { role_id: roleId, branch_id: branchId || null } })
      await loadAccess(selected, item.id); setEditingAssignment(null); setRoleId(''); setBranchId(''); setNotice('Role assignment updated.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to update assignment') }
    finally { setBusy(false) }
  }

  return <div className="space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Organization access</p><h2 className="mt-1 text-2xl font-bold text-slate-900">User Management</h2><p className="mt-2 max-w-3xl text-sm text-slate-500">Manage user profiles, account security, role permissions and branch access.</p></div><button disabled={!canCreate} type="button" onClick={openCreate} className="rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800">＋ Add User</button></header>
    {error && !selected && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    {lookupError && <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{lookupError} <button type="button" className="underline" onClick={() => void load()}>Retry access options</button></p>}
    {notice && !selected && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
    <div className="grid gap-3 sm:grid-cols-3"><Stat label="Total users" value={users.length}/><Stat label="Active users" value={users.filter(user => user.status === 'ACTIVE').length}/>{canAssign && <Stat label="Active custom roles" value={roles.filter(role => role.status === 'ACTIVE' && role.role_type === 'CUSTOM').length}/>}</div>
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-4"><h3 className="font-bold text-slate-900">Users</h3><input className={`${input} max-w-sm`} placeholder="Search username" value={search} onChange={event => setSearch(event.target.value)}/></div>
      {loading ? <p className="p-6 text-sm text-slate-500">Loading users…</p> : filtered.length ? <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">User</th><th className="px-4 py-3">Account type</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Last login</th><th className="px-4 py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{filtered.map(user => <tr key={user.id}><td className="px-4 py-3"><p className="font-semibold text-slate-800">{user.username}</p></td><td className="px-4 py-3 text-slate-600">{user.principal_type === 'EMPLOYEE' ? 'Employee login' : 'External user'}</td><td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${user.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{user.status}</span>{user.force_password_change && <span className="ml-2 rounded-full bg-amber-50 px-2 py-1 text-xs text-amber-800">Password change required</span>}</td><td className="px-4 py-3 text-slate-500">{user.last_login_at ? new Date(user.last_login_at).toLocaleString() : 'Never'}</td><td className="px-4 py-3"><div className="flex flex-wrap gap-3"><button type="button" className="font-semibold text-indigo-700" onClick={() => void openDetails(user)}>User details</button><button type="button" className="font-semibold text-slate-600" disabled={busy || !canManageStatus} onClick={() => void setStatus(user)}>{user.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button></div></td></tr>)}</tbody></table></div> : <p className="p-6 text-sm text-slate-500">No users found.</p>}
    </section>

    {(selected || newUser) && <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-3 backdrop-blur-[2px] sm:p-5" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) closeWorkspace() }}><section role="dialog" aria-modal="true" aria-labelledby="workspace-title" className="flex max-h-[94vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
      <header className="flex shrink-0 items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-6"><div><p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">User workspace</p><h3 id="workspace-title" className="mt-1 text-xl font-bold text-slate-900">{newUser ? 'Create user' : selected?.username}</h3><p className="mt-1 text-sm text-slate-500">{newUser ? 'Create the account, then manage its security and access here.' : `${selected?.username} · ${selected?.status}`}</p></div><button type="button" onClick={closeWorkspace} className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xl text-slate-500 hover:bg-slate-100" aria-label="Close user workspace">×</button></header>
      {error && <p role="alert" className="mx-5 mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 sm:mx-6">{error}</p>}{notice && <p role="status" className="mx-5 mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800 sm:mx-6">{notice}</p>}
      <div className="grid min-h-0 flex-1 gap-4 overflow-hidden p-4 sm:p-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="User workspace sections" className="space-y-1 rounded-2xl border border-slate-200 bg-slate-50 p-2">{workspaceSections.map(item => <button key={item.id} type="button" disabled={newUser && item.id !== 'profile'} onClick={() => setSection(item.id)} className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40 ${section === item.id ? 'bg-white text-indigo-800 shadow-sm ring-1 ring-indigo-100' : 'text-slate-600 hover:bg-white hover:text-slate-900'}`}><span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-700">{item.icon}</span>{item.label}</button>)}</nav>
        <main className="min-h-0 overflow-y-auto pr-1">
          {(newUser || section === 'profile') && <form onSubmit={saveProfile} className="space-y-5"><fieldset disabled={busy || !(newUser ? canCreate : canUpdate)} className="contents"><div><h4 className="text-base font-bold text-slate-900">Profile</h4><p className="mt-1 text-sm text-slate-500">Login credentials are separate from employee profile information.</p></div><div className="grid gap-4 sm:grid-cols-2"><label className="text-sm font-medium text-slate-700">Username<input className={`${input} mt-1`} required value={profile.username} onChange={event => setProfile(current => ({ ...current, username: event.target.value }))}/></label>{newUser && <><label className="text-sm font-medium text-slate-700">Password<input className={`${input} mt-1`} type="password" autoComplete="new-password" minLength={password ? 8 : undefined} required={newUser} value={password} onChange={event => setPassword(event.target.value)}/><span className="mt-1 block text-xs font-normal text-slate-500">At least 8 characters.</span></label><label className="text-sm font-medium text-slate-700">Confirm Password<input className={`${input} mt-1`} type="password" autoComplete="new-password" minLength={password ? 8 : undefined} required={newUser || Boolean(password)} value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)}/></label></>}{(newUser || selected?.principal_type === 'EXTERNAL') ? <><label className="text-sm font-medium text-slate-700">Display Name<input className={`${input} mt-1`} value={profile.display_name} onChange={event => setProfile(current => ({ ...current, display_name: event.target.value }))}/></label><label className="text-sm font-medium text-slate-700">Contact Email<input className={`${input} mt-1`} type="email" value={profile.email} onChange={event => setProfile(current => ({ ...current, email: event.target.value }))}/></label><label className="text-sm font-medium text-slate-700">Contact Phone<input className={`${input} mt-1`} type="tel" value={profile.phone} onChange={event => setProfile(current => ({ ...current, phone: event.target.value }))}/></label></> : <p className="sm:col-span-2 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">Employee personal and contact details are maintained on the Employee record.</p>}</div><div className="flex justify-end border-t border-slate-100 pt-4"><button disabled={busy} className="rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white">{busy ? 'Saving…' : newUser ? 'Create user' : 'Save profile'}</button></div></fieldset></form>}

          {!newUser && selected && section === 'security' && <div className="space-y-5"><div><h4 className="text-base font-bold text-slate-900">Account &amp; Security</h4><p className="mt-1 text-sm text-slate-500">Manage account status and administrator password resets.</p></div><div className="grid gap-4 lg:grid-cols-2"><section className="rounded-2xl border border-slate-200 p-5"><h5 className="font-semibold text-slate-900">Account status</h5><p className="mt-2 text-sm text-slate-600">{selected.status === 'ACTIVE' ? 'This account can sign in.' : 'This account is inactive and cannot sign in.'}</p><p className="mt-1 text-xs text-slate-500">Created {new Date(selected.created_at).toLocaleDateString()} · Last login {selected.last_login_at ? new Date(selected.last_login_at).toLocaleString() : 'Never'}</p>{selected.force_password_change && <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Password change required at next sign-in.</p>}{canManageStatus && <button type="button" disabled={busy} onClick={() => void setStatus(selected)} className="mt-4 rounded-xl border px-3 py-2 text-sm font-semibold">{selected.status === 'ACTIVE' ? 'Deactivate account' : 'Activate account'}</button>}</section>{canReset && selected.id !== session?.user_id && <form onSubmit={resetPassword} className="rounded-2xl border border-slate-200 p-5"><fieldset disabled={busy} className="contents"><h5 className="font-semibold text-slate-900">Admin password reset</h5><label className="mt-3 block text-sm font-medium text-slate-700">Temporary password<input className={`${input} mt-1`} type="password" autoComplete="new-password" minLength={8} required value={securityPassword} onChange={event => setSecurityPassword(event.target.value)}/></label><label className="mt-3 block text-sm font-medium text-slate-700">Confirm password<input className={`${input} mt-1`} type="password" autoComplete="new-password" minLength={8} required value={securityPasswordConfirmation} onChange={event => setSecurityPasswordConfirmation(event.target.value)}/></label><label className="mt-3 block text-sm font-medium text-slate-700">Your current password<input className={input} type="password" autoComplete="current-password" required value={actorPassword} onChange={event => setActorPassword(event.target.value)}/></label><p className="mt-2 text-xs">The user must change the temporary password at next sign-in.</p><button disabled={busy || securityPassword.length < 8 || securityPassword !== securityPasswordConfirmation} className="mt-4 rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white">{busy ? 'Saving…' : 'Reset password'}</button></fieldset></form>}</div></div>}

          {!newUser && selected && section === 'roles' && <div className="space-y-4"><div><h4 className="text-base font-bold text-slate-900">Roles &amp; Permissions</h4><p className="mt-1 text-sm text-slate-500">Select a role assignment to review the permissions it contributes.</p></div><div className="grid items-start gap-4 xl:grid-cols-[minmax(240px,.72fr)_minmax(0,1.45fr)]"><section className="rounded-2xl border border-slate-200 bg-white p-4"><h5 className="font-semibold text-slate-900">Role assignments</h5><form onSubmit={assignRole} className="mt-3 space-y-3 rounded-xl bg-slate-50 p-3"><fieldset disabled={busy || !canAssign} className="contents"><label className="block text-xs font-semibold text-slate-700">Assign role<select className={`${input} mt-1`} required value={roleId} onChange={event => setRoleId(event.target.value)}><option value="">Select custom role</option>{roles.filter(role => role.status === 'ACTIVE' && role.role_type === 'CUSTOM').map(role => <option key={role.id} value={role.id}>{role.name}</option>)}</select></label><label className="block text-xs font-semibold text-slate-700">Branch scope<select className={`${input} mt-1`} required={!canAssignOrganization} value={branchId} onChange={event => setBranchId(event.target.value)}><option value="">{canAssignOrganization ? 'Organization-wide' : 'Select branch'}</option>{branches.filter(branch => branch.status === 'ACTIVE' && canAssignAtBranch(branch.id)).map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label><button disabled={busy || !roleId} className="w-full rounded-xl bg-indigo-700 px-3 py-2 text-sm font-semibold text-white">Assign role</button></fieldset></form><div className="mt-3 space-y-2">{assignments.length ? assignments.map(item => <div key={item.id} className={`rounded-xl border p-2.5 transition ${viewAssignmentId === item.id ? 'border-violet-300 bg-violet-50 ring-1 ring-violet-100' : 'border-slate-200'}`}><div className="flex items-center gap-2"><button type="button" onClick={() => setViewAssignmentId(item.id)} className="min-w-0 flex-1 text-left"><span className="block truncate text-sm font-semibold text-slate-800">{item.role_name}</span><span className="mt-0.5 block truncate text-xs text-slate-500">{item.branch_name} · {item.status}</span></button><div className="flex shrink-0 gap-1"><button type="button" title="Edit assignment" disabled={busy || !canAssignAtBranch(item.branch_id) || item.status !== 'ACTIVE' || item.role_type !== 'CUSTOM'} onClick={() => { setEditingAssignment(editingAssignment === item.id ? null : item.id); setRoleId(item.role_id); setBranchId(item.branch_id ?? '') }} className="rounded-lg border px-2 py-1 text-xs font-semibold disabled:opacity-40">Edit</button><button type="button" title={item.status === 'ACTIVE' ? 'Revoke assignment' : 'Restore assignment'} disabled={busy || !canAssignAtBranch(item.branch_id) || item.role_type !== 'CUSTOM'} onClick={() => void toggleAssignment(item)} className="rounded-lg border px-2 py-1 text-xs font-semibold disabled:opacity-40">{item.status === 'ACTIVE' ? 'Revoke' : 'Restore'}</button></div></div>{editingAssignment === item.id && <form onSubmit={event => void saveAssignmentEdit(event, item)} className="mt-3 space-y-2 border-t border-slate-200 pt-3"><label className="block text-xs font-semibold text-slate-700">Role<select className={`${input} mt-1`} required value={roleId} onChange={event => setRoleId(event.target.value)}>{roles.filter(role => role.status === 'ACTIVE' && role.role_type === 'CUSTOM').map(role => <option key={role.id} value={role.id}>{role.name}</option>)}</select></label><label className="block text-xs font-semibold text-slate-700">Branch scope<select className={`${input} mt-1`} required={!canAssignOrganization} value={branchId} onChange={event => setBranchId(event.target.value)}><option value="">{canAssignOrganization ? 'Organization-wide' : 'Select branch'}</option>{branches.filter(branch => branch.status === 'ACTIVE' && canAssignAtBranch(branch.id)).map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label><button disabled={busy} className="w-full rounded-xl border border-indigo-200 bg-white px-3 py-2 text-xs font-semibold text-indigo-700">Save assignment</button></form>}</div>) : <p className="rounded-xl border border-dashed p-4 text-sm text-slate-500">No role assignments yet.</p>}</div></section>
              <section className="rounded-2xl border border-slate-200 bg-white p-4"><div className="flex flex-wrap items-start justify-between gap-2"><div><h5 className="font-semibold text-slate-900">Permissions contributed by this role</h5><p className="mt-1 text-xs text-slate-500">{selectedEffectiveRole ? `${selectedEffectiveRole.role_name} · ${selectedEffectiveRole.branch_name}` : 'Active permissions contributed in the assignment scope'}</p></div>{selectedEffectiveRole && <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-800">{selectedEffectiveRole.permissions.length} permissions</span>}</div>{!selectedEffectiveRole ? <p className="mt-4 rounded-xl border border-dashed p-5 text-sm text-slate-500">Select a currently effective role assignment. Inactive or out-of-date assignments contribute no permissions.</p> : groupedEffectivePermissions.length ? <div className="mt-3 space-y-2">{groupedEffectivePermissions.map(([module, permissions]) => { const open = openPermissionModules.includes(module); return <section key={module} className="overflow-hidden rounded-xl border border-slate-200"><button type="button" aria-expanded={open} onClick={() => setOpenPermissionModules(current => current.includes(module) ? current.filter(value => value !== module) : [...current, module])} className="flex w-full items-center gap-3 bg-slate-50 px-3 py-3 text-left"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-white text-slate-500">{open ? '−' : '+'}</span><span className="min-w-0 flex-1"><span className="block text-sm font-semibold text-slate-800">{module}</span><span className="mt-0.5 block text-xs text-slate-500">{permissions.length} permission{permissions.length === 1 ? '' : 's'}</span></span></button>{open && <div className="divide-y divide-slate-100 border-t border-slate-200">{permissions.map(permission => <div key={`${module}-${permission.code}`} className="px-3 py-2.5"><p className="text-sm font-semibold text-slate-800">{permission.name}</p><p className="mt-0.5 text-xs text-slate-500">{permission.code}</p></div>)}</div>}</section> })}</div> : <p className="mt-4 rounded-xl border border-dashed p-5 text-sm text-slate-500">This role has no active permissions.</p>}</section>
            </div></div>}

          {!newUser && selected && section === 'branches' && <div className="space-y-4"><div><h4 className="text-base font-bold text-slate-900">Branch Access</h4><p className="mt-1 text-sm text-slate-500">Review each branch’s active role assignments, including organization-wide roles.</p></div><div className="grid gap-3 sm:grid-cols-2">{branches.filter(branch => branch.status === 'ACTIVE').map(branch => { const branchAssignments = assignments.filter(item => (item.branch_id === branch.id || item.branch_id === null) && effective.some(role => role.assignment_id === item.id)); return <section key={branch.id} className="rounded-2xl border border-slate-200 p-4"><h5 className="font-semibold text-slate-900">{branch.name}</h5><p className="mt-1 text-xs text-slate-500">{branchAssignments.filter(item => item.status === 'ACTIVE').length} active assignment(s), including organization-wide roles</p>{branchAssignments.length > 0 && <div className="mt-3 space-y-2">{branchAssignments.map(item => <div key={item.id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2"><span className="text-sm text-slate-700">{item.role_name}{item.branch_id === null ? ' · organization-wide' : ''}</span><button type="button" disabled={busy || !canAssignAtBranch(item.branch_id) || item.role_type !== 'CUSTOM'} onClick={() => void toggleAssignment(item)} className="text-xs font-semibold text-indigo-700 disabled:opacity-40">{item.status === 'ACTIVE' ? 'Revoke' : 'Restore'}</button></div>)}</div>}</section> })}</div></div>}
        </main>
      </div>
    </section></div>}
  </div>
}

function Stat({ label, value }: { label: string; value: number }) { return <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-xs font-medium text-slate-500">{label}</p><p className="mt-1 text-2xl font-bold text-slate-900">{value}</p></div> }
