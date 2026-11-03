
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
  force_password_change: boolean
}

export async function login(
  credentials: LoginRequest,
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>('/auth/login', {
    method: 'POST',
    body: credentials,
  })
}



export type EmployeeStatus = 'ACTIVE' | 'INACTIVE'

export type Employee = {
  id: string
  user_id?: string | null
  employee_code: string
  first_name: string
  last_name: string | null
  display_name: string | null
  phone: string | null
  email: string | null
  status: string
  joined_on: string | null
  created_at: string
  updated_at: string
  picture_file_key?: string | null
  date_of_birth?: string | null
  gender?: string | null
  alternate_phone?: string | null
  address_line_1?: string | null
  address_line_2?: string | null
  city?: string | null
  state?: string | null
  postal_code?: string | null
  country_code?: string
  employment_type?: string | null
  reporting_manager_id?: string | null
  department?: string | null
  probation_end_date?: string | null
  confirmation_date?: string | null
  exit_date?: string | null
  exit_reason?: string | null
  notes?: string | null
}

export type EmployeeCreate = {
  employee_code: string
  first_name: string
  last_name?: string | null
  display_name?: string | null
  phone?: string | null
  email?: string | null
  status: EmployeeStatus
  joined_on?: string | null
  date_of_birth?: string | null
  gender?: string | null
  alternate_phone?: string | null
  address_line_1?: string | null
  address_line_2?: string | null
  city?: string | null
  state?: string | null
  postal_code?: string | null
  country_code?: string
  employment_type?: string | null
  reporting_manager_id?: string | null
  department?: string | null
  probation_end_date?: string | null
  confirmation_date?: string | null
  exit_date?: string | null
  exit_reason?: string | null
  notes?: string | null
  login_account?: { username: string; temporary_password: string } | null
}

export type EmployeeUpdate = Partial<EmployeeCreate>

export function getEmployees(token: string) {
  return apiRequest<Employee[]>('/employees?offset=0&limit=100', {
    method: 'GET',
    token,
  })
}

export function createEmployee(token: string, employee: EmployeeCreate) {
  return apiRequest<Employee>('/employees', {
    method: 'POST',
    token,
    body: employee,
  })
}

export function updateEmployee(
  token: string,
  employeeId: string,
  employee: EmployeeUpdate,
) {
  return apiRequest<Employee>(`/employees/${employeeId}`, {
    method: 'PATCH',
    token,
    body: employee,
  })
}

export function deleteEmployee(token: string, employeeId: string) {
  return apiRequest<void>(`/employees/${employeeId}`, {
    method: 'DELETE',
    token,
  })
}

export type EmployeeProfileFields = {
  date_of_birth?: string | null
  gender?: string | null
  alternate_phone?: string | null
  address_line_1?: string | null
  address_line_2?: string | null
  city?: string | null
  state?: string | null
  postal_code?: string | null
  country_code?: string
  employment_type?: string | null
  department?: string | null
  probation_end_date?: string | null
  confirmation_date?: string | null
  exit_date?: string | null
  exit_reason?: string | null
  notes?: string | null
}

export type EmployeeBranchOption = { id: string; code: string; name: string }
export type EmployeeServiceOption = { id: string; code: string; name: string; duration_minutes: number }
export type EmployeeSkillOption = { id: string; code: string; name: string }
export type EmployeeDesignationOption = { id: string; code: string; name: string }
export type EmployeeBranchAssignment = { id: string; branch_id: string; branch_name: string; from_date: string; to_date: string | null; status: string }
export type EmployeeSchedule = { id?: string; branch_id: string; day_of_week: number; starts_at: string; ends_at: string; break_starts_at?: string | null; break_ends_at?: string | null }
export type EmployeeSkillAssignment = { id: string; skill_id: string; name: string; from_date: string }
export type EmployeeDesignationAssignment = { id: string; designation_id: string; name: string; from_date: string }
export type EmployeeServiceAssignment = { id: string; branch_id: string; branch_name: string; service_id: string; service_name: string; skill_level: string | null; from_date: string }
export type EmployeeCompensation = { id: string; pay_type: 'HOURLY' | 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'COMMISSION' | 'MIXED'; base_salary: string | number; service_commission_percent: string | number; product_commission_percent: string | number; currency_code: string; effective_from: string; effective_to: string | null }
export type EmployeeEmergencyContact = { id?: string; name: string; relationship: string; phone: string; alternate_phone?: string | null }
export type EmployeeDocument = { id: string; document_type: string; file_name: string; content_type: string; size_bytes: number; expires_on: string | null; uploaded_at: string }

