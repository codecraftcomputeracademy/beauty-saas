
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { login as loginRequest, type LoginResponse } from '../../lib/api'

type AuthContextValue = {
  session: LoginResponse | null
  login: (hostname: string, username: string, password: string) => Promise<void>
  logout: () => void
  completePasswordChange: () => void
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<LoginResponse | null>(null)

  const login = useCallback(
    async (hostname: string, username: string, password: string) => {
      const result = await loginRequest({ hostname, username, password })
      setSession(result)
    },
    [],
  )

  const logout = useCallback(() => {
    setSession(null)
  }, [])

  const completePasswordChange = useCallback(() => {
    setSession(current => current ? { ...current, force_password_change: false } : current)
  }, [])

  const value = useMemo(
    () => ({ session, login, logout, completePasswordChange }),
    [session, login, logout, completePasswordChange],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider')
  }

  return context
}
