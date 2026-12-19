import { useEffect, useState, type FormEvent } from 'react'
import SettingsFormDialog from '../branchOperations/SettingsFormDialog'
import { useAuth } from '../auth/AuthContext'
import {
  createConfigDesignation, createConfigSkill, listConfigDesignations, listConfigSkills,
  setConfigDesignationStatus, setConfigSkillStatus, type ConfigCatalogItem,
} from '../../lib/api'

export type ConfigurationTab = 'Designations' | 'Skills'
type Form = { code: string; name: string; description: string }
const emptyForm: Form = { code: '', name: '', description: '' }
const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'

type ConfigurationPageProps = { initialTab?: ConfigurationTab; canManage: boolean }

export default function ConfigurationPage({ initialTab = 'Designations', canManage }: ConfigurationPageProps) {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [tab, setTab] = useState<ConfigurationTab>(initialTab)
  const [designations, setDesignations] = useState<ConfigCatalogItem[]>([])
  const [skills, setSkills] = useState<ConfigCatalogItem[]>([])
  const [form, setForm] = useState<Form | null>(null)
  const [formError, setFormError] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!token) return
    let active = true
    Promise.all([listConfigDesignations(token), listConfigSkills(token)])
      .then(([designationRows, skillRows]) => {
        if (!active) return
        setDesignations(designationRows)
        setSkills(skillRows)
      })
      .catch(e => {
        if (active) setError(e instanceof Error ? e.message : 'Unable to load organization settings')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token])

  const title = tab === 'Designations' ? 'Designations' : 'Skills & Qualifications'
  const label = tab === 'Designations' ? 'Designation' : 'Skill'
  const items = tab === 'Designations' ? designations : skills
  const setItems = tab === 'Designations' ? setDesignations : setSkills

  function openForm() {
    setError('')
    setFormError('')
    setNotice('')
    setForm(emptyForm)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!token || !form || !canManage || busy) return
    setBusy(true)
    setFormError('')
    const payload = { code: form.code.trim().toUpperCase(), name: form.name.trim(), description: form.description || null }
    try {
      const created = tab === 'Designations' ? await createConfigDesignation(token, payload) : await createConfigSkill(token, payload)
      setItems(current => [...current, created])
      setForm(null)
      setNotice(`${label} created.`)
    } catch (e) {
      setFormError(e instanceof Error ? e.message : `Unable to create ${label.toLowerCase()}`)
    } finally {
      setBusy(false)
    }
  }

  async function toggleStatus(item: ConfigCatalogItem) {
    if (!token || !canManage || busy) return
    setBusy(true)
    setError('')
    setNotice('')
    const status = item.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'
    try {
      const updated = tab === 'Designations' ? await setConfigDesignationStatus(token, item.id, status) : await setConfigSkillStatus(token, item.id, status)
      setItems(current => current.map(row => row.id === updated.id ? updated : row))
      setNotice(`${label} ${status.toLowerCase()}.`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to update status')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Organization Settings</p>
        <h2 className="mt-1 text-2xl font-bold text-slate-900">{title}</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
          Maintain organization-wide employee master data. These options are available for staff records across your branches.
        </p>
      </header>
      <nav aria-label="Organization settings sections" className="flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-white p-2">
        {(['Designations', 'Skills'] as const).map(value => (
          <button
            key={value}
            type="button"
            disabled={busy}
            aria-current={tab === value ? 'page' : undefined}
            onClick={() => { setTab(value); setError(''); setNotice(''); setForm(null) }}
            className={`rounded-lg px-4 py-2.5 text-sm font-semibold transition ${tab === value ? 'bg-violet-50 text-violet-800 ring-1 ring-violet-200' : 'text-slate-600 hover:bg-slate-50'}`}
          >
            {value === 'Skills' ? 'Skills & Qualifications' : value}
          </button>
        ))}
      </nav>
      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <p className="font-semibold">Could not complete the request</p>
          <p className="mt-1">{error}</p>
        </div>
      )}
      {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</p>}
      <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm text-slate-600">{items.length} record{items.length === 1 ? '' : 's'} · available to all branches</p>
            <span className="rounded-full bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800">
              {items.filter(item => item.status === 'ACTIVE').length} active
            </span>
          </div>
          {canManage && (
            <button type="button" className={primary} disabled={loading || busy} onClick={() => openForm()}>
              + Add {label}
            </button>
          )}
        </div>
        {loading ? (
          <p role="status" className="rounded-xl bg-slate-50 p-5 text-sm text-slate-500">Loading organization settings…</p>
        ) : items.length ? (
          <div className="max-h-[60dvh] overflow-auto rounded-xl border border-slate-200">
            <table aria-label={title} className="w-full min-w-[540px] text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th scope="col" className="px-4 py-3">Name</th>
                  <th scope="col" className="px-4 py-3">Code</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  {canManage && <th scope="col" className="px-4 py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[...items].sort((a, b) => a.name.localeCompare(b.name)).map(item => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 wrap-anywhere">
                      <p className="font-semibold text-slate-800">{item.name}</p>
                      {item.description && <p className="mt-1 max-w-sm text-xs leading-5 text-slate-500">{item.description}</p>}
                    </td>
                    <td className="px-4 py-3 text-slate-600 wrap-anywhere">{item.code}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${item.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>
                        {item.status}
                      </span>
                    </td>
                    {canManage && (
                      <td className="w-px px-4 py-2">
                        <button type="button" disabled={busy} onClick={() => void toggleStatus(item)} className={secondary}>
                          {item.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">
            No {tab.toLowerCase()} have been added yet.
          </p>
        )}
      </section>

      {canManage && form && (
        <SettingsFormDialog
          title={`Add ${label}`}
          busy={busy}
          error={formError}
          onCancel={() => setForm(null)}
          onSubmit={save}
        >
          <label className="block text-sm font-medium text-slate-700">
            Code
            <input
              className={input}
              required
              maxLength={100}
              value={form.code}
              onChange={e => setForm({ ...form, code: e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '_') })}
              placeholder={tab === 'Designations' ? 'SENIOR_STYLIST' : 'HAIR_COLORING'}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Name
            <input
              className={input}
              required
              maxLength={150}
              value={form.name}
              onChange={e => setForm({ ...form, name: e.target.value })}
              placeholder={tab === 'Designations' ? 'Senior Stylist' : 'Hair Coloring'}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Description
            <textarea
              className={input}
              rows={3}
              value={form.description}
              onChange={e => setForm({ ...form, description: e.target.value })}
            />
          </label>
        </SettingsFormDialog>
      )}
    </div>
  )
}