export function getEmployeeBranches(token: string) { return apiRequest<EmployeeBranchOption[]>('/employees/lookups/branches', { token }) }
export function getEmployeeServices(token: string) { return apiRequest<EmployeeServiceOption[]>('/employees/lookups/services', { token }) }
export function getEmployeeSkills(token: string) { return apiRequest<EmployeeSkillOption[]>('/employees/lookups/skills', { token }) }
export function getEmployeeDesignations(token: string) { return apiRequest<EmployeeDesignationOption[]>('/employees/lookups/designations', { token }) }
export function getEmployeeBranchAssignments(token: string, id: string) { return apiRequest<EmployeeBranchAssignment[]>(`/employees/${id}/branches`, { token }) }
export function saveEmployeeBranchAssignments(token: string, id: string, ids: string[]) { return apiRequest<EmployeeBranchAssignment[]>(`/employees/${id}/branches`, { method: 'PUT', token, body: { ids } }) }
export function getEmployeeSchedules(token: string, id: string) { return apiRequest<EmployeeSchedule[]>(`/employees/${id}/schedules`, { token }) }
export function saveEmployeeSchedules(token: string, id: string, schedules: EmployeeSchedule[]) { return apiRequest<EmployeeSchedule[]>(`/employees/${id}/schedules`, { method: 'PUT', token, body: schedules }) }
export function getEmployeeSkillAssignments(token: string, id: string) { return apiRequest<EmployeeSkillAssignment[]>(`/employees/${id}/skills`, { token }) }
export function saveEmployeeSkillAssignments(token: string, id: string, ids: string[]) { return apiRequest<EmployeeSkillAssignment[]>(`/employees/${id}/skills`, { method: 'PUT', token, body: { ids } }) }
export function getEmployeeDesignation(token: string, id: string) { return apiRequest<EmployeeDesignationAssignment | null>(`/employees/${id}/designation`, { token }) }
export function saveEmployeeDesignation(token: string, id: string, designation_id: string | null) { return apiRequest<EmployeeDesignationAssignment | null>(`/employees/${id}/designation`, { method: 'PUT', token, body: { designation_id } }) }
export function getEmployeeServiceAssignments(token: string, id: string) { return apiRequest<EmployeeServiceAssignment[]>(`/employees/${id}/services`, { token }) }
export function saveEmployeeServiceAssignments(token: string, id: string, assignments: { branch_id: string; service_id: string; skill_level?: string | null }[]) { return apiRequest<EmployeeServiceAssignment[]>(`/employees/${id}/services`, { method: 'PUT', token, body: assignments }) }
export function getEmployeeCompensation(token: string, id: string) { return apiRequest<EmployeeCompensation[]>(`/employees/${id}/compensation`, { token }) }
export function saveEmployeeCompensation(token: string, id: string, compensation: Omit<EmployeeCompensation, 'id'>) { return apiRequest<EmployeeCompensation>(`/employees/${id}/compensation`, { method: 'PUT', token, body: compensation }) }
export function getEmployeeEmergencyContact(token: string, id: string) { return apiRequest<EmployeeEmergencyContact | null>(`/employees/${id}/emergency-contact`, { token }) }
export function saveEmployeeEmergencyContact(token: string, id: string, contact: EmployeeEmergencyContact) { return apiRequest<EmployeeEmergencyContact>(`/employees/${id}/emergency-contact`, { method: 'PUT', token, body: contact }) }
export function getEmployeeDocuments(token: string, id: string) { return apiRequest<EmployeeDocument[]>(`/employees/${id}/documents`, { token }) }
export function uploadEmployeeDocument(token: string, id: string, file: File, document_type: string, expires_on?: string) { const body = new FormData(); body.append('file', file); body.append('document_type', document_type); if (expires_on) body.append('expires_on', expires_on); return apiRequest<EmployeeDocument>(`/employees/${id}/documents`, { method: 'POST', token, body }) }
export function downloadEmployeeDocument(token: string, id: string, documentId: string) { return apiRequest<Blob>(`/employees/${id}/documents/${documentId}/download`, { token }) }
export function deleteEmployeeDocument(token: string, id: string, documentId: string) { return apiRequest<void>(`/employees/${id}/documents/${documentId}`, { method: 'DELETE', token }) }
export function uploadEmployeePicture(token: string, id: string, file: File) { const body = new FormData(); body.append('picture', file); return apiRequest<{ employee_id: string; picture_file_key: string; message: string }>(`/employees/${id}/picture`, { method: 'PUT', token, body }) }
export function getEmployeePicture(token: string, id: string) { return apiRequest<Blob>(`/employees/${id}/picture`, { token }) }

