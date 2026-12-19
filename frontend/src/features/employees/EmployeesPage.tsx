import {EmployeeManagerPicker} from "./EmployeeManagerPicker";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ApiRequestError,
  createEmployee,
  deleteEmployee,
  getEmployeeDirectory,
  getEmployeeWorkspaceOptions,
  getEmployee,
  getWorkforceHistory,
  type WorkforceHistory,
  type EmployeeReview,
  updateEmployee,
  getEmployeeBranches,
  getEmployeeServices,
  getEmployeeSkills,
  getEmployeeDesignations,
  getEmployeeBranchAssignments,
  saveEmployeeBranchAssignments,
  getEmployeeSchedules,
  saveEmployeeSchedules,
  getEmployeeScheduleExceptions,
  createEmployeeScheduleException,
  deleteEmployeeScheduleException,
  getEmployeeSkillAssignments,
  saveEmployeeSkillAssignments,
  getEmployeeDesignation,
  saveEmployeeDesignation,
  getEmployeeServiceAssignments,
  saveEmployeeServiceAssignments,
  getEmployeeCompensation,
  saveEmployeeCompensation,
  getEmployeeEmergencyContact,
  saveEmployeeEmergencyContact,
  getEmployeeDocuments,
  uploadEmployeeDocument,
  downloadEmployeeDocument,
  deleteEmployeeDocument,
  uploadEmployeePicture,
  getEmployeePicture,
  getEmployeeRoleOptions,
  getEmployeeUserAccount,
  saveEmployeeUserAccount,
  rehireEmployee,
  assignEmployeeRole,
  setEmployeeRoleAssignmentStatus,
  type Employee,
  type EmployeeCreate,
  type EmployeeStatus,
  type EmployeeBranchOption,
  type EmployeeServiceOption,
  type EmployeeSkillOption,
  type EmployeeDesignationOption,
  type EmployeeSchedule,
  type EmployeeScheduleException,
  type EmployeeCompensation,
  type EmployeeEmergencyContact,
  type EmployeeDocument,
  type EmployeeRoleOption,
  type EmployeeAssignedRole,
} from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

type ProfileForm = {
  employee_code: string;
  first_name: string;
  last_name: string;
  display_name: string;
  phone: string;
  email: string;
  status: EmployeeStatus;
  joined_on: string;
  date_of_birth: string;
  gender: string;
  alternate_phone: string;
  address_line_1: string;
  address_line_2: string;
  city: string;
  state: string;
  postal_code: string;
  country_code: string;
  employment_type: string;
  reporting_manager_id: string;
  department: string;
  probation_end_date: string;
  confirmation_date: string;
  exit_date: string;
  exit_reason: string;
  notes: string;
};
const emptyForm: ProfileForm = {
  employee_code: "",
  first_name: "",
  last_name: "",
  display_name: "",
  phone: "",
  email: "",
  status: "ACTIVE",
  joined_on: "",
  date_of_birth: "",
  gender: "",
  alternate_phone: "",
  address_line_1: "",
  address_line_2: "",
  city: "",
  state: "",
  postal_code: "",
  country_code: "IN",
  employment_type: "FULL_TIME",
  reporting_manager_id: "",
  department: "",
  probation_end_date: "",
  confirmation_date: "",
  exit_date: "",
  exit_reason: "",
  notes: "",
};
const field =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const gridField =
  "block h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50";
