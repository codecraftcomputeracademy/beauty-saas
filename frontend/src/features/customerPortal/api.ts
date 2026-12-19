import { apiRequest } from '../../lib/api'
import { API_BASE_URL } from '../../lib/apiOrigin'

export type Proof = { account_id: string; challenge_id: string; token: string }
export type IssuedProof = Proof & { expires_at: string; status: string }

// No staff token, account matching or persistent browser session is used here.
const portalBaseUrl = import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? window.location.protocol + '//' + window.location.hostname + ':8000' : API_BASE_URL)

export function portalRequest<T>(path: string, token = '', body?: unknown) {
  return apiRequest<T>('/portal' + path, {
    baseUrl: portalBaseUrl, token, method: body === undefined ? 'GET' : 'POST',
    body, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer',
  })
}

export function proofText(proof: Proof) {
  return [proof.account_id, proof.challenge_id, proof.token].join('.')
}

export function parseProof(value: string): Proof {
  const [account_id, challenge_id, token, extra] = value.trim().split('.')
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
  if (extra || !uuid.test(account_id || '') || !uuid.test(challenge_id || '') || !/^[A-Za-z0-9_-]{32,100}$/.test(token || '')) {
    throw new Error('Paste the complete verification text from your email or salon invitation.')
  }
  return { account_id, challenge_id, token }
}

export function accessLink(proof: Proof, mode: 'activate' | 'reset') {
  const url = new URL('/customer', window.location.origin)
  url.hash = new URLSearchParams({ [mode]: proofText(proof) }).toString()
  return url.toString()
}