export type EmployeeUserOption = { id: string; username: string }
export type EmployeeRoleOption = { id: string; code: string; name: string; scope: string }
export type EmployeeAssignedRole = { id: string; role_id: string; role_name: string; role_code: string; branch_id: string | null }
export type EmployeeUserAccount = { user_id: string | null; username: string | null; principal_type?: string | null; status?: string | null; employee_name?: string | null; roles: EmployeeAssignedRole[] }
export function getEmployeeUserOptions(token: string) { return apiRequest<EmployeeUserOption[]>('/employees/lookups/users', { token }) }
export function getEmployeeRoleOptions(token: string) { return apiRequest<EmployeeRoleOption[]>('/employees/lookups/roles', { token }) }
export function getEmployeeUserAccount(token: string, id: string) { return apiRequest<EmployeeUserAccount>(`/employees/${id}/user-account`, { token }) }
export function saveEmployeeUserAccount(token: string, id: string, credentials: { username: string; temporary_password: string }) { return apiRequest<EmployeeUserAccount>(`/employees/${id}/user-account`, { method: 'POST', token, body: credentials }) }
export function rehireEmployee(token: string, id: string, employment: { username: string; temporary_password: string; joined_on?: string | null; employment_type?: string | null; department?: string | null; reporting_manager_id?: string | null; probation_end_date?: string | null; confirmation_date?: string | null }) { return apiRequest<Employee>(`/employees/${id}/rehire`, { method: 'POST', token, body: employment }) }
export function assignEmployeeRole(token: string, id: string, role_id: string, branch_id: string | null) { return apiRequest<{ id: string; role_id: string; branch_id: string | null; status: string }>(`/employees/${id}/role-assignments`, { method: 'POST', token, body: { role_id, branch_id } }) }

export function setEmployeeRoleAssignmentStatus(token: string, id: string, assignmentId: string, status: 'ACTIVE' | 'INACTIVE') { return apiRequest<{ id: string; role_id: string; branch_id: string | null; status: string }>(`/employees/${id}/role-assignments/${assignmentId}`, { method: 'PATCH', token, body: { status } }) }

export type EmployeeScheduleException = { id: string; branch_id: string; exception_date: string; exception_type: 'OFF' | 'WORK'; starts_at: string | null; ends_at: string | null; reason: string | null }
export function getEmployeeScheduleExceptions(token: string, id: string) { return apiRequest<EmployeeScheduleException[]>(`/employees/${id}/schedule-exceptions`, { token }) }
export function createEmployeeScheduleException(token: string, id: string, exception: Omit<EmployeeScheduleException, 'id'>) { return apiRequest<EmployeeScheduleException>(`/employees/${id}/schedule-exceptions`, { method: 'POST', token, body: exception }) }
export function deleteEmployeeScheduleException(token: string, id: string, exceptionId: string) { return apiRequest<void>(`/employees/${id}/schedule-exceptions/${exceptionId}`, { method: 'DELETE', token }) }


