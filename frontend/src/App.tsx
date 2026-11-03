import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import { apiRequest } from './lib/api'
import { useAuth } from './features/auth/AuthContext'
import AppShell from './components/layout/AppShell'

const LoginPage = lazy(() => import('./features/auth/LoginPage'))
const EmployeesPage = lazy(() => import('./features/employees/EmployeesPage'))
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

function Dashboard() {
  const [activePage, setActivePage] = useState('Dashboard')
  const [checkoutAppointmentId, setCheckoutAppointmentId] = useState<string | null>(null)
  const [apiStatus, setApiStatus] = useState('Checking...')
  const [apiError, setApiError] = useState('')
  const [permissionCodes, setPermissionCodes] = useState<string[] | null>(null)
  const [organizationPermissionCodes, setOrganizationPermissionCodes] = useState<string[] | null>(null)
  const { logout, session } = useAuth()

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
    if (!session?.access_token) { setPermissionCodes(null); setOrganizationPermissionCodes(null); return }
    const refreshAccess = () => apiRequest<{ permission_codes: string[]; organization_permission_codes?: string[] }>('/users/me/access', { token: session.access_token })
      .then(result => { if (active) { setPermissionCodes(result.permission_codes); setOrganizationPermissionCodes(result.organization_permission_codes ?? []) } })
      .catch(() => { if (active) { setPermissionCodes([]); setOrganizationPermissionCodes([]) } })
    void refreshAccess()
    const onFocus = () => { if (document.visibilityState === 'visible') void refreshAccess() }
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    const refreshInterval = window.setInterval(() => { if (document.visibilityState === 'visible') void refreshAccess() }, 60_000)
    return () => { active = false; window.clearInterval(refreshInterval); window.removeEventListener('focus', onFocus); document.removeEventListener('visibilitychange', onFocus) }
  }, [session?.access_token])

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

  function renderContent() {
    if (activePage === 'New Bill / POS') return <BillingPage key={activePage} initialView="POS" initialAppointmentId={checkoutAppointmentId} />
    if (activePage === 'Invoices & Sales History') return <BillingPage key={activePage} initialView="HISTORY" />
    if (activePage === 'Payments & Balances') return <BillingPage key={activePage} initialView="PAYMENTS" />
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
    if (activePage === 'Appointments Calendar' || activePage === 'Appointment List') {
      return <AppointmentsPage canCheckout={permissionCodes?.includes('BILLING_CREATE') ?? false} onCheckout={id => { setCheckoutAppointmentId(id); setActivePage('New Bill / POS') }} />
    }
    if (activePage === 'Walk-ins & Waiting List') return <AppointmentsPage initialTab="WALK_INS" canCheckout={permissionCodes?.includes('BILLING_CREATE') ?? false} onCheckout={id => { setCheckoutAppointmentId(id); setActivePage('New Bill / POS') }} />
    if (activePage === 'Check-in / Check-out') return <AppointmentsPage initialTab="APPOINTMENTS" canCheckout={permissionCodes?.includes('BILLING_CREATE') ?? false} onCheckout={id => { setCheckoutAppointmentId(id); setActivePage('New Bill / POS') }} />
    if (activePage === 'Service Delivery') return <AppointmentsPage initialTab="EMPLOYEE_STATUS" canCheckout={permissionCodes?.includes('BILLING_CREATE') ?? false} onCheckout={id => { setCheckoutAppointmentId(id); setActivePage('New Bill / POS') }} />
    if (activePage === 'Operating Hours & Weekly Offs' || activePage === 'Branch Holidays & Closures' || activePage === 'Rooms & Resources') {
      const initialSection = activePage === 'Branch Holidays & Closures' ? 'holidays' : activePage === 'Rooms & Resources' ? 'resources' : 'hours'
      return <BranchOperationsPage key={activePage} initialSection={initialSection} />
    }
    if (activePage === 'Customers') {
      return <ClientsPage />
    }
    if (activePage === 'Customer Groups & Relationships') {
      return <CustomerRelationshipsPage />
    }
    if (activePage === 'Leads & Enquiries') {
      return <LeadsPage />
    }

    if (activePage === 'Employees' || activePage === 'Branch Assignments' || activePage === 'Work Schedules & Weekly Offs') {
      return <EmployeesPage />
    }
    if (activePage === 'Users') {
      return <UsersPage />
    }
    if (activePage === 'Designations' || activePage === 'Skills & Qualifications') {
      return <ConfigurationPage key={activePage} initialTab={activePage === 'Designations' ? 'Designations' : 'Skills'} />
    }
    if (activePage === 'Organisation Profile' || activePage === 'Branches') {
      return <OrganizationPage key={activePage} initialTab={activePage === 'Branches' ? 'Branches' : 'Organization profile'} />
    }
    if (activePage === 'Service Categories' || activePage === 'Services' || activePage === 'Branch Services & Pricing') {
      const initialTab = activePage === 'Service Categories' ? 'Categories' : activePage === 'Branch Services & Pricing' ? 'Branch Services & Pricing' : 'Services'
      return <CatalogPage key={activePage} initialTab={initialTab} />
    }
    if (activePage === 'Roles & Permissions') {
      return <RolesPermissionsPage />
    }
    if (activePage === 'Dashboard') {
      return (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,1fr)]">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
            <div className="flex items-start gap-4">
              <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-violet-50 text-2xl text-violet-700" aria-hidden="true">✦</div>
              <div>
                <p className="text-xs font-bold uppercase tracking-[.14em] text-violet-700">Phase 1 workspace</p>
                <h2 className="mt-2 text-xl font-bold tracking-tight text-slate-900">Welcome to Beauty+</h2>
                <p className="mt-2 max-w-xl text-sm leading-6 text-slate-500">Build your salon operations from one place. Start with your organisation, branches, service catalogue and team setup. Additional modules will be enabled as they are completed.</p>
              </div>
            </div>
            <div className="mt-7 grid gap-3 sm:grid-cols-2">
              <QuickAction title="Organisation profile" description="Review business details" onClick={() => setActivePage('Organisation Profile')} icon="▣" />
              <QuickAction title="Manage branches" description="Set up salon locations" onClick={() => setActivePage('Branches')} icon="⌂" />
              <QuickAction title="Service catalogue" description="Configure categories and services" onClick={() => setActivePage('Service Categories')} icon="✂" />
              <QuickAction title="Manage your team" description="Employees and work details" onClick={() => setActivePage('Employees')} icon="♙" />
            </div>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 className="text-base font-bold text-slate-900">Implementation roadmap</h2>
            <p className="mt-1 text-sm text-slate-500">Focused on core salon operations first.</p>
            <ol className="mt-5 space-y-4">
              {[
                ['Organisation & branches', 'Profile and branch configuration', 'active'],
                ['Service catalogue', 'Categories, services and branch pricing', 'active'],
                ['Staff & HR', 'Employee profiles and assignments', 'active'],
                ['Appointments & billing', 'Next core operational workflows', 'next'],
              ].map(([title, description, state], index) => (
                <li key={title} className="flex gap-3">
                  <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${state === 'active' ? 'bg-violet-100 text-violet-700' : 'bg-slate-100 text-slate-500'}`}>{state === 'active' ? '✓' : index + 1}</span>
                  <div><p className="text-sm font-semibold text-slate-800">{title}</p><p className="mt-1 text-xs leading-5 text-slate-500">{description}</p></div>
                </li>
              ))}
            </ol>
          </section>
        </div>
      )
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
      onNavigate={page => { if (page !== 'New Bill / POS') setCheckoutAppointmentId(null); setActivePage(page) }}
      onLogout={logout}
      permissionCodes={permissionCodes}
      organizationPermissionCodes={organizationPermissionCodes}
    >
      <Suspense fallback={<div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500" role="status">Loading module…</div>}>
        {renderContent()}
      </Suspense>
    </AppShell>
  )
}

function ForcedPasswordChange({ token, onComplete, onLogout }: { token: string; onComplete: () => void; onLogout: () => void }) {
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
  return <main className="grid min-h-screen place-items-center bg-slate-50 p-4"><section className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-7 shadow-xl"><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Account security</p><h1 className="mt-2 text-2xl font-bold text-slate-900">Change your temporary password</h1><p className="mt-2 text-sm text-slate-600">Your administrator requires a password change before you can continue.</p><form onSubmit={submit} className="mt-6 space-y-4"><label className="block text-sm font-medium">Temporary password<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="current-password" required value={currentPassword} onChange={e => setCurrentPassword(e.target.value)}/></label><label className="block text-sm font-medium">New password<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="new-password" minLength={8} required value={newPassword} onChange={e => setNewPassword(e.target.value)}/></label><label className="block text-sm font-medium">Confirm new password<input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5" type="password" autoComplete="new-password" minLength={8} required value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)}/></label>{error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}<button disabled={busy} className="w-full rounded-xl bg-indigo-700 px-4 py-3 font-semibold text-white">{busy ? 'Updating…' : 'Change password'}</button></form><button onClick={onLogout} className="mt-4 w-full rounded-xl border px-4 py-2.5 text-sm font-semibold">Sign out</button></section></main>
}

function QuickAction({ title, description, icon, onClick }: { title: string; description: string; icon: string; onClick: () => void }) {
  return <button type="button" onClick={onClick} className="group flex items-center gap-3 rounded-xl border border-slate-200 p-4 text-left transition hover:border-violet-200 hover:bg-violet-50/50 focus-visible:outline-violet-500">
    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-slate-100 text-lg text-slate-700 transition group-hover:bg-violet-100 group-hover:text-violet-700" aria-hidden="true">{icon}</span>
    <span className="min-w-0 flex-1"><span className="block text-sm font-semibold text-slate-800">{title}</span><span className="mt-1 block text-xs text-slate-500">{description}</span></span>
    <span className="text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-violet-700" aria-hidden="true">→</span>
  </button>
}

function App() {
  const { session, completePasswordChange, logout } = useAuth()
  return <Suspense fallback={<div className="grid min-h-screen place-items-center bg-slate-50 text-sm text-slate-500" role="status">Loading Beauty+…</div>}>{session ? session.force_password_change ? <ForcedPasswordChange onComplete={completePasswordChange} onLogout={logout} token={session.access_token} /> : <Dashboard /> : <LoginPage />}</Suspense>
}

export default App
