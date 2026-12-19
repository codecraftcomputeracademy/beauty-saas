import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { apiRequest, type Customer } from '../../lib/api'

export const input = 'w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100'
export const primary = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50'
export const secondary = 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50'
export const customerName = (c: Customer) => c.display_name || [c.first_name, c.last_name].filter(Boolean).join(' ')
export const messageOf = (e: unknown) => e instanceof Error ? e.message : 'Unable to complete the request.'
export type PageResult<T> = { items: T[]; total: number; offset: number; limit: number }

export function usePage<T>(token: string, path: string | null, refresh = 0) {
  const [data, setData] = useState<PageResult<T>>({ items: [], total: 0, offset: 0, limit: 25 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    let current = true
    setLoading(true); setError('')
    const timer = window.setTimeout(() => {
      if (!path || !token) { if (current) { setData({ items: [], total: 0, offset: 0, limit: 25 }); setLoading(false) }; return }
      apiRequest<PageResult<T>>(path, { token })
        .then(result => { if (current) setData(result) })
        .catch(e => { if (current) setError(messageOf(e)) })
        .finally(() => { if (current) setLoading(false) })
    }, 200)
    return () => { current = false; window.clearTimeout(timer) }
  }, [token, path, refresh])
  return { data, loading, error }
}

export function Dialog({ title, children, close, busy = false }: { title: string; children: ReactNode; close: () => void; busy?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => { ref.current?.showModal() }, [])
  return <dialog ref={ref} aria-labelledby={id} onCancel={e => { e.preventDefault(); if (!busy) close() }}
    className="m-auto max-h-[92dvh] w-[min(96vw,72rem)] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl backdrop:bg-slate-950/50">
    <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b bg-white p-4"><h3 id={id} className="text-lg font-bold">{title}</h3><button className={secondary} disabled={busy} onClick={close}>Close</button></header>
    <div className="space-y-4 p-4 sm:p-5">{children}</div>
  </dialog>
}

export function Feedback({ error, notice }: { error?: string; notice?: string }) {
  return <>{error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    {notice && <p role="status" className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}</>
}

export function Pager({ page, total, loading, onChange, size = 25 }: { page: number; total: number; loading: boolean; onChange: (n: number) => void; size?: number }) {
  const pages = Math.max(1, Math.ceil(total / size))
  return <div className="flex flex-wrap items-center justify-between gap-3 border-t p-3 text-sm">
    <span>{loading ? 'Loading…' : total + ' records'} · Page {page} of {pages}</span><div className="flex gap-2">
      <button className={secondary} disabled={loading || page <= 1} onClick={() => onChange(page - 1)}>Previous</button>
      <button className={secondary} disabled={loading || page >= pages} onClick={() => onChange(page + 1)}>Next</button>
    </div></div>
}

export function CustomerPicker({ token, selected, onSelect, excludeId, label = 'Find customer', disabled = false }: {
  token: string; selected: Customer | null; onSelect: (c: Customer | null) => void; excludeId?: string; label?: string; disabled?: boolean
}) {
  const [q, setQ] = useState('')
  const { data, loading, error } = usePage<Customer>(token, q.trim() && !selected ? '/customers?include_total=true&status=ACTIVE&limit=20&q=' + encodeURIComponent(q) : null)
  return <div className="space-y-2"><label className="block space-y-1 text-sm font-medium"><span>{label}</span>
    {selected ? <span className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-200 p-3"><span>{customerName(selected)} · {selected.customer_code} · {selected.phone || 'No phone'}</span><button type="button" className={secondary} disabled={disabled} onClick={() => onSelect(null)}>Change</button></span>
      : <input className={input} disabled={disabled} placeholder="Name, code, phone or email" value={q} onChange={e => setQ(e.target.value)} />}
  </label><Feedback error={error} />
  {!selected && q.trim() && <div className="max-h-52 space-y-1 overflow-y-auto" aria-label="Matching customers">
    {loading ? <p role="status">Searching…</p> : data.items.filter(c => c.id !== excludeId).map(c => <button type="button" key={c.id} disabled={disabled} onClick={() => onSelect(c)} className="block w-full rounded-lg border p-3 text-left text-sm hover:bg-indigo-50">{customerName(c)} · {c.customer_code} · {c.phone || c.email || 'No contact'}</button>)}
    {!loading && !error && !data.items.filter(c => c.id !== excludeId).length && <p className="text-sm text-slate-500">No active matching customer.</p>}
  </div>}</div>
}
