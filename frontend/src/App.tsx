import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import { apiRequest, ApiRequestError } from './lib/api'
import { useAuth } from './features/auth/AuthContext'
import AppShell from './components/layout/AppShell'

const LoginPage = lazy(() => import('./features/auth/LoginPage'))
const EmployeesPage = lazy(() => import('./features/employees/EmployeesPage'))
const BenefitPlansPage = lazy(() => import('./features/memberships/BenefitPlansPage'))
const MembershipPolicySettings = lazy(() => import('./features/memberships/MembershipPolicySettings'))
const ConfigurationPage = lazy(() => import('./features/configuration/ConfigurationPage'))
const OrganizationPage = lazy(() => import('./features/organization/OrganizationPage'))
const UsersPage = lazy(() => import('./features/users/UsersPage'))
const RolesPermissionsPage = lazy(() => import('./features/authorization/RolesPermissionsPage'))
const BranchOperationsPage = lazy(() => import('./features/branchOperations/BranchOperationsPage'))
const CatalogPage = lazy(() => import('./features/catalog/CatalogPage'))
const ClientsPage = lazy(() => import('./features/clients/ClientsPage'))
const CustomerRelationshipsPage = lazy(() => import('./features/clients/CustomerRelationshipsPage'))
const LeadsPage = lazy(() => import('./features/clients/LeadsPage'))
const AppointmentsPage = lazy(() => import('./features/appointments/AppointmentsPage'))
const BillingPage = lazy(() => import('./features/billing/BillingPage'))
const SalesRevenuePage = lazy(() => import('./features/reports/SalesRevenuePage'))
const AppointmentOperationsPage = lazy(() => import('./features/reports/AppointmentOperationsPage'))
const InventoryPage = lazy(() => import('./features/inventory/InventoryPage'))
import type { DashboardHandoff } from './features/dashboard/DailyOperationsPage'
const DailyOperationsPage = lazy(() => import('./features/dashboard/DailyOperationsPage'))