// Capability configuration governance (batched catalogue + governed changes).
export type CapabilityConfigurationItem = {
  id: string; capability_key: string; group_key: string; name: string; description: string | null
  classification: 'CORE' | 'OPTIONAL' | string; branch_override_allowed: boolean
  organization_state: 'ENABLED' | 'DISABLED'; branch_state: 'ENABLED' | 'DISABLED' | 'INHERIT' | null
  effective_state: 'ENABLED' | 'DISABLED'; configuration_source: 'DEFAULT' | 'ORGANIZATION' | 'BRANCH_OVERRIDE'
  dependencies: { capability_key: string; name: string }[]
}
export type CapabilityConfigurationResult = { branch_id: string | null; items: CapabilityConfigurationItem[]; count: number }
export type ConfigurationChangeResult = { id: string; status: string; requires_approval: boolean; blockers: { code: string; message: string }[]; warnings: { code: string; message: string }[] }
export const getCapabilityConfiguration = (token: string, branchId?: string) => apiRequest<CapabilityConfigurationResult>(`/configuration/capabilities/configuration${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ''}`, { token })
export const previewCapabilityChange = (token: string, scopeType: 'ORGANIZATION' | 'BRANCH', branchId: string | null, capabilityKey: string, configuredState: 'ENABLED' | 'DISABLED' | 'INHERIT') => apiRequest<{ can_submit: boolean; requires_approval: boolean; blockers: { code: string; message: string }[]; warnings: { code: string; message: string }[] }>('/configuration/changes/preview', { method: 'POST', token, body: { scope_type: scopeType, branch_id: branchId, subject_key: `CAPABILITY:${capabilityKey}`, proposed_values: { configured_state: configuredState } } })
export const submitCapabilityChange = (token: string, scopeType: 'ORGANIZATION' | 'BRANCH', branchId: string | null, capabilityKey: string, configuredState: 'ENABLED' | 'DISABLED' | 'INHERIT', reason: string) => apiRequest<ConfigurationChangeResult>('/configuration/changes', { method: 'POST', token, body: { change_type: 'CAPABILITY_CONFIGURATION', scope_type: scopeType, branch_id: branchId, subject_key: `CAPABILITY:${capabilityKey}`, proposed_values: { configured_state: configuredState }, reason } })
export const applyConfigurationChange = (token: string, requestId: string) => apiRequest<ConfigurationChangeResult>(`/configuration/changes/${requestId}/apply`, { method: 'POST', token, body: {} })

// Frontend-managed organization configuration. No business records are seeded by scripts.
export type ConfigBranch = {
  id: string; code: string; name: string; display_name?: string | null; email?: string | null
  phone?: string | null; city?: string | null; state?: string | null; status: string
  address_line_1?: string | null; address_line_2?: string | null; postal_code?: string | null
  country_code: string; timezone: string; currency_code: string; branch_type: string
}
export type ConfigCatalogItem = { id: string; code: string; name: string; description?: string | null; status: string }
export type ConfigCategory = ConfigCatalogItem & { parent_category_id?: string | null }
export type ConfigServiceAudience = { id: string; code: string; name: string; description?: string | null; status: string }
export type ConfigService = { id: string; category_id: string; service_audience_id: string; branch_id?: string | null; code: string; name: string; description?: string | null; duration_minutes: number; status: string }
export type ConfigRole = { id: string; code: string; name: string; description?: string | null; status: string; role_type?: string }
export type ConfigPermission = { id: string | null; code: string; name: string; description?: string | null; module: string; registered: boolean }
export type ConfigBranchService = { id: string; service_id: string; service_name: string; service_code: string; price: string; duration_minutes: number | null }
export type ConfigBranchInput = Omit<ConfigBranch, 'id' | 'status'>
export type ConfigCatalogInput = { code: string; name: string; description?: string | null }

