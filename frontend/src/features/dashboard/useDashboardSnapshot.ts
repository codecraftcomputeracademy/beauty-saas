import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiRequestError, apiRequest } from '../../lib/api'

type Snapshot<T> = { key: string; data?: T; error: string; loading: boolean; updatedAt?: string }
export function useDashboardSnapshot<T>(path: string | null, token: string, accessKey: string) {
  const key = JSON.stringify([path, token, accessKey])
  const [state, setState] = useState<Snapshot<T>>({ key, error: '', loading: Boolean(path) })
  const refreshRef = useRef<() => void>(() => {})
  useEffect(() => {
    let active = true
    let inFlight = false
    const controller = new AbortController()
    setState({ key, error: '', loading: Boolean(path) })
    async function refresh() {
      if (!path || inFlight || !active) return
      inFlight = true
      setState(old => ({ ...old, loading: true }))
      const requestController = new AbortController()
      const abort = () => requestController.abort()
      controller.signal.addEventListener('abort', abort)
      const timeout = window.setTimeout(abort, 30000)
      try {
        const data = await apiRequest<T>(path, { token, signal: requestController.signal })
        if (active) setState({ key, data, error: '', loading: false, updatedAt: new Date().toISOString() })
      } catch (error) {
        if (active) setState(old => ({
          ...old,
          data: error instanceof ApiRequestError && [401, 403].includes(error.status) ? undefined : old.data,
          error: requestController.signal.aborted ? 'The request timed out. Retry to update this section.' : error instanceof Error ? error.message : 'Unable to load this section.',
          loading: false,
        }))
      } finally {
        window.clearTimeout(timeout)
        controller.signal.removeEventListener('abort', abort)
        inFlight = false
      }
    }
    refreshRef.current = () => { void refresh() }
    void refresh()
    const visibleRefresh = () => { if (!document.hidden) void refresh() }
    const timer = window.setInterval(visibleRefresh, 60000)
    window.addEventListener('focus', visibleRefresh)
    document.addEventListener('visibilitychange', visibleRefresh)
    return () => {
      active = false
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('focus', visibleRefresh)
      document.removeEventListener('visibilitychange', visibleRefresh)
    }
  }, [key, path, token])
  const refresh = useCallback(() => refreshRef.current(), [])
  // Hide old scope synchronously, before the effect starts the next request.
  return { ...(state.key === key ? state : { key, error: '', loading: Boolean(path) }), refresh }
}
