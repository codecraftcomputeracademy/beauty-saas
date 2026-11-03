import { useCallback, useEffect, useState, type FormEvent } from 'react'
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

export default function ConfigurationPage({ initialTab = 'Designations' }: { initialTab?: ConfigurationTab }) {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [tab, setTab] = useState<ConfigurationTab>(initialTab)
  const [designations, setDesignations] = useState<ConfigCatalogItem[]>([])
  const [skills, setSkills] = useState<ConfigCatalogItem[]>([])
  const [form, setForm] = useState<Form>(emptyForm)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    if (!token) return
    setLoading(true); setError('')
    try {
      const [designationRows, skillRows] = await Promise.all([listConfigDesignations(token), listConfigSkills(token)])
      setDesignations(designationRows); setSkills(skillRows)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to load organization settings') }
    finally { setLoading(false) }
  }, [token])
  useEffect(() => { void load() }, [load])

  const items = tab === 'Designations' ? designations : skills
  const setItems = tab === 'Designations' ? setDesignations : setSkills
  async function create(event: FormEvent) {
    event.preventDefault(); if (!token) return
    setBusy(true); setError(''); setNotice('')
    const payload = { code: form.code.trim().toUpperCase(), name: form.name.trim(), description: form.description || null }
    try {
      const created = tab === 'Designations' ? await createConfigDesignation(token, payload) : await createConfigSkill(token, payload)
      setItems(current => [...current, created].sort((a, b) => a.name.localeCompare(b.name)))
      setForm(emptyForm); setNotice(`${tab === 'Designations' ? 'Designation' : 'Skill'} created.`)
    } catch (e) { setError(e instanceof Error ? e.message : `Unable to create ${tab.toLowerCase()}`) }
    finally { setBusy(false) }
  }
  async function toggleStatus(item: ConfigCatalogItem) {
    if (!token) return
    setBusy(true); setError(''); setNotice('')
    const status = item.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'
    try {
      const updated = tab === 'Designations' ? await setConfigDesignationStatus(token, item.id, status) : await setConfigSkillStatus(token, item.id, status)
      setItems(current => current.map(row => row.id === updated.id ? updated : row)); setNotice(`${tab === 'Designations' ? 'Designation' : 'Skill'} ${status.toLowerCase()}.`)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to update status') }
    finally { setBusy(false) }
  }

  return <div className="space-y-6">
    <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Organization Settings</p><h2 className="mt-1 text-2xl font-bold text-slate-900">{tab === 'Designations' ? 'Designations' : 'Skills & Qualifications'}</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Maintain organization-wide employee master data. These options are available for staff records across your branches.</p></header>
    <nav aria-label="Organization settings sections" className="flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-2">{(['Designations', 'Skills'] as const).map(value => <button key={value} type="button" aria-current={tab === value ? 'page' : undefined} onClick={() => { setTab(value); setForm(emptyForm); setError(''); setNotice('') }} className={`shrink-0 rounded-lg px-4 py-2.5 text-sm font-semibold transition ${tab === value ? 'bg-violet-50 text-violet-800 ring-1 ring-violet-200' : 'text-slate-600 hover:bg-slate-50'}`}>{value === 'Skills' ? 'Skills & Qualifications' : value}</button>)}</nav>
    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"><p className="font-semibold">Could not complete the request</p><p className="mt-1">{error}</p></div>}
    {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</p>}
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(280px,.8fr)_minmax(0,1.5fr)]">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="mb-5"><h3 className="text-base font-bold text-slate-900">Add {tab === 'Designations' ? 'designation' : 'skill'}</h3><p className="mt-1 text-sm text-slate-500">Create a reusable organization-level option.</p></div><form onSubmit={create} className="space-y-4"><label className="block text-sm font-medium text-slate-700">Code<input className={input} required maxLength={100} value={form.code} onChange={e => setForm(current => ({ ...current, code: e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '_') }))} placeholder={tab === 'Designations' ? 'SENIOR_STYLIST' : 'HAIR_COLORING'}/></label><label className="block text-sm font-medium text-slate-700">Name<input className={input} required maxLength={150} value={form.name} onChange={e => setForm(current => ({ ...current, name: e.target.value }))} placeholder={tab === 'Designations' ? 'Senior Stylist' : 'Hair Coloring'}/></label><label className="block text-sm font-medium text-slate-700">Description<textarea className={input} rows={3} value={form.description} onChange={e => setForm(current => ({ ...current, description: e.target.value }))}/></label><div className="flex justify-end border-t border-slate-100 pt-4"><button disabled={busy} className={primary}>{busy ? 'Saving…' : `Create ${tab === 'Designations' ? 'designation' : 'skill'}`}</button></div></form></section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="mb-5 flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-base font-bold text-slate-900">Organization {tab === 'Designations' ? 'designations' : 'skills'}</h3><p className="mt-1 text-sm text-slate-500">{items.length} record{items.length === 1 ? '' : 's'} · available to all branches</p></div><span className="rounded-full bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800">{items.filter(item => item.status === 'ACTIVE').length} active</span></div>
        {loading ? <p role="status" className="rounded-xl bg-slate-50 p-5 text-sm text-slate-500">Loading organization settings…</p> : items.length ? <div className="overflow-x-auto rounded-xl border border-slate-200"><table className="w-full min-w-[540px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Code</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Action</th></tr></thead><tbody className="divide-y divide-slate-100">{[...items].sort((a, b) => a.name.localeCompare(b.name)).map(item => <tr key={item.id}><td className="px-4 py-3"><p className="font-semibold text-slate-800">{item.name}</p>{item.description && <p className="mt-1 max-w-sm text-xs leading-5 text-slate-500">{item.description}</p>}</td><td className="px-4 py-3 text-slate-600">{item.code}</td><td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${item.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{item.status}</span></td><td className="px-4 py-3"><button type="button" disabled={busy} onClick={() => void toggleStatus(item)} className={secondary}>{item.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button></td></tr>)}</tbody></table></div> : <p className="rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">No {tab.toLowerCase()} have been added yet.</p>}
      </section>
    </div>
  </div>
}
