import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useAuth } from '../auth/AuthContext'
import {
  ApiRequestError, apiRequest, assignAppointmentServiceEmployees, assignAppointmentServiceResources, closeAppointment, convertWalkIn,
  createAppointment, createCustomer, createWalkIn, editAppointment, getAppointmentContext, getAppointmentResources,
  getAppointmentSettings, getAppointmentServices, getAppointments, getCustomers, getWalkIns, saveAppointmentSettings, searchAppointmentCustomers, updateAppointmentServiceStatus,
  updateAppointmentStatus, updateWalkIn,
  type Appointment, type AppointmentContext, type AppointmentCreateInput, type AppointmentServiceInput,
  type AppointmentServiceLine, type AppointmentServiceStatus,
  type AppointmentResource, type Customer, type WalkIn,
} from '../../lib/api'

const input = 'mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const primary = 'inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50'
const secondary = 'inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50'
const messageOf = (e: unknown) => e instanceof ApiRequestError ? e.message : e instanceof Error ? e.message : 'Something went wrong.'
type Employee = { id: string; first_name: string; last_name?: string | null; display_name?: string | null; status?: string }
type BranchService = { id: string; service_name: string; service_audience: string; price: string; duration_minutes: number | null }
type ServiceDraft = { branch_service_id: string; employee_id: string; resource_ids: string[] }
type Tab = 'OVERVIEW' | 'APPOINTMENTS' | 'WALK_INS' | 'EMPLOYEE_STATUS'
type SettingsForm = {
  confirmation_mode: string; employee_assignment_required_at_booking: boolean; employee_assignment_required_before_start: boolean; new_customer_mode: string;
  reminders_enabled: boolean; branch_overrides_allowed: boolean; walk_ins_enabled: boolean;
  walkin_queue_order: string; allow_walkin_conversion: boolean; slot_interval_minutes: number;
  minimum_advance_minutes: number; maximum_advance_days: number; cancellation_cutoff_minutes: number;
  reschedule_cutoff_minutes: number; require_skip_reason: boolean; auto_close_when_services_resolved: boolean;
}
const settingsDefaults: SettingsForm = {
  confirmation_mode: 'AUTO_CONFIRM', employee_assignment_required_at_booking: false, employee_assignment_required_before_start: true, new_customer_mode: 'CREATE_PROFILE',
  reminders_enabled: false, branch_overrides_allowed: true, walk_ins_enabled: true, walkin_queue_order: 'FIFO',
  allow_walkin_conversion: true, slot_interval_minutes: 15, minimum_advance_minutes: 0, maximum_advance_days: 90,
  cancellation_cutoff_minutes: 120, reschedule_cutoff_minutes: 120, require_skip_reason: true, auto_close_when_services_resolved: false,
}
const localDateTimeValue = (date: Date) => {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000)
  return shifted.toISOString().slice(0, 16)
}
const statusLabel = (value: string) => value.replaceAll('_', ' ').toLowerCase().replace(/\b\w/g, c => c.toUpperCase())
const prettyTime = (value: string, timezone?: string) => new Date(value).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', ...(timezone ? { timeZone: timezone } : {}) })
const dateKey = (value: string, timezone?: string) => {
  const date = new Date(value)
  if (timezone) return new Intl.DateTimeFormat('en-CA', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(date)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const statusPill = (status: string) => {
  const style = status === 'COMPLETED' ? 'bg-emerald-50 text-emerald-700' : status === 'IN_PROGRESS' || status === 'IN_SERVICE' ? 'bg-blue-50 text-blue-700' : status === 'CANCELLED' || status === 'NO_SHOW' ? 'bg-rose-50 text-rose-700' : status === 'CHECKED_IN' ? 'bg-violet-50 text-violet-700' : 'bg-amber-50 text-amber-800'
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${style}`}>{statusLabel(status)}</span>
}

export default function AppointmentsPage({ initialTab = 'OVERVIEW', canCheckout = false, onCheckout }: { initialTab?: Tab; canCheckout?: boolean; onCheckout?: (appointmentId: string) => void }) {
  const { session } = useAuth()
  const token = session?.access_token || ''
  const [tab, setTab] = useState<Tab>(initialTab)
  const [context, setContext] = useState<AppointmentContext | null>(null)
  const [branchId, setBranchId] = useState('')
  const [rows, setRows] = useState<Appointment[]>([])
  const [walkIns, setWalkIns] = useState<WalkIn[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [remoteCustomers, setRemoteCustomers] = useState<Customer[]>([])
  const [employees, setEmployees] = useState<Employee[]>([])
  const [services, setServices] = useState<BranchService[]>([])
  const [resources, setResources] = useState<AppointmentResource[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [listFilter, setListFilter] = useState('ACTIVE')
  const [showModal, setShowModal] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [modalMode, setModalMode] = useState<'APPOINTMENT' | 'WALK_IN'>('APPOINTMENT')
  const [editing, setEditing] = useState<Appointment | null>(null)
  const [customerSearch, setCustomerSearch] = useState('')
  const [customerId, setCustomerId] = useState('')
  const [newCustomer, setNewCustomer] = useState(false)
  const [newFirstName, setNewFirstName] = useState('')
  const [newLastName, setNewLastName] = useState('')
  const [newPhone, setNewPhone] = useState('')
  const [start, setStart] = useState(localDateTimeValue(new Date(Date.now() + 30 * 60000)))
  const [notes, setNotes] = useState('')
  const [serviceDrafts, setServiceDrafts] = useState<ServiceDraft[]>([{ branch_service_id: '', employee_id: '', resource_ids: [] }])
  const [settings, setSettings] = useState<SettingsForm>(settingsDefaults)
  const [conversionTarget, setConversionTarget] = useState<WalkIn | null>(null)
  const [conversionStart, setConversionStart] = useState(localDateTimeValue(new Date(Date.now() + 60 * 60000)))

  const reload = useCallback(async () => {
    if (!token) return
    setLoading(true)
    try {
      const [a, c, e, ctx] = await Promise.all([
        getAppointments(token), getCustomers(token), apiRequest<Employee[]>('/employees?limit=100', { token }), getAppointmentContext(token),
      ])
      setRows(a)
      setCustomers(c)
      setEmployees(e.filter(x => x.status !== 'INACTIVE'))
      setContext(ctx)
      setBranchId(current => current || ctx.default_branch_id || '')
      setError('')
    } catch (err) { setError(messageOf(err)) } finally { setLoading(false) }
  }, [token])

  const reloadWalkIns = useCallback(async () => {
    if (!token) return
    try { setWalkIns(await getWalkIns(token, branchId || undefined)) } catch (err) { setError(messageOf(err)) }
  }, [token, branchId])

  useEffect(() => { setTab(initialTab) }, [initialTab])
  useEffect(() => { void reload() }, [reload])
  useEffect(() => { void reloadWalkIns() }, [reloadWalkIns])
  useEffect(() => {
    if (!token || !branchId) { setResources([]); return }
    let active = true
    getAppointmentResources(token, branchId).then(value => { if (active) setResources(value) }).catch(err => { if (active) { setResources([]); setError(messageOf(err)) } })
    return () => { active = false }
  }, [token, branchId])
  useEffect(() => {
    if (!token || !customerSearch.trim()) { setRemoteCustomers([]); return }
    let active = true
    searchAppointmentCustomers(token, customerSearch.trim())
      .then(data => { if (active) setRemoteCustomers(data) })
      .catch(() => { if (active) setRemoteCustomers([]) })
    return () => { active = false }
  }, [token, customerSearch])

  useEffect(() => {
    if (!token || !branchId) { setServices([]); return }
    let active = true
    getAppointmentServices(token, branchId)
      .then(data => { if (active) setServices(data) })
      .catch(err => { if (active) setError(messageOf(err)) })
    return () => { active = false }
  }, [token, branchId])
  useEffect(() => {
    if (!token) return
    let active = true
    getAppointmentSettings(token, branchId || undefined)
      .then(result => {
        if (!active) return
        setSettings({ ...settingsDefaults, ...(result.effective_settings as unknown as Partial<SettingsForm>) })
      })
      .catch(err => { if (active) setError(messageOf(err)) })
    return () => { active = false }
  }, [token, branchId])

  const branchTimezone = context?.branches.find(b => b.id === branchId)?.timezone || 'Asia/Kolkata'
  const todayKey = dateKey(new Date().toISOString(), branchTimezone)
  const todays = useMemo(() => rows.filter(a => a.booking_source !== 'WALK_IN' && (!branchId || a.branch_id === branchId) && dateKey(a.scheduled_start, branchTimezone) === todayKey), [rows, branchId, branchTimezone, todayKey])
  const activeWalkIns = walkIns.filter(w => ['WAITING', 'ASSIGNED', 'IN_SERVICE'].includes(w.status))
  const activeAppointments = todays.filter(a => !['COMPLETED', 'CANCELLED', 'NO_SHOW'].includes(a.status))
  const completedCount = todays.filter(a => a.status === 'COMPLETED').length
  const comingUp = activeAppointments.filter(a => ['BOOKED', 'CONFIRMED', 'DRAFT'].includes(a.status) && new Date(a.scheduled_start).getTime() >= Date.now())
  const checkedIn = todays.filter(a => a.status === 'CHECKED_IN')
  const inProgress = todays.filter(a => a.status === 'IN_PROGRESS')
  const employeeStatusRows = useMemo(() => {
    const workItems = [
      ...todays.flatMap(appointment => (appointment.services || []).map(service => ({ service, appointment }))),
      ...walkIns.flatMap(walkIn => (walkIn.appointment?.services || []).map(service => ({ service, appointment: walkIn.appointment! }))),
    ]
    return employees.map(employee => {
      const assigned = workItems.filter(x => x.service.employees?.some(e => e.id === employee.id) && x.service.status === 'PENDING').length
      const working = workItems.filter(x => x.service.employees?.some(e => e.id === employee.id) && x.service.status === 'IN_PROGRESS').length
      const completed = workItems.filter(x => x.service.employees?.some(e => e.id === employee.id) && x.service.status === 'COMPLETED').length
      return { employee, assigned, working, completed, total: assigned + working + completed }
    }).sort((a, b) => Number(b.working > 0) - Number(a.working > 0) || b.assigned - a.assigned || a.employee.first_name.localeCompare(b.employee.first_name))
  }, [employees, todays, walkIns])
  const unassignedCount = todays.reduce((sum, a) => sum + (a.services || []).filter(s => !s.employees?.length && !['COMPLETED', 'SKIPPED'].includes(s.status)).length, 0) + activeWalkIns.reduce((sum, w) => sum + (w.appointment?.services || []).filter(s => !s.employees?.length && !['COMPLETED', 'SKIPPED'].includes(s.status)).length, 0)
  const overdue = rows.filter(a => a.booking_source !== 'WALK_IN' && (!branchId || a.branch_id === branchId) && new Date(a.scheduled_start).getTime() < Date.now() && !['COMPLETED', 'CANCELLED', 'NO_SHOW'].includes(a.status) && (a.services || []).some(s => !['COMPLETED', 'SKIPPED'].includes(s.status)))
  const visibleRows = useMemo(() => {
    let result = rows.filter(a => a.booking_source !== 'WALK_IN' && (!branchId || a.branch_id === branchId) && `${a.appointment_number} ${a.customer_name} ${a.customer_phone || ''} ${a.service_name} ${a.branch_name} ${a.status}`.toLowerCase().includes(search.toLowerCase().trim()))
    if (listFilter === 'ACTIVE') result = result.filter(a => !['COMPLETED', 'CANCELLED', 'NO_SHOW'].includes(a.status))
    else if (listFilter !== 'ALL') result = result.filter(a => a.status === listFilter)
    return result.sort((a, b) => new Date(a.scheduled_start).getTime() - new Date(b.scheduled_start).getTime())
  }, [rows, branchId, search, listFilter])
  const customerMatches = customerSearch.trim() ? [...new Map([...remoteCustomers, ...customers.filter(c => c.status === 'ACTIVE' && `${c.phone || ''} ${c.display_name || ''} ${c.first_name} ${c.last_name || ''} ${c.customer_code}`.toLowerCase().includes(customerSearch.toLowerCase().trim()))].map(c => [c.id, c])).values()].slice(0, 8) : []

  function openNew(mode: 'APPOINTMENT' | 'WALK_IN') {
    setModalMode(mode); setEditing(null); setShowModal(true); setError(''); setNotice('')
    setCustomerSearch(''); setCustomerId(''); setNewCustomer(false); setNewFirstName(''); setNewLastName(''); setNewPhone('')
    setStart(localDateTimeValue(new Date(Date.now() + 30 * 60000))); setNotes(''); setServiceDrafts([{ branch_service_id: '', employee_id: '', resource_ids: [] }])
  }
  function openEdit(item: Appointment) {
    setModalMode('APPOINTMENT'); setEditing(item); setShowModal(true); setError(''); setNotice('')
    setCustomerId(item.customer_id); setCustomerSearch(item.customer_name); setNewCustomer(false)
    setStart(localDateTimeValue(new Date(item.scheduled_start))); setNotes(item.notes || '')
    setServiceDrafts(item.services.map(s => ({ branch_service_id: s.branch_service_id, employee_id: s.employees[0]?.id || '', resource_ids: s.resources?.map(resource => resource.id) || [] })))
  }
  function updateDraft(index: number, field: keyof ServiceDraft, value: string | string[]) {
    setServiceDrafts(current => current.map((item, i) => i === index ? { ...item, [field]: value } : item))
  }
  function addServiceRow() { setServiceDrafts(current => [...current, { branch_service_id: '', employee_id: '', resource_ids: [] }]) }
  function removeServiceRow(index: number) { setServiceDrafts(current => current.length <= 1 ? current : current.filter((_, i) => i !== index)) }

  async function resolveCustomer(): Promise<string> {
    if (!newCustomer) {
      if (!customerId) throw new Error('Select an existing customer or register a new customer.')
      return customerId
    }
    if (!newFirstName.trim() || !newPhone.trim()) throw new Error('Enter the new customer name and mobile number.')
    const normalizedPhone = newPhone.replace(/[\s()-]/g, '')
    const duplicate = [...customers, ...remoteCustomers].find(c => c.status === 'ACTIVE' && (c.phone || '').replace(/[\s()-]/g, '') === normalizedPhone)
    if (duplicate) throw new Error(`A customer with this mobile number already exists: ${duplicate.display_name || `${duplicate.first_name} ${duplicate.last_name || ''}`.trim()}. Select that customer instead.`)
    const created = await createCustomer(token, {
      customer_code: `CUST-${Date.now().toString().slice(-8)}`,
      first_name: newFirstName.trim(), last_name: newLastName.trim() || null, phone: newPhone.trim(),
    })
    setCustomers(current => [created, ...current])
    return created.id
  }

  async function submitSettings(event: FormEvent) {
    event.preventDefault()
    if (!token) return
    setBusy(true); setError(''); setNotice('')
    try {
      await saveAppointmentSettings(token, settings as unknown as Record<string, unknown>, branchId || undefined)
      setNotice(branchId ? 'Branch appointment settings saved.' : 'Organization appointment defaults saved.')
      setShowSettings(false)
      const result = await getAppointmentSettings(token, branchId || undefined)
      setSettings({ ...settingsDefaults, ...(result.effective_settings as unknown as Partial<SettingsForm>) })
    } catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }

  async function submitModal(event: FormEvent) {
    event.preventDefault()
    if (!token || !branchId) { setError('A branch must be selected before booking.'); return }
    setBusy(true); setError(''); setNotice('')
    try {
      const resolvedCustomerId = await resolveCustomer()
      const selectedServices: AppointmentServiceInput[] = serviceDrafts.filter(s => s.branch_service_id).map(s => ({ branch_service_id: s.branch_service_id, employee_ids: s.employee_id ? [s.employee_id] : [], resource_ids: s.resource_ids }))
      if (!selectedServices.length) throw new Error('Add at least one service.')
      if (settings.employee_assignment_required_at_booking && selectedServices.some(s => !s.employee_ids?.length)) throw new Error('Appointment settings require an employee for every service.')
      if (modalMode === 'WALK_IN') {
        await createWalkIn(token, { branch_id: branchId, customer_id: resolvedCustomerId, services: selectedServices, notes: notes.trim() || null })
        setNotice('Walk-in added to the waiting queue.')
      } else {
        const body: AppointmentCreateInput = { branch_id: branchId, customer_id: resolvedCustomerId, scheduled_start: new Date(start).toISOString(), services: selectedServices, notes: notes.trim() || null }
        if (editing) await editAppointment(token, editing.id, body)
        else await createAppointment(token, body)
        setNotice(editing ? 'Appointment updated successfully.' : 'Appointment booked successfully.')
      }
      setShowModal(false); await reload(); await reloadWalkIns()
    } catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }

  async function changeAppointmentStatus(item: Appointment, next: Appointment['status']) {
    setBusy(true); setError(''); setNotice('')
    try { await updateAppointmentStatus(token, item.id, next); setNotice(`${item.appointment_number} updated.`); await reload() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function changeServiceStatus(item: Appointment, service: AppointmentServiceLine, next: AppointmentServiceStatus) {
    let skipped_reason: string | undefined
    if (next === 'SKIPPED') {
      skipped_reason = window.prompt('Why is this service being skipped?') || ''
      if (!skipped_reason.trim() && settings.require_skip_reason) { setError('A reason is required when skipping a service.'); return }
    }
    setBusy(true); setError('')
    try { await updateAppointmentServiceStatus(token, item.id, service.id, next, skipped_reason); await reload(); await reloadWalkIns() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function closeVisit(item: Appointment, checkoutAfterClose = false) {
    setBusy(true); setError('')
    try { await closeAppointment(token, item.id); setNotice(`${item.appointment_number} closed.`); await reload(); if (checkoutAfterClose) onCheckout?.(item.id) }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function assignEmployee(item: Appointment, service: AppointmentServiceLine, employeeId: string) {
    setBusy(true); setError('')
    try { await assignAppointmentServiceEmployees(token, item.id, service.id, employeeId ? [employeeId] : []); await reload(); await reloadWalkIns() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function assignResource(item: Appointment, service: AppointmentServiceLine, resourceIds: string[]) {
    setBusy(true); setError('')
    try { await assignAppointmentServiceResources(token, item.id, service.id, resourceIds); await reload(); await reloadWalkIns() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function updateQueue(item: WalkIn, next: WalkIn['status'], priority?: number) {
    setBusy(true); setError('')
    try { await updateWalkIn(token, item.id, next, undefined, priority); await reload(); await reloadWalkIns() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }
  async function submitConversion(event: FormEvent) {
    event.preventDefault()
    if (!conversionTarget) return
    setBusy(true); setError('')
    try { await convertWalkIn(token, conversionTarget.id, new Date(conversionStart).toISOString()); setConversionTarget(null); setNotice('Walk-in converted to a scheduled appointment. Queue history has been retained.'); await reload(); await reloadWalkIns() }
    catch (err) { setError(messageOf(err)) } finally { setBusy(false) }
  }


  const attentionCount = unassignedCount + overdue.length

  return <div className="space-y-5 pb-8">
    <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-start">
        <div><p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">Salon daily operations</p><h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">Appointments</h1><p className="mt-1 text-sm text-slate-500">Manage scheduled visits, walk-ins and service delivery in one place.</p></div>
        <div className="flex flex-wrap gap-2"><button className={secondary} onClick={() => setShowSettings(true)}>⚙ Branch Settings</button><button className={secondary} onClick={() => openNew('WALK_IN')}>＋ New walk-in</button><button className={primary} onClick={() => openNew('APPOINTMENT')}>＋ New appointment</button></div>
      </div>
      <div className="mt-4 flex flex-col gap-3 xl:flex-row xl:items-end xl:justify-between">
        {context && <div className="flex flex-wrap items-end gap-3"><label className="text-xs font-semibold uppercase tracking-wide text-slate-500">Branch<select className={`${input} mt-1 min-w-52`} value={branchId} onChange={e => setBranchId(e.target.value)}><option value="">All accessible branches</option>{context.branches.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label><div className="pb-2 text-sm text-slate-500">{new Date().toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: branchTimezone })}</div></div>}
        <div className="flex min-w-0 flex-wrap gap-2 xl:justify-end" role="tablist" aria-label="Appointment views">
          {([['OVERVIEW', 'Daily Dashboard'], ['APPOINTMENTS', 'All Appointments'], ['WALK_INS', `Walk-in Queue${activeWalkIns.length ? ` (${activeWalkIns.length})` : ''}`], ['EMPLOYEE_STATUS', 'Show Employee Status']] as [Tab, string][]).map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)} className={`whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-semibold transition ${tab === key ? 'bg-indigo-700 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{label}</button>)}
        </div>
      </div>
      {error && <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700" role="alert">{error}</div>}
      {notice && <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800" role="status">{notice}</div>}
    </section>

    {loading ? <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Loading appointment operations…</div> : <>
      {tab === 'OVERVIEW' && <>
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-6">
          <Metric label="Today's appointments" value={todays.length} caption="Scheduled for today" icon="▦" onClick={() => { setTab('APPOINTMENTS'); setListFilter('ALL') }} />
          <Metric label="Walk-ins" value={activeWalkIns.length} caption="Waiting or active" icon="↳" onClick={() => setTab('WALK_INS')} />
          <Metric label="Coming up" value={comingUp.length} caption="Customers due next" icon="◷" onClick={() => { setTab('APPOINTMENTS'); setListFilter('CONFIRMED') }} />
          <Metric label="Checked in" value={checkedIn.length} caption="Arrived, not started" icon="✓" onClick={() => { setTab('APPOINTMENTS'); setListFilter('CHECKED_IN') }} />
          <Metric label="In progress" value={inProgress.length + activeWalkIns.filter(w => w.status === 'IN_SERVICE').length} caption="Appointments and walk-ins" icon="✂" onClick={() => { setTab('APPOINTMENTS'); setListFilter('IN_PROGRESS') }} />
          <Metric label="Completed" value={completedCount} caption="Appointments closed" icon="✓" onClick={() => { setTab('APPOINTMENTS'); setListFilter('COMPLETED') }} />
        </div>
        <div className="space-y-4">
          <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold text-slate-900">Today's schedule</h2><p className="mt-1 text-sm text-slate-500">Upcoming work first. Completed visits remain available in the Completed filter.</p></div><button className={secondary} onClick={() => { setTab('APPOINTMENTS'); setListFilter('ALL') }}>View all</button></div>
            <div className="mt-4 space-y-3">{activeAppointments.filter(a => new Date(a.scheduled_start).getTime() >= Date.now() || ['CHECKED_IN', 'IN_PROGRESS'].includes(a.status)).sort((a, b) => new Date(a.scheduled_start).getTime() - new Date(b.scheduled_start).getTime()).slice(0, 8).map(item => <AppointmentCard key={item.id} item={item} timezone={branchTimezone} onEdit={() => openEdit(item)} onStatus={next => void changeAppointmentStatus(item, next)} onServiceStatus={(service, next) => void changeServiceStatus(item, service, next)} onAssign={(service, employeeId) => void assignEmployee(item, service, employeeId)} onAssignResource={(service, resourceIds) => void assignResource(item, service, resourceIds)} resources={resources} canCheckout={canCheckout} onCheckout={() => onCheckout?.(item.id)} onClose={() => void closeVisit(item)} onCloseAndCheckout={() => void closeVisit(item, true)} employees={employees} settings={settings} busy={busy} />)}{activeAppointments.length === 0 && <Empty title="No active appointments today" description="New appointments and walk-ins will appear here as they're added." action={<button className={primary} onClick={() => openNew('APPOINTMENT')}>Book appointment</button>} />}</div>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-bold text-slate-900">Walk-in queue</h2><p className="mt-1 text-sm text-slate-500">Full-width queue for customers waiting without a scheduled slot.</p></div><div className="flex items-center gap-2"><span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">{activeWalkIns.length} waiting / active</span><button className={primary} onClick={() => openNew('WALK_IN')}>＋ New walk-in</button></div></div>
            <div className="mt-4 grid gap-3 lg:grid-cols-2 2xl:grid-cols-3">{activeWalkIns.map(w => <WalkInCard key={w.id} item={w} timezone={branchTimezone} onStatus={next => void updateQueue(w, next)} onPriority={() => void updateQueue(w, w.status, w.priority ? 0 : 1)} onConvert={() => { setConversionTarget(w); setConversionStart(localDateTimeValue(new Date(Date.now() + 60 * 60000))) }} onServiceStatus={(service, next) => { if (w.appointment) void changeServiceStatus(w.appointment, service, next) }} onAssign={(service, employeeId) => { if (w.appointment) void assignEmployee(w.appointment, service, employeeId) }} onAssignResource={(service, resourceIds) => { if (w.appointment) void assignResource(w.appointment, service, resourceIds) }} resources={resources} employees={employees} settings={settings} busy={busy} />)}{activeWalkIns.length === 0 && <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500 lg:col-span-2 2xl:col-span-3">No walk-ins in the queue.</p>}</div>
            <button className={`${secondary} mt-4`} onClick={() => setTab('WALK_INS')}>Open full walk-in queue</button>
          </section>
          <section className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 sm:p-5"><div className="flex items-center justify-between gap-3"><h2 className="font-bold text-slate-900">Needs attention</h2><span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-800">{attentionCount}</span></div><div className="mt-3 grid gap-3 md:grid-cols-2">{unassignedCount > 0 && <AttentionRow title="Unassigned services" description="Services still need an employee" count={unassignedCount} onClick={() => { setTab('APPOINTMENTS'); setListFilter('ACTIVE') }} />}{overdue.length > 0 && <AttentionRow title="Overdue / pending" description="Past appointments with unresolved services" count={overdue.length} onClick={() => { setTab('APPOINTMENTS'); setListFilter('OVERDUE') }} />}{attentionCount === 0 && <p className="text-sm text-slate-600">Nothing needs immediate attention.</p>}</div></section>
        </div>
      </>}

      {tab === 'EMPLOYEE_STATUS' && <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center"><div><h2 className="text-lg font-bold text-slate-900">Employee Status</h2><p className="mt-1 text-sm text-slate-500">Employee workload for {new Date().toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: branchTimezone })}, using the selected branch.</p></div><span className="rounded-full bg-indigo-50 px-3 py-1.5 text-sm font-semibold text-indigo-700">{employeeStatusRows.length} employees</span></div>
        <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200"><table className="w-full min-w-[680px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Employee</th><th className="px-4 py-3">Assigned</th><th className="px-4 py-3">Working On</th><th className="px-4 py-3">Completed</th><th className="px-4 py-3">Current Status</th></tr></thead><tbody className="divide-y divide-slate-100">{employeeStatusRows.map(row => <tr key={row.employee.id} className="hover:bg-slate-50"><td className="px-4 py-3 font-semibold text-slate-800">{row.employee.display_name || `${row.employee.first_name} ${row.employee.last_name || ''}`.trim()}</td><td className="px-4 py-3"><span className="inline-flex min-w-10 justify-center rounded-lg bg-amber-50 px-3 py-1.5 font-bold text-amber-800">{row.assigned}</span></td><td className="px-4 py-3"><span className="inline-flex min-w-10 justify-center rounded-lg bg-blue-50 px-3 py-1.5 font-bold text-blue-800">{row.working}</span></td><td className="px-4 py-3"><span className="inline-flex min-w-10 justify-center rounded-lg bg-emerald-50 px-3 py-1.5 font-bold text-emerald-800">{row.completed}</span></td><td className="px-4 py-3"><span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${row.working ? 'bg-blue-50 text-blue-700' : row.assigned ? 'bg-amber-50 text-amber-700' : row.completed ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>{row.working ? 'Working On' : row.assigned ? 'Assigned' : row.completed ? 'Completed' : 'Available'}</span></td></tr>)}{employeeStatusRows.length === 0 && <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">No employees or assigned services found for this branch and date.</td></tr>}</tbody></table></div>
      </section>}

      {tab === 'APPOINTMENTS' && <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5"><div className="flex flex-col justify-between gap-3 md:flex-row md:items-end"><div><h2 className="text-lg font-bold text-slate-900">Appointment list</h2><p className="mt-1 text-sm text-slate-500">Service statuses are tracked independently for each visit.</p></div><div className="flex flex-col gap-2 sm:flex-row"><input className={`${input} mt-0 sm:min-w-64`} value={search} onChange={e => setSearch(e.target.value)} placeholder="Search customer, mobile, service…" aria-label="Search appointments"/><select className={`${input} mt-0 sm:min-w-44`} value={listFilter} onChange={e => setListFilter(e.target.value)}><option value="ACTIVE">Active appointments</option><option value="ALL">All appointments</option><option value="BOOKED">Booked</option><option value="CONFIRMED">Confirmed</option><option value="CHECKED_IN">Checked in</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option><option value="NO_SHOW">No-show</option><option value="OVERDUE">Overdue / pending</option></select></div></div><div className="mt-4 space-y-3">{visibleRows.filter(a => listFilter !== 'OVERDUE' || overdue.some(o => o.id === a.id)).map(item => <AppointmentCard key={item.id} item={item} timezone={branchTimezone} onEdit={() => openEdit(item)} onStatus={next => void changeAppointmentStatus(item, next)} onServiceStatus={(service, next) => void changeServiceStatus(item, service, next)} onAssign={(service, employeeId) => void assignEmployee(item, service, employeeId)} onAssignResource={(service, resourceIds) => void assignResource(item, service, resourceIds)} resources={resources} canCheckout={canCheckout} onCheckout={() => onCheckout?.(item.id)} onClose={() => void closeVisit(item)} onCloseAndCheckout={() => void closeVisit(item, true)} employees={employees} settings={settings} busy={busy} />)}{visibleRows.filter(a => listFilter !== 'OVERDUE' || overdue.some(o => o.id === a.id)).length === 0 && <Empty title="No matching appointments" description="Try another filter or create a new appointment." action={<button className={primary} onClick={() => openNew('APPOINTMENT')}>New appointment</button>} />}</div></section>}

      {tab === 'WALK_INS' && <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold text-slate-900">Walk-in waiting queue</h2><p className="mt-1 text-sm text-slate-500">Arrival order is preserved. Priority changes are explicit and auditable.</p></div><button className={primary} onClick={() => openNew('WALK_IN')}>＋ Add walk-in</button></div><div className="mt-4 grid gap-3">{activeWalkIns.map(w => <WalkInCard key={w.id} item={w} timezone={branchTimezone} onStatus={next => void updateQueue(w, next)} onPriority={() => void updateQueue(w, w.status, w.priority ? 0 : 1)} onConvert={() => { setConversionTarget(w); setConversionStart(localDateTimeValue(new Date(Date.now() + 60 * 60000))) }} onServiceStatus={(service, next) => { if (w.appointment) void changeServiceStatus(w.appointment, service, next) }} onAssign={(service, employeeId) => { if (w.appointment) void assignEmployee(w.appointment, service, employeeId) }} onAssignResource={(service, resourceIds) => { if (w.appointment) void assignResource(w.appointment, service, resourceIds) }} resources={resources} employees={employees} settings={settings} busy={busy} />)}{activeWalkIns.length === 0 && <div><Empty title="The queue is clear" description="Register a walk-in when a customer arrives without an appointment." action={<button className={primary} onClick={() => openNew('WALK_IN')}>Register walk-in</button>} /></div>}</div><div className="mt-6 border-t border-slate-100 pt-4"><h3 className="font-semibold text-slate-900">Today's walk-in history</h3><div className="mt-3 space-y-2">{walkIns.filter(w => ['COMPLETED', 'CONVERTED', 'CANCELLED'].includes(w.status)).map(w => <div key={w.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 p-3"><div><p className="text-sm font-semibold text-slate-800">Queue #{w.queue_number} · {w.customer_name}</p><p className="text-xs text-slate-500">Arrived {prettyTime(w.arrived_at, branchTimezone)}</p></div><div className="flex items-center gap-2">{statusPill(w.status)}{canCheckout && w.status === 'COMPLETED' && w.appointment_id && w.appointment?.services.some(service => service.status === 'COMPLETED') && <button type="button" className={secondary} onClick={() => onCheckout?.(w.appointment_id!)}>Create invoice</button>}</div></div>)}{walkIns.every(w => !['COMPLETED', 'CONVERTED', 'CANCELLED'].includes(w.status)) && <p className="text-sm text-slate-500">No resolved walk-ins yet.</p>}</div></div></section>}


    </>}

    {showSettings && <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-950/40 p-0 backdrop-blur-[2px] sm:items-center sm:p-4" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) setShowSettings(false) }}><div role="dialog" aria-modal="true" aria-labelledby="appointment-settings-title" className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-2xl sm:rounded-2xl sm:p-6"><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">Branch Settings</p><h2 id="appointment-settings-title" className="mt-1 text-xl font-bold text-slate-900">Appointment & Walk-in Rules</h2><p className="mt-1 text-sm text-slate-500">{branchId ? `Overrides for ${context?.branches.find(b => b.id === branchId)?.name || 'selected branch'}` : 'Organization defaults'} · Organization-enforced policies remain authoritative.</p></div><button className={secondary} type="button" onClick={() => setShowSettings(false)} aria-label="Close settings">✕</button></div><form onSubmit={submitSettings} className="mt-5 space-y-5"><section><h3 className="font-semibold text-slate-900">Booking & confirmation</h3><div className="mt-3 grid gap-3 sm:grid-cols-2"><label className="text-sm font-medium text-slate-700">Confirmation mode<select className={input} value={settings.confirmation_mode} onChange={e => setSettings(v => ({...v, confirmation_mode:e.target.value}))}><option value="AUTO_CONFIRM">Automatically confirm</option><option value="STAFF_CONFIRMATION">Require staff confirmation</option></select></label><label className="text-sm font-medium text-slate-700">New customer handling<select className={input} value={settings.new_customer_mode} onChange={e => setSettings(v => ({...v, new_customer_mode:e.target.value}))}><option value="CREATE_PROFILE">Create customer profile</option><option value="TEMPORARY">Temporary customer</option></select></label></div><div className="mt-3 grid gap-3 sm:grid-cols-2">{([["employee_assignment_required_at_booking","Require employee at booking"],["employee_assignment_required_before_start","Require employee before service starts"],["branch_overrides_allowed","Allow branch-level overrides"],["reminders_enabled","Enable appointment reminders"]] as [keyof SettingsForm,string][]).map(([key,label]) => <label key={key} className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" checked={Boolean(settings[key])} onChange={e => setSettings(v => ({...v,[key]:e.target.checked}))} />{label}</label>)}</div></section><section><h3 className="font-semibold text-slate-900">Walk-in & queue</h3><div className="mt-3 grid gap-3 sm:grid-cols-2"><label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" checked={settings.walk_ins_enabled} onChange={e => setSettings(v => ({...v,walk_ins_enabled:e.target.checked}))} />Enable walk-ins</label><label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" checked={settings.allow_walkin_conversion} onChange={e => setSettings(v => ({...v,allow_walkin_conversion:e.target.checked}))} />Allow conversion to appointment</label><label className="text-sm font-medium text-slate-700">Queue order<select className={input} value={settings.walkin_queue_order} onChange={e => setSettings(v => ({...v,walkin_queue_order:e.target.value}))}><option value="FIFO">First in, first out</option><option value="PRIORITY_FIFO">Priority first, then arrival order</option></select></label><label className="text-sm font-medium text-slate-700">Slot interval (minutes)<input type="number" min={5} max={120} className={input} value={settings.slot_interval_minutes} onChange={e => setSettings(v => ({...v,slot_interval_minutes:Number(e.target.value)}))}/></label></div></section><section><h3 className="font-semibold text-slate-900">Scheduling & service workflow</h3><div className="mt-3 grid gap-3 sm:grid-cols-2">{([["minimum_advance_minutes","Minimum advance notice (minutes)",0,10080],["maximum_advance_days","Maximum advance booking (days)",1,730],["cancellation_cutoff_minutes","Cancellation cutoff (minutes)",0,10080],["reschedule_cutoff_minutes","Rescheduling cutoff (minutes)",0,10080]] as [keyof SettingsForm,string,number,number][]).map(([key,label,min,max]) => <label key={key} className="text-sm font-medium text-slate-700">{label}<input type="number" min={min} max={max} className={input} value={Number(settings[key])} onChange={e => setSettings(v => ({...v,[key]:Number(e.target.value)}))}/></label>)}<label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" checked={settings.require_skip_reason} onChange={e => setSettings(v => ({...v,require_skip_reason:e.target.checked}))} />Require reason when skipping a service</label><label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" checked={settings.auto_close_when_services_resolved} onChange={e => setSettings(v => ({...v,auto_close_when_services_resolved:e.target.checked}))} />Auto-close after all services are resolved</label></div></section><div className="flex justify-end gap-2 border-t border-slate-100 pt-4"><button type="button" className={secondary} onClick={() => setShowSettings(false)}>Cancel</button><button type="submit" className={primary} disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</button></div></form></div></div>}

    {showModal && <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/40 p-0 backdrop-blur-[2px] sm:items-center sm:p-4" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) setShowModal(false) }}><div role="dialog" aria-modal="true" aria-labelledby="appointment-modal-title" className="max-h-[95vh] w-full max-w-5xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-2xl sm:rounded-2xl sm:p-6"><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">{modalMode === 'WALK_IN' ? 'Walk-in queue' : 'Appointment management'}</p><h2 id="appointment-modal-title" className="mt-1 text-xl font-bold text-slate-900">{modalMode === 'WALK_IN' ? 'Register walk-in' : editing ? 'Edit appointment' : 'New appointment'}</h2><p className="mt-1 text-sm text-slate-500">Branch: {context?.branches.find(b => b.id === branchId)?.name || 'Select a branch above'}</p></div><button className={secondary} type="button" onClick={() => setShowModal(false)} aria-label="Close appointment modal">✕</button></div><form onSubmit={submitModal} className="mt-5 space-y-5"><section><div className="flex flex-col gap-2 sm:flex-row sm:items-end"><label className="block flex-1 text-sm font-semibold text-slate-700">Find customer by mobile number or name<input className={input} value={customerSearch} onChange={e => { setCustomerSearch(e.target.value); setCustomerId(''); setNewCustomer(false) }} placeholder="Search mobile number, customer name or code" autoFocus /></label><button type="button" className={`${secondary} shrink-0`} onClick={() => { setNewCustomer(true); setCustomerId(''); setNewFirstName(''); setNewLastName(''); setNewPhone(customerSearch.match(/[+\d][\d\s()-]{6,}/)?.[0]?.trim() || '') }}>＋ Add New Customer</button></div>{customerSearch.trim() && <div className="mt-2 max-h-44 space-y-1 overflow-y-auto">{customerMatches.map(c => <button key={c.id} type="button" onClick={() => { setCustomerId(c.id); setCustomerSearch(`${c.display_name || `${c.first_name} ${c.last_name || ''}`.trim()} · ${c.phone || c.customer_code}`); setNewCustomer(false) }} className={`flex w-full items-center justify-between gap-3 rounded-xl border p-3 text-left text-sm ${customerId === c.id ? 'border-indigo-300 bg-indigo-50' : 'border-slate-100 hover:bg-slate-50'}`}><span><span className="block font-semibold text-slate-800">{c.display_name || `${c.first_name} ${c.last_name || ''}`.trim()}</span><span className="text-xs text-slate-500">{c.phone || 'No mobile on file'} · {c.customer_code}</span></span>{customerId === c.id ? <span className="text-indigo-700">Selected ✓</span> : <span className="text-slate-400">Select</span>}</button>)}{customerMatches.length === 0 && !newCustomer && <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-500">No matching customer found. Use Add New Customer to register one.</p>}</div>}{newCustomer && <div className="mt-3 grid gap-3 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3 sm:grid-cols-3"><label className="text-sm font-medium text-slate-700">First name<input required className={input} value={newFirstName} onChange={e => setNewFirstName(e.target.value)} /></label><label className="text-sm font-medium text-slate-700">Last name<input className={input} value={newLastName} onChange={e => setNewLastName(e.target.value)} /></label><label className="text-sm font-medium text-slate-700">Mobile number<input required className={input} value={newPhone} onChange={e => setNewPhone(e.target.value)} /></label></div>}</section><section><div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-end"><h3 className="font-semibold text-slate-900 sm:mr-auto">Services</h3><label className="min-w-0 flex-1 text-sm font-medium text-slate-700">Service<select className={input} value={serviceDrafts[serviceDrafts.length - 1]?.branch_service_id || ''} onChange={e => updateDraft(serviceDrafts.length - 1, 'branch_service_id', e.target.value)}><option value="">Select service to add</option>{services.map(s => <option key={s.id} value={s.id}>{s.service_name} · {s.service_audience}</option>)}</select></label><label className="min-w-0 flex-1 text-sm font-medium text-slate-700">Employee (optional)<select className={input} value={serviceDrafts[serviceDrafts.length - 1]?.employee_id || ''} onChange={e => updateDraft(serviceDrafts.length - 1, 'employee_id', e.target.value)}><option value="">Assign later</option>{employees.map(e => <option key={e.id} value={e.id}>{e.display_name || `${e.first_name} ${e.last_name || ''}`.trim()}</option>)}</select></label><label className="min-w-0 flex-1 text-sm font-medium text-slate-700">Room / resource (optional)<div className="mt-1 max-h-28 space-y-1 overflow-y-auto rounded-xl border border-slate-200 p-2">{resources.length ? resources.map(resource => <label key={resource.id} className="flex items-center gap-2 py-1 text-xs font-normal"><input type="checkbox" className="accent-indigo-700" checked={serviceDrafts[serviceDrafts.length - 1]?.resource_ids.includes(resource.id) || false} onChange={e => { const current = serviceDrafts[serviceDrafts.length - 1]?.resource_ids || []; updateDraft(serviceDrafts.length - 1, 'resource_ids', e.target.checked ? [...current, resource.id] : current.filter(id => id !== resource.id)) }} />{resource.name} · {resource.resource_type}</label>) : <p className="py-1 text-xs font-normal text-slate-500">No active resources at this branch.</p>}</div></label><button type="button" className={`${primary} shrink-0`} onClick={() => { const last = serviceDrafts[serviceDrafts.length - 1]; if (last?.branch_service_id) addServiceRow(); else setError('Choose a service before adding another row.') }}>＋ Add Service</button></div><div className="overflow-x-auto rounded-xl border border-slate-200"><div className="min-w-[760px]"><div className="grid grid-cols-[minmax(220px,2fr)_90px_minmax(150px,1.2fr)_110px_110px_76px] gap-3 bg-slate-50 px-3 py-3 text-xs font-bold uppercase tracking-wide text-slate-500"><span>Service</span><span>Duration</span><span>Employee</span><span>Status</span><span className="text-right">Amount</span><span className="text-right">Action</span></div>{serviceDrafts.map((draft, index) => { const selected = services.find(service => service.id === draft.branch_service_id); const employee = employees.find(item => item.id === draft.employee_id); return <div key={index} className="grid grid-cols-[minmax(220px,2fr)_90px_minmax(150px,1.2fr)_110px_110px_76px] items-center gap-3 border-t border-slate-100 px-3 py-3 text-sm"><div className="min-w-0"><span className="block truncate font-semibold text-slate-800">{selected?.service_name || 'Choose a service above'}</span></div><span className="text-slate-600">{selected?.duration_minutes ? `${selected.duration_minutes} min` : '—'}</span><span className="truncate text-slate-600">{employee ? (employee.display_name || `${employee.first_name} ${employee.last_name || ''}`.trim()) : 'Unassigned'}</span><span><span className="rounded-full bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-700">Pending</span></span><span className="text-right font-semibold tabular-nums text-slate-900">{selected ? `₹${selected.price}` : '—'}</span><span className="text-right"><button type="button" className="rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-50" disabled={serviceDrafts.length === 1} onClick={() => removeServiceRow(index)}>Remove</button></span></div> })}<div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-3 py-3"><span className="text-xs text-slate-500">{serviceDrafts.filter(d => d.branch_service_id).length} service(s) added</span><span className="text-sm font-semibold text-slate-700">Total amount <strong className="ml-2 text-base text-slate-900">₹{serviceDrafts.reduce((total, draft) => total + (Number(services.find(service => service.id === draft.branch_service_id)?.price || 0)), 0).toFixed(2)}</strong></span></div></div></div><p className="mt-2 text-xs text-slate-500">Each service has its own employee assignment and status. Employee assignment can be completed later. Service selection, grid and amount summary are shared by appointments and walk-ins.</p></section>{modalMode === 'APPOINTMENT' && <label className="block text-sm font-semibold text-slate-700">Appointment date & time<input required type="datetime-local" value={start} onChange={e => setStart(e.target.value)} className={input}/></label>}<label className="block text-sm font-semibold text-slate-700">Notes (optional)<textarea className={input} rows={2} maxLength={4000} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Customer requests or service notes"/></label><div className="flex flex-col-reverse justify-between gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center"><p className="text-xs text-slate-500">Booking checks branch services and applicable availability rules. Unassigned services remain visible for follow-up.</p><div className="flex gap-2"><button type="button" className={secondary} onClick={() => setShowModal(false)}>Cancel</button><button type="submit" className={primary} disabled={busy || !branchId || (!customerId && !newCustomer) || !serviceDrafts.some(d => d.branch_service_id)}>{busy ? 'Saving…' : modalMode === 'WALK_IN' ? 'Add to queue' : editing ? 'Save changes' : 'Book appointment'}</button></div></div></form></div></div>}

    {conversionTarget && <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/40 p-0 sm:items-center sm:p-4"><form onSubmit={submitConversion} className="w-full max-w-md rounded-t-2xl bg-white p-5 shadow-2xl sm:rounded-2xl"><h2 className="text-lg font-bold text-slate-900">Convert walk-in to appointment</h2><p className="mt-1 text-sm text-slate-500">Queue #{conversionTarget.queue_number} · {conversionTarget.customer_name}. Arrival history will be retained.</p><label className="mt-4 block text-sm font-semibold text-slate-700">Appointment date & time<input required type="datetime-local" className={input} value={conversionStart} onChange={e => setConversionStart(e.target.value)}/></label><div className="mt-5 flex justify-end gap-2"><button type="button" className={secondary} onClick={() => setConversionTarget(null)}>Cancel</button><button type="submit" className={primary} disabled={busy}>{busy ? 'Converting…' : 'Convert appointment'}</button></div></form></div>}
  </div>
}

function Metric({ label, value, caption, icon, onClick }: { label: string; value: number; caption: string; icon: string; onClick: () => void }) {
  return <button type="button" onClick={onClick} className="rounded-2xl border border-slate-200 bg-white p-4 text-left transition hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-sm"><div className="flex items-center justify-between gap-2"><span className="text-xs font-bold uppercase tracking-wide text-slate-500">{label}</span><span className="grid h-8 w-8 place-items-center rounded-xl bg-slate-100 text-lg text-slate-600">{icon}</span></div><div className="mt-3 text-3xl font-bold tracking-tight text-slate-900">{value}</div><p className="mt-1 text-xs text-slate-500">{caption}</p></button>
}
function Empty({ title, description, action }: { title: string; description: string; action?: ReactNode }) { return <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-8 text-center"><div className="mx-auto grid h-11 w-11 place-items-center rounded-2xl bg-white text-xl text-slate-400 shadow-sm">▦</div><h3 className="mt-3 font-semibold text-slate-800">{title}</h3><p className="mx-auto mt-1 max-w-md text-sm text-slate-500">{description}</p>{action && <div className="mt-4">{action}</div>}</div> }
function AttentionRow({ title, description, count, onClick }: { title: string; description: string; count: number; onClick: () => void }) { return <button type="button" onClick={onClick} className="flex w-full items-center gap-3 text-left"><span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-amber-700">!</span><span className="min-w-0 flex-1"><span className="block text-sm font-semibold text-slate-800">{title}</span><span className="block text-xs text-slate-600">{description}</span></span><span className="rounded-full bg-white px-2.5 py-1 text-xs font-bold text-slate-800">{count}</span></button> }
function AppointmentCard({ item, timezone, onEdit, onStatus, onServiceStatus, onAssign, onAssignResource, onCheckout, canCheckout, onClose, onCloseAndCheckout, employees, resources, settings, busy }: { item: Appointment; timezone: string; onEdit: () => void; onStatus: (next: Appointment['status']) => void; onServiceStatus: (service: AppointmentServiceLine, next: AppointmentServiceStatus) => void; onAssign: (service: AppointmentServiceLine, employeeId: string) => void; onAssignResource: (service: AppointmentServiceLine, resourceIds: string[]) => void; onCheckout: () => void; canCheckout: boolean; onClose: () => void; onCloseAndCheckout: () => void; employees: Employee[]; resources: AppointmentResource[]; settings: SettingsForm; busy: boolean }) {
  const transitions: Partial<Record<Appointment['status'], Appointment['status'][]>> = { BOOKED: ['CONFIRMED', 'CHECKED_IN', 'CANCELLED', 'NO_SHOW'], CONFIRMED: ['CHECKED_IN', 'CANCELLED', 'NO_SHOW'], CHECKED_IN: ['CANCELLED', 'NO_SHOW'], IN_PROGRESS: ['CANCELLED'] }
  return <article className="rounded-2xl border border-slate-200 p-4 transition hover:border-slate-300"><div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start"><div className="flex min-w-0 gap-3"><div className="w-20 shrink-0 rounded-xl bg-slate-50 p-2 text-center"><p className="text-sm font-bold text-slate-900">{prettyTime(item.scheduled_start, timezone)}</p><p className="mt-1 text-[10px] font-semibold uppercase text-slate-400">{item.appointment_number}</p></div><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold text-slate-900">{item.customer_name}</h3>{item.customer_phone && <span className="text-xs text-slate-500">{item.customer_phone}</span>}{statusPill(item.status)}{item.booking_source === 'WALK_IN' && <span className="rounded-full bg-violet-50 px-2 py-1 text-[10px] font-bold uppercase text-violet-700">Walk-in</span>}</div><p className="mt-1 text-sm text-slate-600">{item.service_name}</p><p className="mt-1 text-xs text-slate-500">{item.duration_minutes} min · ₹{item.price} · {item.branch_name}</p></div></div><div className="flex flex-wrap gap-2"><button className={secondary} onClick={onEdit} disabled={busy || ['IN_PROGRESS', 'COMPLETED', 'CANCELLED', 'NO_SHOW'].includes(item.status)}>Edit</button>{transitions[item.status]?.map(next => <button key={next} className={secondary} disabled={busy} onClick={() => onStatus(next)}>{next === 'CHECKED_IN' ? 'Check in' : next === 'NO_SHOW' ? 'No-show' : next === 'CANCELLED' ? 'Cancel' : 'Confirm'}</button>)}{canCheckout && item.status === 'COMPLETED' && item.services.some(service => service.status === 'COMPLETED') && <button className={primary} disabled={busy} onClick={onCheckout}>Create invoice</button>}</div></div><div className="mt-4 space-y-2">{(item.services || []).map(service => <div key={service.id} className="rounded-xl bg-slate-50 p-3"><div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center"><div><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-semibold text-slate-800">{service.service_name}</span>{statusPill(service.status)}</div><p className="mt-1 text-xs text-slate-500">{service.duration_minutes} min · ₹{service.price}</p></div><div className="flex flex-wrap items-center gap-2"><label className="text-xs font-medium text-slate-500">Employee<select aria-label={`Assign employee to ${service.service_name}`} className="ml-2 max-w-44 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs" value={service.employees[0]?.id || ''} disabled={busy || ['COMPLETED', 'SKIPPED'].includes(service.status)} onChange={e => onAssign(service, e.target.value)}><option value="">Unassigned</option>{employees.map(e => <option key={e.id} value={e.id}>{e.display_name || `${e.first_name} ${e.last_name || ''}`.trim()}</option>)}</select></label><label className="text-xs font-medium text-slate-500">Room / resource<select aria-label={`Assign room or resource to ${service.service_name}`} className="ml-2 max-w-44 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs" multiple value={service.resources?.map(resource => resource.id) || []} disabled={busy || ['COMPLETED', 'SKIPPED'].includes(service.status)} onChange={e => onAssignResource(service, Array.from(e.target.selectedOptions, option => option.value))}>{resources.map(resource => <option key={resource.id} value={resource.id}>{resource.name} · {resource.resource_type}</option>)}</select></label>{service.status === 'PENDING' && <button className="rounded-lg bg-blue-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50" disabled={busy || (settings.employee_assignment_required_before_start && !service.employees.length)} title={settings.employee_assignment_required_before_start && !service.employees.length ? 'Assign an employee before starting this service' : ''} onClick={() => onServiceStatus(service, 'IN_PROGRESS')}>Start</button>}{service.status === 'IN_PROGRESS' && <button className="rounded-lg bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50" disabled={busy} onClick={() => onServiceStatus(service, 'COMPLETED')}>Complete</button>}{['PENDING', 'IN_PROGRESS'].includes(service.status) && <button className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-50" disabled={busy} onClick={() => onServiceStatus(service, 'SKIPPED')}>Skip</button>}</div></div>{service.skipped_reason && <p className="mt-2 text-xs text-amber-700">Skipped: {service.skipped_reason}</p>}</div>)}{item.services.length > 0 && item.services.every(s => ['COMPLETED', 'SKIPPED'].includes(s.status)) && !['COMPLETED', 'CANCELLED', 'NO_SHOW'].includes(item.status) && <div className="flex justify-end gap-2"><button className={secondary} disabled={busy} onClick={onClose}>Close appointment</button>{canCheckout && item.services.some(service => service.status === 'COMPLETED') && <button className={primary} disabled={busy} onClick={onCloseAndCheckout}>Close &amp; checkout</button>}</div>}</div></article>
}
function WalkInCard({ item, timezone, onStatus, onPriority, onConvert, onServiceStatus, onAssign, onAssignResource, employees, resources, settings, busy, compact = false }: { item: WalkIn; timezone: string; onStatus: (next: WalkIn['status']) => void; onPriority: () => void; onConvert: () => void; onServiceStatus: (service: AppointmentServiceLine, next: AppointmentServiceStatus) => void; onAssign: (service: AppointmentServiceLine, employeeId: string) => void; onAssignResource: (service: AppointmentServiceLine, resourceIds: string[]) => void; employees: Employee[]; resources: AppointmentResource[]; settings: SettingsForm; busy: boolean; compact?: boolean }) {
  const waitingMinutes = Math.max(0, Math.floor((Date.now() - new Date(item.arrived_at).getTime()) / 60000))
  const services = item.appointment?.services || []
  const firstPendingService = services.find(service => service.status === 'PENDING')
  return <article className={`rounded-2xl border border-slate-200 bg-white ${compact ? 'p-3' : 'p-4'}`}><div className="flex items-start gap-3"><div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-indigo-50 text-sm font-bold text-indigo-700">W{String(item.queue_number).padStart(2, '0')}</div><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold text-slate-900">{item.customer_name}</h3>{statusPill(item.status)}</div><p className="mt-1 text-sm text-slate-600">{item.appointment?.service_name || 'Services selected'}</p><p className="mt-1 text-xs text-slate-500">Arrived {prettyTime(item.arrived_at, timezone)} · Waiting {waitingMinutes} min</p></div></div>{services.length > 0 && <div className="mt-3 space-y-2">{services.map(service => <div key={service.id} className="rounded-xl bg-slate-50 p-3"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-sm font-semibold text-slate-800">{service.service_name}</p><div className="mt-1">{statusPill(service.status)}</div></div><div className="flex flex-wrap items-center gap-2"><select aria-label={`Assign employee to walk-in ${service.service_name}`} className="max-w-40 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs" value={service.employees[0]?.id || ''} disabled={busy || ['COMPLETED', 'SKIPPED'].includes(service.status)} onChange={e => onAssign(service, e.target.value)}><option value="">Unassigned</option>{employees.map(e => <option key={e.id} value={e.id}>{e.display_name || `${e.first_name} ${e.last_name || ''}`.trim()}</option>)}</select><select aria-label={`Assign room or resource to walk-in ${service.service_name}`} className="max-w-40 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs" multiple value={service.resources?.map(resource => resource.id) || []} disabled={busy || ['COMPLETED', 'SKIPPED'].includes(service.status)} onChange={e => onAssignResource(service, Array.from(e.target.selectedOptions, option => option.value))}>{resources.map(resource => <option key={resource.id} value={resource.id}>{resource.name}</option>)}</select>{service.status === 'PENDING' && <button className="rounded-lg bg-blue-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50" disabled={busy || !service.employees.length || item.status !== 'IN_SERVICE'} onClick={() => onServiceStatus(service, 'IN_PROGRESS')}>Start</button>}{service.status === 'IN_PROGRESS' && <button className="rounded-lg bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50" disabled={busy} onClick={() => onServiceStatus(service, 'COMPLETED')}>Complete</button>}{['PENDING', 'IN_PROGRESS'].includes(service.status) && <button className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-50" disabled={busy} onClick={() => onServiceStatus(service, 'SKIPPED')}>Skip</button>}</div></div></div>)}</div>}<div className="mt-3 flex flex-wrap gap-2">{item.status === 'WAITING' && <button className={secondary} disabled={busy} onClick={() => onStatus('ASSIGNED')}>Mark assigned</button>}{settings.walkin_queue_order === 'PRIORITY_FIFO' && ['WAITING', 'ASSIGNED'].includes(item.status) && <button className={secondary} disabled={busy} onClick={onPriority}>{item.priority ? 'Remove priority' : 'Mark priority'}</button>}{['WAITING', 'ASSIGNED'].includes(item.status) && <button className={primary} disabled={busy || (settings.employee_assignment_required_before_start && !!firstPendingService && !firstPendingService.employees.length)} title={settings.employee_assignment_required_before_start && firstPendingService && !firstPendingService.employees.length ? 'Assign an employee to the next service first' : ''} onClick={() => onStatus('IN_SERVICE')}>Start service</button>}{item.status !== 'IN_SERVICE' && <button className={secondary} disabled={busy} onClick={onConvert}>Convert to appointment</button>}{item.status === 'IN_SERVICE' && <button className={secondary} disabled={busy || services.some(s => !['COMPLETED', 'SKIPPED'].includes(s.status))} onClick={() => onStatus('COMPLETED')}>Complete visit</button>}{['WAITING', 'ASSIGNED'].includes(item.status) && <button className={secondary} disabled={busy} onClick={() => onStatus('CANCELLED')}>Remove</button>}</div></article>
}