export const listConfigBranches = (token: string) => apiRequest<ConfigBranch[]>('/configuration/branches', { token })
export const createConfigBranch = (token: string, body: ConfigBranchInput) => apiRequest<ConfigBranch>('/configuration/branches', { method: 'POST', token, body })
export const setConfigBranchStatus = (token: string, id: string, status: string) => apiRequest<ConfigBranch>(`/configuration/branches/${id}/status`, { method: 'PATCH', token, body: { status } })
export const updateConfigBranch = (token: string, id: string, body: ConfigBranchInput) => apiRequest<ConfigBranch>(`/configuration/branches/${id}`, { method: 'PUT', token, body })
export type ConfigBranchAdmin = { assignment_id: string; user_id: string; username: string; display_name: string; email: string | null; role_id: string; role_code: string; role_name: string }
export const getConfigBranchAdmins = (token: string, branchId: string) => apiRequest<ConfigBranchAdmin[]>(`/configuration/branches/${branchId}/admin`, { token })
export const setConfigBranchAdmin = (token: string, branchId: string, target_user_id: string, role_id: string) => apiRequest<ConfigBranchAdmin[]>(`/configuration/branches/${branchId}/admin`, { method: 'PUT', token, body: { target_user_id, role_id } })
export const listConfigDesignations = (token: string) => apiRequest<ConfigCatalogItem[]>('/configuration/designations', { token })
export const createConfigDesignation = (token: string, body: ConfigCatalogInput) => apiRequest<ConfigCatalogItem>('/configuration/designations', { method: 'POST', token, body })
export const setConfigDesignationStatus = (token: string, id: string, status: string) => apiRequest<ConfigCatalogItem>(`/configuration/designations/${id}/status`, { method: 'PATCH', token, body: { status } })
export const listConfigSkills = (token: string) => apiRequest<ConfigCatalogItem[]>('/configuration/skills', { token })
export const createConfigSkill = (token: string, body: ConfigCatalogInput) => apiRequest<ConfigCatalogItem>('/configuration/skills', { method: 'POST', token, body })
export const setConfigSkillStatus = (token: string, id: string, status: string) => apiRequest<ConfigCatalogItem>(`/configuration/skills/${id}/status`, { method: 'PATCH', token, body: { status } })
export const listConfigCategories = (token: string) => apiRequest<ConfigCategory[]>('/configuration/service-categories', { token })
export const listServiceAudiences = (token: string) => apiRequest<ConfigServiceAudience[]>('/configuration/service-audiences', { token })
export const createConfigCategory = (token: string, body: ConfigCatalogInput & { parent_category_id?: string | null }) => apiRequest<ConfigCategory>('/configuration/service-categories', { method: 'POST', token, body })
export const setConfigCategoryStatus = (token: string, id: string, status: string) => apiRequest<ConfigCategory>(`/configuration/service-categories/${id}/status`, { method: 'PATCH', token, body: { status } })
export const setConfigServiceStatus = (token: string, id: string, status: string) => apiRequest<ConfigService>(`/services/${id}/status`, { method: 'PATCH', token, body: { status } })
export const listConfigServices = (token: string, branchId?: string) => apiRequest<ConfigService[]>(`/services${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ''}`, { token })
export const createConfigService = (token: string, body: { category_id: string; service_audience_id?: string; branch_id?: string | null; code: string; name: string; description?: string | null; duration_minutes: number }) => apiRequest<ConfigService>('/configuration/services', { method: 'POST', token, body })
export const listConfigRoles = (token: string) => apiRequest<ConfigRole[]>('/configuration/roles', { token })
export const createConfigRole = (token: string, body: ConfigCatalogInput) => apiRequest<ConfigRole>('/configuration/roles', { method: 'POST', token, body })
export const updateConfigRole = (token: string, id: string, body: { name: string; description?: string | null }) => apiRequest<ConfigRole>(`/configuration/roles/${id}`, { method: 'PATCH', token, body })
export const setConfigRoleStatus = (token: string, id: string, status: 'ACTIVE' | 'INACTIVE') => apiRequest<ConfigRole>(`/configuration/roles/${id}/status`, { method: 'PATCH', token, body: { status } })
export const listConfigPermissions = (token: string) => apiRequest<ConfigPermission[]>('/configuration/permissions', { token })
export const registerConfigPermission = (token: string, code: string) => apiRequest<ConfigPermission>('/configuration/permissions/register', { method: 'POST', token, body: { code } })
export const getConfigRolePermissions = (token: string, roleId: string) => apiRequest<ConfigPermission[]>(`/configuration/roles/${roleId}/permissions`, { token })
export const saveConfigRolePermissions = (token: string, roleId: string, permissionIds: string[]) => apiRequest<ConfigPermission[]>(`/configuration/roles/${roleId}/permissions`, { method: 'PUT', token, body: { permission_ids: permissionIds } })
export const listConfigBranchServices = (token: string, branchId: string) => apiRequest<ConfigBranchService[]>(`/configuration/branches/${branchId}/services`, { token })
export const saveConfigBranchServices = (token: string, branchId: string, services: { service_id: string; price: number; duration_minutes?: number | null }[]) => apiRequest<ConfigBranchService[]>(`/configuration/branches/${branchId}/services`, { method: 'PUT', token, body: { services } })