const shiftTimes = [
  ["starts_at", "Starts"],
  ["ends_at", "Ends"],
  ["break_starts_at", "Break starts"],
  ["break_ends_at", "Break ends"],
] as const;
const tabs = [
  ["personal", "Personal details"],
  ["employment", "Employment"],
  ["branches", "Branches"],
  ["schedule", "Working schedule"],
  ["services", "Services & skills"],
  ["access", "Login & roles"],
  ["pay", "Pay & emergency contact"],
  ["documents", "Documents"],
  ["history", "Employment history"],
] as const;
type Tab = (typeof tabs)[number][0];
const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
function errText(error: unknown) {
  if (error instanceof ApiRequestError) {
    if (error.status === 401)
      return "Your session has expired. Please sign in again.";
    if (error.status === 403)
      return "Your account does not have permission for this action.";
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong.";
}
function nullable(value: string) {
  return value.trim() || null;
}
function dateValue(value: string) {
  return value || null;
}

export default function EmployeesPage({permissions = []}: {permissions?: string[]}) {
  const can = (code: string) => permissions.includes(code);
  const canUpdate = can("EMPLOYEE_UPDATE"), canCreate = can("EMPLOYEE_CREATE");
  const { session } = useAuth();
  const token = session?.access_token;
  const revision = useRef("");
  const [history, setHistory] = useState<WorkforceHistory | null>(null);
  const [offset, setOffset] = useState(0), [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const listRequest = useRef(0);
  const detailRequest = useRef(0);
  function review(employee?: Employee): EmployeeReview {
    return {revision: employee?.updated_at || revision.current, onUpdated: stamp => {
      if (!employee || employee.id === editing?.id) {
        revision.current = stamp;
        setEditing(old => old ? {...old, updated_at: stamp} : old);
      }
      setEmployees(old => old.map(item => item.id === (employee?.id || editing?.id) ? {...item, updated_at: stamp} : item));
    }};
  }
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [detailsReady, setDetailsReady] = useState(false);
  const [compensationAvailable, setCompensationAvailable] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Employee | null>(null);
  const [form, setForm] = useState<ProfileForm>(emptyForm);
  const [tab, setTab] = useState<Tab>("personal");
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoUrl, setPhotoUrl] = useState("");
  const [branches, setBranches] = useState<EmployeeBranchOption[]>([]);
  const [services, setServices] = useState<EmployeeServiceOption[]>([]);
  const [skills, setSkills] = useState<EmployeeSkillOption[]>([]);
  const [designations, setDesignations] = useState<EmployeeDesignationOption[]>(
    [],
  );
  const [branchIds, setBranchIds] = useState<string[]>([]);
  const [schedules, setSchedules] = useState<EmployeeSchedule[]>([]);
  const [scheduleExceptions, setScheduleExceptions] = useState<
    EmployeeScheduleException[]
  >([]);
  const [exceptionForm, setExceptionForm] = useState({
    branch_id: "",
    exception_date: new Date().toISOString().slice(0, 10),
    exception_type: "OFF" as "OFF" | "WORK",
    starts_at: "",
    ends_at: "",
    reason: "",
  });
  const [skillIds, setSkillIds] = useState<string[]>([]);
  const [designationId, setDesignationId] = useState("");
  const [serviceAssignments, setServiceAssignments] = useState<
    { branch_id: string; service_id: string; skill_level: string }[]
  >([]);
  const [compensations, setCompensations] = useState<EmployeeCompensation[]>(
    [],
  );
  const [payForm, setPayForm] = useState({
    pay_type: "MONTHLY" as EmployeeCompensation["pay_type"],
    base_salary: "0",
    service_commission_percent: "0",
    product_commission_percent: "0",
    currency_code: "INR",
    effective_from: new Date().toISOString().slice(0, 10),
    effective_to: "",
  });
  const [emergency, setEmergency] = useState<EmployeeEmergencyContact>({
    name: "",
    relationship: "",
    phone: "",
    alternate_phone: "",
  });
  const [documents, setDocuments] = useState<EmployeeDocument[]>([]);
  const [roleOptions, setRoleOptions] = useState<EmployeeRoleOption[]>([]);
  const [linkedUserId, setLinkedUserId] = useState("");
  const [loginUsername, setLoginUsername] = useState("");
  const [temporaryPassword, setTemporaryPassword] = useState("");
  const [createLoginOnSave, setCreateLoginOnSave] = useState(false);
  const [roleId, setRoleId] = useState("");
  const [roleBranchId, setRoleBranchId] = useState("");
  const [assignedRoles, setAssignedRoles] = useState<EmployeeAssignedRole[]>(
    [],
  );
  const [documentType, setDocumentType] = useState("IDENTITY");
  const [documentExpiry, setDocumentExpiry] = useState("");
  const [documentFile, setDocumentFile] = useState<File | null>(null);

  const loadEmployees = useCallback(async () => {
    if (!token) {
      setLoading(false);
      setError("Please sign in to view employees.");
      return;
    }
    setLoading(true);
    setError("");
    const request = ++listRequest.current;
    try {
      const result = await getEmployeeDirectory(token, search, offset, statusFilter);
      if (request !== listRequest.current) return;
      setEmployees(result.items);
      setTotal(result.total);
    } catch (e) {
      if(request === listRequest.current) setError(errText(e));
    } finally {
      if(request === listRequest.current) setLoading(false);
    }
  }, [token, search, offset, statusFilter]);
  useEffect(() => {
    const timer=setTimeout(() => void loadEmployees(), 180);
    return () => {++listRequest.current;clearTimeout(timer);};
  }, [loadEmployees]);

  const filtered = employees;

  async function loadLookups() {
    if (!token) return;
    const [b, s, sk, d, r] = await Promise.all([
      getEmployeeBranches(token),
      getEmployeeServices(token),
      getEmployeeSkills(token),
      getEmployeeDesignations(token),
      can("ROLE_ASSIGN") ? getEmployeeRoleOptions(token) : Promise.resolve([]),
    ]);
    setBranches(b);
    setServices(s);
    setSkills(sk);
    setDesignations(d);
    setRoleOptions(r);
  }
  async function loadDetails(employee: Employee) {
    if (!token) return;
    setLoadingDetails(true);
    setDetailsReady(false);
    const requestId = ++detailRequest.current;
    try {
      const workspace = (can("EMPLOYEE_COMPENSATION_VIEW") || can("EMPLOYEE_COMPENSATION_MANAGE")) ? await getEmployeeWorkspaceOptions(token) : {compensation_available: false};
      if(requestId !== detailRequest.current) return;
      setCompensationAvailable(workspace.compensation_available);
      const [ba, sch, exceptions, sk, des, svc, pay, em, docs, pic, account, lifecycle] =
        await Promise.all([
          getEmployeeBranchAssignments(token, employee.id),
          getEmployeeSchedules(token, employee.id),
          getEmployeeScheduleExceptions(token, employee.id),
          getEmployeeSkillAssignments(token, employee.id),
          getEmployeeDesignation(token, employee.id),
          getEmployeeServiceAssignments(token, employee.id),
          can("EMPLOYEE_COMPENSATION_VIEW") && workspace.compensation_available ? getEmployeeCompensation(token, employee.id) : Promise.resolve([]),
          getEmployeeEmergencyContact(token, employee.id),
          can("EMPLOYEE_DOCUMENT_VIEW") ? getEmployeeDocuments(token, employee.id) : Promise.resolve([]),
          getEmployeePicture(token, employee.id).catch(() => null),
          getEmployeeUserAccount(token, employee.id),
          getWorkforceHistory(token, employee.id),
        ]);
      if (requestId !== detailRequest.current) return;
      setHistory(lifecycle);
      setDetailsReady(true);
      setBranchIds(ba.map((x) => x.branch_id));
      setSchedules(
        sch.map((x) => ({
          ...x,
          starts_at: x.starts_at.slice(0, 5),
          ends_at: x.ends_at.slice(0, 5),
          break_starts_at: x.break_starts_at?.slice(0, 5) || "",
          break_ends_at: x.break_ends_at?.slice(0, 5) || "",
        })),
      );
      setScheduleExceptions(exceptions);
      setExceptionForm((old) => ({
        ...old,
        branch_id: ba[0]?.branch_id || "",
      }));
      setSkillIds(sk.map((x) => x.skill_id));
      setDesignationId(des?.designation_id || "");
      setServiceAssignments(
        svc.map((x) => ({
          branch_id: x.branch_id,
          service_id: x.service_id,
          skill_level: x.skill_level || "",
        })),
      );
      setCompensations(pay);
      if (pay[0])
        setPayForm({
          pay_type: pay[0].pay_type,
          base_salary: String(pay[0].base_salary),
          service_commission_percent: String(pay[0].service_commission_percent),
          product_commission_percent: String(pay[0].product_commission_percent),
          currency_code: pay[0].currency_code,
          effective_from: pay[0].effective_from,
          effective_to: pay[0].effective_to || "",
        });
      else
        setPayForm({
          pay_type: "MONTHLY",
          base_salary: "0",
          service_commission_percent: "0",
          product_commission_percent: "0",
          currency_code: "INR",
          effective_from: new Date().toISOString().slice(0, 10),
          effective_to: "",
        });
      setEmergency(
        em || { name: "", relationship: "", phone: "", alternate_phone: "" },
      );
      setDocuments(docs);
      setLinkedUserId(account.user_id || "");
      setLoginUsername("");
      setTemporaryPassword("");
      setAssignedRoles(account.roles || []);
      if (photoUrl) URL.revokeObjectURL(photoUrl);
      setPhotoUrl(pic ? URL.createObjectURL(pic) : "");
    } catch (e) {
      if(requestId !== detailRequest.current) return;
      setError(
        `Some employee profile details could not be loaded: ${errText(e)}`,
      );
    } finally {
      if(requestId === detailRequest.current) setLoadingDetails(false);
    }
  }
  function startCreate() {
    ++detailRequest.current;
    revision.current = "";
    setHistory(null);
    setEditing(null);
    setForm(emptyForm);
    setTab("personal");
    setPhotoFile(null);
    setPhotoUrl("");
    setBranchIds([]);
    setSchedules([]);
    setScheduleExceptions([]);
    setExceptionForm({
      branch_id: "",
      exception_date: new Date().toISOString().slice(0, 10),
      exception_type: "OFF",
      starts_at: "",
      ends_at: "",
      reason: "",
    });
    setSkillIds([]);
    setDesignationId("");
    setServiceAssignments([]);
    setCompensations([]);
    setEmergency({
      name: "",
      relationship: "",
      phone: "",
      alternate_phone: "",
    });
    setDocuments([]);
    setLinkedUserId("");
    setLoginUsername("");
    setTemporaryPassword("");
    setCreateLoginOnSave(false);
    setAssignedRoles([]);
    setRoleId("");
    setRoleBranchId("");
    setError("");
    setNotice("");
    setShowForm(true);
    void loadLookups().catch((e) => setError(errText(e)));
  }
  function startEdit(employee: Employee) {
    revision.current = employee.updated_at;
    setHistory(null);
    setEditing(employee);
    setTab("personal");
    setPhotoFile(null);
    setCreateLoginOnSave(false);
    setError("");
    setNotice("");
    setShowForm(true);
    setForm({
      employee_code: employee.employee_code,
      first_name: employee.first_name,
      last_name: employee.last_name || "",
      display_name: employee.display_name || "",
      phone: employee.phone || "",
      email: employee.email || "",
      status: employee.status === "INACTIVE" ? "INACTIVE" : "ACTIVE",
      joined_on: employee.joined_on || "",
      date_of_birth: employee.date_of_birth || "",
      gender: employee.gender || "",
      alternate_phone: employee.alternate_phone || "",
      address_line_1: employee.address_line_1 || "",
      address_line_2: employee.address_line_2 || "",
      city: employee.city || "",
      state: employee.state || "",
      postal_code: employee.postal_code || "",
      country_code: employee.country_code || "IN",
      employment_type: employee.employment_type || "FULL_TIME",
      reporting_manager_id: employee.reporting_manager_id || "",
      department: employee.department || "",
      probation_end_date: employee.probation_end_date || "",
      confirmation_date: employee.confirmation_date || "",
      exit_date: employee.exit_date || "",
      exit_reason: employee.exit_reason || "",
      notes: employee.notes || "",
    });
    void Promise.all([loadLookups(), loadDetails(employee)]).catch((e) =>
      setError(errText(e)),
    );
  }
  async function handleProfileSave(event?: FormEvent) {
    event?.preventDefault();
    if (!token) return;
    if (editing?.status === "ACTIVE" && (form.status === "INACTIVE" || form.exit_date) &&
      !window.confirm("Offboard this employee now? Login will be disabled, operational assignments closed, and open visits retained for reassignment.")) return;
    setSaving(true);
    setError("");
    setNotice("");
    const payload: EmployeeCreate = {
      employee_code: form.employee_code.trim(),
      first_name: form.first_name.trim(),
      last_name: nullable(form.last_name),
      display_name: nullable(form.display_name),
      phone: nullable(form.phone),
      email: nullable(form.email),
      status: form.status,
      joined_on: dateValue(form.joined_on),
      date_of_birth: dateValue(form.date_of_birth),
      gender: nullable(form.gender),
      alternate_phone: nullable(form.alternate_phone),
      address_line_1: nullable(form.address_line_1),
      address_line_2: nullable(form.address_line_2),
      city: nullable(form.city),
      state: nullable(form.state),
      postal_code: nullable(form.postal_code),
      country_code: form.country_code || "IN",
      employment_type: nullable(form.employment_type),
      reporting_manager_id: form.reporting_manager_id || null,
      department: nullable(form.department),
      probation_end_date: dateValue(form.probation_end_date),
      confirmation_date: dateValue(form.confirmation_date),
      exit_date: dateValue(form.exit_date),
      exit_reason: nullable(form.exit_reason),
      notes: nullable(form.notes),
      login_account:
        !editing && createLoginOnSave
          ? {
              username: loginUsername.trim(),
              temporary_password: temporaryPassword,
            }
          : null,
    };
    try {
      const employeePayload: EmployeeCreate = { ...payload };
      delete employeePayload.login_account;
      const saved = editing
        ? await updateEmployee(
            token,
            editing.id,
            editing.status === "INACTIVE"
              ? {
                  employee_code: employeePayload.employee_code,
                  first_name: employeePayload.first_name,
                  last_name: employeePayload.last_name,
                  display_name: employeePayload.display_name,
                  phone: employeePayload.phone,
                  email: employeePayload.email,
                  status: "INACTIVE",
                  date_of_birth: employeePayload.date_of_birth,
                  gender: employeePayload.gender,
                  alternate_phone: employeePayload.alternate_phone,
                  address_line_1: employeePayload.address_line_1,
                  address_line_2: employeePayload.address_line_2,
                  city: employeePayload.city,
                  state: employeePayload.state,
                  postal_code: employeePayload.postal_code,
                  country_code: employeePayload.country_code,
                  notes: employeePayload.notes,
                }
              : employeePayload, review())
        : await createEmployee(token, payload);
      revision.current = saved.updated_at;
      setEditing(saved);
      setEmployees((old) =>
        old.some((x) => x.id === saved.id)
          ? old.map((x) => (x.id === saved.id ? saved : x))
          : [...old, saved].sort((a, b) =>
              a.first_name.localeCompare(b.first_name),
            ),
      );
      if (photoFile) {
        await uploadEmployeePicture(token, saved.id, photoFile, review(saved));
        setPhotoFile(null);
        const blob = await getEmployeePicture(token, saved.id);
        setPhotoUrl(URL.createObjectURL(blob));
      }
      if (!editing || saved.status !== editing.status) await loadDetails(saved);
      setLinkedUserId(saved.user_id || "");
      setCreateLoginOnSave(false);
      setLoginUsername("");
      setTemporaryPassword("");
      setNotice(
        !editing && saved.user_id
          ? "Employee and login account created. Assign the account a role to grant access."
          : "Employee profile saved successfully. You can now complete the remaining profile sections.",
      );
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveLinkedUser() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      const account = await saveEmployeeUserAccount(token, editing.id, {
        username: loginUsername.trim(),
        temporary_password: temporaryPassword,
      }, review());
      setLinkedUserId(account.user_id || "");
      setAssignedRoles(account.roles || []);
      setLoginUsername("");
      setTemporaryPassword("");
      setNotice("New employee login created. Assign roles to grant access.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function handleRehire() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      const saved = await rehireEmployee(token, editing.id, {
        username: loginUsername.trim(),
        temporary_password: temporaryPassword,
        joined_on: dateValue(form.joined_on),
        employment_type: nullable(form.employment_type),
        department: nullable(form.department),
        reporting_manager_id: form.reporting_manager_id || null,
        probation_end_date: dateValue(form.probation_end_date),
        confirmation_date: dateValue(form.confirmation_date),
      }, review());
      revision.current = saved.updated_at;
      setEditing(saved);
      setEmployees((old) => old.map((x) => (x.id === saved.id ? saved : x)));
      startEdit(saved);
      setNotice(
        "New employment period and login created. Assign new roles to grant access.",
      );
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveRoleAssignment() {
    if (!token || !editing || !roleId) return;
    setSaving(true);
    setError("");
    try {
      await assignEmployeeRole(token, editing.id, roleId, roleBranchId || null, review());
      const account = await getEmployeeUserAccount(token, editing.id);
      setAssignedRoles(account.roles || []);
      setNotice("Role assigned successfully.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function deactivateRoleAssignment(assignmentId: string) {
    if (
      !token ||
      !editing ||
      !window.confirm("Deactivate this role assignment?")
    )
      return;
    setSaving(true);
    setError("");
    try {
      await setEmployeeRoleAssignmentStatus(
        token,
        editing.id,
        assignmentId,
        "INACTIVE", review());
      const account = await getEmployeeUserAccount(token, editing.id);
      setAssignedRoles(account.roles || []);
      setNotice("Role assignment deactivated.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }

  async function saveBranches() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await saveEmployeeBranchAssignments(token, editing.id, branchIds, review());
      const [freshSchedules, freshServices, freshExceptions] =
        await Promise.all([
          getEmployeeSchedules(token, editing.id),
          getEmployeeServiceAssignments(token, editing.id),
          getEmployeeScheduleExceptions(token, editing.id),
        ]);
      setScheduleExceptions(freshExceptions);
      setSchedules(
        freshSchedules.map((x) => ({
          ...x,
          starts_at: x.starts_at.slice(0, 5),
          ends_at: x.ends_at.slice(0, 5),
          break_starts_at: x.break_starts_at?.slice(0, 5) || "",
          break_ends_at: x.break_ends_at?.slice(0, 5) || "",
        })),
      );
      setServiceAssignments(
        freshServices.map((x) => ({
          branch_id: x.branch_id,
          service_id: x.service_id,
          skill_level: x.skill_level || "",
        })),
      );
      setNotice("Branch assignments saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveSchedule() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await saveEmployeeSchedules(
        token,
        editing.id,
        schedules.map(({ id: _id, ...x }) => ({
          ...x,
          break_starts_at: x.break_starts_at || null,
          break_ends_at: x.break_ends_at || null,
        })), review());
      setNotice("Working schedule saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveScheduleException() {
    if (!token || !editing) return;
    if (!exceptionForm.branch_id) {
      setError("Select an assigned branch for this exception.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await createEmployeeScheduleException(token, editing.id, {
        branch_id: exceptionForm.branch_id,
        exception_date: exceptionForm.exception_date,
        exception_type: exceptionForm.exception_type,
        starts_at:
          exceptionForm.exception_type === "WORK" || exceptionForm.starts_at
            ? exceptionForm.starts_at || null
            : null,
        ends_at:
          exceptionForm.exception_type === "WORK" || exceptionForm.ends_at
            ? exceptionForm.ends_at || null
            : null,
        reason: exceptionForm.reason || null,
      }, review());
      setScheduleExceptions(
        await getEmployeeScheduleExceptions(token, editing.id),
      );
      setNotice("Schedule exception saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function removeScheduleException(exceptionId: string) {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await deleteEmployeeScheduleException(token, editing.id, exceptionId, review());
      setScheduleExceptions(
        await getEmployeeScheduleExceptions(token, editing.id),
      );
      setNotice("Schedule exception removed.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }

  async function saveSkillsAndDesignation() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await saveEmployeeSkillAssignments(token, editing.id, skillIds, review());
      await saveEmployeeDesignation(token, editing.id, designationId || null, review());
      setNotice("Skills and designation saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveServices() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await saveEmployeeServiceAssignments(
        token,
        editing.id,
        serviceAssignments
          .filter((x) => x.branch_id && x.service_id)
          .map((x) => ({ ...x, skill_level: x.skill_level || null })), review());
      setNotice("Employee services saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveEmergencyOnly() {
    if (!token || !editing) return;
    if (
      !emergency.name.trim() ||
      !emergency.relationship.trim() ||
      !emergency.phone.trim()
    ) {
      setError("Enter contact name, relationship and phone.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await saveEmployeeEmergencyContact(token, editing.id, emergency, review());
      setNotice("Emergency contact saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function saveCompensationOnly() {
    if (!token || !editing) return;
    setSaving(true);
    setError("");
    try {
      await saveEmployeeCompensation(token, editing.id, {
        ...payForm,
        base_salary: Number(payForm.base_salary),
        service_commission_percent: Number(payForm.service_commission_percent),
        product_commission_percent: Number(payForm.product_commission_percent),
        effective_to: payForm.effective_to || null,
      }, review());
      setCompensations(await getEmployeeCompensation(token, editing.id));
      setNotice("Compensation saved.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }

  async function handleDocumentUpload() {
    if (!token || !editing || !documentFile) return;
    setSaving(true);
    setError("");
    try {
      await uploadEmployeeDocument(
        token,
        editing.id,
        documentFile,
        documentType,
        documentExpiry || undefined, review());
      setDocuments(await getEmployeeDocuments(token, editing.id));
      setDocumentFile(null);
      setDocumentExpiry("");
      setNotice("Document uploaded securely.");
    } catch (e) {
      setError(errText(e));
    } finally {
      setSaving(false);
    }
  }
  async function handleDocumentDownload(doc: EmployeeDocument) {
    if (!token || !editing) return;
    try {
      const blob = await downloadEmployeeDocument(token, editing.id, doc.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.file_name;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(errText(e));
    }
  }
  async function handleDocumentDelete(doc: EmployeeDocument) {
    if (!token || !editing || !window.confirm(`Delete ${doc.file_name}?`))
      return;
    try {
      await deleteEmployeeDocument(token, editing.id, doc.id, review());
      setDocuments(await getEmployeeDocuments(token, editing.id));
      setNotice("Document deleted.");
    } catch (e) {
      setError(errText(e));
    }
  }
  async function handleDelete(employee: Employee) {
    if (
      !token ||
      !window.confirm(
        `Archive ${employee.first_name} ${employee.last_name || ""}? Employment and audit history will be retained, and any linked login will be disabled.`,
      )
    )
      return;
    setSaving(true);
    setError("");
    try {
      await deleteEmployee(token, employee.id, review(employee));
      setEmployees((old) =>
        old.map((x) =>
          x.id === employee.id ? { ...x, status: "INACTIVE" } : x,
        ),
      );
      setNotice("Employee archived; employment history retained.");
    } catch (e) {
      setError(errText(e));
    } finally {setSaving(false)}
  }
  function closeForm() {
    ++detailRequest.current;
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    setPhotoUrl("");
    setShowForm(false);
    setPhotoFile(null);
  }
  const selectedEmployeeName = editing
    ? editing.display_name ||
      `${editing.first_name} ${editing.last_name || ""}`.trim()
    : "New employee";

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">
            Employee management
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Manage employee profiles, branches, schedules, services,
            compensation and documents.
          </p>
        </div>
        <button
          disabled={!canCreate}
          onClick={startCreate}
          className="rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800"
        >
          + Add employee
        </button>
      </header>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Matching employees" value={total} />
        <Stat
          label="Active on this page"
          value={employees.filter((x) => x.status === "ACTIVE").length}
        />
        <Stat
          label="Inactive on this page"
          value={employees.filter((x) => x.status === "INACTIVE").length}
        />
      </div>
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700"
        >
          {notice}
        </div>
      )}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-4">
          <div>
            <h3 className="font-bold text-slate-900">Employee directory</h3>
            <p className="mt-1 text-xs text-slate-500">
              Search employees by name, code, contact or department.
            </p>
          </div>
          <div className="flex gap-2">
            <input
              aria-label="Search employees"
              placeholder="Search employees…"
              value={search}
              onChange={(e) => {setSearch(e.target.value); setOffset(0);}}
              className="w-64 max-w-full rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-500"
            />
            <button
              onClick={() => void loadEmployees()}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50"
            >
              Refresh
            </button>
          </div>
        </div>
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-500">
            Loading employees…
          </p>
        ) : filtered.length === 0 ? (
          <div className="p-10 text-center">
            <p className="font-semibold text-slate-800">
              {search ? "No matching employees" : "No employees yet"}
            </p>
            <p className="mt-2 text-sm text-slate-500">
              {search
                ? "Try a different search."
                : "Add your first employee to get started."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Employee</th>
                  <th className="px-5 py-3">Code / Department</th>
                  <th className="px-5 py-3">Contact</th>
                  <th className="px-5 py-3">Joined</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">
                        {e.display_name ||
                          `${e.first_name} ${e.last_name || ""}`.trim()}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {e.first_name} {e.last_name || ""}
                      </p>
                    </td>
                    <td className="px-5 py-4">
                      <p className="font-mono text-xs text-slate-600">
                        {e.employee_code}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {e.department || "—"}
                      </p>
                    </td>
                    <td className="px-5 py-4 text-slate-600">
                      <p>{e.phone || "—"}</p>
                      <p className="mt-1 text-xs">{e.email || "—"}</p>
                    </td>
                    <td className="px-5 py-4 text-slate-600">
                      {e.joined_on || "—"}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${e.status === "ACTIVE" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}
                      >
                        {e.status}
                      </span>
                    </td>
                    <td className="px-5 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        <button
                          onClick={() => { if(token) void getEmployee(token, e.id).then(startEdit).catch(error => setError(errText(error))); }}
                          className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
                        >
                          Manage profile
                        </button>
                        <button
                          disabled={!can("EMPLOYEE_DELETE") || saving || e.status === "INACTIVE"}
                          onClick={() => void handleDelete(e)}
                          className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
                        >
                          Archive
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="flex flex-wrap items-center justify-end gap-3 text-sm">
        <label>Status <select aria-label="Employee status filter" className={field} value={statusFilter} onChange={e => {setStatusFilter(e.target.value);setOffset(0);}}><option value="">All statuses</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option></select></label>
        <span>{total ? offset + 1 : 0}–{Math.min(offset + 25, total)} of {total}</span>
        <button disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0,offset-25))}>Previous</button>
        <button disabled={loading || offset+25 >= total} onClick={() => setOffset(offset+25)}>Next</button>
      </div>
      {showForm && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-950/50 p-2 sm:p-5"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget && !saving) closeForm();
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="employee-dialog-title"
            className="my-2 flex max-h-[calc(100vh-1rem)] w-full max-w-7xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl sm:my-0 sm:max-h-[calc(100vh-2.5rem)]"
          >
            <header className="flex shrink-0 items-center justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-7">
              <div>
                <h3
                  id="employee-dialog-title"
                  className="text-xl font-bold text-slate-900"
                >
                  {selectedEmployeeName}
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  {editing
                    ? `Employee code: ${editing.employee_code}`
                    : "Create the employee record first, then complete profile sections."}
                </p>
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={closeForm}
                aria-label="Close employee profile"
                className="flex h-10 w-10 items-center justify-center rounded-xl text-xl text-slate-500 hover:bg-slate-100"
              >
                ×
              </button>
            </header>
            <div className="flex min-h-0 flex-1 flex-col md:flex-row">
              <nav className="flex shrink-0 gap-1 overflow-x-auto border-b border-slate-200 bg-slate-50 p-2 md:w-56 md:flex-col md:overflow-y-auto md:border-b-0 md:border-r md:p-3">
                {tabs.filter(([id]) => (id !== "documents" || can("EMPLOYEE_DOCUMENT_VIEW")) && (id !== "history" || editing)).map(([id, label]) => (
                  <button
                    key={id}
                    disabled={
                      !editing && id !== "personal" && id !== "employment"
                    }
                    onClick={() => setTab(id)}
                    className={`whitespace-nowrap rounded-lg px-3 py-2.5 text-left text-sm font-medium ${tab === id ? "bg-indigo-700 text-white" : "text-slate-600 hover:bg-white"} disabled:cursor-not-allowed disabled:opacity-40`}
                  >
                    {label}
                  </button>
                ))}
              </nav>
              <main className="min-h-0 flex-1 overflow-y-auto p-5 sm:p-7">
                {loadingDetails && (
                  <p className="mb-4 rounded-lg bg-indigo-50 p-3 text-sm text-indigo-800">
                    Loading saved employee details…
                  </p>
                )}
                {error && (
                  <div
                    role="alert"
                    className="mb-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
                  >
                    {error}
                  </div>
                )}
                {notice && <p role="status" className="mb-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
                {editing && <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span>{editing.status === "INACTIVE" ? "Inactive · login disabled · new employment and account required for rehire" : "Workforce assignment and system access are managed separately."}</span>
                  <button type="button" disabled={saving} className="rounded-lg border px-3 py-2" onClick={() => {
                    if(token && window.confirm("Reload the employee and discard unsaved changes?")) void getEmployee(token, editing.id).then(startEdit).catch(e => setError(errText(e)));
                  }}>Reload employee</button>
                </div>}
                <fieldset className="min-w-0" disabled={saving || loadingDetails || (!!editing && !detailsReady) || ((tab === "personal" || tab === "employment" || tab === "branches" || tab === "schedule" || tab === "services") && !(editing ? canUpdate : canCreate))}>
                {tab === "personal" && (
                  <form
                    id="employee-profile-form"
                    onSubmit={handleProfileSave}
                    className="space-y-6"
                  >
                    <div className="flex flex-wrap items-center gap-4">
                      <div className="flex h-24 w-24 items-center justify-center overflow-hidden rounded-2xl border border-slate-200 bg-slate-100 text-2xl font-bold text-indigo-700">
                        {photoUrl ? (
                          <img
                            src={photoUrl}
                            alt="Employee profile"
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          `${form.first_name[0] || "E"}${form.last_name[0] || ""}`
                        )}
                      </div>
                      <div className="space-y-1">
                        <label className="block text-sm font-semibold text-slate-700">
                          Profile photo{" "}
                          <input
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            className="mt-2 block max-w-full text-sm"
                            onChange={(e) => {
                              const f = e.target.files?.[0] || null;
                              if (f && f.size > 5 * 1024 * 1024) {
                                setError("Profile photo must not exceed 5 MB.");
                                return;
                              }
                              setPhotoFile(f);
                              if (f) {
                                if (photoUrl) URL.revokeObjectURL(photoUrl);
                                setPhotoUrl(URL.createObjectURL(f));
                              }
                            }}
                          />
                        </label>
                        <p className="text-xs text-slate-500">
                          JPEG, PNG or WebP; maximum 5 MB. Uploads after the
                          profile is saved.
                        </p>
                      </div>
                    </div>
                    <Section title="Identity & contact">
                      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                        <Input
                          label="Employee code *"
                          required
                          value={form.employee_code}
                          onChange={(v) =>
                            setForm({ ...form, employee_code: v })
                          }
                        />
                        <Input
                          label="First name *"
                          required
                          value={form.first_name}
                          onChange={(v) => setForm({ ...form, first_name: v })}
                        />
                        <Input
                          label="Last name"
                          value={form.last_name}
                          onChange={(v) => setForm({ ...form, last_name: v })}
                        />
                        <Input
                          label="Display name"
                          value={form.display_name}
                          onChange={(v) =>
                            setForm({ ...form, display_name: v })
                          }
                        />
                        <Input
                          label="Phone"
                          value={form.phone}
                          onChange={(v) => setForm({ ...form, phone: v })}
                          type="tel"
                        />
                        <Input
                          label="Alternate phone"
                          value={form.alternate_phone}
                          onChange={(v) =>
                            setForm({ ...form, alternate_phone: v })
                          }
                          type="tel"
                        />
                        <Input
                          label="Email"
                          value={form.email}
                          onChange={(v) => setForm({ ...form, email: v })}
                          type="email"
                        />
                        <Input
                          label="Date of birth"
                          value={form.date_of_birth}
                          onChange={(v) =>
                            setForm({ ...form, date_of_birth: v })
                          }
                          type="date"
                        />
                        <label className="text-sm font-medium text-slate-700">
                          Gender
                          <select
                            className={field}
                            value={form.gender}
                            onChange={(e) =>
                              setForm({ ...form, gender: e.target.value })
                            }
                          >
                            <option value="">Prefer not to say</option>
                            <option value="FEMALE">Female</option>
                            <option value="MALE">Male</option>
                            <option value="NON_BINARY">Non-binary</option>
                            <option value="OTHER">Other</option>
                          </select>
                        </label>
                      </div>
                    </Section>
                    <Section title="Address">
                      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                        <Input
                          label="Address line 1"
                          value={form.address_line_1}
                          onChange={(v) =>
                            setForm({ ...form, address_line_1: v })
                          }
                        />
                        <Input
                          label="Address line 2"
                          value={form.address_line_2}
                          onChange={(v) =>
                            setForm({ ...form, address_line_2: v })
                          }
                        />
                        <Input
                          label="City"
                          value={form.city}
                          onChange={(v) => setForm({ ...form, city: v })}
                        />
                        <Input
                          label="State"
                          value={form.state}
                          onChange={(v) => setForm({ ...form, state: v })}
                        />
                        <Input
                          label="PIN / postal code"
                          value={form.postal_code}
                          onChange={(v) => setForm({ ...form, postal_code: v })}
                        />
                        <Input
                          label="Country code"
                          value={form.country_code}
                          onChange={(v) =>
                            setForm({
                              ...form,
                              country_code: v.toUpperCase().slice(0, 2),
                            })
                          }
                        />
                      </div>
                    </Section>
                    {!editing && (
                      <Section title="Login account (optional)">
                        <p className="mb-3 text-sm text-slate-500">
                          Create the employee and their login in one save. The
                          employee profile stays the source for personal and
                          contact details.
                        </p>
                        <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4 text-sm text-slate-700">
                          <input
                            className="mt-1 accent-indigo-700"
                            type="checkbox"
                            disabled={!can("USER_CREATE")}
                              checked={createLoginOnSave}
                            onChange={(e) =>
                              setCreateLoginOnSave(e.target.checked)
                            }
                          />
                          <span>
                            <strong className="block">
                              Create a login account
                            </strong>
                            <span className="mt-1 block text-xs text-slate-500">
                              A role must be assigned before the account can
                              access salon modules. The user will be required to
                              change the temporary password.
                            </span>
                          </span>
                        </label>
                        {createLoginOnSave && (
                          <div className="mt-3 grid gap-4 sm:grid-cols-2">
                            <Input
                              label="Username"
                              required
                              value={loginUsername}
                              onChange={setLoginUsername}
                            />
                            <Input
                              label="Temporary password (8+ characters)"
                              required
                              type="password"
                              value={temporaryPassword}
                              onChange={setTemporaryPassword}
                            />
                          </div>
                        )}
                      </Section>
                    )}{" "}
                    <div className="flex justify-end">
                      <button
                        disabled={saving}
                        className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving
                          ? "Saving…"
                          : editing
                            ? "Save personal details"
                            : "Create employee"}
                      </button>
                    </div>
                  </form>
                )}
                {tab === "employment" && (
                  <div className="space-y-6">
                    <Section title="Employment details">
                      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                        <Input
                          label="Joining date"
                          type="date"
                          value={form.joined_on}
                          onChange={(v) => setForm({ ...form, joined_on: v })}
                        />
                        <label className="text-sm font-medium text-slate-700">
                          Employee status
                          <select
                            className={field}
                            value={form.status}
                            onChange={(e) =>
                              setForm({
                                ...form,
                                status: e.target.value as EmployeeStatus,
                              })
                            }
                          >
                            <option
                              value="ACTIVE"
                              disabled={Boolean(
                                editing && editing.status === "INACTIVE",
                              )}
                            >
                              Active
                            </option>
                            <option value="INACTIVE">Inactive</option>
                          </select>
                        </label>
                        <label className="text-sm font-medium text-slate-700">
                          Employment type
                          <select
                            className={field}
                            value={form.employment_type}
                            onChange={(e) =>
                              setForm({
                                ...form,
                                employment_type: e.target.value,
                              })
                            }
                          >
                            <option value="FULL_TIME">Full-time</option>
                            <option value="PART_TIME">Part-time</option>
                            <option value="CONTRACT">Contract</option>
                            <option value="TEMPORARY">Temporary</option>
                            <option value="INTERN">Intern</option>
                            <option value="FREELANCE">Freelance</option>
                          </select>
                        </label>
                        <Input
                          label="Department"
                          value={form.department}
                          onChange={(v) => setForm({ ...form, department: v })}
                        />
                        <EmployeeManagerPicker token={token || ""} value={form.reporting_manager_id} exclude={editing?.id} onChange={value => setForm({...form, reporting_manager_id: value})}/>
                        <Input
                          label="Probation end date"
                          type="date"
                          value={form.probation_end_date}
                          onChange={(v) =>
                            setForm({ ...form, probation_end_date: v })
                          }
                        />
                        <Input
                          label="Confirmation date"
                          type="date"
                          value={form.confirmation_date}
                          onChange={(v) =>
                            setForm({ ...form, confirmation_date: v })
                          }
                        />
                        <Input
                          label="Exit date"
                          type="date"
                          value={form.exit_date}
                          onChange={(v) => setForm({ ...form, exit_date: v })}
                        />
                      </div>
                      <label className="mt-4 block text-sm font-medium text-slate-700">
                        Exit reason
                        <textarea
                          className={field}
                          rows={2}
                          value={form.exit_reason}
                          onChange={(e) =>
                            setForm({ ...form, exit_reason: e.target.value })
                          }
                        />
                      </label>
                      <label className="mt-4 block text-sm font-medium text-slate-700">
                        Internal notes
                        <textarea
                          className={field}
                          rows={3}
                          value={form.notes}
                          onChange={(e) =>
                            setForm({ ...form, notes: e.target.value })
                          }
                        />
                      </label>
                    </Section>
                    <div className="flex justify-end">
                      <button
                        onClick={() => void handleProfileSave()}
                        disabled={saving}
                        className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save employment details"}
                      </button>
                    </div>
                  </div>
                )}
                {tab === "branches" && (
                  <div className="space-y-5">
                    <Section title="Branch assignments">
                      <p className="mb-3 text-sm text-slate-500">
                        Choose every branch where this employee is allowed to
                        work. Schedules and services can only be assigned to
                        these branches.
                      </p>
                      {branches.length === 0 ? (
                        <Empty text="No active branches are available. Create an active branch first." />
                      ) : (
                        <div className="grid gap-3 sm:grid-cols-2">
                          {branches.map((b) => (
                            <label
                              key={b.id}
                              className="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 p-4 hover:bg-slate-50"
                            >
                              <input
                                type="checkbox"
                                checked={branchIds.includes(b.id)}
                                onChange={(e) =>
                                  setBranchIds((old) =>
                                    e.target.checked
                                      ? [...old, b.id]
                                      : old.filter((x) => x !== b.id),
                                  )
                                }
                                className="h-4 w-4 accent-indigo-700"
                              />
                              <span>
                                <span className="block font-semibold text-slate-800">
                                  {b.name}
                                </span>
                                <span className="text-xs text-slate-500">
                                  {b.code}
                                </span>
                              </span>
                            </label>
                          ))}
                        </div>
                      )}
                    </Section>
                    <div className="flex justify-end">
                      <button
                        onClick={() => void saveBranches()}
                        disabled={saving || !editing}
                        className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save branch assignments"}
                      </button>
                    </div>
                  </div>
                )}
                {tab === "schedule" && (
                  <div className="space-y-5">
                    <Section title="Working days, shifts & breaks">
                      <p className="mb-3 text-sm text-slate-500">
                        Add one row per shift. Leave a day without a shift to mark it as a weekly off at that branch.
                      </p>
                      <div className="mb-3 max-h-[55dvh] overflow-auto rounded-xl border border-slate-200">
                        <table aria-label="Working days, shifts & breaks" className="w-full min-w-[58rem] table-fixed text-left text-sm">
                          <thead className="sticky top-0 z-10 bg-slate-50 text-xs text-slate-600">
                            <tr>
                              <th scope="col" className="px-3 py-2">Branch</th>
                              <th scope="col" className="w-36 px-1.5 py-2">Day</th>
                              {shiftTimes.map(([key, label]) => (
                                <th key={key} scope="col" className="w-36 px-1.5 py-2">{label}</th>
                              ))}
                              <th scope="col" className="w-16 py-2 text-center">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {schedules.map((s, i) => (
                              <tr key={s.id ?? i}>
                                <td className="py-1.5 pr-1.5 pl-3">
                                  <select
                                    aria-label={`Branch for shift ${i + 1}`}
                                    className={gridField}
                                    value={s.branch_id}
                                    onChange={(e) => changeSchedule(i, { branch_id: e.target.value })}
                                  >
                                    <option value="">Select branch</option>
                                    {branches
                                      .filter((b) => branchIds.includes(b.id))
                                      .map((b) => (
                                        <option key={b.id} value={b.id}>{b.name}</option>
                                      ))}
                                  </select>
                                </td>
                                <td className="p-1.5">
                                  <select
                                    aria-label={`Day for shift ${i + 1}`}
                                    className={gridField}
                                    value={s.day_of_week}
                                    onChange={(e) => changeSchedule(i, { day_of_week: Number(e.target.value) })}
                                  >
                                    {weekdays.map((day, n) => (
                                      <option key={day} value={n}>{day}</option>
                                    ))}
                                  </select>
                                </td>
                                {shiftTimes.map(([key, label]) => (
                                  <td key={key} className="p-1.5">
                                    <input
                                      aria-label={`${label} for shift ${i + 1}`}
                                      className={gridField}
                                      type="time"
                                      value={s[key] ?? ""}
                                      onChange={(e) => changeSchedule(i, { [key]: e.target.value })}
                                    />
                                  </td>
                                ))}
                                <td className="py-1.5 text-center">
                                  <button
                                    type="button"
                                    aria-label={`Remove shift ${i + 1}`}
                                    title="Remove shift"
                                    onClick={() => setSchedules((old) => old.filter((_, n) => n !== i))}
                                    className="h-9 w-9 rounded-lg border border-red-200 text-red-700 hover:bg-red-50"
                                  >
                                    ×
                                  </button>
                                </td>
                              </tr>
                            ))}
                            {!schedules.length && (
                              <tr>
                                <td colSpan={7} className="p-4 text-center text-slate-500">
                                  No shifts scheduled.
                                </td>
                              </tr>
                            )}
                          </tbody>
                        </table>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          setSchedules((old) => [
                            ...old,
                            {
                              branch_id: branchIds[0] || "",
                              day_of_week: 0,
                              starts_at: "09:00",
                              ends_at: "18:00",
                              break_starts_at: "13:00",
                              break_ends_at: "14:00",
                            },
                          ])
                        }
                        className="rounded-xl border border-indigo-200 px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
                      >
                        + Add shift
                      </button>
                    </Section>
                    <Section title="Date-specific exceptions">
                      <p className="mb-3 text-sm text-slate-500">
                        Add a full-day off, partial-day off, or a special
                        working-time override for a date.
                      </p>
                      <div className="grid gap-3 rounded-xl border border-slate-200 p-4 sm:grid-cols-2 xl:grid-cols-5">
                        <label className="text-sm font-medium text-slate-700">
                          Branch
                          <select
                            className={field}
                            value={exceptionForm.branch_id}
                            onChange={(e) =>
                              setExceptionForm({
                                ...exceptionForm,
                                branch_id: e.target.value,
                              })
                            }
                          >
                            <option value="">Select branch</option>
                            {branches
                              .filter((b) => branchIds.includes(b.id))
                              .map((b) => (
                                <option key={b.id} value={b.id}>
                                  {b.name}
                                </option>
                              ))}
                          </select>
                        </label>
                        <Input
                          label="Date"
                          type="date"
                          value={exceptionForm.exception_date}
                          onChange={(v) =>
                            setExceptionForm({
                              ...exceptionForm,
                              exception_date: v,
                            })
                          }
                        />
                        <label className="text-sm font-medium text-slate-700">
                          Exception type
                          <select
                            className={field}
                            value={exceptionForm.exception_type}
                            onChange={(e) =>
                              setExceptionForm({
                                ...exceptionForm,
                                exception_type: e.target.value as
                                  | "OFF"
                                  | "WORK",
                              })
                            }
                          >
                            <option value="OFF">Day off</option>
                            <option value="WORK">Special working hours</option>
                          </select>
                        </label>
                        {exceptionForm.exception_type === "WORK" ||
                        exceptionForm.starts_at ? (
                          <Input
                            label="Starts (optional for full day off)"
                            type="time"
                            value={exceptionForm.starts_at}
                            onChange={(v) =>
                              setExceptionForm({
                                ...exceptionForm,
                                starts_at: v,
                              })
                            }
                          />
                        ) : (
                          <div />
                        )}
                        {exceptionForm.exception_type === "WORK" ||
                        exceptionForm.ends_at ? (
                          <Input
                            label="Ends"
                            type="time"
                            value={exceptionForm.ends_at}
                            onChange={(v) =>
                              setExceptionForm({ ...exceptionForm, ends_at: v })
                            }
                          />
                        ) : (
                          <div />
                        )}
                        <Input
                          label="Reason"
                          value={exceptionForm.reason}
                          onChange={(v) =>
                            setExceptionForm({ ...exceptionForm, reason: v })
                          }
                        />
                        <div className="flex items-end">
                          <button
                            onClick={() => void saveScheduleException()}
                            disabled={saving || !editing}
                            className="w-full rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                          >
                            Add exception
                          </button>
                        </div>
                      </div>
                      {scheduleExceptions.length === 0 ? (
                        <Empty text="No date-specific exceptions have been added." />
                      ) : (
                        <div className="mt-3 divide-y divide-slate-100">
                          {scheduleExceptions.map((x) => (
                            <div
                              key={x.id}
                              className="flex flex-wrap items-center justify-between gap-3 py-3"
                            >
                              <div>
                                <p className="font-semibold text-slate-800">
                                  {x.exception_date} ·{" "}
                                  {x.exception_type === "OFF"
                                    ? "Day off"
                                    : "Special working hours"}
                                </p>
                                <p className="text-xs text-slate-500">
                                  {branches.find((b) => b.id === x.branch_id)
                                    ?.name || "Branch"}
                                  {x.starts_at && x.ends_at
                                    ? ` · ${x.starts_at.slice(0, 5)}–${x.ends_at.slice(0, 5)}`
                                    : ""}
                                  {x.reason ? ` · ${x.reason}` : ""}
                                </p>
                              </div>
                              <button
                                onClick={() =>
                                  void removeScheduleException(x.id)
                                }
                                className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700"
                              >
                                Remove
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </Section>
                    <div className="flex justify-end">
                      <button
                        onClick={() => void saveSchedule()}
                        disabled={saving || !editing}
                        className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save working schedule"}
                      </button>
                    </div>
                  </div>
                )}
                {tab === "services" && (
                  <div className="space-y-6">
                    <Section title="Designation">
                      <label className="block max-w-xl text-sm font-medium text-slate-700">
                        Current designation
                        <select
                          className={field}
                          value={designationId}
                          onChange={(e) => setDesignationId(e.target.value)}
                        >
                          <option value="">No designation selected</option>
                          {designations.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.name} ({d.code})
                            </option>
                          ))}
                        </select>
                      </label>
                    </Section>
                    <Section title="Skills">
                      <p className="mb-3 text-sm text-slate-500">
                        Select the skills the employee has. Skills can be used
                        by salon qualification rules.
                      </p>
                      {skills.length === 0 ? (
                        <Empty text="No active skills configured yet." />
                      ) : (
                        <div className="grid gap-3 sm:grid-cols-2">
                          {skills.map((s) => (
                            <label
                              key={s.id}
                              className="flex items-center gap-3 rounded-xl border border-slate-200 p-3"
                            >
                              <input
                                type="checkbox"
                                checked={skillIds.includes(s.id)}
                                onChange={(e) =>
                                  setSkillIds((old) =>
                                    e.target.checked
                                      ? [...old, s.id]
                                      : old.filter((x) => x !== s.id),
                                  )
                                }
                                className="accent-indigo-700"
                              />
                              <span className="text-sm font-medium text-slate-800">
                                {s.name}
                              </span>
                            </label>
                          ))}
                        </div>
                      )}
                    </Section>
                    <Section title="Services the employee can perform">
                      <p className="mb-3 text-sm text-slate-500">
                        A service must be enabled for the selected branch in
                        your service catalog.
                      </p>
                      <div className="mb-3 max-h-[55dvh] overflow-auto rounded-xl border border-slate-200">
                        <table aria-label="Services the employee can perform" className="w-full min-w-[42rem] table-fixed text-left text-sm">
                          <thead className="sticky top-0 z-10 bg-slate-50 text-xs text-slate-600">
                            <tr>
                              <th scope="col" className="w-[30%] px-3 py-2">Branch</th>
                              <th scope="col" className="px-1.5 py-2">Service</th>
                              <th scope="col" className="w-44 px-1.5 py-2">Skill level</th>
                              <th scope="col" className="w-28 py-2 text-center">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {serviceAssignments.map((assignment, i) => (
                              <tr key={i}>
                                <td className="py-1.5 pr-1.5 pl-3">
                                  <select
                                    aria-label={`Branch for assignment ${i + 1}`}
                                    className={gridField}
                                    value={assignment.branch_id}
                                    onChange={(e) => changeServiceAssignment(i, "branch_id", e.target.value)}
                                  >
                                    <option value="">Select branch</option>
                                    {branches
                                      .filter((branch) => branchIds.includes(branch.id))
                                      .map((branch) => (
                                        <option key={branch.id} value={branch.id}>{branch.name}</option>
                                      ))}
                                  </select>
                                </td>
                                <td className="p-1.5">
                                  <select
                                    aria-label={`Service for assignment ${i + 1}`}
                                    className={gridField}
                                    value={assignment.service_id}
                                    onChange={(e) => changeServiceAssignment(i, "service_id", e.target.value)}
                                  >
                                    <option value="">Select service</option>
                                    {services.map((service) => (
                                      <option key={service.id} value={service.id}>{service.name}</option>
                                    ))}
                                  </select>
                                </td>
                                <td className="p-1.5">
                                  <select
                                    aria-label={`Skill level for assignment ${i + 1}`}
                                    className={gridField}
                                    value={assignment.skill_level}
                                    onChange={(e) => changeServiceAssignment(i, "skill_level", e.target.value)}
                                  >
                                    <option value="">Not specified</option>
                                    <option value="JUNIOR">Junior</option>
                                    <option value="INTERMEDIATE">Intermediate</option>
                                    <option value="SENIOR">Senior</option>
                                    <option value="EXPERT">Expert</option>
                                  </select>
                                </td>
                                <td className="py-1.5 text-center">
                                  <button
                                    type="button"
                                    aria-label={`Remove service assignment ${i + 1}`}
                                    onClick={() => setServiceAssignments((old) => old.filter((_, n) => n !== i))}
                                    className="h-9 rounded-lg border border-red-200 px-3 text-sm text-red-700 hover:bg-red-50"
                                  >
                                    Remove
                                  </button>
                                </td>
                              </tr>
                            ))}
                            {!serviceAssignments.length && (
                              <tr>
                                <td colSpan={4} className="p-4 text-center text-slate-500">
                                  No services assigned.
                                </td>
                              </tr>
                            )}
                          </tbody>
                        </table>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          setServiceAssignments((old) => [
                            ...old,
                            {
                              branch_id: branchIds[0] || "",
                              service_id: "",
                              skill_level: "",
                            },
                          ])
                        }
                        className="rounded-xl border border-indigo-200 px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
                      >
                        + Add service assignment
                      </button>
                    </Section>
                    <div className="flex justify-end">
                      <button
                        onClick={() => void saveSkillsAndDesignation()}
                        disabled={saving || !editing}
                        className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save designation & skills"}
                      </button>
                      <button
                        onClick={() => void saveServices()}
                        disabled={saving || !editing}
                        className="ml-2 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save services"}
                      </button>
                    </div>
                  </div>
                )}
                {tab === "access" && (
                  <div className="space-y-6">
                    <Section title="Employee login account">
                      {!editing ? (
                        <p className="text-sm text-slate-500">
                          You can create a login together with the employee from
                          Personal Details. The account will need a role
                          assignment before it can access salon modules.
                        </p>
                      ) : editing.status === "INACTIVE" ? (
                        <>
                          <p className="mb-3 text-sm text-slate-500">
                            Rehire starts a new employment period and creates a
                            new login account. Previous accounts and role
                            assignments remain inactive for audit history.
                          </p>
                          <div className="grid gap-4 sm:grid-cols-2">
                            <Input
                              label="New joining date"
                              type="date"
                              value={form.joined_on}
                              onChange={(v) =>
                                setForm({ ...form, joined_on: v })
                              }
                            />
                            <Input
                              label="Employment type"
                              value={form.employment_type}
                              onChange={(v) =>
                                setForm({ ...form, employment_type: v })
                              }
                            />
                            <Input
                              label="Department"
                              value={form.department}
                              onChange={(v) =>
                                setForm({ ...form, department: v })
                              }
                            />
                            <EmployeeManagerPicker token={token || ""} value={form.reporting_manager_id} exclude={editing?.id} onChange={value => setForm({...form, reporting_manager_id: value})}/>
                            <Input
                              label="Username for new account"
                              value={loginUsername}
                              onChange={setLoginUsername}
                            />
                            <Input
                              label="Temporary password"
                              type="password"
                              value={temporaryPassword}
                              onChange={setTemporaryPassword}
                            />
                          </div>
                          <button
                            onClick={() => void handleRehire()}
                            disabled={
                              saving ||
                              !loginUsername.trim() ||
                              temporaryPassword.length < 8
                             || !(canUpdate && can("USER_CREATE"))}
                            className="mt-4 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                          >
                            {saving ? "Rehiring…" : "Create employment & login"}
                          </button>
                        </>
                      ) : linkedUserId ? (
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                          <p className="font-semibold text-slate-900">
                            {editing.display_name ||
                              `${editing.first_name} ${editing.last_name || ""}`.trim()}
                          </p>
                          <p className="mt-1 text-sm text-slate-600">
                            Username: {loginUsername || "linked account"} ·
                            Account:{" "}
                            {assignedRoles.length
                              ? "roles assigned"
                              : "no roles assigned"}
                          </p>
                          <p className="mt-2 text-xs text-slate-500">
                            Employee profile details come from this Employee
                            record. Deactivating or terminating the employee
                            disables this account. Historical role assignments are retained.
                          </p>
                        </div>
                      ) : (
                        <>
                          <p className="mb-3 text-sm text-slate-500">
                            Create a new login account for this employee.
                            Employee contact and profile data remain on the
                            Employee record.
                          </p>
                          <div className="grid gap-4 sm:grid-cols-2">
                            <Input
                              label="Username"
                              value={loginUsername}
                              onChange={setLoginUsername}
                            />
                            <Input
                              label="Temporary password"
                              type="password"
                              value={temporaryPassword}
                              onChange={setTemporaryPassword}
                            />
                          </div>
                          <button
                            onClick={() => void saveLinkedUser()}
                            disabled={
                              saving ||
                              !loginUsername.trim() ||
                              temporaryPassword.length < 8
                             || !(canUpdate && can("USER_CREATE"))}
                            className="mt-4 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                          >
                            {saving ? "Creating…" : "Create login account"}
                          </button>
                        </>
                      )}
                    </Section>
                    {editing && linkedUserId && editing.status === "ACTIVE" && (
                      <>
                        <Section title="Assign role & branch scope">
                          <p className="mb-3 text-sm text-slate-500">
                            A role assignment requires a linked user. A blank
                            branch means organization-wide scope; otherwise the
                            employee must be assigned to that branch first.
                          </p>
                          <div className="grid gap-4 sm:grid-cols-3">
                            <label className="text-sm font-medium text-slate-700">
                              Role
                              <select
                                className={field}
                                value={roleId}
                                onChange={(e) => setRoleId(e.target.value)}
                              >
                                <option value="">Select role</option>
                                {roleOptions.map((r) => (
                                  <option key={r.id} value={r.id}>
                                    {r.name} · {r.scope}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <label className="text-sm font-medium text-slate-700">
                              Branch scope
                              <select
                                className={field}
                                value={roleBranchId}
                                onChange={(e) =>
                                  setRoleBranchId(e.target.value)
                                }
                              >
                                <option value="">Organization-wide</option>
                                {branches
                                  .filter((b) => branchIds.includes(b.id))
                                  .map((b) => (
                                    <option key={b.id} value={b.id}>
                                      {b.name}
                                    </option>
                                  ))}
                              </select>
                            </label>
                            <div className="flex items-end">
                              <button
                                onClick={() => void saveRoleAssignment()}
                                disabled={saving || !roleId || !(can("ROLE_ASSIGN"))}
                                className="w-full rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                              >
                                {saving ? "Assigning…" : "Assign role"}
                              </button>
                            </div>
                          </div>
                          {roleOptions.length === 0 && (
                            <p className="mt-3 text-xs text-amber-700">
                              Role options require the ROLE_ASSIGN permission.
                            </p>
                          )}
                        </Section>
                        <Section title="Current role assignments">
                          {assignedRoles.length === 0 ? (
                            <Empty text="No active role assignments are linked to this employee account." />
                          ) : (
                            <div className="divide-y divide-slate-100">
                              {assignedRoles.map((r) => (
                                <div
                                  key={r.id}
                                  className="flex flex-wrap items-center justify-between gap-2 py-3"
                                >
                                  <div>
                                    <p className="font-semibold text-slate-800">
                                      {r.role_name}
                                    </p>
                                    <p className="text-xs text-slate-500">
                                      {r.role_code}
                                    </p>
                                  </div>
                                  <div className="flex items-center gap-2">
                                    <span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">
                                      {r.branch_id
                                        ? branches.find(
                                            (b) => b.id === r.branch_id,
                                          )?.name || "Branch scope"
                                        : "Organization-wide"}
                                    </span>
                                    <button
                                      disabled={!can("ROLE_ASSIGN") || saving}
                                      onClick={() =>
                                        void deactivateRoleAssignment(r.id)
                                      }
                                      className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700"
                                    >
                                      Deactivate
                                    </button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </Section>
                      </>
                    )}
                  </div>
                )}{" "}
                {tab === "pay" && (
                  <div className="space-y-6">
                    {can("EMPLOYEE_COMPENSATION_VIEW") && compensationAvailable && <Section title="Salary & incentives">
                      <p className="mb-3 text-sm text-slate-500">
                        Compensation is protected by dedicated
                        EMPLOYEE_COMPENSATION_VIEW /
                        EMPLOYEE_COMPENSATION_MANAGE permissions.
                      </p>
                      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                        <label className="text-sm font-medium text-slate-700">
                          Pay type
                          <select
                            className={field}
                            value={payForm.pay_type}
                            onChange={(e) =>
                              setPayForm({
                                ...payForm,
                                pay_type: e.target
                                  .value as EmployeeCompensation["pay_type"],
                              })
                            }
                          >
                            {[
                              "HOURLY",
                              "DAILY",
                              "WEEKLY",
                              "MONTHLY",
                              "COMMISSION",
                              "MIXED",
                            ].map((x) => (
                              <option key={x}>{x}</option>
                            ))}
                          </select>
                        </label>
                        <Input
                          label="Base amount"
                          type="number"
                          value={payForm.base_salary}
                          onChange={(v) =>
                            setPayForm({ ...payForm, base_salary: v })
                          }
                        />
                        <Input
                          label="Currency code"
                          value={payForm.currency_code}
                          onChange={(v) =>
                            setPayForm({
                              ...payForm,
                              currency_code: v.toUpperCase().slice(0, 3),
                            })
                          }
                        />
                        <Input
                          label="Service commission %"
                          type="number"
                          value={payForm.service_commission_percent}
                          onChange={(v) =>
                            setPayForm({
                              ...payForm,
                              service_commission_percent: v,
                            })
                          }
                        />
                        <Input
                          label="Product sales commission %"
                          type="number"
                          value={payForm.product_commission_percent}
                          onChange={(v) =>
                            setPayForm({
                              ...payForm,
                              product_commission_percent: v,
                            })
                          }
                        />
                        <Input
                          label="Effective from"
                          type="date"
                          value={payForm.effective_from}
                          onChange={(v) =>
                            setPayForm({ ...payForm, effective_from: v })
                          }
                        />
                        <Input
                          label="Effective to (optional)"
                          type="date"
                          value={payForm.effective_to}
                          onChange={(v) =>
                            setPayForm({ ...payForm, effective_to: v })
                          }
                        />
                      </div>
                      <button
                        onClick={() => void saveCompensationOnly()}
                        disabled={saving || !editing || !(can("EMPLOYEE_COMPENSATION_MANAGE"))}
                        className="mt-4 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save compensation"}
                      </button>
                      {compensations.length > 0 && (
                        <div className="mt-4 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
                          {compensations.length} compensation record(s) on file.
                          Latest effective date:{" "}
                          {compensations[0].effective_from}.
                        </div>
                      )}
                    </Section>}
                    <Section title="Emergency contact">
                      <div className="grid gap-4 sm:grid-cols-2">
                        <Input
                          label="Contact name"
                          value={emergency.name}
                          onChange={(v) =>
                            setEmergency({ ...emergency, name: v })
                          }
                        />
                        <Input
                          label="Relationship"
                          value={emergency.relationship}
                          onChange={(v) =>
                            setEmergency({ ...emergency, relationship: v })
                          }
                        />
                        <Input
                          label="Phone"
                          value={emergency.phone}
                          onChange={(v) =>
                            setEmergency({ ...emergency, phone: v })
                          }
                        />
                        <Input
                          label="Alternate phone"
                          value={emergency.alternate_phone || ""}
                          onChange={(v) =>
                            setEmergency({ ...emergency, alternate_phone: v })
                          }
                        />
                      </div>
                      <button
                        onClick={() => void saveEmergencyOnly()}
                        disabled={saving || !editing || !(canUpdate)}
                        className="mt-4 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Saving…" : "Save emergency contact"}
                      </button>
                      <p className="mt-3 text-xs text-slate-500">
                        Salary information requires dedicated payroll
                        permissions; emergency contact management uses employee
                        update permission.
                      </p>
                    </Section>
                  </div>
                )}
                {tab === "documents" && (
                  <div className="space-y-6">
                    <Section title="Upload employee document">
                      <div className="grid gap-4 sm:grid-cols-2">
                        <label className="text-sm font-medium text-slate-700">
                          Document type
                          <select
                            className={field}
                            value={documentType}
                            onChange={(e) => setDocumentType(e.target.value)}
                          >
                            {[
                              "IDENTITY",
                              "ADDRESS",
                              "EDUCATION",
                              "CERTIFICATE",
                              "EMPLOYMENT",
                              "CONTRACT",
                              "OTHER",
                            ].map((x) => (
                              <option key={x}>{x}</option>
                            ))}
                          </select>
                        </label>
                        <Input
                          label="Expiry date (optional)"
                          type="date"
                          value={documentExpiry}
                          onChange={setDocumentExpiry}
                        />
                        <label className="text-sm font-medium text-slate-700 sm:col-span-2">
                          Choose file
                          <input
                            type="file"
                            className="mt-1 block w-full rounded-xl border border-slate-200 p-2 text-sm"
                            onChange={(e) =>
                              setDocumentFile(e.target.files?.[0] || null)
                            }
                          />
                          <span className="mt-1 block text-xs text-slate-500">
                            PDF, PNG, JPG, WebP, DOCX, XLSX or TXT; maximum 10
                            MB.
                          </span>
                        </label>
                      </div>
                      <button
                        onClick={() => void handleDocumentUpload()}
                        disabled={!editing || !documentFile || saving || !(can("EMPLOYEE_DOCUMENT_MANAGE"))}
                        className="mt-4 rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {saving ? "Uploading…" : "Upload document"}
                      </button>
                    </Section>
                    <Section title="Saved documents">
                      {documents.length === 0 ? (
                        <Empty text="No documents uploaded for this employee." />
                      ) : (
                        <div className="divide-y divide-slate-100">
                          {documents.map((doc) => (
                            <div
                              key={doc.id}
                              className="flex flex-wrap items-center justify-between gap-3 py-3"
                            >
                              <div>
                                <p className="font-semibold text-slate-800">
                                  {doc.file_name}
                                </p>
                                <p className="mt-1 text-xs text-slate-500">
                                  {doc.document_type} ·{" "}
                                  {(doc.size_bytes / 1024).toFixed(0)} KB ·
                                  Uploaded{" "}
                                  {new Date(
                                    doc.uploaded_at,
                                  ).toLocaleDateString()}
                                  {doc.expires_on
                                    ? ` · Expires ${doc.expires_on}`
                                    : ""}
                                </p>
                              </div>
                              <div className="flex gap-2">
                                <button
                                  onClick={() =>
                                    void handleDocumentDownload(doc)
                                  }
                                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold"
                                >
                                  Download
                                </button>
                                <button
                                  disabled={!can("EMPLOYEE_DOCUMENT_MANAGE") || saving} onClick={() => void handleDocumentDelete(doc)}
                                  className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700"
                                >
                                  Delete
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </Section>
                  </div>
                )}
                {tab === "history" && history && <div className="space-y-5">
                  <Section title="Employment periods"><div className="overflow-auto"><table className="w-full text-left text-sm"><thead><tr><th>Joined</th><th>Exited</th><th>Department</th><th>Status</th></tr></thead><tbody>{history.employment_records.map(period => <tr key={period.id} className="border-t"><td className="py-3">{period.started_on}</td><td>{period.ended_on || "—"}</td><td>{period.department || "—"}</td><td>{period.status}</td></tr>)}</tbody></table></div></Section>
                  <Section title={"Open booked services · " + history.open_work_total}><p className="mb-3 text-sm text-slate-600">Offboarding immediately disables login. These visits remain recorded and need explicit reassignment in Appointments.</p>{history.open_work.map((work, i) => <p key={work.appointment_id + i} className="border-t py-2 text-sm">{work.branch_name} · {new Date(work.scheduled_start).toLocaleString(undefined, {timeZone: work.branch_timezone})} ({work.branch_timezone}) · {work.status}</p>)}</Section>
                  <Section title="Branch history">{history.branch_history.map(item => <p key={item.id} className="border-t py-2 text-sm">{item.branch_name} · {item.from_date} – {item.to_date || "Current"} · {item.status}</p>)}</Section>
                  <Section title="Recent workforce changes">{history.events.map(item => <p key={item.id} className="border-t py-2 text-sm">{new Date(item.created_at).toLocaleString()} · {item.section} · {item.action === "WORKFORCE_CREATED" ? "Created" : "Updated"}</p>)}</Section>
                </div>}
                </fieldset>
              </main>
            </div>
            <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-white px-5 py-3 sm:px-7">
              <p className="text-xs text-slate-500">
                Changes are saved per section. Profile photos and documents are
                stored separately from employee data.
              </p>
              <div className="flex gap-2">
                <button
                  onClick={closeForm}
                  disabled={saving}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700"
                >
                  Close
                </button>
                {tab === "personal" && (editing ? canUpdate : canCreate) && (
                  <button
                    form="employee-profile-form"
                    type="submit"
                    disabled={saving || loadingDetails || (!!editing && !detailsReady)}
                    className="rounded-xl bg-indigo-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                  >
                    {saving
                      ? "Saving…"
                      : editing
                        ? "Save profile"
                        : "Create employee"}
                  </button>
                )}
              </div>
            </footer>
          </section>
        </div>
      )}
    </div>
  );

  function changeSchedule(index: number, changes: Partial<EmployeeSchedule>) {
    setSchedules((old) =>
      old.map((item, i) => (i === index ? { ...item, ...changes } : item)),
    );
  }
  function changeServiceAssignment(index: number, key: keyof (typeof serviceAssignments)[number], value: string) {
    setServiceAssignments((old) =>
      old.map((item, i) => (i === index ? { ...item, [key]: value } : item)),
    );
  }
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-bold text-slate-900">{value}</p>
    </article>
  );
}
function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h4 className="mb-4 border-b border-slate-100 pb-2 text-sm font-bold uppercase tracking-wide text-slate-500">
        {title}
      </h4>
      {children}
    </section>
  );
}
function Input({
  label,
  value,
  onChange,
  type = "text",
  required = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
}) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <input
        required={required}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={field}
      />
    </label>
  );
}
function Empty({ text }: { text: string }) {
  return (
    <p className="rounded-xl border border-dashed border-slate-300 p-5 text-sm text-slate-500">
      {text}
    </p>
  );
}
