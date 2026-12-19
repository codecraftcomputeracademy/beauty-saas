import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { ReceiptHistory } from './ReceiptHistory'
import { useAuth } from '../auth/AuthContext'
import { apiRequest } from '../../lib/api'
import { useDurableCommand } from '../../lib/useDurableCommand'

type Tab = 'PRODUCTS' | 'STOCK' | 'MOVEMENTS' | 'TRANSFERS' | 'COUNTS' | 'PROCUREMENT' | 'RETURNS' | 'PRICING' | 'ALERTS'
type Branch = { id: string; name: string; currency_code: string; permission_codes: string[] }
type Category = { id: string; category_code: string; name: string; status: string }
type Product = { id: string; product_code: string; name: string; product_type: string; unit_of_measure: string; category_id: string | null; category_name: string | null; barcode: string | null; reorder_level: string; status: string; quantity_on_hand?: string; revision?: number }
type Movement = { id: string; product_id: string; movement_type: string; quantity_delta: string; quantity_after: string; reason: string; reference: string | null; created_at: string }
type Transfer = { id: string; source_branch_id: string; destination_branch_id: string; product_id: string; quantity: string; reason: string; reference: string | null; created_at: string }
type StockCount = { id: string; product_id: string; count_session_id: string | null; count_number: string | null; quantity_system: string; quantity_counted: string; variance: string; reason: string; reference: string | null; created_at: string }
type Supplier = { updated_at?: string; id: string; supplier_code: string; name: string; contact_name: string | null; email: string | null; phone: string | null; status: string }
type PurchaseOrder = { updated_at: string; close_reason?: string; id: string; branch_id: string; supplier_id: string; supplier_name: string; order_number: string; status: string; lines: { id: string; product_id: string; product_name: string; product_code: string; unit_of_measure: string; ordered_quantity: string; received_quantity: string; remaining_quantity: string; returnable_quantity: string }[] }
type SupplierReturn = { id: string; return_number: string; reason: string; returned_at: string; lines: { purchase_order_line_id: string; product_name: string; quantity: string }[] }
type SupplierReturnSummary = SupplierReturn & { branch_id: string; purchase_order_id: string; order_number: string; supplier_name: string }
type BranchPrice = { product_id: string; product_code: string; product_name: string; unit_of_measure: string; price: string | null; status: string }
type LowStockAlert = { product_id: string; product_code: string; product_name: string; unit_of_measure: string; quantity_on_hand: string; reorder_level: string; suggested_restock_quantity: string }

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800'
const button = 'rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50'
const secondary = 'rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-50'