export type OrganizationProfile = {
  id: string; client_id: string; name: string; legal_name: string | null; slug: string; code: string
  hostname: string; email: string | null; phone: string | null; website: string | null
  logo_file_key: string | null; timezone: string; currency_code: string; locale: string
  country_code: string; status: string; validity_until: string; description: string | null
}
export type OrganizationProfileInput = Pick<OrganizationProfile,
  'name' | 'legal_name' | 'email' | 'phone' | 'website' | 'timezone' | 'currency_code' | 'locale' | 'country_code' | 'description'
>
export const getOrganizationProfile = (token: string) => apiRequest<OrganizationProfile>('/organization/profile', { token })
export const updateOrganizationProfile = (token: string, body: Partial<OrganizationProfileInput>) => apiRequest<OrganizationProfile>('/organization/profile', { method: 'PATCH', token, body })

export type BranchOperationsBranch = { id: string; code: string; name: string; timezone: string }
export type BranchBusinessHour = { day_of_week: number; is_closed: boolean; opens_at: string | null; closes_at: string | null }
export type BranchHoliday = { id: string; holiday_date: string; name: string; reason: string | null; status: boolean }
export const listAccessibleOperationBranches = (token: string) => apiRequest<BranchOperationsBranch[]>('/branch-operations/branches', { token })
export const getBranchBusinessHours = (token: string, branchId: string) => apiRequest<BranchBusinessHour[]>(`/branch-operations/branches/${branchId}/business-hours`, { token })
export const saveBranchBusinessHours = (token: string, branchId: string, days: BranchBusinessHour[]) => apiRequest<BranchBusinessHour[]>(`/branch-operations/branches/${branchId}/business-hours`, { method: 'PUT', token, body: { days } })
export const listBranchHolidays = (token: string, branchId: string) => apiRequest<BranchHoliday[]>(`/branch-operations/branches/${branchId}/holidays`, { token })
export const createBranchHoliday = (token: string, branchId: string, body: { holiday_date: string; name: string; reason?: string | null }) => apiRequest<BranchHoliday>(`/branch-operations/branches/${branchId}/holidays`, { method: 'POST', token, body })
export const updateBranchHoliday = (token: string, branchId: string, holidayId: string, body: { holiday_date: string; name: string; reason?: string | null }) => apiRequest<BranchHoliday>(`/branch-operations/branches/${branchId}/holidays/${holidayId}`, { method: 'PUT', token, body })
export const setBranchHolidayStatus = (token: string, branchId: string, holidayId: string, status: 'ACTIVE' | 'INACTIVE') => apiRequest<{ id: string; status: string }>(`/branch-operations/branches/${branchId}/holidays/${holidayId}/status`, { method: 'PATCH', token, body: { status } })

// Service catalogue CRUD and image assets.
export const updateConfigCategory = (token: string, id: string, body: ConfigCatalogInput & { parent_category_id?: string | null }) =>
  apiRequest<ConfigCategory>(`/configuration/service-categories/${id}`, { method: 'PATCH', token, body })
