import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import CapabilityConfigurationPanel from '../configuration/CapabilityConfigurationPanel'
import OrganizationEditRecords from './OrganizationEditRecords'
import OrganizationRecordSummary from './OrganizationRecordSummary'
import {
  ApiRequestError,
  createConfigBranch,
  getConfigBranchAdmins,
  getEmployeeUserOptions,
  getOrganizationProfile,
  listConfigBranches,
  listBranchAdminRoleOptions,
  setConfigBranchAdmin,
  setConfigBranchStatus,
  updateConfigBranch,
  updateOrganizationProfile,
  type ConfigBranch,
  type ConfigBranchAdmin,
  type ConfigRole,
  type EmployeeUserOption,
  type OrganizationProfile,
  type OrganizationProfileInput,
} from '../../lib/api'

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
const errorMessage = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'

type Tab = 'Organization profile' | 'Branding' | 'Branches' | 'Settings & Capabilities' | 'Registrations & Licences' | 'Contacts' | 'Addresses' | 'Banking Details'
type EditSection = 'General Information' | 'Branding' | 'Registrations' | 'Licences' | 'Contacts' | 'Addresses' | 'Banking Details' | 'Documents' | 'Audit Information'
type BranchForm = {
  code: string; name: string; display_name: string; email: string; phone: string
  address_line_1: string; address_line_2: string; city: string; state: string; postal_code: string
  country_code: string; timezone: string; currency_code: string; branch_type: string
}
const blankBranch: BranchForm = {
  code: '', name: '', display_name: '', email: '', phone: '', address_line_1: '', address_line_2: '',
  city: '', state: '', postal_code: '', country_code: 'IN', timezone: 'Asia/Kolkata', currency_code: 'INR', branch_type: 'BRANCH',
}
const emptyProfile: OrganizationProfileInput = {
  name: '', legal_name: '', email: '', phone: '', website: '', timezone: 'Asia/Kolkata',
  currency_code: 'INR', locale: 'en-IN', country_code: 'IN', description: '',
}
const editSections: { label: EditSection; description: string; available: boolean }[] = [
  { label: 'General Information', description: 'Organisation identity and business defaults', available: true },
  { label: 'Branding', description: 'Organisation logo and visual identity', available: true },
  { label: 'Registrations', description: 'Tax and statutory registrations', available: true },
  { label: 'Licences', description: 'Trade licences, permits and validity', available: true },
  { label: 'Contacts', description: 'Primary and additional contacts', available: true },
  { label: 'Addresses', description: 'Registered and correspondence addresses', available: true },
  { label: 'Banking Details', description: 'Organisation bank accounts', available: true },
  { label: 'Documents', description: 'Organisation documents and attachments', available: false },
  { label: 'Audit Information', description: 'Record history and change activity', available: false },
]