function Dashboard({ onChangePassword }: { onChangePassword: () => void }) {
  const [activePage, setActivePage] = useState('Dashboard')
  const [handoff, setHandoff] = useState<DashboardHandoff>({})
  const [checkoutAppointmentId, setCheckoutAppointmentId] = useState<string | null>(null)
  const [apiStatus, setApiStatus] = useState('Checking...')
  const [apiError, setApiError] = useState('')
  const [permissionCodes, setPermissionCodes] = useState<string[] | null>(null)
  const [organizationPermissionCodes, setOrganizationPermissionCodes] = useState<string[] | null>(null)
  const [organizationGrants, setOrganizationGrants] = useState<string[]>([])
  const [branchGrants, setBranchGrants] = useState<Record<string, string[]>>({})
  const [accessError, setAccessError] = useState('')
  const [accessRetry, setAccessRetry] = useState(0)
  const { logout, expireSession, session } = useAuth()

  useEffect(() => {
    void import('./assets/css/app-shell.css')
    let active = true
    apiRequest<{ status: string }>('/health')
      .then(() => {
        if (!active) return
        setApiStatus('Connected')
        setApiError('')
      })
      .catch((error: Error) => {
        if (!active) return
        setApiStatus('Connection failed')
        setApiError(error.message)
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    let active = true
    let refreshing = false
    if (!session?.access_token) { setPermissionCodes(null); setOrganizationPermissionCodes(null); setOrganizationGrants([]); setBranchGrants({}); return }
    const refreshAccess = async () => {
      if (refreshing) return
      refreshing = true
      try {
        const result = await apiRequest<{ permission_codes: string[]; organization_permission_codes?: string[]; shared_customer_permission_codes?: string[]; organization_grants: string[]; branch_grants: Record<string, string[]> }>('/users/me/access', { token: session.access_token })
        if (active) {
          setPermissionCodes(result.permission_codes)
          setOrganizationPermissionCodes(result.shared_customer_permission_codes ?? result.organization_permission_codes ?? [])
          setOrganizationGrants(result.organization_grants ?? [])
          setBranchGrants(result.branch_grants ?? {})
          setAccessError('')
        }
      } catch (error) {
        if (!active) return
        if (error instanceof ApiRequestError && (error.status === 401 || error.status === 403)) {
          expireSession()
        } else {
          setAccessError('Access information could not be refreshed. Your current page is preserved; actions are still checked by the server.')
        }
      } finally { refreshing = false }
    }
    void refreshAccess()
    const onFocus = () => { if (document.visibilityState === 'visible') void refreshAccess() }
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    const refreshInterval = window.setInterval(() => { if (document.visibilityState === 'visible') void refreshAccess() }, 60_000)
    return () => { active = false; window.clearInterval(refreshInterval); window.removeEventListener('focus', onFocus); document.removeEventListener('visibilitychange', onFocus) }
  }, [session?.access_token, expireSession, accessRetry])

  const pageDescription: Record<string, string> = {
    Dashboard: 'Your role-based overview and quick access to daily work.',
    Employees: 'Manage employee records, branch assignments, schedules, skills, compensation and documents.',
    'Appointments Calendar': 'Book appointments and manage daily salon visits.',
    'Appointment List': 'Search appointments and update their operational status.',
    'New Bill / POS': 'Create a service invoice and record payments.',
    'Invoices & Sales History': 'Review invoices, payment history and balances due.',
    'Payments & Balances': 'Review payments and collect outstanding invoice balances.',
    'Sales & Revenue': 'Review invoiced sales, payments and open balances by branch.',
    'Appointments & Cancellations': 'Review appointment counts by status and branch-local date.',
    Products: 'Manage retail and backbar product records.',
    'Inventory Overview': 'Review on-hand quantities and reorder levels.',
    'Stock by Branch': 'Review product stock at an authorized branch.',
    'Stock Adjustments': 'Record auditable branch stock corrections.',
    'Stock Counts': 'Record physical quantities and reconcile stock variances.',
    'Branch Transfers': 'Move stock between authorized branches.',
    'Branch Product Pricing': 'Set branch-specific retail product prices.',
    'Low Stock Alerts': 'Review products at or below their branch reorder level.',
    Suppliers: 'Maintain supplier records for inventory purchasing.',
    'Purchase Orders': 'Create supplier orders and record goods receipts.',
    Customers: 'Manage customer profiles and contact information.',
    'Customer Groups & Relationships': 'Manage relationship types and links between customer records.',
    'Leads & Enquiries': 'Capture enquiries, manage follow-ups and convert prospects into customers.',
    'Organisation Profile': 'Manage organisation profile, branding and capabilities.',
    Branches: 'Create and manage branches under this organisation.',
    'Service Categories': 'Manage top-level service categories and subcategories.',
    Services: 'Manage organisation-wide service definitions.',
    'Branch Services & Pricing': 'Configure which services a branch offers and its price and duration.',
    Designations: 'Maintain employee designations.',
    'Skills & Qualifications': 'Maintain skills and qualifications used by employee assignments.',
    'Branch Assignments': 'Manage employee branch assignments.',
    'Work Schedules & Weekly Offs': 'Manage employee schedules and weekly availability.',
    'Compensation & Incentives': 'Maintain employee compensation and incentive details.',
    'Employee Documents': 'Manage employee documents and expiry information.',
    Users: 'Manage organisation users, accounts and branch access assignments.',
    'Roles & Permissions': 'Create custom roles, protect system roles and manage module permissions.',
    Capabilities: 'Configure available modules and branch-level capability overrides.',
  }

  function appointmentActionAllowed(code: string, branchId: string) {
    return organizationGrants.includes(code) || (branchGrants[branchId] || []).includes(code)
  }

  function renderContent() {
    if (activePage === 'Membership Plans') return <BenefitPlansPage key={activePage} kind="MEMBERSHIP" />
    if (activePage === 'Service Packages') return <BenefitPlansPage key={activePage} kind="PACKAGE" />
    if (activePage === 'Membership & Package Policies') return <MembershipPolicySettings key={activePage} />
    if (activePage === 'Branch Membership Policies') return <MembershipPolicySettings key={activePage} branchMode />
    if (activePage === 'New Bill / POS') return <BillingPage allows={appointmentActionAllowed} key={activePage} initialView="POS" initialBranchId={handoff.branchId} initialAppointmentId={checkoutAppointmentId} />
    if (activePage === 'Invoices & Sales History') return <BillingPage allows={appointmentActionAllowed} key={activePage} initialView="HISTORY" initialBranchId={handoff.branchId} initialInvoiceId={handoff.invoiceId} />
    if (activePage === 'Payments & Balances') return <BillingPage allows={appointmentActionAllowed} key={activePage} initialView="PAYMENTS" initialBranchId={handoff.branchId} />
    if (activePage === 'Sales & Revenue') return <SalesRevenuePage />
    if (activePage === 'Appointments & Cancellations') return <AppointmentOperationsPage />
    if (activePage === 'Products') return <InventoryPage initialTab="PRODUCTS" />
    if (activePage === 'Inventory Overview' || activePage === 'Stock by Branch' || activePage === 'Stock Adjustments') return <InventoryPage initialTab="STOCK" />
    if (activePage === 'Stock Counts') return <InventoryPage initialTab="COUNTS" />
    if (activePage === 'Branch Transfers') return <InventoryPage initialTab="TRANSFERS" />
    if (activePage === 'Branch Product Pricing') return <InventoryPage initialTab="PRICING" />
    if (activePage === 'Low Stock Alerts') return <InventoryPage initialTab="ALERTS" />
    if (activePage === 'Suppliers' || activePage === 'Purchase Orders') return <InventoryPage initialTab="PROCUREMENT" />
    if (activePage === 'Supplier Returns') return <InventoryPage initialTab="RETURNS" />
    const appointmentTabs = {
      'Appointments Calendar': 'OVERVIEW', 'Appointment List': 'APPOINTMENTS',
      'Walk-ins & Waiting List': 'WALK_INS', 'Check-in / Check-out': 'APPOINTMENTS',
      'Service Delivery': 'EMPLOYEE_STATUS',
    } as const
    if (Object.hasOwn(appointmentTabs, activePage)) {
      return <AppointmentsPage
        key={activePage}
        initialBranchId={handoff.branchId} initialDate={handoff.date} initialAppointmentId={handoff.appointmentId} initialAction={handoff.action} initialCustomerId={handoff.customerId} initialRebookAppointmentId={handoff.rebookAppointmentId}
        initialTab={appointmentTabs[activePage as keyof typeof appointmentTabs]}
        allows={appointmentActionAllowed}
        canCreateCustomer={organizationPermissionCodes?.includes('CUSTOMER_CREATE') ?? false}
        onCheckout={id => { setCheckoutAppointmentId(id); setActivePage('New Bill / POS') }}
      />
    }
    if (activePage === 'Appointment Settings' || activePage === 'Operating Hours & Weekly Offs' || activePage === 'Branch Holidays & Closures' || activePage === 'Rooms & Resources' || activePage === 'Branch Billing Policies') {
      const initialSection = activePage === 'Appointment Settings' ? 'appointments' : activePage === 'Branch Billing Policies' ? 'billing' : activePage === 'Branch Holidays & Closures' ? 'holidays' : activePage === 'Rooms & Resources' ? 'resources' : 'hours'
      return <BranchOperationsPage key={activePage} initialSection={initialSection} appointmentActionAllowed={appointmentActionAllowed} />
    }
    if (activePage === 'Customers') {
      return <ClientsPage canManageAccess={organizationGrants.includes('CUSTOMER_ACCESS_MANAGE')} canRecoverAccess={organizationGrants.includes('CUSTOMER_ACCESS_RECOVER')} canViewBenefits={permissionCodes?.some(code=>["MEMBERSHIP_VIEW","MEMBERSHIP_SELL","MEMBERSHIP_REDEEM","MEMBERSHIP_MANAGE","MEMBERSHIP_CANCEL"].includes(code))} permissions={organizationPermissionCodes ?? []} canMerge={organizationGrants.includes('CUSTOMER_MERGE')} initialCustomerId={handoff.customerId} allows={appointmentActionAllowed}
        onRebook={(customerId, branchId, rebookAppointmentId) => { setHandoff({ customerId, branchId, rebookAppointmentId, action: 'APPOINTMENT' }); setActivePage('Appointments Calendar') }}
        onInvoice={(invoiceId, branchId) => { setHandoff({ invoiceId, branchId }); setActivePage('Invoices & Sales History') }} />
    }
    if (activePage === 'Customer Groups & Relationships') {
      return <CustomerRelationshipsPage canManage={organizationPermissionCodes?.includes('CUSTOMER_RELATIONSHIP_MANAGE') ?? false} canViewCustomers={organizationPermissionCodes?.includes('CUSTOMER_VIEW') ?? false} />
    }
    if (activePage === 'Leads & Enquiries') {
      return <LeadsPage permissions={organizationGrants} customerPermissions={organizationPermissionCodes ?? []} onCustomer={customerId => { setHandoff({ customerId }); setActivePage('Customers') }} />
    }

    if (activePage === 'Employees' || activePage === 'Branch Assignments' || activePage === 'Work Schedules & Weekly Offs') {
      return <EmployeesPage permissions={organizationGrants} />
    }
    if (activePage === 'Users') {
      return <UsersPage organizationGrants={organizationGrants} branchGrants={branchGrants} />
    }
    if (activePage === 'Designations' || activePage === 'Skills & Qualifications') {
      return <ConfigurationPage
        key={activePage}
        initialTab={activePage === 'Designations' ? 'Designations' : 'Skills'}
        canManage={organizationGrants.includes('EMPLOYEE_UPDATE')}
      />
    }
    if (activePage === 'Organisation Profile' || activePage === 'Branches') {
      return <OrganizationPage key={activePage} initialTab={activePage === 'Branches' ? 'Branches' : 'Organization profile'} />
    }
    if (activePage === 'Service Categories' || activePage === 'Services' || activePage === 'Branch Services & Pricing') {
      const initialTab = activePage === 'Service Categories' ? 'Categories' : activePage === 'Branch Services & Pricing' ? 'Branch Services & Pricing' : 'Services'
      return <CatalogPage key={activePage} initialTab={initialTab} />
    }
    if (activePage === 'Roles & Permissions') {
      return <RolesPermissionsPage organizationGrants={organizationGrants} />
    }
    if (activePage === 'Dashboard') {
      return <DailyOperationsPage token={session?.access_token ?? ''} organizationPermissions={organizationGrants} customerPermissions={organizationPermissionCodes ?? []} branchGrants={branchGrants} onNavigate={(page, context = {}) => {
        setHandoff(context); setCheckoutAppointmentId(page === 'New Bill / POS' ? context.appointmentId ?? null : null); setActivePage(page)
      }} />
    }
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
        <p className="text-xs font-bold uppercase tracking-[.14em] text-violet-700">Phase 1 module</p>
        <h2 className="mt-2 text-lg font-bold text-slate-900">{activePage}</h2>
        <p className="mt-2 text-sm leading-6 text-slate-500">This module is part of the approved navigation baseline. Its full workflow will be completed in its own phase-one module pass. Existing implemented pages remain available from the navigation.</p>
      </section>
    )
  }

  return (
    <AppShell
      activePage={activePage}
      pageDescription={pageDescription[activePage] ?? 'Manage your salon business.'}
      apiStatus={apiStatus}
      apiError={apiError}
      onNavigate={page => { setHandoff({}); setCheckoutAppointmentId(null); setActivePage(page) }}
      onLogout={logout}
      onChangePassword={onChangePassword}
      permissionCodes={permissionCodes}
      organizationPermissionCodes={organizationPermissionCodes}
      organizationGrants={organizationGrants}
    >
      {accessError && <div role="status" className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{accessError} <button type="button" className="font-semibold underline" onClick={() => setAccessRetry(value => value + 1)}>Retry</button></div>}
      <Suspense fallback={<div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500" role="status">Loading module…</div>}>
        {renderContent()}
      </Suspense>
    </AppShell>
  )
}

function PasswordChange({ token, forced, onComplete, onLogout, onCancel }: { token: string; forced: boolean; onComplete: () => void; onLogout: () => void; onCancel: () => void }) {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('')
    if (newPassword !== confirmPassword) { setError('The new passwords do not match.'); return }
    setBusy(true)
    try {
      await apiRequest('/users/me/password', { method: 'PATCH', token, body: { current_password: currentPassword, new_password: newPassword } })
      onComplete()
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to change password') }
    finally { setBusy(false) }
  }
  return <main className="grid min-h-screen place-items-center bg-slate-50 p-4"><section className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-7 shadow-xl"><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Account security</p><h1 className="mt-2 text-2xl font-bold text-slate-900">{forced ? "Change your temporary password" : "Change your password"}</h1><p className="mt-2 text-sm text-slate-600">{forced ? "Change your temporary password, then sign in again." : "Changing your password signs you out of all sessions."}</p><form onSubmit={submit} className="mt-6 space-y-4"><label className="block text-sm font-medium">{forced ? "Temporary password" : "Current password"}<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="current-password" required value={currentPassword} onChange={e => setCurrentPassword(e.target.value)}/></label><label className="block text-sm font-medium">New password<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="new-password" minLength={8} required value={newPassword} onChange={e => setNewPassword(e.target.value)}/></label><label className="block text-sm font-medium">Confirm new password<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="new-password" minLength={8} required value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)}/></label>{error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}<button disabled={busy} className="w-full rounded-xl bg-indigo-700 px-4 py-3 font-semibold text-white">{busy ? 'Updating…' : 'Change password'}</button></form>{!forced && <button onClick={onCancel} className="mt-4 w-full rounded-xl border px-4 py-2.5">Cancel</button>}<button onClick={onLogout} className="mt-4 w-full rounded-xl border px-4 py-2.5 text-sm font-semibold">Sign out</button></section></main>
}

function App() {
  const { session, completePasswordChange, logout } = useAuth()
  const [editingPassword, setEditingPassword] = useState(false)
  const closePassword = () => setEditingPassword(false)
  return <Suspense fallback={<div className="grid min-h-screen place-items-center" role="status">Loading Beauty+…</div>}>
    {session ? session.force_password_change || editingPassword
      ? <PasswordChange token={session.access_token} forced={session.force_password_change} onCancel={closePassword}
          onComplete={() => { closePassword(); completePasswordChange() }} onLogout={() => { closePassword(); void logout() }} />
      : <Dashboard onChangePassword={() => setEditingPassword(true)} />
      : <LoginPage />}
  </Suspense>
}

export default App