export const updateConfigService = (token: string, id: string, body: { category_id: string; service_audience_id?: string; branch_id?: string | null; code: string; name: string; description?: string | null; duration_minutes: number }) =>
  apiRequest<ConfigService>(`/services/${id}`, { method: 'PATCH', token, body })
export async function uploadCatalogImage(token: string, kind: 'category' | 'service', id: string, file: File): Promise<void> {
  const path = kind === 'category' ? `/configuration/service-categories/${id}/image` : `/configuration/services/${id}/image`
  const data = new FormData(); data.append('file', file)
  await apiRequest<void>(path, { method: 'PUT', token, body: data })
}
export async function getCatalogImage(token: string, kind: 'category' | 'service', id: string): Promise<Blob | null> {
  const path = kind === 'category' ? `/configuration/service-categories/${id}/image` : `/configuration/services/${id}/image`
  try { return await apiRequest<Blob>(path, { token }) } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return null
    throw error
  }
}


export type Customer = {
  id: string; customer_code: string; first_name: string; last_name: string | null;
  display_name: string | null; phone: string | null; email: string | null;
  date_of_birth: string | null; gender: string | null; notes: string | null;
  status: 'ACTIVE' | 'INACTIVE'; created_at: string; updated_at: string;
}
export type CustomerInput = {
  customer_code: string; first_name: string; last_name?: string | null; display_name?: string | null;
  phone?: string | null; email?: string | null; date_of_birth?: string | null; gender?: string | null; notes?: string | null;
}
export const getCustomers = (token: string) => apiRequest<Customer[]>('/customers?offset=0&limit=500', { token })
export const createCustomer = (token: string, body: CustomerInput) => apiRequest<Customer>('/customers', { method: 'POST', token, body })
export const updateCustomer = (token: string, id: string, body: CustomerInput) => apiRequest<Customer>(`/customers/${id}`, { method: 'PATCH', token, body })
export const setCustomerStatus = (token: string, id: string, status: 'ACTIVE' | 'INACTIVE') => apiRequest<Customer>(`/customers/${id}/status`, { method: 'PATCH', token, body: { status } })

