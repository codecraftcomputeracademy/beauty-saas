import { useEffect, useState } from 'react'
import { apiRequest } from '../../lib/api'

type Receipt = { id: string; receipt_number: string; received_at: string; lines: { purchase_order_line_id: string; product_name: string; quantity: string }[] }

export function ReceiptHistory({ token, orderId, version }: { token: string; orderId: string; version: string }) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<Receipt[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!open) return
    let active = true
    setItems(null); setError('')
    apiRequest<Receipt[]>('/inventory/purchase-orders/' + orderId + '/receipts', { token })
      .then(rows => { if (active) setItems(rows) })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : 'Unable to load receipts') })
    return () => { active = false }
  }, [open, orderId, token, version])
  return <details className="rounded-xl border border-slate-200 p-3" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer text-sm font-semibold text-slate-700">Goods receipt history</summary>
    {open && (error ? <p role="alert" className="mt-2 text-sm text-rose-800">{error}</p> : items === null ? <p role="status">Loading receipts…</p> : !items.length ? <p className="mt-2 text-sm text-slate-500">No deliveries recorded.</p> :
      <div className="mt-3 max-h-64 overflow-auto"><table className="w-full min-w-[480px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr><th className="p-2">Receipt</th><th className="p-2">Received</th><th className="p-2">Product</th><th className="p-2 text-right">Quantity</th></tr></thead><tbody>{items.flatMap(receipt => receipt.lines.map(line => <tr key={receipt.id + line.purchase_order_line_id}><td className="p-2">{receipt.receipt_number}</td><td className="p-2">{new Date(receipt.received_at).toLocaleString()}</td><td className="p-2">{line.product_name}</td><td className="p-2 text-right">{line.quantity}</td></tr>))}</tbody></table></div>)}
  </details>
}
