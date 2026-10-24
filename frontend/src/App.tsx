import { useEffect, useState } from 'react'
import { apiRequest } from './lib/api'
import { useAuth } from './features/auth/AuthContext'
import LoginPage from './features/auth/LoginPage'


const navigation = [
  { label: 'Dashboard', icon: '▦', active: true },
  { label: 'Appointments', icon: '▣' },
  { label: 'Clients', icon: '♙' },
  { label: 'Services', icon: '✳' },
  { label: 'Employees', icon: '♧' },
  { label: 'Branches', icon: '⌂' },
  { label: 'Billing', icon: '₹' },
  { label: 'Reports', icon: '▤' },
]

const stats = [
  { label: "Today's Appointments", value: '24', note: 'Scheduled for today' },
  { label: "Today's Revenue", value: '₹18,450', note: 'Sample dashboard data' },
  { label: 'Total Clients', value: '1,284', note: 'Across your organization' },
  { label: 'Active Employees', value: '12', note: 'Across all branches' },
]

function Dashboard() {
  const [apiStatus, setApiStatus] = useState('Checking...')
  const [apiError, setApiError] = useState('')
  const { logout } = useAuth()

  useEffect(() => {
  apiRequest<Record<string, unknown>>('/health')
    .then((data) => {
      setApiStatus('Connected')
      console.log('Backend health response:', data)
    })
    .catch((error: Error) => {
      setApiStatus('Connection failed')
      setApiError(error.message)
      console.error('Backend health check failed:', error)
    })
}, [])
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 md:flex">
      <aside className="w-full bg-indigo-950 p-5 text-white md:min-h-screen md:w-64 md:shrink-0">
        <div className="mb-8">
          <div className="text-xl font-bold tracking-wide">BEAUTY<span className="text-pink-300">+</span></div>
          <p className="mt-1 text-xs text-indigo-200">Salon Management Platform</p>
        </div>

        <p className="mb-3 text-xs font-semibold uppercase tracking-widest text-indigo-300">
          Workspace
        </p>
<button
  onClick={logout}
  className="rounded-lg border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50"
>
  Sign out
</button>
        <nav className="flex gap-2 overflow-x-auto md:flex-col">
          {navigation.map((item) => (
            <a
              key={item.label}
              href="#"
              className={`flex shrink-0 items-center gap-3 rounded-xl px-4 py-3 text-sm transition ${
                item.active
                  ? 'bg-white text-indigo-950 font-semibold'
                  : 'text-indigo-100 hover:bg-indigo-900'
              }`}
            >
              <span className="text-lg">{item.icon}</span>
              {item.label}
            </a>
          ))}
        </nav>

        <div className="mt-8 hidden rounded-xl border border-indigo-800 bg-indigo-900/50 p-4 md:block">
          <p className="text-sm font-semibold">Need help?</p>
          <p className="mt-1 text-xs leading-5 text-indigo-200">
            Manage your salon operations from one place.
          </p>
        </div>
      </aside>

      <main className="min-w-0 flex-1">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-5 lg:px-10">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Dashboard</h1>
            <p className="mt-1 text-sm text-slate-500">
              Welcome back! Here is your salon overview.
            </p>
          </div>
          <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4">
  <p className="font-semibold">Backend API Status</p>

  <p className="mt-2 text-sm">
    Status:{' '}
    <span
      className={
        apiStatus === 'Connected'
          ? 'font-semibold text-green-600'
          : apiStatus === 'Connection failed'
            ? 'font-semibold text-red-600'
            : 'text-slate-500'
      }
    >
      {apiStatus}
    </span>
  </p>

  {apiError && (
    <p className="mt-2 text-sm text-red-600">{apiError}</p>
  )}
</div>
          <div className="flex items-center gap-3">
            <button
              aria-label="Notifications"
              className="rounded-xl border border-slate-200 px-3 py-2 hover:bg-slate-50"
            >
              ♧
            </button>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-pink-100 font-bold text-pink-700">
                A
              </div>
              <div>
                <p className="text-sm font-semibold">Administrator</p>
                <p className="text-xs text-slate-500">Organization Admin</p>
              </div>
            </div>
          </div>
        </header>

        <div className="space-y-8 p-6 lg:p-10">
          <section>
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Overview</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Key business metrics at a glance.
                </p>
              </div>
              <span className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
                Demo data
              </span>
            </div>

            <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
              {stats.map((stat) => (
                <article
                  key={stat.label}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <p className="text-sm text-slate-500">{stat.label}</p>
                  <p className="mt-4 text-3xl font-bold tracking-tight text-slate-900">
                    {stat.value}
                  </p>
                  <p className="mt-2 text-xs text-slate-500">{stat.note}</p>
                </article>
              ))}
            </div>
          </section>

          <section className="grid gap-6 xl:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 xl:col-span-2">
              <div className="mb-5 flex items-center justify-between">
                <div>
                  <h2 className="font-bold text-slate-900">Upcoming Appointments</h2>
                  <p className="mt-1 text-sm text-slate-500">Today's schedule</p>
                </div>
                <button className="text-sm font-semibold text-indigo-700 hover:text-indigo-900">
                  View all
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                      <th className="py-3 pr-4 font-medium">Client</th>
                      <th className="py-3 pr-4 font-medium">Service</th>
                      <th className="py-3 pr-4 font-medium">Time</th>
                      <th className="py-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ['Priya Sharma', 'Hair Styling', '10:00 AM', 'Confirmed'],
                      ['Ananya Patel', 'Facial', '11:30 AM', 'Checked in'],
                      ['Neha Verma', 'Manicure', '01:00 PM', 'Confirmed'],
                      ['Riya Singh', 'Bridal Makeup', '02:30 PM', 'Pending'],
                    ].map(([client, service, time, status]) => (
                      <tr key={client} className="border-b border-slate-50 last:border-0">
                        <td className="py-4 pr-4 font-medium text-slate-800">{client}</td>
                        <td className="py-4 pr-4 text-slate-600">{service}</td>
                        <td className="py-4 pr-4 text-slate-600">{time}</td>
                        <td className="py-4">
                          <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${
                            status === 'Confirmed'
                              ? 'bg-emerald-50 text-emerald-700'
                              : status === 'Checked in'
                                ? 'bg-blue-50 text-blue-700'
                                : 'bg-amber-50 text-amber-700'
                          }`}>
                            {status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="font-bold text-slate-900">Quick Actions</h2>
              <p className="mt-1 text-sm text-slate-500">Common tasks</p>

              <div className="mt-5 space-y-3">
                {[
                  ['+', 'New Appointment', 'Schedule a client visit'],
                  ['♙', 'Add Client', 'Create a client profile'],
                  ['✳', 'Add Service', 'Configure salon services'],
                  ['♧', 'Add Employee', 'Register a team member'],
                ].map(([icon, title, description]) => (
                  <button
                    key={title}
                    className="flex w-full items-center gap-3 rounded-xl border border-slate-200 p-3 text-left transition hover:border-indigo-300 hover:bg-indigo-50"
                  >
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-lg text-indigo-700">
                      {icon}
                    </span>
                    <span>
                      <span className="block text-sm font-semibold text-slate-800">{title}</span>
                      <span className="mt-1 block text-xs text-slate-500">{description}</span>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </section>

          <footer className="text-center text-xs text-slate-400">
            Beauty SaaS · Salon Management Platform
          </footer>
        </div>
      </main>
    </div>
  )
}

function App() {
  const { session } = useAuth()
  return session ? <Dashboard /> : <LoginPage />
}

export default App
