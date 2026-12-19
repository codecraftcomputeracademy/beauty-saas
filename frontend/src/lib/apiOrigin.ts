// Preserve local development, but never send a deployed tenant to a fixed demo host.
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? 'http://test-beauty.localhost:8000' : window.location.origin)
