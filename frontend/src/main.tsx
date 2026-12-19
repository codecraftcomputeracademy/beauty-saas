import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './assets/css/global.css'
import { AuthProvider } from './features/auth/AuthContext'
const App = lazy(() => import('./App.tsx'))
const CustomerPortal = lazy(() => import('./features/customerPortal/CustomerPortal'))
const isCustomerPortal = window.location.pathname === '/customer' || window.location.pathname.startsWith('/customer/')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Suspense fallback={<p role="status" className="p-6">Loading…</p>}>
      {isCustomerPortal ? <CustomerPortal /> : <AuthProvider><App /></AuthProvider>}
    </Suspense>
  </StrictMode>,
)