export type AppointmentServiceStatus = 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'SKIPPED'
export type AppointmentServiceLine = {
  id: string; branch_service_id: string; service_name: string; price: string; duration_minutes: number;
  scheduled_start: string; scheduled_end: string; status: AppointmentServiceStatus; skipped_reason: string | null; employees: { id: string }[];
  resources: { id: string; name: string; resource_type: string }[]
}
export type Appointment = {
  id: string; appointment_number: string; branch_id: string; branch_name: string;
  customer_id: string; customer_name: string; customer_phone: string | null; scheduled_start: string; scheduled_end: string;
  status: 'DRAFT' | 'BOOKED' | 'CONFIRMED' | 'CHECKED_IN' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED' | 'NO_SHOW';
  booking_source?: 'APPOINTMENT' | 'PHONE' | 'WALK_IN' | 'WHATSAPP' | 'ONLINE';
  services: AppointmentServiceLine[]; service_name: string; branch_service_id: string | null; price: string; duration_minutes: number;
  employees: { id: string }[]; notes: string | null;
}
export type AppointmentServiceInput = { branch_service_id: string; employee_ids?: string[]; resource_ids?: string[] }
export type AppointmentResource = { id: string; code: string; name: string; resource_type: string }
export type AppointmentCreateInput = { branch_id: string; customer_id: string; scheduled_start: string; services: AppointmentServiceInput[]; notes?: string | null; booking_source?: string }
export type AppointmentContext = { default_branch_id: string | null; branch_selection_required: boolean; can_manage_organization_settings: boolean; branches: { id: string; name: string; timezone?: string }[] }
export type WalkIn = { id: string; branch_id: string; branch_name: string; customer_id: string; customer_name: string; queue_number: number; status: 'WAITING' | 'ASSIGNED' | 'IN_SERVICE' | 'CONVERTED' | 'COMPLETED' | 'CANCELLED'; priority: number; arrived_at: string; notes: string | null; appointment_id: string | null; appointment: Appointment | null }
export type AppointmentSettingsResponse = { organization_settings: Record<string, unknown>; branch_settings: Record<string, unknown>; effective_settings: Record<string, unknown>; scope: 'ORGANIZATION' | 'BRANCH'; branch_overrides_allowed: boolean }
export const getAppointments = (token: string) => apiRequest<Appointment[]>('/appointments?limit=500', { token })
export const createAppointment = (token: string, body: AppointmentCreateInput) => apiRequest<Appointment>('/appointments', { method: 'POST', token, body })
export const editAppointment = (token: string, id: string, body: AppointmentCreateInput) => apiRequest<Appointment>(`/appointments/${id}`, { method: 'PATCH', token, body })
export const updateAppointmentStatus = (token: string, id: string, status: Appointment['status'], reason?: string) => apiRequest<Appointment>(`/appointments/${id}/status`, { method: 'PATCH', token, body: { status, reason } })
export const updateAppointmentServiceStatus = (token: string, appointmentId: string, serviceId: string, status: AppointmentServiceStatus, skipped_reason?: string) => apiRequest<Appointment>(`/appointments/${appointmentId}/services/${serviceId}/status`, { method: 'PATCH', token, body: { status, skipped_reason } })
export const assignAppointmentServiceEmployees = (token: string, appointmentId: string, serviceId: string, employee_ids: string[]) => apiRequest<Appointment>(`/appointments/${appointmentId}/services/${serviceId}/employees`, { method: 'PUT', token, body: { employee_ids } })
export const assignAppointmentServiceResources = (token: string, appointmentId: string, serviceId: string, resource_ids: string[]) => apiRequest<Appointment>(`/appointments/${appointmentId}/services/${serviceId}/resources`, { method: 'PUT', token, body: { resource_ids } })
export const getAppointmentResources = (token: string, branchId: string) => apiRequest<AppointmentResource[]>(`/appointment-resources?branch_id=${encodeURIComponent(branchId)}`, { token })
export type AppointmentBranchService = { id: string; service_name: string; service_audience: string; price: string; duration_minutes: number | null }
export const getAppointmentServices = (token: string, branchId: string) => apiRequest<AppointmentBranchService[]>(`/appointment-services?branch_id=${encodeURIComponent(branchId)}`, { token })
export const closeAppointment = (token: string, id: string) => apiRequest<Appointment>(`/appointments/${id}/close`, { method: 'PATCH', token })
export const getAppointmentContext = (token: string) => apiRequest<AppointmentContext>('/appointments/context', { token })
export const searchAppointmentCustomers = (token: string, q: string) => apiRequest<Customer[]>(`/appointments/customer-search?q=${encodeURIComponent(q)}`, { token })
export const getWalkIns = (token: string, branchId?: string) => apiRequest<WalkIn[]>(`/walk-ins${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ''}`, { token })
export const createWalkIn = (token: string, body: { branch_id: string; customer_id: string; services: AppointmentServiceInput[]; notes?: string | null; priority?: number }) => apiRequest<unknown>('/walk-ins', { method: 'POST', token, body })
export const updateWalkIn = (token: string, id: string, status: WalkIn['status'], notes?: string, priority?: number) => apiRequest<unknown>(`/walk-ins/${id}`, { method: 'PATCH', token, body: { status, notes, priority } })
export const convertWalkIn = (token: string, id: string, scheduled_start: string) => apiRequest<unknown>(`/walk-ins/${id}/convert`, { method: 'POST', token, body: { scheduled_start } })
export const getAppointmentSettings = (token: string, branchId?: string) => apiRequest<AppointmentSettingsResponse>(`/appointment-settings${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ''}`, { token })
export const saveAppointmentSettings = (token: string, settings: Record<string, unknown>, branchId?: string) => apiRequest<AppointmentSettingsResponse>('/appointment-settings', { method: 'PUT', token, body: { branch_id: branchId || null, settings } })
