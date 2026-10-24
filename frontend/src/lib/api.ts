
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://test-beauty.localhost:8000'

type ApiError = {
  detail?: string | { msg?: string }[]
}

export class ApiRequestError extends Error {
  status: number
  data: unknown

  constructor(status: number, message: string, data: unknown) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.data = data
  }
}

type ApiOptions = Omit<RequestInit, 'body'> & {
  body?: unknown
  token?: string
}

export async function apiRequest<T>(
  path: string,
  options: ApiOptions = {},
): Promise<T> {
  const { token, body, headers, ...requestOptions } = options

  const requestHeaders = new Headers(headers)
  requestHeaders.set('Accept', 'application/json')

  if (token) {
    requestHeaders.set('Authorization', `Bearer ${token}`)
  }

  let requestBody: BodyInit | undefined

  if (body instanceof FormData) {
    requestBody = body
  } else if (body !== undefined) {
    requestHeaders.set('Content-Type', 'application/json')
    requestBody = JSON.stringify(body)
  }

  const response = await fetch(
    `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`,
    {
      ...requestOptions,
      headers: requestHeaders,
      body: requestBody,
    },
  )

  if (!response.ok) {
    const responseText = await response.text()
    let data: unknown

    try {
      data = responseText ? JSON.parse(responseText) : null
    } catch {
      data = responseText
    }

    const errorData = data as ApiError | null
    const detail = errorData?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((item) => item.msg || 'Invalid request').join(', ')
          : `Request failed with status ${response.status}`

    throw new ApiRequestError(response.status, message, data)
  }

  if (response.status === 204) {
    return undefined as T
  }

  const contentType = response.headers.get('content-type') || ''

  if (contentType.includes('application/json')) {
    return (await response.json()) as T
  }


  return (await response.blob()) as T
}

export type LoginRequest = {
  hostname: string
  username: string
  password: string
}

export type LoginResponse = {
  access_token: string
  token_type: 'bearer'
  user_id: string
  organization_id: string
}

export async function login(
  credentials: LoginRequest,
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>('/auth/login', {
    method: 'POST',
    body: credentials,
  })
}