export default function OrganizationPage({ initialTab = 'Organization profile' }: { initialTab?: Tab }) {
  const { session } = useAuth()
  const token = session?.access_token
  const [tab, setTab] = useState<Tab>(initialTab)
  const [profile, setProfile] = useState<OrganizationProfile | null>(null)
  const [form, setForm] = useState<OrganizationProfileInput>(emptyProfile)
  const [branches, setBranches] = useState<ConfigBranch[]>([])
  const [branchForm, setBranchForm] = useState<BranchForm>(blankBranch)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [editOpen, setEditOpen] = useState(false)
  const [editSection, setEditSection] = useState<EditSection>('General Information')
  const [branchSearch, setBranchSearch] = useState('')
  const [branchModalOpen, setBranchModalOpen] = useState(false)
  const [branchEditId, setBranchEditId] = useState<string | null>(null)
  const [branchViewOnly, setBranchViewOnly] = useState(false)
  const [branchAdminModalOpen, setBranchAdminModalOpen] = useState(false)
  const [branchAdminTarget, setBranchAdminTarget] = useState<ConfigBranch | null>(null)
  const [branchAdmins, setBranchAdmins] = useState<ConfigBranchAdmin[]>([])
  const [adminUsers, setAdminUsers] = useState<EmployeeUserOption[]>([])
  const [adminRoles, setAdminRoles] = useState<ConfigRole[]>([])
  const [adminUserId, setAdminUserId] = useState('')
  const [adminRoleId, setAdminRoleId] = useState('')
  const [branchSort, setBranchSort] = useState<'name' | 'code' | 'status'>('name')
  const [branchSortDesc, setBranchSortDesc] = useState(false)
  const [branchPage, setBranchPage] = useState(1)
  const branchPageSize = 8

  const loadProfile = useCallback(async () => {
    if (!token) return
    setLoading(true)
    try {
      const data = await getOrganizationProfile(token)
      setProfile(data)
      setForm({
        name: data.name, legal_name: data.legal_name ?? '', email: data.email ?? '', phone: data.phone ?? '',
        website: data.website ?? '', timezone: data.timezone, currency_code: data.currency_code,
        locale: data.locale, country_code: data.country_code, description: data.description ?? '',
      })
      setError('')
    } catch (e) { setError(errorMessage(e)) }
    finally { setLoading(false) }
  }, [token])

  const loadBranches = useCallback(async () => {
    if (!token) return
    try { setBranches(await listConfigBranches(token)) }
    catch (e) { setError(errorMessage(e)) }
  }, [token])

  useEffect(() => { void loadProfile(); void loadBranches() }, [loadProfile, loadBranches])
  useEffect(() => setTab(initialTab), [initialTab])
  useEffect(() => {
    if (!editOpen) return
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === 'Escape' && !busy) setEditOpen(false) }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [editOpen, busy])

  async function saveProfile(event: FormEvent) {
    event.preventDefault()
    if (!token) return
    setBusy(true); setError(''); setNotice('')
    try {
      const updated = await updateOrganizationProfile(token, {
        ...form,
        name: form.name.trim(), legal_name: form.legal_name?.trim() || null,
        email: form.email?.trim() || null, phone: form.phone?.trim() || null,
        website: form.website?.trim() || null, description: form.description?.trim() || null,
        timezone: form.timezone.trim(), currency_code: form.currency_code.trim().toUpperCase(),
        locale: form.locale.trim(), country_code: form.country_code.trim().toUpperCase(),
      })
      setProfile(updated)
      setForm({ name: updated.name, legal_name: updated.legal_name ?? '', email: updated.email ?? '', phone: updated.phone ?? '', website: updated.website ?? '', timezone: updated.timezone, currency_code: updated.currency_code, locale: updated.locale, country_code: updated.country_code, description: updated.description ?? '' })
      setNotice('Organization profile updated successfully.')
      setEditOpen(false)
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  function branchPayload() {
    return {
      ...branchForm, code: branchForm.code.trim().toUpperCase(), name: branchForm.name.trim(),
      display_name: branchForm.display_name.trim() || null, email: branchForm.email.trim() || null,
      phone: branchForm.phone.trim() || null, address_line_1: branchForm.address_line_1.trim() || null,
      address_line_2: branchForm.address_line_2.trim() || null, city: branchForm.city.trim() || null,
      state: branchForm.state.trim() || null, postal_code: branchForm.postal_code.trim() || null,
      country_code: branchForm.country_code.trim().toUpperCase(), currency_code: branchForm.currency_code.trim().toUpperCase(),
    }
  }

  function openCreateBranch() {
    setBranchForm(blankBranch); setBranchEditId(null); setBranchViewOnly(false); setError(''); setNotice(''); setBranchModalOpen(true)
  }

  function openBranch(branch: ConfigBranch, readOnly: boolean) {
    setBranchForm({
      code: branch.code, name: branch.name, display_name: branch.display_name ?? '', email: branch.email ?? '', phone: branch.phone ?? '',
      address_line_1: branch.address_line_1 ?? '', address_line_2: branch.address_line_2 ?? '', city: branch.city ?? '', state: branch.state ?? '',
      postal_code: branch.postal_code ?? '', country_code: branch.country_code, timezone: branch.timezone, currency_code: branch.currency_code, branch_type: branch.branch_type,
    })
    setBranchEditId(branch.id); setBranchViewOnly(readOnly); setError(''); setNotice(''); setBranchModalOpen(true)
  }

  async function saveBranch(event: FormEvent) {
    event.preventDefault()
    if (!token || branchViewOnly) return
    setBusy(true); setError(''); setNotice('')
    try {
      const payload = branchPayload()
      if (branchEditId) {
        await updateConfigBranch(token, branchEditId, payload)
        setNotice('Branch details updated successfully.')
      } else {
        await createConfigBranch(token, payload)
        setNotice('Branch created under this organisation.')
      }
      setBranchModalOpen(false); setBranchForm(blankBranch); setBranchEditId(null); await loadBranches()
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  async function openAssignAdmin(branch: ConfigBranch) {
    if (!token) return
    setBranchAdminTarget(branch); setBranchAdminModalOpen(true); setError(''); setNotice(''); setBusy(true)
    try {
      const [users, roles, assignments] = await Promise.all([
        getEmployeeUserOptions(token), listBranchAdminRoleOptions(token), getConfigBranchAdmins(token, branch.id),
      ])
      const adminRoleOptions = roles.filter(role => role.status === 'ACTIVE' && role.role_type === 'CUSTOM' && role.can_assign)
      setAdminUsers(users); setAdminRoles(adminRoleOptions); setBranchAdmins(assignments)
      setAdminUserId(assignments[0]?.user_id ?? ''); setAdminRoleId(assignments[0]?.role_id ?? adminRoleOptions[0]?.id ?? '')
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  async function saveBranchAdmin(event: FormEvent) {
    event.preventDefault()
    if (!token || !branchAdminTarget || !adminUserId || !adminRoleId) return
    setBusy(true); setError(''); setNotice('')
    try {
      const updated = await setConfigBranchAdmin(token, branchAdminTarget.id, adminUserId, adminRoleId)
      setBranchAdmins(updated); setNotice(`Branch administrator assigned for ${branchAdminTarget.name}.`); setBranchAdminModalOpen(false)
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  async function toggleBranch(branch: ConfigBranch) {
    if (!token) return
    setBusy(true); setError(''); setNotice('')
    try { await setConfigBranchStatus(token, branch.id, branch.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'); await loadBranches(); setNotice('Branch status updated.') }
    catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  function openOrganizationEditor(section: EditSection) {
    if (profile) setForm({ name: profile.name, legal_name: profile.legal_name ?? '', email: profile.email ?? '', phone: profile.phone ?? '', website: profile.website ?? '', timezone: profile.timezone, currency_code: profile.currency_code, locale: profile.locale, country_code: profile.country_code, description: profile.description ?? '' })
    setEditSection(section); setEditOpen(true); setError(''); setNotice('')
  }

  const setProfileField = (key: keyof OrganizationProfileInput, value: string) => setForm(old => ({ ...old, [key]: value }))
  const setBranchField = (key: keyof BranchForm, value: string) => setBranchForm(old => ({ ...old, [key]: value }))
  const fields: { key: keyof OrganizationProfileInput; label: string; type?: string; required?: boolean }[] = [
    { key: 'name', label: 'Organization / brand name', required: true }, { key: 'legal_name', label: 'Legal business name' },
    { key: 'email', label: 'Business email', type: 'email' }, { key: 'phone', label: 'Business phone', type: 'tel' },
    { key: 'website', label: 'Website', type: 'url' }, { key: 'timezone', label: 'Timezone', required: true },
    { key: 'currency_code', label: 'Default currency code', required: true }, { key: 'locale', label: 'Locale', required: true },
    { key: 'country_code', label: 'Country code', required: true },
  ]
  const branchFields: { key: keyof BranchForm; label: string; type?: string; required?: boolean }[] = [
    { key: 'code', label: 'Branch code', required: true }, { key: 'name', label: 'Branch name', required: true },
    { key: 'display_name', label: 'Display name' }, { key: 'phone', label: 'Phone', type: 'tel' },
    { key: 'email', label: 'Email', type: 'email' }, { key: 'address_line_1', label: 'Address line 1' },
    { key: 'address_line_2', label: 'Address line 2' }, { key: 'city', label: 'City' }, { key: 'state', label: 'State' },
    { key: 'postal_code', label: 'Postal code' }, { key: 'country_code', label: 'Country code', required: true },
    { key: 'timezone', label: 'Timezone', required: true }, { key: 'currency_code', label: 'Currency code', required: true },
  ]
  const visibleBranches = branches.filter(branch => `${branch.name} ${branch.code} ${branch.city ?? ''} ${branch.state ?? ''}`.toLowerCase().includes(branchSearch.toLowerCase()))
  const sortedBranches = [...visibleBranches].sort((a, b) => {
    const av = String(a[branchSort] ?? '').toLowerCase(); const bv = String(b[branchSort] ?? '').toLowerCase()
    return (av.localeCompare(bv) || a.name.localeCompare(b.name)) * (branchSortDesc ? -1 : 1)
  })
  const branchPageCount = Math.max(1, Math.ceil(sortedBranches.length / branchPageSize))
  const pagedBranches = sortedBranches.slice((branchPage - 1) * branchPageSize, branchPage * branchPageSize)
  const displayValue = (value?: string | null) => value?.trim() || 'Not provided'

  return <div className="space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Organisation</p><h2 className="mt-1 text-2xl font-bold text-slate-900">{tab === 'Branches' ? 'Branches' : tab === 'Settings & Capabilities' ? 'Settings & Capabilities' : 'Organisation details'}</h2><p className="mt-2 max-w-3xl text-sm text-slate-500">{tab === 'Branches' ? 'Manage the branches belonging to your organisation.' : tab === 'Settings & Capabilities' ? 'Enable or disable features for your organisation and manage related branch settings.' : 'Manage your organisation profile, branding and related settings.'}</p></div>
      {tab === 'Organization profile' && <button type="button" onClick={() => openOrganizationEditor('General Information')} disabled={!profile || loading} className={primary}>Edit organisation</button>}
    </header>

    <nav aria-label="Organisation details sections" className="flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-2">
      {([['Organization profile', 'Overview', true], ['Branding', 'Branding', true], ['Registrations & Licences', 'Registrations & Licences', true], ['Contacts', 'Contacts', true], ['Addresses', 'Addresses', true], ['Banking Details', 'Banking Details', true], ['Settings & Capabilities', 'Settings & Capabilities', true], ['Branches', 'Branches', true], ['Organization profile', 'Documents · Final phase', false], ['Organization profile', 'Audit Information · Final phase', false], ['Organization profile', 'License Code · Final phase', false]] as const).map(([value, label, available], index) => <button key={`${label}-${index}`} type="button" disabled={!available} onClick={() => setTab(value)} aria-current={available && tab === value ? 'page' : undefined} title={available ? label : `${label} is not implemented yet`} className={`shrink-0 rounded-lg px-4 py-2.5 text-sm font-semibold transition ${available && tab === value ? 'bg-violet-50 text-violet-800 ring-1 ring-violet-200' : available ? 'text-slate-600 hover:bg-slate-50 hover:text-slate-900' : 'cursor-not-allowed text-slate-300'}`}>{label}</button>)}
    </nav>

    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"><p className="font-semibold">Could not complete the request</p><p className="mt-1">{error}</p>{error.includes('permission') || error.includes('Permission') ? <p className="mt-2">Ask an authorized administrator to register and assign the required Organization Manage permission in User Management &amp; Security → Roles &amp; Permissions.</p> : null}</div>}
    {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</p>}

    {tab === 'Organization profile' && <>
      {loading ? <section className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500" role="status">Loading organisation details…</section> : profile ? <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,.8fr)]">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="mb-5 flex items-center gap-4"><div className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-indigo-50 text-xl font-bold text-indigo-700" aria-hidden="true">{profile.name.trim().slice(0, 1).toUpperCase() || 'O'}</div><div><h3 className="text-lg font-bold text-slate-900">{profile.name}</h3><p className="mt-1 text-sm text-slate-500">{displayValue(profile.legal_name)}</p></div></div>
          <dl className="grid gap-x-6 gap-y-5 sm:grid-cols-2">{[
            ['Business email', profile.email], ['Business phone', profile.phone], ['Website', profile.website], ['Country', profile.country_code], ['Timezone', profile.timezone], ['Default currency', profile.currency_code], ['Locale', profile.locale],
          ].map(([label, value]) => <div key={label}><dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt><dd className="mt-1 break-words text-sm font-semibold text-slate-800">{displayValue(value)}</dd></div>)}</dl>
          <div className="mt-6 border-t border-slate-100 pt-5"><h4 className="text-sm font-semibold text-slate-800">Description</h4><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-600">{displayValue(profile.description)}</p></div>
        </section>
        <aside className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h3 className="text-base font-bold text-slate-900">Account identity</h3><p className="mt-1 text-sm text-slate-500">System-managed identifiers and account status.</p><dl className="mt-5 space-y-4">{[
          ['Organisation code', profile.code], ['Client ID', profile.client_id], ['Workspace hostname', profile.hostname], ['URL slug', profile.slug], ['Account status', profile.status], ['Validity until', profile.validity_until],
        ].map(([label, value]) => <div key={label}><dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt><dd className="mt-1 break-all text-sm font-semibold text-slate-800">{displayValue(value)}</dd></div>)}</dl><p className="mt-5 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-800">Hostname, organisation code, slug and subscription validity are read-only because they affect tenant routing or account lifecycle.</p></aside>
      </div> : <section className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Organisation details could not be loaded.</section>}
      <div className="grid gap-4 xl:grid-cols-2">
        <OrganizationRecordSummary token={token ?? ''} kind="registrations" onEdit={() => openOrganizationEditor('Registrations')} />
        <OrganizationRecordSummary token={token ?? ''} kind="contacts" onEdit={() => openOrganizationEditor('Contacts')} />
        <OrganizationRecordSummary token={token ?? ''} kind="addresses" onEdit={() => openOrganizationEditor('Addresses')} />
        <OrganizationRecordSummary token={token ?? ''} kind="banking" onEdit={() => openOrganizationEditor('Banking Details')} />
        <section className="rounded-2xl border border-slate-200 bg-white p-5"><div className="flex items-center justify-between gap-3"><div><h3 className="font-bold text-slate-900">Branding</h3><p className="mt-1 text-sm text-slate-500">Organisation logo and visual identity</p></div><button type="button" onClick={() => openOrganizationEditor('Branding')} className={secondary}>Edit</button></div></section>
      </div>
      <section className="rounded-2xl border border-slate-200 bg-white p-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-bold text-slate-900">Branches</h3><p className="mt-1 text-sm text-slate-500">{branches.length} branch{branches.length === 1 ? '' : 'es'} linked to this organisation.</p></div><button type="button" className={secondary} onClick={() => setTab('Branches')}>Manage branches</button></div></section>
    </>}

    {tab === 'Settings & Capabilities' && <CapabilityConfigurationPanel />}
    {tab === 'Registrations & Licences' && <OrganizationRecordSummary token={token ?? ''} kind="registrations" onEdit={() => openOrganizationEditor('Registrations')} />}
    {tab === 'Contacts' && <OrganizationRecordSummary token={token ?? ''} kind="contacts" onEdit={() => openOrganizationEditor('Contacts')} />}
    {tab === 'Addresses' && <OrganizationRecordSummary token={token ?? ''} kind="addresses" onEdit={() => openOrganizationEditor('Addresses')} />}
    {tab === 'Banking Details' && <OrganizationRecordSummary token={token ?? ''} kind="banking" onEdit={() => openOrganizationEditor('Banking Details')} />}
    {tab === 'Branding' && <section className="rounded-2xl border border-slate-200 bg-white p-5"><div className="flex items-center justify-between gap-3"><div><h3 className="font-bold text-slate-900">Organisation Branding</h3><p className="mt-1 text-sm text-slate-500">Manage your organisation logo.</p></div><button type="button" onClick={() => openOrganizationEditor('Branding')} className={secondary}>Edit</button></div><p className="mt-4 text-sm text-slate-500">Logo status is managed securely in the edit modal.</p></section>}

    {tab === 'Branches' && <div className="space-y-5">
      <section className="rounded-2xl border border-indigo-100 bg-indigo-50 p-4 sm:p-5">
        <div className="flex items-start gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white text-indigo-700" aria-hidden="true">ⓘ</span><div><h3 className="text-sm font-bold text-indigo-950">Branch administration is managed by the Branch Admin</h3><p className="mt-1 text-sm leading-6 text-indigo-900">For fully managing a branch, like Services, users, Operating Hours, Weekly Offs, Holidays, Closures and other operational settings, log in with the Admin User assigned to that branch.</p></div></div>
      </section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-lg font-bold text-slate-900">Branches</h3><p className="mt-1 text-sm text-slate-500">Create and maintain branch identity, status and branch administrator assignment.</p></div><button type="button" onClick={openCreateBranch} className={primary}>＋ Add Branch</button></div>
        <div className="mb-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end"><label className="block text-sm font-medium text-slate-700">Search branches<input className={input} value={branchSearch} onChange={e => { setBranchSearch(e.target.value); setBranchPage(1) }} placeholder="Search by name, code or location" /></label><p className="text-sm text-slate-500">{visibleBranches.length} result{visibleBranches.length === 1 ? '' : 's'} · {branches.length} total</p></div>
        {pagedBranches.length ? <div className="overflow-x-auto rounded-xl border border-slate-200"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr>
          {([['name','Branch'],['code','Code'],['status','Status']] as const).map(([key,label]) => <th key={key} scope="col" className="px-4 py-3"><button type="button" className="inline-flex items-center gap-1 font-semibold hover:text-slate-900" onClick={() => { if (branchSort === key) setBranchSortDesc(v => !v); else { setBranchSort(key); setBranchSortDesc(false) } }}>{label}<span aria-hidden="true">{branchSort === key ? (branchSortDesc ? '↓' : '↑') : '↕'}</span></button></th>)}
          <th scope="col" className="px-4 py-3">Location</th><th scope="col" className="px-4 py-3">Branch Admin</th><th scope="col" className="px-4 py-3 text-right">Actions</th>
        </tr></thead><tbody className="divide-y divide-slate-100">{pagedBranches.map(branch => <tr key={branch.id} className="hover:bg-slate-50/70">
          <td className="px-4 py-4"><p className="font-semibold text-slate-900">{branch.display_name || branch.name}</p><p className="mt-1 text-xs text-slate-500">{branch.branch_type.replaceAll('_', ' ')} · {branch.timezone}</p></td>
          <td className="px-4 py-4 font-mono text-xs text-slate-600">{branch.code}</td>
          <td className="px-4 py-4"><span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${branch.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{branch.status}</span></td>
          <td className="px-4 py-4 text-slate-600">{[branch.city, branch.state].filter(Boolean).join(', ') || 'Not provided'}</td>
          <td className="px-4 py-4"><button type="button" className="font-semibold text-indigo-700 hover:text-indigo-900" onClick={() => void openAssignAdmin(branch)}>Assign / view admin</button></td>
          <td className="px-4 py-4"><div className="flex justify-end gap-2"><button type="button" className={secondary} onClick={() => openBranch(branch, true)}>View</button><button type="button" className={secondary} onClick={() => openBranch(branch, false)}>Edit</button><button type="button" disabled={busy} className={secondary} onClick={() => void toggleBranch(branch)}>{branch.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button></div></td>
        </tr>)}</tbody></table></div> : <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center"><p className="font-semibold text-slate-800">{branches.length ? 'No branches match your search.' : 'No branches have been created yet.'}</p><p className="mt-1 text-sm text-slate-500">{branches.length ? 'Try another search term.' : 'Add your first branch to start configuring branch administration.'}</p></div>}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3"><p className="text-xs text-slate-500">Showing {sortedBranches.length ? (branchPage - 1) * branchPageSize + 1 : 0}–{Math.min(branchPage * branchPageSize, sortedBranches.length)} of {sortedBranches.length}</p><div className="flex items-center gap-2"><button type="button" className={secondary} disabled={branchPage <= 1} onClick={() => setBranchPage(p => Math.max(1, p - 1))}>Previous</button><span className="px-2 text-sm text-slate-600">Page {Math.min(branchPage, branchPageCount)} of {branchPageCount}</span><button type="button" className={secondary} disabled={branchPage >= branchPageCount} onClick={() => setBranchPage(p => Math.min(branchPageCount, p + 1))}>Next</button></div></div>
      </section>
    </div>}

    {branchModalOpen && <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 p-2 sm:p-5" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget && !busy) setBranchModalOpen(false) }}>
      <section role="dialog" aria-modal="true" aria-labelledby="branch-modal-title" className="flex max-h-[96vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-6"><div><p className="text-xs font-bold uppercase tracking-wide text-indigo-700">Organisation · Branches</p><h2 id="branch-modal-title" className="mt-1 text-xl font-bold text-slate-900">{branchViewOnly ? 'Branch details' : branchEditId ? 'Edit branch' : 'Create branch'}</h2><p className="mt-1 text-sm text-slate-500">Manage only the branch's basic identity and contact details here.</p></div><button type="button" aria-label="Close branch dialog" disabled={busy} onClick={() => setBranchModalOpen(false)} className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xl text-slate-500 hover:bg-slate-100">×</button></header>
        <div className="min-h-0 overflow-y-auto p-5 sm:p-6"><div className="mb-5 rounded-xl border border-indigo-100 bg-indigo-50 p-3 text-sm leading-6 text-indigo-950"><strong>For fully managing a branch</strong>, including Services, users, Operating Hours, Weekly Offs, Holidays and other operational settings, log in with the Admin User assigned to this branch.</div>
          {branchViewOnly ? <dl className="grid gap-4 sm:grid-cols-2">{branchFields.map(f => <div key={f.key}><dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{f.label}</dt><dd className="mt-1 break-words text-sm font-semibold text-slate-800">{String(branchForm[f.key] || 'Not provided')}</dd></div>)}<div><dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Branch type</dt><dd className="mt-1 text-sm font-semibold text-slate-800">{branchForm.branch_type.replaceAll('_', ' ')}</dd></div></dl> : <form id="branch-edit-form" onSubmit={saveBranch} className="grid gap-4 sm:grid-cols-2">{branchFields.map(f => <label key={f.key} className="block text-sm font-medium text-slate-700">{f.label}{f.required && <span className="ml-1 text-red-600">*</span>}<input required={f.required} type={f.type ?? 'text'} value={branchForm[f.key]} onChange={e => setBranchField(f.key, e.target.value)} className={input}/></label>)}<label className="block text-sm font-medium text-slate-700">Branch type<select className={input} value={branchForm.branch_type} onChange={e => setBranchField('branch_type', e.target.value)}><option value="BRANCH">Branch</option><option value="HEAD_OFFICE">Head office</option><option value="FRANCHISE">Franchise</option></select></label></form>}
        </div><footer className="flex flex-wrap justify-between gap-3 border-t border-slate-200 bg-white px-5 py-3 sm:px-6"><div>{branchEditId && <button type="button" disabled={busy} onClick={() => { const branch = branches.find(b => b.id === branchEditId); if (branch) { setBranchModalOpen(false); void openAssignAdmin(branch) } }} className={secondary}>Assign Branch Admin</button>}</div><div className="flex gap-2"><button type="button" disabled={busy} onClick={() => setBranchModalOpen(false)} className={secondary}>Close</button>{!branchViewOnly && <button type="submit" form="branch-edit-form" disabled={busy} className={primary}>{busy ? 'Saving…' : branchEditId ? 'Save changes' : 'Create branch'}</button>}{branchViewOnly && <button type="button" className={primary} onClick={() => { const branch = branches.find(b => b.id === branchEditId); if (branch) openBranch(branch, false) }}>Edit branch</button>}</div></footer>
      </section>
    </div>}

    {branchAdminModalOpen && branchAdminTarget && <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/50 p-2 sm:p-5" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget && !busy) setBranchAdminModalOpen(false) }}>
      <section role="dialog" aria-modal="true" aria-labelledby="branch-admin-title" className="flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4"><div><p className="text-xs font-bold uppercase tracking-wide text-indigo-700">Branch administration</p><h2 id="branch-admin-title" className="mt-1 text-xl font-bold text-slate-900">Assign Branch Admin</h2><p className="mt-1 text-sm text-slate-500">{branchAdminTarget.name} · {branchAdminTarget.code}</p></div><button type="button" aria-label="Close assign branch admin dialog" disabled={busy} onClick={() => setBranchAdminModalOpen(false)} className="grid h-9 w-9 place-items-center rounded-lg text-xl text-slate-500 hover:bg-slate-100">×</button></header>
        <div className="min-h-0 overflow-y-auto p-5"><div className="mb-4 rounded-xl bg-slate-50 p-3 text-sm leading-6 text-slate-600">The assigned user must be active in this organisation. Assigning a new admin role replaces the currently assigned branch admin role.</div>
          <div className="mb-5"><h3 className="text-sm font-bold text-slate-900">Current branch admin</h3>{branchAdmins.length ? <div className="mt-2 space-y-2">{branchAdmins.map(admin => <div key={admin.assignment_id} className="rounded-xl border border-slate-200 p-3"><p className="text-sm font-semibold text-slate-800">{admin.display_name}</p><p className="mt-1 text-xs text-slate-500">{admin.username}{admin.email ? ` · ${admin.email}` : ''}</p><span className="mt-2 inline-flex rounded-full bg-indigo-50 px-2 py-1 text-xs font-semibold text-indigo-700">{admin.role_name}</span></div>)}</div> : <p className="mt-2 rounded-lg border border-dashed border-slate-300 p-3 text-sm text-slate-500">No branch admin is currently assigned.</p>}</div>
          {adminRoles.length ? <form id="branch-admin-form" onSubmit={saveBranchAdmin} className="space-y-4"><label className="block text-sm font-medium text-slate-700">Active organisation user<select required className={input} value={adminUserId} onChange={e => setAdminUserId(e.target.value)}><option value="">Select user</option>{adminUsers.map(user => <option key={user.id} value={user.id}>{user.username}</option>)}</select></label><label className="block text-sm font-medium text-slate-700">Branch admin role<select required className={input} value={adminRoleId} onChange={e => setAdminRoleId(e.target.value)}><option value="">Select admin role</option>{adminRoles.map(role => <option key={role.id} value={role.id}>{role.name} ({role.code})</option>)}</select></label>{!adminUsers.length && <p className="text-sm text-amber-800">No active organisation users are available. Create or activate a user in User Management first.</p>}</form> : <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm leading-6 text-amber-900">No active custom role grants role assignment at this branch. Create and configure a Branch Admin role in User Management &amp; Security → Roles &amp; Permissions, then return here.</div>}
        </div><footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3"><button type="button" disabled={busy} onClick={() => setBranchAdminModalOpen(false)} className={secondary}>Close</button>{adminRoles.length > 0 && <button type="submit" form="branch-admin-form" disabled={busy || !adminUserId || !adminRoleId} className={primary}>{busy ? 'Saving…' : 'Assign Branch Admin'}</button>}</footer>
      </section>
    </div>}

    {editOpen && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-2 sm:p-5" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget && !busy) setEditOpen(false) }}>
      <section role="dialog" aria-modal="true" aria-labelledby="organization-edit-title" className="flex max-h-[96vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-6"><div><p className="text-xs font-bold uppercase tracking-[.12em] text-indigo-700">Organisation settings</p><h2 id="organization-edit-title" className="mt-1 text-xl font-bold text-slate-900">Edit organisation</h2><p className="mt-1 text-sm text-slate-500">Manage the organisation and its related records in one place.</p></div><button type="button" aria-label="Close edit organisation dialog" disabled={busy} onClick={() => setEditOpen(false)} className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xl text-slate-500 hover:bg-slate-100 disabled:opacity-50">×</button></header>
        <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden md:grid-cols-[235px_minmax(0,1fr)]">
          <nav aria-label="Organisation edit sections" className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-slate-50 p-2 md:block md:overflow-y-auto md:border-b-0 md:border-r md:p-3">{editSections.map(section => <button key={section.label} type="button" onClick={() => setEditSection(section.label)} className={`flex min-w-max items-start gap-3 rounded-xl px-3 py-2.5 text-left md:mb-1 md:w-full ${editSection === section.label ? 'bg-indigo-100 text-indigo-900' : 'text-slate-600 hover:bg-white hover:text-slate-900'}`}><span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${section.available ? 'bg-emerald-500' : 'bg-slate-300'}`} aria-hidden="true"/><span><span className="block text-sm font-semibold">{section.label}</span><span className="mt-0.5 hidden text-xs leading-4 text-slate-500 md:block">{section.description}</span></span></button>)}</nav>
          <div className="min-h-0 overflow-y-auto p-5 sm:p-6">
            {editSection === 'General Information' && <form id="organization-profile-form" onSubmit={saveProfile} className="space-y-5"><div><h3 className="text-base font-bold text-slate-900">General information</h3><p className="mt-1 text-sm text-slate-500">Update the organisation's public and business profile. System identifiers remain read-only.</p></div><div className="grid gap-4 sm:grid-cols-2">{fields.map(f => <label key={f.key} className="block text-sm font-medium text-slate-700">{f.label}{f.required && <span className="ml-1 text-red-600">*</span>}<input required={f.required} type={f.type ?? 'text'} value={String(form[f.key] ?? '')} onChange={e => setProfileField(f.key, e.target.value)} className={input}/></label>)}<label className="block text-sm font-medium text-slate-700 sm:col-span-2">Description<textarea rows={4} value={form.description ?? ''} onChange={e => setProfileField('description', e.target.value)} className={input}/></label></div><div className="rounded-xl bg-slate-50 p-4"><p className="text-sm font-semibold text-slate-800">System-managed identity</p><p className="mt-1 text-xs leading-5 text-slate-500">Code: {profile?.code ?? '—'} · Hostname: {profile?.hostname ?? '—'} · Slug: {profile?.slug ?? '—'}. These fields cannot be changed from this form.</p></div><div className="flex justify-end border-t border-slate-100 pt-4"><button type="submit" disabled={busy || loading} className={primary}>{busy ? 'Saving…' : 'Save organisation details'}</button></div></form>}
            {['Branding','Registrations','Licences','Contacts','Addresses','Banking Details'].includes(editSection) && token && <OrganizationEditRecords token={token} section={editSection as 'Branding'|'Registrations'|'Licences'|'Contacts'|'Addresses'|'Banking Details'} onSaved={() => { setNotice('Organisation information saved.'); void loadProfile() }} />}
            {['Documents','Audit Information'].includes(editSection) && <div className="flex min-h-[260px] flex-col items-start justify-center"><div className="grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-500" aria-hidden="true">◷</div><h3 className="mt-4 text-base font-bold text-slate-900">{editSection}</h3><p className="mt-2 max-w-md text-sm leading-6 text-slate-500">This section is reserved for the final phase. It is intentionally not editable yet.</p><span className="mt-4 rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">To be done in final phase</span></div>}
          </div>
        </div>
        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-white px-5 py-3 sm:px-6"><p className="text-xs text-slate-500">Save each section from its own form. Changes are reflected in the organisation overview.</p><button type="button" disabled={busy} onClick={() => setEditOpen(false)} className={secondary}>Close</button></footer>
      </section>
    </div>}
  </div>
}