export default function InventoryPage({ initialTab = 'PRODUCTS' }: { initialTab?: Tab }) {
  const { session } = useAuth()
  const token = session?.access_token ?? ''
  const [tab, setTab] = useState<Tab>(initialTab)
  const [branches, setBranches] = useState<Branch[]>([])
  const [branchId, setBranchId] = useState('')
  const [categories, setCategories] = useState<Category[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [movements, setMovements] = useState<Movement[]>([])
  const [transfers, setTransfers] = useState<Transfer[]>([])
  const [counts, setCounts] = useState<StockCount[]>([])
  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [editingSupplierId, setEditingSupplierId] = useState('')
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([])
  const [supplierReturns, setSupplierReturns] = useState<Record<string, SupplierReturn[]>>({})
  const [supplierReturnHistory, setSupplierReturnHistory] = useState<SupplierReturnSummary[]>([])
  const [editingOrderId, setEditingOrderId] = useState('')
  const [branchPrices, setBranchPrices] = useState<BranchPrice[]>([])
  const [lowStockAlerts, setLowStockAlerts] = useState<LowStockAlert[]>([])
  const [priceEdits, setPriceEdits] = useState<Record<string, string>>({})
  const [organizationCodes, setOrganizationCodes] = useState<string[]>([])
  const permissionCodes = useMemo(() => [...organizationCodes.filter(code => ['PRODUCT_VIEW','PRODUCT_CREATE','SUPPLIER_VIEW','SUPPLIER_CREATE','SUPPLIER_UPDATE'].includes(code)), ...(branches.find(b => b.id === branchId)?.permission_codes ?? [])], [organizationCodes, branches, branchId])
  const command = useDurableCommand(token, session?.organization_id + '.' + session?.user_id, 'inventory', '/inventory/commands')
  const [page, setPage] = useState(0)
  const [pageSize, setPageSize] = useState(0)
  const [viewLoading, setViewLoading] = useState(false)
  const [loadedView, setLoadedView] = useState('')
  const [reconciliation, setReconciliation] = useState<{ status: string; products_checked: number; mismatches: {product_name: string; difference: string}[] } | null>(null)
  const [closeOrder, setCloseOrder] = useState<PurchaseOrder | null>(null)
  const [closeReason, setCloseReason] = useState('')
  const [supplierVersion, setSupplierVersion] = useState('')
  const [orderVersion, setOrderVersion] = useState('')
  const generation = useRef(0)
  const viewKey = token + ':' + branchId + ':' + tab + ':' + page

  const [search, setSearch] = useState('')
  const currentView = useRef(viewKey)
  currentView.current = viewKey
  const [categoryForm, setCategoryForm] = useState({ category_code: '', name: '' })
  const [productForm, setProductForm] = useState({ product_code: '', name: '', product_type: 'RETAIL', unit_of_measure: 'EA', category_id: '', barcode: '', reorder_level: '0' })
  const [adjustment, setAdjustment] = useState({ product_id: '', quantity_delta: '', reason: '', reference: '' })
  const [transferForm, setTransferForm] = useState({ destination_branch_id: '', product_id: '', quantity: '', reason: '', reference: '' })
  const [countSessionForm, setCountSessionForm] = useState({ count_number: '', reason: 'Cycle count', reference: '', lines: [{ product_id: '', quantity_counted: '', expected_revision: -1, quantity_system: '' }] })
  const [supplierForm, setSupplierForm] = useState({ supplier_code: '', name: '', contact_name: '', email: '', phone: '' })
  const [orderForm, setOrderForm] = useState({ supplier_id: '', order_number: '', lines: [{ product_id: '', ordered_quantity: '' }] })
  const [receiptForm, setReceiptForm] = useState({ purchase_order_id: '', receipt_number: '', quantities: {} as Record<string, string> })
  const [returnForm, setReturnForm] = useState({ purchase_order_id: '', return_number: '', reason: '', quantities: {} as Record<string, string> })
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const loadBase = useCallback(async () => {
    if (!token) return
    const [access, rows] = await Promise.all([
      apiRequest<{ organization_grants: string[] }>('/users/me/access', { token }),
      apiRequest<Branch[]>('/inventory/branches', { token }),
    ])
    setOrganizationCodes(access.organization_grants ?? [])
    setBranches(rows)
    setBranchId(current => rows.some(b => b.id === current) ? current : rows[0]?.id ?? '')
  }, [token])

  const loadCurrent = useCallback(async () => {
    const key = viewKey, run = ++generation.current
    const fresh = () => currentView.current === key && run === generation.current
    if (!token) return
    const can = (code: string) => permissionCodes.includes(code)
    const get = <T,>(path: string) => apiRequest<T>(path, { token })
    const query = '?branch_id=' + encodeURIComponent(branchId)
    const paging = '&offset=' + page * 100 + '&limit=100'
    setViewLoading(true); setError(''); setPageSize(0)
    setSuppliers([]); setCategories([]); setProducts([]); setMovements([]); setTransfers([]); setCounts([]); setPurchaseOrders([])
    setSupplierReturnHistory([]); setSupplierReturns({}); setBranchPrices([]); setLowStockAlerts([]); setReconciliation(null)
    try {
      if (tab === 'PRODUCTS') {
        const [items, cats] = await Promise.all([
          can('PRODUCT_VIEW') ? get<Product[]>('/inventory/products?offset=' + page * 100 + '&limit=100&q=' + encodeURIComponent(search)) : [],
          can('PRODUCT_VIEW') ? get<Category[]>('/inventory/categories') : [],
        ])
        if (fresh()) { setProducts(items); setCategories(cats); setPageSize(items.length) }
      } else if (branchId && ['STOCK','MOVEMENTS','TRANSFERS','COUNTS','ALERTS'].includes(tab)) {
        const stock = can('INVENTORY_VIEW') ? await get<{items: Product[]}>('/inventory/stock' + query) :
          (can('INVENTORY_ADJUST') || can('INVENTORY_TRANSFER')) ? {items: (await get<{products: Product[]}>('/inventory/lookups' + query)).products} : {items: []}
        const paths: Partial<Record<Tab, string>> = {MOVEMENTS:'/inventory/stock/movements', TRANSFERS:'/inventory/transfers', COUNTS:'/inventory/stock/counts', ALERTS:'/inventory/alerts/low-stock'}
        const path = paths[tab]
        const history = can('INVENTORY_VIEW') && path ? await get<Movement[] & Transfer[] & StockCount[] & LowStockAlert[]>(path + query + paging) : []
        const recon = tab === 'STOCK' && can('INVENTORY_VIEW') ? await get<NonNullable<typeof reconciliation>>('/inventory/stock/reconciliation' + query) : null
        if (fresh()) {
          setProducts(stock.items); setReconciliation(recon); setPageSize(history.length)
          if (tab === 'MOVEMENTS') setMovements(history)
          if (tab === 'TRANSFERS') setTransfers(history)
          if (tab === 'COUNTS') setCounts(history)
          if (tab === 'ALERTS') setLowStockAlerts(history)
        }
      } else if (tab === 'PROCUREMENT' || tab === 'RETURNS') {
        const lookups = branchId && tab === 'PROCUREMENT' && (can('PURCHASE_ORDER_CREATE') || can('PURCHASE_ORDER_UPDATE')) ?
          await get<{products: Product[]; suppliers: Supplier[]}>('/inventory/lookups' + query) : {products: [], suppliers: []}
        const supplierRows = tab === 'PROCUREMENT' && can('SUPPLIER_VIEW') ? await get<Supplier[]>('/inventory/suppliers') : lookups.suppliers
        const orderRows = branchId && tab === 'PROCUREMENT' && can('PURCHASE_ORDER_VIEW') ? await get<PurchaseOrder[]>('/inventory/purchase-orders' + query + paging) : []
        const returns = branchId && can('SUPPLIER_RETURN_VIEW') ? await get<SupplierReturnSummary[]>('/inventory/supplier-returns' + query + paging) : []
        if (fresh()) {
          setProducts(lookups.products); setSuppliers(supplierRows); setPurchaseOrders(orderRows); setSupplierReturnHistory(returns)
          setSupplierReturns(Object.fromEntries(orderRows.map(o => [o.id, returns.filter(r => r.purchase_order_id === o.id)])))
          setPageSize(tab === 'RETURNS' ? returns.length : orderRows.length)
        }
      } else if (tab === 'PRICING' && branchId && can('PRODUCT_PRICE_MANAGE')) {
        const rows = await get<BranchPrice[]>('/inventory/branch-prices' + query)
        if (fresh()) { setBranchPrices(rows); setPriceEdits(Object.fromEntries(rows.map(row => [row.product_id, row.price ?? '']))) }
      }
    } catch (e) { if (fresh()) setError(e instanceof Error ? e.message : 'Unable to load inventory') }
    finally { if (fresh()) { setViewLoading(false); setLoadedView(key) } }
  }, [token, branchId, tab, page, search, permissionCodes, viewKey])
  const loadStock = loadCurrent, loadProcurement = loadCurrent, loadBranchPrices = loadCurrent
  useEffect(() => {
    let active = true
    setLoading(true)
    loadBase().catch(e => { if (active) setError(e instanceof Error ? e.message : 'Unable to load inventory') }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [loadBase])
  useEffect(() => { setTab(initialTab); setPage(0) }, [initialTab])
  useEffect(() => {
    const timer = setTimeout(() => void loadCurrent(), 100)
    return () => { clearTimeout(timer); generation.current++ }
  }, [loadCurrent])
  useEffect(() => {
    setCountSessionForm({ count_number: '', reason: 'Cycle count', reference: '', lines: [{product_id:'',quantity_counted:'',expected_revision:-1,quantity_system:''}] })
    setAdjustment({product_id:'',quantity_delta:'',reason:'',reference:''})
    setTransferForm({destination_branch_id:'',product_id:'',quantity:'',reason:'',reference:''})
    setReceiptForm({purchase_order_id:'',receipt_number:'',quantities:{}})
    setReturnForm({purchase_order_id:'',return_number:'',reason:'',quantities:{}})
    setEditingOrderId(''); setCloseOrder(null); setPage(0)
  }, [branchId])

  const visibleProducts = products.filter(product => `${product.name} ${product.product_code} ${product.barcode ?? ''}`.toLowerCase().includes(search.toLowerCase()))

  async function saveCategory(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest('/inventory/categories', { method: 'POST', token, body: categoryForm })
      setCategoryForm({ category_code: '', name: '' }); await loadBase(); await loadCurrent(); setNotice('Product category created.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to save category') }
    finally { setBusy(false) }
  }

  async function saveProduct(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      await apiRequest('/inventory/products', { method: 'POST', token, body: { ...productForm, category_id: productForm.category_id || null, barcode: productForm.barcode || null } })
      setProductForm({ product_code: '', name: '', product_type: 'RETAIL', unit_of_measure: 'EA', category_id: '', barcode: '', reorder_level: '0' }); await loadBase(); await loadCurrent(); setNotice('Product created.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to save product') }
    finally { setBusy(false) }
  }

  async function saveAdjustment(event: FormEvent) {
    event.preventDefault(); if (!branchId) return
    setBusy(true); setError(''); setNotice('')
    try {
      await command.execute('/inventory/stock/adjustments', { ...adjustment, branch_id: branchId }, 'Stock adjustment')
      setAdjustment({ product_id: '', quantity_delta: '', reason: '', reference: '' }); await loadStock(); setNotice('Stock adjustment recorded.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record stock adjustment') }
    finally { setBusy(false) }
  }

  async function saveTransfer(event: FormEvent) {
    event.preventDefault(); if (!branchId) return
    setBusy(true); setError(''); setNotice('')
    try {
      await command.execute('/inventory/transfers', { ...transferForm, source_branch_id: branchId }, 'Branch transfer')
      setTransferForm({ destination_branch_id: '', product_id: '', quantity: '', reason: '', reference: '' }); await loadStock(); setNotice('Branch transfer recorded.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to transfer stock') }
    finally { setBusy(false) }
  }

  async function saveCount(event: FormEvent) {
    event.preventDefault(); if (!branchId) return
    const lines = countSessionForm.lines.filter(line => line.product_id && line.quantity_counted !== '' && line.expected_revision >= 0).map(line => ({ product_id: line.product_id, quantity_counted: line.quantity_counted, expected_revision: line.expected_revision }))
    if (lines.length !== countSessionForm.lines.length || new Set(lines.map(line => line.product_id)).size !== lines.length) {
      setError('Select a different product and enter its physical quantity on every line.'); return
    }
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await command.execute<{ line_count: number; counts: { variance: string }[] }>('/inventory/stock/count-sessions', { ...countSessionForm, branch_id: branchId, lines }, 'Stock count')
      setCountSessionForm({ count_number: '', reason: 'Cycle count', reference: '', lines: [{ product_id: '', quantity_counted: '', expected_revision: -1, quantity_system: '' }] }); await loadStock()
      const adjustments = result.counts.filter(line => Number(line.variance) !== 0).length
      setNotice(`${result.line_count} product counts recorded; ${adjustments} variance adjustment${adjustments === 1 ? '' : 's'} posted.`)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record stock count') }
    finally { setBusy(false) }
  }

  function updateCountLine(index: number, patch: Partial<{ product_id: string; quantity_counted: string }>) {
    const selected = patch.product_id ? products.find(p => p.id === patch.product_id) : null
    const review = 'product_id' in patch ? { expected_revision: selected?.revision ?? -1, quantity_system: selected?.quantity_on_hand ?? '' } : {}
    setCountSessionForm(current => ({ ...current, lines: current.lines.map((line, lineIndex) => lineIndex === index ? { ...line, ...patch, ...review } : line) }))
  }

  function addCountLine() {
    setCountSessionForm(current => current.lines.length < 200 ? { ...current, lines: [...current.lines, { product_id: '', quantity_counted: '', expected_revision: -1, quantity_system: '' }] } : current)
  }

  function removeCountLine(index: number) {
    setCountSessionForm(current => current.lines.length > 1 ? { ...current, lines: current.lines.filter((_, lineIndex) => lineIndex !== index) } : current)
  }

  async function saveSupplier(event: FormEvent) {
    event.preventDefault(); const updating = Boolean(editingSupplierId); setBusy(true); setError(''); setNotice('')
    try { await apiRequest(editingSupplierId ? `/inventory/suppliers/${editingSupplierId}` : '/inventory/suppliers', { method: updating ? 'PATCH' : 'POST', token, body: { ...supplierForm, ...(updating ? {expected_updated_at: supplierVersion} : {}) } }); setSupplierForm({ supplier_code: '', name: '', contact_name: '', email: '', phone: '' }); setEditingSupplierId(''); await loadProcurement(); setNotice(updating ? 'Supplier updated.' : 'Supplier created.') }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to create supplier') }
    finally { setBusy(false) }
  }

  function editSupplier(supplier: Supplier) {
    setEditingSupplierId(supplier.id); setSupplierVersion(supplier.updated_at ?? '')
    setSupplierForm({ supplier_code: supplier.supplier_code, name: supplier.name, contact_name: supplier.contact_name || '', email: supplier.email || '', phone: supplier.phone || '' })
  }

  async function toggleSupplierStatus(supplier: Supplier) {
    setBusy(true); setError(''); setNotice('')
    try { await apiRequest(`/inventory/suppliers/${supplier.id}`, { method: 'PATCH', token, body: { expected_updated_at: supplier.updated_at, status: supplier.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' } }); await loadProcurement(); setNotice(`Supplier ${supplier.status === 'ACTIVE' ? 'deactivated' : 'reactivated'}.`) }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to change supplier status') }
    finally { setBusy(false) }
  }

  async function cancelOrder(order: PurchaseOrder) {
    setBusy(true); setError(''); setNotice('')
    try { await command.execute(`/inventory/purchase-orders/${order.id}/cancel`, { expected_updated_at: order.updated_at, reason: closeReason }, 'Close purchase order'); setCloseOrder(null); setCloseReason(''); await loadProcurement(); setNotice(`Purchase order ${order.order_number} closed.`) }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to cancel purchase order') }
    finally { setBusy(false) }
  }

  async function saveOrder(event: FormEvent) {
    event.preventDefault(); if (!branchId) return
    const updating = Boolean(editingOrderId)
    setBusy(true); setError(''); setNotice('')
    try { await (updating ? apiRequest(`/inventory/purchase-orders/${editingOrderId}`, { method: 'PATCH', token, body: { ...orderForm, expected_updated_at: orderVersion } }) : command.execute('/inventory/purchase-orders', { ...orderForm, branch_id: branchId }, 'Purchase order')); setOrderForm({ supplier_id: '', order_number: '', lines: [{ product_id: '', ordered_quantity: '' }] }); setEditingOrderId(''); await loadProcurement(); setNotice(updating ? 'Purchase order updated.' : 'Purchase order created.') }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to save purchase order') }
    finally { setBusy(false) }
  }

  function editOrder(order: PurchaseOrder) {
    setEditingOrderId(order.id); setOrderVersion(order.updated_at)
    setOrderForm({ supplier_id: order.supplier_id, order_number: order.order_number, lines: order.lines.map(line => ({ product_id: line.product_id, ordered_quantity: line.ordered_quantity })) })
  }

  function updateOrderLine(index: number, patch: Partial<{ product_id: string; ordered_quantity: string }>) {
    setOrderForm(current => ({ ...current, lines: current.lines.map((line, lineIndex) => lineIndex === index ? { ...line, ...patch } : line) }))
  }

  function addOrderLine() {
    setOrderForm(current => current.lines.length < 200 ? ({ ...current, lines: [...current.lines, { product_id: '', ordered_quantity: '' }] }) : current)
  }

  function removeOrderLine(index: number) {
    setOrderForm(current => ({ ...current, lines: current.lines.length > 1 ? current.lines.filter((_, lineIndex) => lineIndex !== index) : current.lines }))
  }

  async function saveSupplierReturn(event: FormEvent) {
    event.preventDefault()
    const order = purchaseOrders.find(item => item.id === returnForm.purchase_order_id)
    if (!order) return
    const lines = order.lines.filter(line => Number(returnForm.quantities[line.id] || 0) > 0).map(line => ({ purchase_order_line_id: line.id, quantity: returnForm.quantities[line.id] }))
    if (!lines.length) { setError('Enter a return quantity for at least one order line.'); return }
    setBusy(true); setError(''); setNotice('')
    try {
      await command.execute(`/inventory/purchase-orders/${order.id}/returns`, { return_number: returnForm.return_number, reason: returnForm.reason, lines }, 'Supplier return')
      setReturnForm({ purchase_order_id: '', return_number: '', reason: '', quantities: {} });
      await loadCurrent(); setNotice('Supplier return recorded and branch stock reduced.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record supplier return') }
    finally { setBusy(false) }
  }

  async function saveReceipt(event: FormEvent) {
    event.preventDefault(); const order = purchaseOrders.find(item => item.id === receiptForm.purchase_order_id); if (!order) return
    const lines = order.lines.filter(line => Number(receiptForm.quantities[line.id] || 0) > 0).map(line => ({ purchase_order_line_id: line.id, quantity: receiptForm.quantities[line.id] }))
    if (!lines.length) { setError('Enter a received quantity for at least one order line.'); return }
    setBusy(true); setError(''); setNotice('')
    try { await command.execute(`/inventory/purchase-orders/${order.id}/receipts`, { receipt_number: receiptForm.receipt_number, lines }, 'Goods receipt'); setReceiptForm({ purchase_order_id: '', receipt_number: '', quantities: {} }); await loadCurrent(); setNotice('Goods receipt recorded and stock updated.') }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to record goods receipt') }
    finally { setBusy(false) }
  }

  async function savePrice(productId: string) {
    setBusy(true); setError(''); setNotice('')
    try { await apiRequest(`/inventory/branch-prices/${productId}?branch_id=${encodeURIComponent(branchId)}`, { method: 'PUT', token, body: { price: priceEdits[productId] } }); await loadBranchPrices(); setNotice('Branch retail price saved.') }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to save branch price') }
    finally { setBusy(false) }
  }

  const tabAllowed = (value: Tab) => ({
    PRODUCTS: ['PRODUCT_VIEW','PRODUCT_CREATE'].some(c => permissionCodes.includes(c)),
    STOCK: ['INVENTORY_VIEW','INVENTORY_ADJUST'].some(c => permissionCodes.includes(c)),
    MOVEMENTS: permissionCodes.includes('INVENTORY_VIEW'),
    TRANSFERS: ['INVENTORY_VIEW','INVENTORY_TRANSFER'].some(c => permissionCodes.includes(c)),
    COUNTS: permissionCodes.includes('INVENTORY_VIEW'),
    PROCUREMENT: permissionCodes.some(c => c.startsWith('SUPPLIER_') || c.startsWith('PURCHASE_ORDER_')),
    RETURNS: permissionCodes.includes('SUPPLIER_RETURN_VIEW'),
    PRICING: permissionCodes.includes('PRODUCT_PRICE_MANAGE'),
    ALERTS: permissionCodes.includes('INVENTORY_VIEW'),
  })[value]
  return <div className="space-y-6">
    {command.pending && <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-4"><strong>{command.pending.label}: outcome needs confirmation.</strong><p>The original request is saved. Check its result before submitting more stock changes.</p><button className={button} disabled={busy} onClick={async () => { setBusy(true); setError(''); try { await command.retry();
        setAdjustment({product_id:'',quantity_delta:'',reason:'',reference:''});
        setTransferForm({destination_branch_id:'',product_id:'',quantity:'',reason:'',reference:''});
        setCountSessionForm({count_number:'',reason:'Cycle count',reference:'',lines:[{product_id:'',quantity_counted:'',expected_revision:-1,quantity_system:''}]});
        setReceiptForm({purchase_order_id:'',receipt_number:'',quantities:{}});
        setReturnForm({purchase_order_id:'',return_number:'',reason:'',quantities:{}});
        setOrderForm({supplier_id:'',order_number:'',lines:[{product_id:'',ordered_quantity:''}]});
        setCloseOrder(null); await loadCurrent(); setNotice('Original inventory request confirmed.'); } catch (e) { setError(e instanceof Error ? e.message : 'Unable to recover request') } finally { setBusy(false) } }}>Check original result</button></div>}
    {closeOrder && <form onSubmit={e => {e.preventDefault(); void cancelOrder(closeOrder)}} className="rounded-xl border border-amber-300 bg-amber-50 p-4"><h3>Close {closeOrder.order_number}</h3><p>Unreceived quantities will be closed. Received quantities and returns remain in history.</p><label>Reason<input className={input} required maxLength={250} value={closeReason} onChange={e => setCloseReason(e.target.value)} /></label><button className={button} disabled={busy || !!command.pending}>Confirm closure</button><button type="button" className={secondary} onClick={() => setCloseOrder(null)}>Keep open</button></form>}
    {reconciliation && <div role="status" className={reconciliation.status === 'PASS' ? 'text-sm text-emerald-800' : 'rounded-xl bg-amber-50 p-4 text-amber-900'}>{reconciliation.status === 'PASS' ? 'Stock reconciles with recorded movements (' + reconciliation.products_checked + ' products).' : 'Stock requires review. Do not overwrite history to resolve a difference.'}{reconciliation.mismatches.map(m => <p key={m.product_name}>{m.product_name}: difference {m.difference}</p>)}</div>}
    <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Inventory &amp; Purchasing</p><h2 className="mt-1 text-2xl font-bold text-slate-900">Products &amp; Stock</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Manage products, branch quantities, auditable adjustments, and transfers between authorized branches.</p></header>
    <div className="flex flex-wrap gap-2 rounded-2xl border border-slate-200 bg-white p-2">{([['PRODUCTS', 'Products'], ['STOCK', 'Stock by branch'], ['MOVEMENTS', 'Movement history'], ['TRANSFERS', 'Branch transfers'], ['COUNTS', 'Stock counts'], ['PROCUREMENT', 'Suppliers & purchasing'], ['RETURNS', 'Supplier returns'], ['PRICING', 'Branch pricing'], ['ALERTS', 'Low stock alerts']] as const).filter(([value]) => tabAllowed(value)).map(([value, label]) => <button key={value} type="button" onClick={() => { setTab(value); setPage(0); setError(''); setNotice('') }} className={tab === value ? button : secondary}>{label}</button>)}</div>
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}{notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</p>}
      {(tab === 'STOCK' || tab === 'MOVEMENTS' || tab === 'TRANSFERS' || tab === 'COUNTS' || tab === 'PROCUREMENT' || tab === 'RETURNS' || tab === 'PRICING' || tab === 'ALERTS') && <label className="block max-w-md text-sm font-medium text-slate-700">{tab === 'TRANSFERS' ? 'Source branch' : 'Branch'}<select className={input} value={branchId} disabled={busy || !!command.pending} onChange={event => setBranchId(event.target.value)}><option value="">Select branch</option>{branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>}
    {viewLoading && <p role="status" className="text-sm text-slate-500">Refreshing inventory…</p>}
    {loading || loadedView !== viewKey ? <div role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Loading inventory…</div> : <>
      {tab === 'PRODUCTS' && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,.8fr)]">
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(220px,360px)] sm:items-center"><h3 className="font-bold text-slate-900">Product catalogue</h3><input className="w-full min-w-0 rounded-xl border border-slate-200 px-3 py-2 text-sm" aria-label="Search products" placeholder="Search products" value={search} onChange={event => {setSearch(event.target.value); setPage(0)}}/></div>{visibleProducts.length ? <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Unit</th><th className="px-4 py-3">Reorder at</th></tr></thead><tbody className="divide-y divide-slate-100">{visibleProducts.map(product => <tr key={product.id}><td className="px-4 py-3"><strong className="block">{product.name}</strong><span className="text-xs text-slate-500">{product.product_code}{product.barcode ? ` · ${product.barcode}` : ''}</span></td><td className="px-4 py-3">{product.product_type}</td><td className="px-4 py-3">{product.category_name || '—'}</td><td className="px-4 py-3">{product.unit_of_measure}</td><td className="px-4 py-3">{product.reorder_level}</td></tr>)}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">No products yet. Add your first retail or backbar product.</p>}</section>
        <div className="space-y-5">{permissionCodes.includes('PRODUCT_CREATE') && <form onSubmit={saveProduct} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">Add product</h3><label className="block text-sm font-medium">Product code<input className={input} required maxLength={50} value={productForm.product_code} onChange={event => setProductForm({ ...productForm, product_code: event.target.value })}/></label><label className="block text-sm font-medium">Name<input className={input} required maxLength={180} value={productForm.name} onChange={event => setProductForm({ ...productForm, name: event.target.value })}/></label><div className="grid grid-cols-2 gap-3"><label className="text-sm font-medium">Type<select className={input} value={productForm.product_type} onChange={event => setProductForm({ ...productForm, product_type: event.target.value })}><option value="RETAIL">Retail</option><option value="BACKBAR">Backbar</option></select></label><label className="text-sm font-medium">Unit<input className={input} required maxLength={20} value={productForm.unit_of_measure} onChange={event => setProductForm({ ...productForm, unit_of_measure: event.target.value.toUpperCase() })}/></label></div><label className="block text-sm font-medium">Category<select className={input} value={productForm.category_id} onChange={event => setProductForm({ ...productForm, category_id: event.target.value })}><option value="">No category</option>{categories.filter(category => category.status === 'ACTIVE').map(category => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label><div className="grid grid-cols-2 gap-3"><label className="text-sm font-medium">Barcode<input className={input} maxLength={100} value={productForm.barcode} onChange={event => setProductForm({ ...productForm, barcode: event.target.value })}/></label><label className="text-sm font-medium">Reorder level<input className={input} type="number" min="0" step="0.001" value={productForm.reorder_level} onChange={event => setProductForm({ ...productForm, reorder_level: event.target.value })}/></label></div><button className={button} disabled={busy || !!command.pending || viewLoading}>{busy ? 'Saving…' : 'Create product'}</button></form>}{permissionCodes.includes('PRODUCT_CREATE') && <form onSubmit={saveCategory} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">Add product category</h3><div className="grid grid-cols-2 gap-3"><label className="text-sm font-medium">Code<input className={input} required maxLength={50} value={categoryForm.category_code} onChange={event => setCategoryForm({ ...categoryForm, category_code: event.target.value })}/></label><label className="text-sm font-medium">Name<input className={input} required maxLength={120} value={categoryForm.name} onChange={event => setCategoryForm({ ...categoryForm, name: event.target.value })}/></label></div><button className={secondary} disabled={busy || !!command.pending || viewLoading}>Create category</button></form>}</div>
      </div>}
      {tab === 'STOCK' && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,.8fr)]"><section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">On-hand quantity</h3><p className="mt-1 text-sm text-slate-500">Quantity is maintained from the branch movement ledger.</p></div>{products.length ? <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3 text-right">On hand</th><th className="px-4 py-3 text-right">Reorder at</th><th className="px-4 py-3">Status</th></tr></thead><tbody className="divide-y divide-slate-100">{products.map(product => { const qty = Number(product.quantity_on_hand || 0); const low = qty <= Number(product.reorder_level); return <tr key={product.id}><td className="px-4 py-3"><strong>{product.name}</strong><span className="ml-2 text-xs text-slate-500">{product.product_code}</span></td><td className="px-4 py-3 text-right font-semibold">{qty.toFixed(3)} {product.unit_of_measure}</td><td className="px-4 py-3 text-right">{product.reorder_level}</td><td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${low ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-700'}`}>{low ? 'Reorder' : 'In stock'}</span></td></tr>})}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">Create a product before recording stock.</p>}</section>
        {permissionCodes.includes('INVENTORY_ADJUST') && <form onSubmit={saveAdjustment} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">Stock adjustment</h3><p className="text-sm leading-5 text-slate-500">Use a positive quantity to add stock or a negative quantity to record shrinkage, spoilage, or a count correction. Reason is retained in the ledger.</p><label className="block text-sm font-medium">Product<select className={input} required value={adjustment.product_id} onChange={event => setAdjustment({ ...adjustment, product_id: event.target.value })}><option value="">Select product</option>{products.map(product => <option key={product.id} value={product.id}>{product.name} ({product.product_code})</option>)}</select></label><label className="block text-sm font-medium">Quantity change<input className={input} type="number" step="0.001" required value={adjustment.quantity_delta} onChange={event => setAdjustment({ ...adjustment, quantity_delta: event.target.value })} placeholder="e.g. 12 or -1.5"/></label><label className="block text-sm font-medium">Reason<input className={input} required maxLength={250} value={adjustment.reason} onChange={event => setAdjustment({ ...adjustment, reason: event.target.value })} placeholder="Opening count, damaged stock, correction"/></label><label className="block text-sm font-medium">Reference (optional)<input className={input} maxLength={100} value={adjustment.reference} onChange={event => setAdjustment({ ...adjustment, reference: event.target.value })}/></label><button className={button} disabled={busy || !!command.pending || viewLoading || !branchId || !products.length}>{busy ? 'Recording…' : 'Record adjustment'}</button></form>}</div>}
      {tab === 'MOVEMENTS' && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Recent stock movements</h3><p className="mt-1 text-sm text-slate-500">The ledger is append-only; corrections use new adjustments.</p></div>{movements.length ? <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">When</th><th className="px-4 py-3">Movement type</th><th className="px-4 py-3">Product</th><th className="px-4 py-3 text-right">Change</th><th className="px-4 py-3 text-right">After</th><th className="px-4 py-3">Reason</th><th className="px-4 py-3">Reference</th></tr></thead><tbody className="divide-y divide-slate-100">{movements.map(item => <tr key={item.id}><td className="px-4 py-3 text-slate-500">{new Date(item.created_at).toLocaleString()}</td><td className="px-4 py-3">{item.movement_type.replaceAll('_', ' ')}</td><td className="px-4 py-3">{products.find(product => product.id === item.product_id)?.name || item.product_id}</td><td className="px-4 py-3 text-right font-semibold">{item.quantity_delta}</td><td className="px-4 py-3 text-right">{item.quantity_after}</td><td className="px-4 py-3">{item.reason}</td><td className="px-4 py-3">{item.reference || '—'}</td></tr>)}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">No movements for this branch.</p>}</section>}
      {tab === 'TRANSFERS' && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,.8fr)]"><section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Recent transfers</h3><p className="mt-1 text-sm text-slate-500">Completed transfers post both branch movements atomically.</p></div>{transfers.length ? <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">When</th><th className="px-4 py-3">Route</th><th className="px-4 py-3">Product</th><th className="px-4 py-3 text-right">Quantity</th><th className="px-4 py-3">Reason</th></tr></thead><tbody className="divide-y divide-slate-100">{transfers.map(item => <tr key={item.id}><td className="px-4 py-3 text-slate-500">{new Date(item.created_at).toLocaleString()}</td><td className="px-4 py-3">{branches.find(branch => branch.id === item.source_branch_id)?.name || '—'} → {branches.find(branch => branch.id === item.destination_branch_id)?.name || '—'}</td><td className="px-4 py-3">{products.find(product => product.id === item.product_id)?.name || item.product_id}</td><td className="px-4 py-3 text-right">{item.quantity}</td><td className="px-4 py-3">{item.reason}</td></tr>)}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">No transfers involving this branch.</p>}</section>{permissionCodes.includes('INVENTORY_TRANSFER') && <form onSubmit={saveTransfer} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">Transfer stock</h3><p className="text-sm leading-5 text-slate-500">Stock is moved immediately and recorded in both branch ledgers. Both branches must be in your transfer scope.</p><label className="block text-sm font-medium">Destination branch<select className={input} required value={transferForm.destination_branch_id} onChange={event => setTransferForm({ ...transferForm, destination_branch_id: event.target.value })}><option value="">Select branch</option>{branches.filter(branch => branch.id !== branchId && branch.permission_codes.includes('INVENTORY_TRANSFER')).map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label><label className="block text-sm font-medium">Product<select className={input} required value={transferForm.product_id} onChange={event => setTransferForm({ ...transferForm, product_id: event.target.value })}><option value="">Select product</option>{products.map(product => <option key={product.id} value={product.id}>{product.name} ({product.product_code})</option>)}</select></label><label className="block text-sm font-medium">Quantity<input className={input} type="number" min="0.001" step="0.001" required value={transferForm.quantity} onChange={event => setTransferForm({ ...transferForm, quantity: event.target.value })}/></label><label className="block text-sm font-medium">Reason<input className={input} required maxLength={250} value={transferForm.reason} onChange={event => setTransferForm({ ...transferForm, reason: event.target.value })}/></label><label className="block text-sm font-medium">Reference (optional)<input className={input} maxLength={100} value={transferForm.reference} onChange={event => setTransferForm({ ...transferForm, reference: event.target.value })}/></label><button className={button} disabled={busy || !!command.pending || viewLoading || !branchId || !transferForm.destination_branch_id || !transferForm.product_id}>{busy ? 'Transferring…' : 'Complete transfer'}</button></form>}</div>}
      {tab === 'COUNTS' && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,.8fr)]"><section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Recent cycle counts</h3><p className="mt-1 text-sm text-slate-500">Counts retain the system quantity, physical quantity and resulting variance.</p></div>{counts.length ? <div className="overflow-x-auto"><table className="w-full min-w-[650px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">When</th><th className="px-4 py-3">Product</th><th className="px-4 py-3 text-right">System</th><th className="px-4 py-3 text-right">Counted</th><th className="px-4 py-3 text-right">Variance</th><th className="px-4 py-3">Reason</th></tr></thead><tbody className="divide-y divide-slate-100">{counts.map(item => <tr key={item.id}><td className="px-4 py-3 text-slate-500">{new Date(item.created_at).toLocaleString()}</td><td className="px-4 py-3">{products.find(product => product.id === item.product_id)?.name || item.product_id}</td><td className="px-4 py-3 text-right">{item.quantity_system}</td><td className="px-4 py-3 text-right">{item.quantity_counted}</td><td className="px-4 py-3 text-right font-semibold">{item.variance}</td><td className="px-4 py-3">{item.reason}</td></tr>)}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">No counts recorded for this branch.</p>}</section>{permissionCodes.includes('INVENTORY_ADJUST') && permissionCodes.includes('INVENTORY_VIEW') && <form onSubmit={saveCount} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5"><div><h3 className="font-bold text-slate-900">Record a count session</h3><p className="mt-1 text-sm leading-5 text-slate-500">Count multiple products together. System quantities are captured under stock locks when you submit, and variances post auditable movements atomically.</p></div><label className="block text-sm font-medium">Count number<input className={input} required maxLength={50} value={countSessionForm.count_number} onChange={event => setCountSessionForm({ ...countSessionForm, count_number: event.target.value })}/></label><div className="space-y-3">{countSessionForm.lines.map((line, index) => <div key={index} className="grid items-end gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-[minmax(0,1fr)_140px_auto]"><label className="text-sm font-medium">Product<select className={input} required value={line.product_id} onChange={event => updateCountLine(index, { product_id: event.target.value })}><option value="">Select product</option>{products.filter(product => !countSessionForm.lines.some((other, otherIndex) => otherIndex !== index && other.product_id === product.id)).map(product => <option key={product.id} value={product.id}>{product.name} ({product.product_code})</option>)}</select></label><label className="text-sm font-medium">Physical quantity<input className={input} type="number" min="0" step="0.001" required value={line.quantity_counted} onChange={event => updateCountLine(index, { quantity_counted: event.target.value })}/><span className="text-xs text-slate-500">Reviewed stock: {line.quantity_system || "—"}</span><button type="button" className="mt-1 block text-xs font-semibold text-indigo-700" disabled={!line.product_id || viewLoading || !!command.pending} onClick={() => updateCountLine(index, {product_id: line.product_id, quantity_counted: ''})}>Review current stock and recount</button></label><button type="button" className={secondary} disabled={countSessionForm.lines.length <= 1} onClick={() => removeCountLine(index)}>Remove</button></div>)}</div><button type="button" className={secondary} disabled={countSessionForm.lines.length >= 200} onClick={addCountLine}>＋ Add product</button><label className="block text-sm font-medium">Reason<input className={input} required maxLength={250} value={countSessionForm.reason} onChange={event => setCountSessionForm({ ...countSessionForm, reason: event.target.value })}/></label><label className="block text-sm font-medium">Reference (optional)<input className={input} maxLength={100} value={countSessionForm.reference} onChange={event => setCountSessionForm({ ...countSessionForm, reference: event.target.value })}/></label><button className={button} disabled={busy || !!command.pending || viewLoading || !branchId || !countSessionForm.count_number || countSessionForm.lines.some(line => !line.product_id || line.quantity_counted === '')}>{busy ? 'Recording…' : 'Post count session'}</button></form>}</div>}
      {tab === 'PRICING' && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Branch retail prices</h3><p className="mt-1 text-sm text-slate-500">Prices apply in the selected branch’s currency and are copied to invoice lines at sale time.</p></div>{branchPrices.length ? <div className="divide-y divide-slate-100">{branchPrices.map(row => <div key={row.product_id} className="flex flex-wrap items-center gap-3 p-4"><div className="min-w-48 flex-1"><strong className="block text-sm text-slate-900">{row.product_name}</strong><span className="text-xs text-slate-500">{row.product_code} · {row.unit_of_measure}</span></div><label className="w-40 text-xs font-semibold text-slate-600">Unit selling price<input className={input} type="number" min="0" step="0.01" value={priceEdits[row.product_id] ?? ''} onChange={event => setPriceEdits({ ...priceEdits, [row.product_id]: event.target.value })} placeholder="0.00"/></label><button type="button" className={button} disabled={busy || priceEdits[row.product_id] === ''} onClick={() => void savePrice(row.product_id)}>Save price</button></div>)}</div> : <p className="p-8 text-center text-sm text-slate-500">No active retail products are available to price.</p>}</section>}
      {tab === 'ALERTS' && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Low stock</h3><p className="mt-1 text-sm text-slate-500">Products at zero stock or at/below their configured reorder level.</p></div>{lowStockAlerts.length ? <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3 text-right">On hand</th><th className="px-4 py-3 text-right">Reorder at</th><th className="px-4 py-3 text-right">Suggested restock</th><th className="px-4 py-3">Status</th></tr></thead><tbody className="divide-y divide-slate-100">{lowStockAlerts.map(row => <tr key={row.product_id}><td className="px-4 py-3"><strong>{row.product_name}</strong><span className="ml-2 text-xs text-slate-500">{row.product_code}</span></td><td className="px-4 py-3 text-right">{row.quantity_on_hand} {row.unit_of_measure}</td><td className="px-4 py-3 text-right">{row.reorder_level}</td><td className="px-4 py-3 text-right font-semibold">{row.suggested_restock_quantity}</td><td className="px-4 py-3"><span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800">{Number(row.quantity_on_hand) === 0 ? 'Out of stock' : 'Reorder'}</span></td></tr>)}</tbody></table></div> : <p className="p-8 text-center text-sm text-slate-500">No low stock items for this branch.</p>}</section>}
      {tab === 'RETURNS' && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Supplier return history</h3><p className="mt-1 text-sm text-slate-500">Returns posted from purchase orders for this branch.</p></div>{!permissionCodes.includes('SUPPLIER_RETURN_VIEW') ? <p className="p-6 text-sm text-slate-500">You need supplier return view permission to see this history.</p> : supplierReturnHistory.length ? <div className="divide-y divide-slate-100">{supplierReturnHistory.map(item => <article key={item.id} className="space-y-2 p-5"><div className="flex flex-wrap items-start justify-between gap-2"><div><h4 className="font-semibold text-slate-900">{item.return_number} · {item.supplier_name}</h4><p className="text-xs text-slate-500">Purchase order {item.order_number} · {new Date(item.returned_at).toLocaleString()}</p></div><span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800">{item.lines.length} product lines</span></div><p className="text-sm text-slate-600">{item.reason}</p><ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">{item.lines.map(line => <li key={line.purchase_order_line_id}>{line.product_name}: {line.quantity}</li>)}</ul></article>)}</div> : <p className="p-8 text-center text-sm text-slate-500">No supplier returns have been recorded for this branch.</p>}</section>}
      {tab === 'PROCUREMENT' && <div className="space-y-5"><div className="grid items-start gap-5 xl:grid-cols-2">{(permissionCodes.includes('SUPPLIER_CREATE') || (permissionCodes.includes('SUPPLIER_UPDATE') && Boolean(editingSupplierId))) && <form onSubmit={saveSupplier} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">{editingSupplierId ? 'Edit supplier' : 'Add supplier'}</h3><div className="grid gap-3 sm:grid-cols-2"><label className="text-sm font-medium">Supplier code<input className={input} required value={supplierForm.supplier_code} onChange={event => setSupplierForm({ ...supplierForm, supplier_code: event.target.value })}/></label><label className="text-sm font-medium">Supplier name<input className={input} required value={supplierForm.name} onChange={event => setSupplierForm({ ...supplierForm, name: event.target.value })}/></label><label className="text-sm font-medium">Contact name<input className={input} value={supplierForm.contact_name} onChange={event => setSupplierForm({ ...supplierForm, contact_name: event.target.value })}/></label><label className="text-sm font-medium">Email<input className={input} type="email" value={supplierForm.email} onChange={event => setSupplierForm({ ...supplierForm, email: event.target.value })}/></label><label className="text-sm font-medium">Phone<input className={input} value={supplierForm.phone} onChange={event => setSupplierForm({ ...supplierForm, phone: event.target.value })}/></label></div><button className={button} disabled={busy || !!command.pending || viewLoading}>{busy ? 'Saving…' : editingSupplierId ? 'Save supplier' : 'Create supplier'}</button></form>}{(permissionCodes.includes('PURCHASE_ORDER_CREATE') || (permissionCodes.includes('PURCHASE_ORDER_UPDATE') && Boolean(editingOrderId))) && <form onSubmit={saveOrder} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5"><h3 className="font-bold text-slate-900">{editingOrderId ? 'Edit purchase order' : 'Create purchase order'}</h3><label className="block text-sm font-medium">Supplier<select className={input} required value={orderForm.supplier_id} onChange={event => setOrderForm({ ...orderForm, supplier_id: event.target.value })}><option value="">Select supplier</option>{suppliers.filter(supplier => supplier.status === 'ACTIVE' || supplier.id === orderForm.supplier_id).map(supplier => <option key={supplier.id} value={supplier.id}>{supplier.name} ({supplier.supplier_code})</option>)}</select></label><label className="block text-sm font-medium">Order number<input className={input} required value={orderForm.order_number} onChange={event => setOrderForm({ ...orderForm, order_number: event.target.value })}/></label><div className="space-y-3">{orderForm.lines.map((line, index) => <div key={index} className="grid items-end gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-[minmax(0,1fr)_140px_auto]"><label className="text-sm font-medium">Product<select className={input} required value={line.product_id} onChange={event => updateOrderLine(index, { product_id: event.target.value })}><option value="">Select product</option>{products.filter(product => (product.status === 'ACTIVE' || orderForm.lines.some(line => line.product_id === product.id)) && !orderForm.lines.some((other, otherIndex) => otherIndex !== index && other.product_id === product.id)).map(product => <option key={product.id} value={product.id}>{product.name} ({product.product_code})</option>)}</select></label><label className="text-sm font-medium">Quantity<input className={input} type="number" min="0.001" step="0.001" required value={line.ordered_quantity} onChange={event => updateOrderLine(index, { ordered_quantity: event.target.value })}/></label><button type="button" className={secondary} disabled={orderForm.lines.length <= 1} onClick={() => removeOrderLine(index)}>Remove</button></div>)}</div><button type="button" className={secondary} disabled={orderForm.lines.length >= 200} onClick={addOrderLine}>＋ Add product line</button><div className="flex flex-wrap gap-2"><button className={button} disabled={busy || !!command.pending || viewLoading || !branchId || !suppliers.length || !products.length || orderForm.lines.some(line => !line.product_id || !line.ordered_quantity)}>{busy ? 'Saving…' : editingOrderId ? 'Save changes' : 'Create order'}</button>{editingOrderId && <button type="button" className={secondary} disabled={busy || !!command.pending || viewLoading} onClick={() => { setEditingOrderId(''); setOrderForm({ supplier_id: '', order_number: '', lines: [{ product_id: '', ordered_quantity: '' }] }) }}>Stop editing</button>}</div></form>}</div>
        {permissionCodes.includes('SUPPLIER_VIEW') && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Suppliers</h3><p className="mt-1 text-sm text-slate-500">Deactivation prevents new purchase orders but preserves history.</p></div>{suppliers.length ? <div className="divide-y divide-slate-100">{suppliers.map(supplier => <div key={supplier.id} className="flex flex-wrap items-center gap-3 p-4"><div className="min-w-48 flex-1"><strong className="block text-sm text-slate-900">{supplier.name}</strong><span className="text-xs text-slate-500">{supplier.supplier_code}{supplier.contact_name ? ` · ${supplier.contact_name}` : ''}{supplier.email ? ` · ${supplier.email}` : ''}</span></div><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${supplier.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{supplier.status}</span>{permissionCodes.includes('SUPPLIER_UPDATE') && <><button type="button" className={secondary} onClick={() => editSupplier(supplier)}>Edit</button><button type="button" className={secondary} disabled={busy || !!command.pending || viewLoading} onClick={() => void toggleSupplierStatus(supplier)}>{supplier.status === 'ACTIVE' ? 'Deactivate' : 'Reactivate'}</button></>}</div>)}</div> : <p className="p-6 text-center text-sm text-slate-500">No suppliers have been added.</p>}</section>}
        {permissionCodes.includes('PURCHASE_ORDER_VIEW') && <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><div className="border-b border-slate-100 p-5"><h3 className="font-bold text-slate-900">Purchase orders</h3><p className="mt-1 text-sm text-slate-500">Receive deliveries against open quantities; received items are posted to branch stock.</p></div>{purchaseOrders.length ? <div className="divide-y divide-slate-100">{purchaseOrders.map(order => <article key={order.id} className="space-y-3 p-5"><div className="flex flex-wrap items-center justify-between gap-2"><div><h4 className="font-semibold text-slate-900">{order.order_number} · {order.supplier_name}</h4><p className="text-xs text-slate-500">{order.status}{order.close_reason ? " · " + order.close_reason : ""}</p></div>{permissionCodes.includes('PURCHASE_ORDER_RECEIVE') && ['ORDERED','PARTIALLY_RECEIVED'].includes(order.status) && <button type="button" className={secondary} onClick={() => setReceiptForm({ purchase_order_id: order.id, receipt_number: '', quantities: Object.fromEntries(order.lines.map(line => [line.id, ''])) })}>Receive goods</button>}{permissionCodes.includes('PURCHASE_ORDER_UPDATE') && order.status === 'ORDERED' && <button type="button" className={secondary} disabled={busy || !!command.pending || viewLoading} onClick={() => editOrder(order)}>Edit order</button>}{permissionCodes.includes('PURCHASE_ORDER_CANCEL') && ['ORDERED','PARTIALLY_RECEIVED'].includes(order.status) && <button type="button" className={secondary} disabled={busy || !!command.pending || viewLoading} onClick={() => { setCloseOrder(order); setCloseReason('') }}>{order.status === "PARTIALLY_RECEIVED" ? "Close remainder" : "Cancel order"}</button>}</div><div className="overflow-x-auto"><table className="w-full min-w-[500px] text-left text-sm"><thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">Product</th><th className="py-2 text-right">Ordered</th><th className="py-2 text-right">Received</th><th className="py-2 text-right">Unreceived</th></tr></thead><tbody>{order.lines.map(line => <tr key={line.id}><td className="py-2">{line.product_name}</td><td className="py-2 text-right">{line.ordered_quantity}</td><td className="py-2 text-right">{line.received_quantity}</td><td className="py-2 text-right">{line.remaining_quantity}</td></tr>)}</tbody></table></div><ReceiptHistory token={token} orderId={order.id} version={order.updated_at} />{permissionCodes.includes('SUPPLIER_RETURN_CREATE') && order.lines.some(line => Number(line.returnable_quantity) > 0) && <><button type="button" className={secondary} disabled={busy || !!command.pending || viewLoading} onClick={() => setReturnForm({ purchase_order_id: order.id, return_number: '', reason: '', quantities: {} })}>Return to supplier</button>{returnForm.purchase_order_id === order.id && <form onSubmit={saveSupplierReturn} className="grid gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:grid-cols-2"><label className="text-sm font-medium">Return number<input className={input} required value={returnForm.return_number} onChange={event => setReturnForm({ ...returnForm, return_number: event.target.value })}/></label><label className="text-sm font-medium">Reason<input className={input} required value={returnForm.reason} onChange={event => setReturnForm({ ...returnForm, reason: event.target.value })}/></label>{order.lines.filter(line => Number(line.returnable_quantity) > 0).map(line => <label key={line.id} className="text-sm font-medium">{line.product_name} returned<input className={input} type="number" min="0" max={line.returnable_quantity} step="0.001" value={returnForm.quantities[line.id] || ''} onChange={event => setReturnForm({ ...returnForm, quantities: { ...returnForm.quantities, [line.id]: event.target.value } })} placeholder={`Up to ${line.returnable_quantity}`}/></label>)}<div className="flex gap-2 sm:col-span-2"><button className={button} disabled={busy || !!command.pending || viewLoading}>{busy ? 'Posting…' : 'Post supplier return'}</button><button type="button" className={secondary} onClick={() => setReturnForm({ purchase_order_id: '', return_number: '', reason: '', quantities: {} })}>Cancel</button></div></form>}</>}{receiptForm.purchase_order_id === order.id && <form onSubmit={saveReceipt} className="grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-2"><label className="text-sm font-medium">Receipt number<input className={input} required value={receiptForm.receipt_number} onChange={event => setReceiptForm({ ...receiptForm, receipt_number: event.target.value })}/></label>{order.lines.filter(line => Number(line.remaining_quantity) > 0).map(line => <label key={line.id} className="text-sm font-medium">{line.product_name} received<input className={input} type="number" min="0" max={line.remaining_quantity} step="0.001" value={receiptForm.quantities[line.id] || ''} onChange={event => setReceiptForm({ ...receiptForm, quantities: { ...receiptForm.quantities, [line.id]: event.target.value } })} placeholder={`Remaining ${line.remaining_quantity}`}/></label>)}<div className="flex gap-2 sm:col-span-2"><button className={button} disabled={busy || !!command.pending || viewLoading}>{busy ? 'Receiving…' : 'Post receipt'}</button><button type="button" className={secondary} onClick={() => setReceiptForm({ purchase_order_id: '', receipt_number: '', quantities: {} })}>Cancel</button></div></form>}{permissionCodes.includes('SUPPLIER_RETURN_VIEW') && (supplierReturns[order.id] || []).length > 0 && <div className="rounded-xl bg-slate-50 p-4"><h5 className="text-sm font-semibold text-slate-800">Supplier return history</h5><ul className="mt-2 space-y-2">{(supplierReturns[order.id] || []).map(item => <li key={item.id} className="text-xs text-slate-600"><strong>{item.return_number}</strong> · {item.reason} · {item.lines.map(line => `${line.product_name}: ${line.quantity}`).join(', ')}</li>)}</ul></div>}</article>)}</div> : <p className="p-8 text-center text-sm text-slate-500">No purchase orders for this branch.</p>}</section>}
      </div>}
    </>}
    {['PRODUCTS','MOVEMENTS','TRANSFERS','COUNTS','PROCUREMENT','RETURNS','ALERTS'].includes(tab) && <div className="flex items-center gap-3"><button type="button" className={secondary} disabled={page === 0 || viewLoading || busy} onClick={() => setPage(p => p-1)}>Previous</button><span>Page {page+1}</span><button type="button" className={secondary} disabled={pageSize < 100 || viewLoading || busy} onClick={() => setPage(p => p+1)}>Next</button><button type="button" className={secondary} disabled={busy || viewLoading} onClick={() => void loadCurrent()}>Refresh</button></div>}
  </div>
}
