import { useCallback, useEffect, useMemo, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import {
  ApiRequestError, applyConfigurationChange, getCapabilityConfiguration, listConfigBranches,
  previewCapabilityChange, submitCapabilityChange, type CapabilityConfigurationItem, type ConfigBranch,
} from '../../lib/api'

const field = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const button = 'rounded-lg bg-indigo-700 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
const errorText = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'

export default function CapabilityConfigurationPanel() {
  const { session } = useAuth()
  const token = session?.access_token
  const [branches, setBranches] = useState<ConfigBranch[]>([])
  const [branchId, setBranchId] = useState('')
  const [items, setItems] = useState<CapabilityConfigurationItem[]>([])
  const [reason, setReason] = useState('')
  const [busyKey, setBusyKey] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [pending, setPending] = useState<{ item: CapabilityConfigurationItem; state: 'ENABLED'|'DISABLED'|'INHERIT'; blockers: {code:string;message:string}[]; warnings: {code:string;message:string}[] } | null>(null)

  const reload = useCallback(async () => {
    if (!token) return
    setLoading(true); setError('')
    try {
      const result = await getCapabilityConfiguration(token, branchId || undefined)
      setItems(result.items)
    } catch (e) { setError(errorText(e)) } finally { setLoading(false) }
  }, [token, branchId])

  useEffect(() => { if (!token) return; listConfigBranches(token).then(setBranches).catch(e => setError(errorText(e))) }, [token])
  useEffect(() => { void reload() }, [reload])

  const grouped = useMemo(() => items.reduce<Record<string, CapabilityConfigurationItem[]>>((acc, item) => {
    (acc[item.group_key || 'OTHER'] ||= []).push(item); return acc
  }, {}), [items])

  async function prepare(item: CapabilityConfigurationItem, state: 'ENABLED'|'DISABLED'|'INHERIT') {
    if (!token) return
    setBusyKey(item.capability_key); setError(''); setNotice(''); setPending(null)
    try {
      const preview = await previewCapabilityChange(token, branchId ? 'BRANCH' : 'ORGANIZATION', branchId || null, item.capability_key, state)
      setPending({ item, state, blockers: preview.blockers || [], warnings: preview.warnings || [] })
    } catch (e) { setError(errorText(e)) } finally { setBusyKey('') }
  }

  async function confirmChange() {
    if (!token || !pending) return
    setBusyKey(pending.item.capability_key); setError(''); setNotice('')
    try {
      const request = await submitCapabilityChange(token, branchId ? 'BRANCH' : 'ORGANIZATION', branchId || null, pending.item.capability_key, pending.state, reason.trim())
      if (request.status === 'READY_TO_APPLY') {
        const applied = await applyConfigurationChange(token, request.id)
        setNotice(applied.status === 'APPLIED' ? 'Capability setting updated.' : `Change status: ${applied.status}.`)
      } else if (request.status === 'PENDING_APPROVAL') {
        setNotice('Change submitted and is awaiting approval. A different authorized user must approve it.')
      } else { setNotice(`Change submitted with status: ${request.status}.`) }
      setPending(null); setReason(''); await reload()
    } catch (e) { setError(errorText(e)) } finally { setBusyKey('') }
  }

  const [selectedKey, setSelectedKey] = useState('')
  const [detailTab, setDetailTab] = useState<'Overview' | 'Dependencies' | 'Branches' | 'Settings' | 'History'>('Overview')
  const [search, setSearch] = useState('')
  const selected = items.find(item => item.capability_key === selectedKey) ?? items[0] ?? null
  const filteredGroups = Object.entries(grouped).map(([group, rows]) => [group, rows.filter(item => `${item.name} ${item.description ?? ''} ${item.capability_key}`.toLowerCase().includes(search.toLowerCase()))] as const).filter(([, rows]) => rows.length)

  return <section className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4">
      <div><h3 className="text-base font-bold text-slate-900">Settings & Capabilities</h3><p className="mt-1 text-sm text-slate-500">Enable or disable features for your organisation and manage permitted branch overrides.</p></div>
      <div className="flex items-center gap-2"><label className="text-xs font-semibold text-slate-600" htmlFor="capability-scope">Scope</label><select id="capability-scope" className={field} value={branchId} onChange={e => { setBranchId(e.target.value); setPending(null) }}><option value="">Organisation</option>{branches.filter(x => x.status === 'ACTIVE').map(x => <option key={x.id} value={x.id}>{x.name} · {x.code}</option>)}</select><button type="button" onClick={() => void reload()} disabled={loading} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 disabled:opacity-50">{loading ? 'Refreshing…' : 'Refresh'}</button></div>
    </div>
    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
    {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</div>}
    {pending && <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-5"><h3 className="font-semibold text-slate-900">Review change: {pending.item.name}</h3><p className="mt-1 text-sm text-slate-600">Set {branchId ? 'branch override' : 'organisation state'} to <strong>{pending.state}</strong>?</p>{pending.blockers.length > 0 && <div className="mt-3 space-y-1 text-sm text-red-700">{pending.blockers.map((x,i)=><p key={`${x.code}-${i}`}>• {x.message}</p>)}</div>}{pending.warnings.length > 0 && <div className="mt-3 space-y-1 text-sm text-amber-800">{pending.warnings.map((x,i)=><p key={`${x.code}-${i}`}>• {x.message}</p>)}</div>}<label className="mt-4 block text-sm font-medium text-slate-700">Reason (optional)<input value={reason} onChange={e=>setReason(e.target.value)} maxLength={2000} placeholder="Why is this configuration changing?" className={`${field} mt-1 w-full`} /></label><div className="mt-4 flex gap-2"><button type="button" disabled={busyKey!==''||pending.blockers.length>0} onClick={()=>void confirmChange()} className={button}>Confirm change</button><button type="button" onClick={()=>setPending(null)} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700">Cancel</button></div></div>}
    {loading && items.length===0 ? <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Loading capabilities…</div> : items.length === 0 ? <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">{error ? 'Capabilities could not be loaded.' : 'No active capabilities are configured.'}</div> : <div className="grid items-start gap-4 xl:grid-cols-[minmax(320px,.82fr)_minmax(0,1.35fr)]">
      <aside className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 p-3"><input aria-label="Search capabilities" className={`${field} w-full`} value={search} onChange={e=>setSearch(e.target.value)} placeholder="⌕  Search capabilities…"/><p className="mt-2 text-xs text-slate-500">{items.length} capabilities · {filteredGroups.reduce((n,[,rows])=>n+rows.length,0)} shown</p></div>
        <div className="max-h-[720px] overflow-y-auto">{filteredGroups.map(([group, rows])=><section key={group}><div className="sticky top-0 border-y border-slate-100 bg-violet-50/70 px-4 py-2 text-xs font-bold uppercase tracking-wide text-violet-800">{group.replaceAll('_',' ')} <span className="ml-1 font-medium text-slate-500">{rows.length}</span></div>{rows.map(item=><button type="button" key={item.id} onClick={()=>{setSelectedKey(item.capability_key);setDetailTab('Overview')}} className={`flex w-full items-center gap-3 border-b border-slate-100 px-3 py-3 text-left transition hover:bg-slate-50 ${selected?.id===item.id?'border-l-2 border-l-violet-600 bg-violet-50/70':''}`}><span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-violet-50 text-lg text-violet-700">◈</span><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold text-slate-900">{item.name}</span><span className="mt-0.5 block truncate text-xs text-slate-500">{item.description || item.capability_key}</span></span><span className={`shrink-0 rounded-full px-2 py-1 text-[10px] font-semibold ${item.effective_state==='ENABLED'?'bg-emerald-100 text-emerald-700':'bg-slate-100 text-slate-600'}`}>{item.effective_state==='ENABLED'?'Enabled':'Disabled'}</span><span className="text-slate-400">›</span></button>)}</section>)}</div>
      </aside>
      {selected && <section className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 p-5"><div className="flex flex-wrap items-start justify-between gap-3"><div className="flex min-w-0 gap-4"><span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-violet-50 text-2xl text-violet-700">◈</span><div><div className="flex flex-wrap items-center gap-2"><h3 className="text-xl font-bold text-slate-900">{selected.name}</h3><span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">{selected.classification === 'CORE' ? 'Core Feature' : 'Optional Feature'}</span></div><p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">{selected.description || selected.capability_key}</p></div></div><span className={`rounded-full px-3 py-1.5 text-xs font-semibold ${selected.effective_state==='ENABLED'?'bg-emerald-100 text-emerald-700':'bg-slate-100 text-slate-600'}`}>● {selected.effective_state==='ENABLED'?'Enabled':'Disabled'}</span></div></div>
        <nav aria-label="Capability details" className="flex gap-1 overflow-x-auto border-b border-slate-200 px-4 pt-2">{(['Overview','Dependencies','Branches','Settings','History'] as const).map(t=><button key={t} type="button" onClick={()=>setDetailTab(t)} className={`shrink-0 border-b-2 px-3 py-3 text-sm font-medium ${detailTab===t?'border-violet-700 text-violet-800':'border-transparent text-slate-600 hover:text-slate-900'}`}>{t}</button>)}</nav>
        <div className="space-y-4 p-5">
          {detailTab==='Overview' && <><div className="rounded-xl bg-slate-50 p-4"><h4 className="text-sm font-bold text-slate-900">Capability overview</h4><div className="mt-3 grid gap-3 sm:grid-cols-2"><div><p className="text-xs text-slate-500">Organisation level</p><p className="mt-1 text-sm font-semibold text-slate-800">{selected.organization_state}</p></div><div><p className="text-xs text-slate-500">Effective availability</p><p className="mt-1 text-sm font-semibold text-slate-800">{selected.effective_state}</p></div><div><p className="text-xs text-slate-500">Branch override</p><p className="mt-1 text-sm font-semibold text-slate-800">{selected.branch_override_allowed?'Allowed':'Not allowed'}</p></div><div><p className="text-xs text-slate-500">Required</p><p className="mt-1 text-sm font-semibold text-slate-800">{selected.classification==='CORE'?'Yes (Core Feature)':'No (Optional Feature)'}</p></div></div></div><div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4"><div><h4 className="text-sm font-bold text-slate-900">Configure availability</h4><p className="mt-1 text-xs text-slate-500">{branchId?'Changes apply to the selected branch only.':'Changes apply across the organisation unless overridden.'}</p></div><select aria-label={`Capability state for ${selected.name}`} className={field} value={branchId?(selected.branch_state||'INHERIT'):selected.organization_state} disabled={(!branchId&&selected.classification==='CORE')||(Boolean(branchId&&!selected.branch_override_allowed))||busyKey===selected.capability_key} onChange={e=>void prepare(selected,e.target.value as 'ENABLED'|'DISABLED'|'INHERIT')}><option value="ENABLED">Enabled</option><option value="DISABLED">Disabled</option>{branchId&&selected.branch_override_allowed&&<option value="INHERIT">Inherit organisation</option>}</select></div></>}
          {detailTab==='Dependencies' && <div><h4 className="font-bold text-slate-900">Dependencies</h4>{selected.dependencies.length?<ul className="mt-3 space-y-2">{selected.dependencies.map(dep=><li key={dep.capability_key} className="rounded-xl border border-slate-200 p-3 text-sm"><span className="font-semibold">{dep.name}</span><span className="ml-2 text-xs text-slate-500">{dep.capability_key}</span></li>)}</ul>:<p className="mt-2 text-sm text-slate-500">This capability has no declared dependencies.</p>}</div>}
          {detailTab==='Branches' && <div><h4 className="font-bold text-slate-900">Branch availability</h4><p className="mt-2 text-sm text-slate-600">Choose a branch from the scope selector above to inspect its effective state and configure an override.</p><p className="mt-3 text-sm">Override policy: <strong>{selected.branch_override_allowed?'Allowed':'Not allowed for this capability'}</strong></p></div>}
          {detailTab==='Settings' && <div><h4 className="font-bold text-slate-900">Capability settings</h4><p className="mt-2 text-sm text-slate-600">Capability key: <code>{selected.capability_key}</code></p><p className="mt-1 text-sm text-slate-600">Configuration source: {selected.configuration_source.replaceAll('_',' ').toLowerCase()}.</p><p className="mt-1 text-sm text-slate-600">{selected.classification==='CORE'?'Core capabilities are required and cannot be disabled.':'Optional capabilities can be enabled or disabled subject to dependency validation.'}</p></div>}
          {detailTab==='History' && <div><h4 className="font-bold text-slate-900">Configuration history</h4><p className="mt-2 text-sm text-slate-600">Changes to this capability are validated and recorded in the configuration audit log. Use Configuration History to review submitted and applied changes.</p></div>}
        </div>
      </section>}
    </div>}
  </section>
}
