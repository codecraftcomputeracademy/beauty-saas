import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { branchTimeInput, branchInstant, branchDayBounds } from "./branchTime";
import AssignmentDropdown from "./AssignmentDropdown";
import AppointmentSettingsSection from "../branchOperations/AppointmentSettingsSection";
import { useAuth } from "../auth/AuthContext";
import {
  ApiRequestError,
  apiRequest,
  assignAppointmentServiceEmployees,
  assignAppointmentServiceResources,
  closeAppointment,
  convertWalkIn,
  createAppointment,
  createCustomer,
  createWalkIn,
  editAppointment,
  getAppointmentContext,
  getAppointmentResources,
  getAppointmentSettings,
  getAppointmentServices,
  getAppointmentStaff,
  getWalkIns,
  searchAppointmentCustomers,
  updateAppointmentServiceStatus,
  updateAppointmentStatus,
  updateWalkIn,
  type Appointment,
  type AppointmentContext,
  type AppointmentCreateInput,
  type AppointmentServiceInput,
  type AppointmentServiceLine,
  type AppointmentServiceStatus,
  type AppointmentResource,
  type Customer,
  type WalkIn,
} from "../../lib/api";

const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const primary =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50";
const secondary =
  "inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50";
const calendarField =
  "h-10 min-w-0 rounded-xl border border-slate-200 bg-white px-2 text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const messageOf = (e: unknown) =>
  e instanceof ApiRequestError
    ? e.message
    : e instanceof Error
      ? e.message
      : "Something went wrong.";
type Employee = {
  id: string;
  first_name: string;
  last_name?: string | null;
  display_name?: string | null;
  status?: string;
};
function employeeOption(person: Employee) {
  return { id: person.id, name: person.display_name || [person.first_name, person.last_name].filter(Boolean).join(" ") };
}
function resourceOption(resource: AppointmentResource) {
  return { id: resource.id, name: `${resource.name} · ${resource.resource_type}` };
}
type BranchService = {
  id: string;
  service_name: string;
  service_audience: string;
  price: string;
  duration_minutes: number | null;
};
type ServiceDraft = {
  branch_service_id: string;
  employee_ids: string[];
  resource_ids: string[];
};
type Tab = "OVERVIEW" | "APPOINTMENTS" | "WALK_INS" | "EMPLOYEE_STATUS";
type SettingsForm = {
  confirmation_mode: string;
  employee_assignment_required_at_booking: boolean;
  employee_assignment_required_before_start: boolean;
  new_customer_mode: string;
  reminders_enabled: boolean;
  branch_overrides_allowed: boolean;
  walk_ins_enabled: boolean;
  walkin_queue_order: string;
  allow_walkin_conversion: boolean;
  slot_interval_minutes: number;
  minimum_advance_minutes: number;
  maximum_advance_days: number;
  cancellation_cutoff_minutes: number;
  reschedule_cutoff_minutes: number;
  require_skip_reason: boolean;
  auto_close_when_services_resolved: boolean;
};
const settingsDefaults: SettingsForm = {
  confirmation_mode: "AUTO_CONFIRM",
  employee_assignment_required_at_booking: false,
  employee_assignment_required_before_start: true,
  new_customer_mode: "CREATE_PROFILE",
  reminders_enabled: false,
  branch_overrides_allowed: true,
  walk_ins_enabled: true,
  walkin_queue_order: "FIFO",
  allow_walkin_conversion: true,
  slot_interval_minutes: 15,
  minimum_advance_minutes: 0,
  maximum_advance_days: 90,
  cancellation_cutoff_minutes: 120,
  reschedule_cutoff_minutes: 120,
  require_skip_reason: true,
  auto_close_when_services_resolved: false,
};
const localDateTimeValue = (date: Date) => {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return shifted.toISOString().slice(0, 16);
};
const statusLabel = (value: string) =>
  value
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase());
const prettyTime = (value: string, timezone?: string) =>
  new Date(value).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
    ...(timezone ? { timeZone: timezone } : {}),
  });
const dateKey = (value: string, timezone?: string) => {
  const date = new Date(value);
  if (timezone)
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(date);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
};
const statusPill = (status: string) => {
  const style =
    status === "COMPLETED"
      ? "bg-emerald-50 text-emerald-700"
      : status === "IN_PROGRESS" || status === "IN_SERVICE"
        ? "bg-blue-50 text-blue-700"
        : status === "CANCELLED" || status === "NO_SHOW"
          ? "bg-rose-50 text-rose-700"
          : status === "CHECKED_IN"
            ? "bg-violet-50 text-violet-700"
            : "bg-amber-50 text-amber-800";
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${style}`}
    >
      {statusLabel(status)}
    </span>
  );
};

export default function AppointmentsPage({
  initialTab = "OVERVIEW",
  initialBranchId, initialDate, initialAppointmentId, initialAction, initialCustomerId, initialRebookAppointmentId,
  allows,
  canCreateCustomer,
  onCheckout,
}: {
  initialTab?: Tab;
  initialCustomerId?: string; initialRebookAppointmentId?: string;
  initialBranchId?: string; initialDate?: string; initialAppointmentId?: string; initialAction?: "APPOINTMENT" | "WALK_IN";
  allows: (permission: string, branchId: string) => boolean;
  canCreateCustomer: boolean;
  onCheckout?: (appointmentId: string) => void;
}) {
  const { session } = useAuth();
  const token = session?.access_token || "";
  const [tab, setTab] = useState<Tab>(initialTab);
  const [context, setContext] = useState<AppointmentContext | null>(null);
  const [branchId, setBranchId] = useState(initialBranchId || "");
  const [selectedDate, setSelectedDate] = useState(initialDate || "");
  const [focusedVisit, setFocusedVisit] = useState(initialAppointmentId || "");
  const currentBranch = useRef(branchId);
  currentBranch.current = branchId;
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const initialActionOpened = useRef(false);
  const customerCreationCode = useRef("");
  const [rows, setRows] = useState<Appointment[]>([]);
  const [walkIns, setWalkIns] = useState<WalkIn[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [remoteCustomers, setRemoteCustomers] = useState<Customer[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [services, setServices] = useState<BranchService[]>([]);
  const [resources, setResources] = useState<AppointmentResource[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [customerSearchError, setCustomerSearchError] = useState("");
  const [scheduleError, setScheduleError] = useState("");
  const [queueError, setQueueError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [listFilter, setListFilter] = useState(initialAppointmentId ? "ALL" : "ACTIVE");
  const [showModal, setShowModal] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [modalMode, setModalMode] = useState<"APPOINTMENT" | "WALK_IN">(
    "APPOINTMENT",
  );
  const [editing, setEditing] = useState<Appointment | null>(null);
  const [customerSearch, setCustomerSearch] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(
    null,
  );
  const [newCustomer, setNewCustomer] = useState(false);
  const [newFirstName, setNewFirstName] = useState("");
  const [newLastName, setNewLastName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [start, setStart] = useState(
    localDateTimeValue(new Date(Date.now() + 30 * 60000)),
  );
  const [notes, setNotes] = useState("");
  const [serviceDrafts, setServiceDrafts] = useState<ServiceDraft[]>([
    { branch_service_id: "", employee_ids: [], resource_ids: [] },
  ]);
  const [settingsVersion, setSettingsVersion] = useState(0);
  const [settings, setSettings] = useState<SettingsForm>(settingsDefaults);
  const [conversionTarget, setConversionTarget] = useState<WalkIn | null>(null);
  const [conversionStart, setConversionStart] = useState(
    localDateTimeValue(new Date(Date.now() + 60 * 60000)),
  );

  const latestSchedule = useRef(0);
  const latestQueue = useRef(0);
  const initialBranchChosen = useRef(false);
  const reload = useCallback(async () => {
    if (!token) return;
    const request = ++latestSchedule.current;
    setLoading(true);
    try {
      const ctx = await getAppointmentContext(token);
      if (request !== latestSchedule.current) return;
      if (!initialBranchChosen.current) {
        initialBranchChosen.current = true;
        if (!branchId && ctx.default_branch_id) {
          setContext(ctx);
          setBranchId(ctx.default_branch_id);
          return;
        }
      }
      if (branchId && !ctx.branches.some(branch => branch.id === branchId)) {
        setRows([]);
        throw new Error("The selected branch is no longer available for appointments.");
      }
      const visibleBranches = branchId
        ? ctx.branches.filter((branch) => branch.id === branchId)
        : ctx.branches;
      const appointmentsByBranch = await Promise.all(
        visibleBranches.map((branch) => {
          const timezone = branch.timezone || "Asia/Kolkata";
          const date =
            selectedDate || dateKey(new Date().toISOString(), timezone);
          const bounds = branchDayBounds(date, timezone);
          const params = new URLSearchParams({
            branch_id: branch.id,
            start: bounds.start.toISOString(),
            end: bounds.end.toISOString(),
            limit: "500",
          });
          return apiRequest<Appointment[]>(
            `/appointments?${params.toString()}`,
            { token },
          );
        }),
      );
      if (request !== latestSchedule.current) return;
      const loaded = appointmentsByBranch.flat();
      if (focusedVisit && !loaded.some(item => item.id === focusedVisit)) {
        const target = await apiRequest<Appointment[]>(`/appointments?branch_id=${encodeURIComponent(branchId)}&appointment_id=${encodeURIComponent(focusedVisit)}`, { token });
        if (request !== latestSchedule.current) return;
        loaded.push(...target);
      }
      setRows(loaded);
      setContext(ctx);
      setScheduleError("");
    } catch (err) {
      if (request === latestSchedule.current) setScheduleError(messageOf(err));
    } finally {
      if (request === latestSchedule.current) setLoading(false);
    }
  }, [token, branchId, selectedDate, focusedVisit]);

  const reloadWalkIns = useCallback(async () => {
    if (!token) return;
    const request = ++latestQueue.current;
    try {
      const entries = await getWalkIns(token, branchId || undefined);
      if (request === latestQueue.current) { setWalkIns(entries); setQueueError(""); }
    } catch (err) {
      if (request === latestQueue.current) setQueueError(messageOf(err));
    }
  }, [token, branchId]);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);
  useEffect(() => {
    void reload();
    return () => { latestSchedule.current++; };
  }, [reload]);
  useEffect(() => {
    void reloadWalkIns();
    return () => { latestQueue.current++; };
  }, [reloadWalkIns]);
  useEffect(() => {
    if (!token || !branchId) {
      setResources([]);
      return;
    }
    let active = true;
    setResources([]);
    getAppointmentResources(token, branchId)
      .then((value) => {
        if (active) setResources(value);
      })
      .catch((err) => {
        if (active) {
          setResources([]);
          setError(messageOf(err));
        }
      });
    return () => {
      active = false;
    };
  }, [token, branchId]);
  const staffDate = showModal ? (modalMode === "APPOINTMENT" ? start.slice(0, 10) : undefined) : selectedDate;
  useEffect(() => {
    if (!token || !branchId) {
      setEmployees([]);
      return;
    }
    let active = true;
    setEmployees([]);
    getAppointmentStaff(token, branchId, staffDate || undefined)
      .then((rows) => {
        if (active)
          setEmployees(rows.filter((employee) => employee.status === "ACTIVE"));
      })
      .catch(() => {
        if (active) setEmployees([]);
      });
    return () => {
      active = false;
    };
  }, [token, branchId, staffDate]);
  useEffect(() => {
    setCustomerSearchError("");
    setRemoteCustomers([]);
    if (!token || !showModal || !customerSearch.trim() || customerId) {
      return;
    }
    let active = true;
    searchAppointmentCustomers(token, customerSearch.trim())
      .then((data) => {
        if (active) setRemoteCustomers(data);
      })
      .catch((err) => {
        if (active) { setRemoteCustomers([]); setCustomerSearchError(messageOf(err)); }
      });
    return () => {
      active = false;
    };
  }, [token, showModal, customerSearch, customerId]);

  useEffect(() => {
    if (!token || !branchId) {
      setServices([]);
      return;
    }
    let active = true;
    setServices([]);
    getAppointmentServices(token, branchId)
      .then((data) => {
        if (active) setServices(data);
      })
      .catch((err) => {
        if (active) setError(messageOf(err));
      });
    return () => {
      active = false;
    };
  }, [token, branchId]);
  useEffect(() => {
    if (!token) return;
    let active = true;
    getAppointmentSettings(token, branchId || undefined)
      .then((result) => {
        if (!active) return;
        setSettings({
          ...settingsDefaults,
          ...(result.effective_settings as unknown as Partial<SettingsForm>),
        });
      })
      .catch((err) => {
        if (active) setError(messageOf(err));
      });
    return () => {
      active = false;
    };
  }, [token, branchId, settingsVersion]);

  const branchTimezone =
    context?.branches.find((b) => b.id === branchId)?.timezone ||
    "Asia/Kolkata";
  const todayKey = dateKey(new Date().toISOString(), branchTimezone);
  const viewDate = selectedDate || todayKey;
  const selectedDateLabel = new Date(
    `${viewDate}T12:00:00.000Z`,
  ).toLocaleDateString([], {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
  const todays = useMemo(
    () =>
      rows.filter(
        (a) =>
          a.booking_source !== "WALK_IN" &&
          (!branchId || a.branch_id === branchId) &&
          dateKey(
            a.scheduled_start,
            context?.branches.find((branch) => branch.id === a.branch_id)
              ?.timezone || branchTimezone,
          ) === viewDate,
      ),
    [rows, branchId, branchTimezone, context, viewDate],
  );
  const walkInsForDate = useMemo(() => walkIns.filter(w =>
    (!branchId || w.branch_id === branchId) && dateKey(w.arrived_at, context?.branches.find(b => b.id === w.branch_id)?.timezone || branchTimezone) === viewDate,
  ), [walkIns, branchId, context, branchTimezone, viewDate]);
  const activeWalkIns = walkIns.filter((w) => (!branchId || w.branch_id === branchId) &&
    ["WAITING", "ASSIGNED", "IN_SERVICE"].includes(w.status),
  );
  const activeAppointments = todays.filter(
    (a) => !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(a.status),
  );
  const completedCount = todays.filter((a) => a.status === "COMPLETED").length;
  const comingUp = activeAppointments.filter(
    (a) =>
      ["BOOKED", "CONFIRMED", "DRAFT"].includes(a.status) &&
      new Date(a.scheduled_start).getTime() >= Date.now(),
  );
  const checkedIn = todays.filter((a) => a.status === "CHECKED_IN");
  const inProgress = todays.filter((a) => a.status === "IN_PROGRESS");
  const employeeStatusRows = useMemo(() => {
    const workItems = [
      ...todays.filter(visit => !["CANCELLED", "NO_SHOW"].includes(visit.status)).flatMap((appointment) =>
        (appointment.services || []).map((service) => ({
          service,
          appointment,
        })),
      ),
      ...walkInsForDate.filter(entry => !["CANCELLED", "CONVERTED"].includes(entry.status)).flatMap((walkIn) =>
        (walkIn.appointment?.services || []).map((service) => ({
          service,
          appointment: walkIn.appointment!,
        })),
      ),
    ];
    return employees
      .map((employee) => {
        const assigned = workItems.filter(
          (x) =>
            x.service.employees?.some((e) => e.id === employee.id) &&
            x.service.status === "PENDING",
        ).length;
        const working = workItems.filter(
          (x) =>
            x.service.employees?.some((e) => e.id === employee.id) &&
            x.service.status === "IN_PROGRESS",
        ).length;
        const completed = workItems.filter(
          (x) =>
            x.service.employees?.some((e) => e.id === employee.id) &&
            x.service.status === "COMPLETED",
        ).length;
        return {
          employee,
          assigned,
          working,
          completed,
          total: assigned + working + completed,
        };
      })
      .sort(
        (a, b) =>
          Number(b.working > 0) - Number(a.working > 0) ||
          b.assigned - a.assigned ||
          a.employee.first_name.localeCompare(b.employee.first_name),
      );
  }, [employees, todays, walkInsForDate]);
  const unassignedCount =
    activeAppointments.reduce(
      (sum, a) =>
        sum +
        (a.services || []).filter(
          (s) =>
            !s.employees?.length &&
            !["COMPLETED", "SKIPPED"].includes(s.status),
        ).length,
      0,
    ) +
    activeWalkIns.reduce(
      (sum, w) =>
        sum +
        (w.appointment?.services || []).filter(
          (s) =>
            !s.employees?.length &&
            !["COMPLETED", "SKIPPED"].includes(s.status),
        ).length,
      0,
    );
  const overdue = todays.filter(
    (a) =>
      new Date(a.scheduled_start).getTime() < Date.now() &&
      ["BOOKED", "CONFIRMED"].includes(a.status) &&
      (a.services || []).some(
        (s) => !["COMPLETED", "SKIPPED"].includes(s.status),
      ),
  );
  const visibleRows = useMemo(() => {
    let result = (focusedVisit ? rows.filter(item => item.id === focusedVisit && item.branch_id === branchId) : todays).filter((a) =>
      `${a.appointment_number} ${a.customer_name} ${a.customer_phone || ""} ${a.service_name} ${a.branch_name} ${a.status}`
        .toLowerCase()
        .includes(search.toLowerCase().trim()),
    );
    if (listFilter === "ACTIVE")
      result = result.filter(
        (a) => !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(a.status),
      );
    else if (listFilter !== "ALL" && listFilter !== "OVERDUE")
      result = result.filter((a) => a.status === listFilter);
    return result.sort(
      (a, b) =>
        new Date(a.scheduled_start).getTime() -
        new Date(b.scheduled_start).getTime(),
    );
  }, [todays, rows, focusedVisit, branchId, search, listFilter]);
  const customerMatches = customerId
    ? selectedCustomer
      ? [selectedCustomer]
      : []
    : customerSearch.trim()
      ? [
          ...new Map(
            [
              ...remoteCustomers,
              ...customers.filter(
                (c) =>
                  c.status === "ACTIVE" &&
                  `${c.phone || ""} ${c.display_name || ""} ${c.first_name} ${c.last_name || ""} ${c.customer_code}`
                    .toLowerCase()
                    .includes(customerSearch.toLowerCase().trim()),
              ),
            ].map((c) => [c.id, c]),
          ).values(),
        ].slice(0, 8)
      : [];

  function openNew(mode: "APPOINTMENT" | "WALK_IN") {
    setModalMode(mode);
    setEditing(null);
    setShowModal(true);
    setError("");
    setNotice("");
    setCustomerSearch("");
    setCustomerId("");
    setSelectedCustomer(null);
    setNewCustomer(false);
    customerCreationCode.current = "CUST-" + crypto.randomUUID().slice(0, 12).toUpperCase();
    setNewFirstName("");
    setNewLastName("");
    setNewPhone("");
    const suggestion = branchTimeInput(new Date(Date.now() + 30 * 60000), branchTimezone);
    setStart(selectedDate ? selectedDate + suggestion.slice(10) : suggestion);
    setNotes("");
    setServiceDrafts([
      { branch_service_id: "", employee_ids: [], resource_ids: [] },
    ]);
  }
  function openEdit(item: Appointment) {
    setModalMode("APPOINTMENT");
    setEditing(item);
    setBranchId(item.branch_id);
    setShowModal(true);
    setError("");
    setNotice("");
    setCustomerId(item.customer_id);
    setSelectedCustomer(customers.find((customer) => customer.id === item.customer_id) || null);
    setCustomerSearch(item.customer_name);
    setNewCustomer(false);
    setStart(branchTimeInput(new Date(item.scheduled_start), context?.branches.find(b => b.id === item.branch_id)?.timezone || branchTimezone));
    setNotes(item.notes || "");
    setServiceDrafts(
      item.services.map((s) => ({
        branch_service_id: s.branch_service_id,
        employee_ids: s.employees.map((employee) => employee.id),
        resource_ids: s.resources?.map((resource) => resource.id) || [],
      })),
    );
  }
  const employeeLabel = settings.employee_assignment_required_at_booking ? "Employees (required)" : "Employees (optional)";
  function updateDraft(
    index: number,
    field: keyof ServiceDraft,
    value: string | string[],
  ) {
    setServiceDrafts((current) =>
      current.map((item, i) =>
        i === index ? { ...item, [field]: value } : item,
      ),
    );
  }
  function addServiceRow() {
    setServiceDrafts((current) => [
      ...current,
      { branch_service_id: "", employee_ids: [], resource_ids: [] },
    ]);
  }
  function removeServiceRow(index: number) {
    setServiceDrafts((current) =>
      current.length <= 1 ? current : current.filter((_, i) => i !== index),
    );
  }

  async function resolveCustomer(): Promise<string> {
    if (!newCustomer) {
      if (!customerId)
        throw new Error(
          "Select an existing customer or register a new customer.",
        );
      return customerId;
    }
    if (!newFirstName.trim() || !newPhone.trim())
      throw new Error("Enter the new customer name and mobile number.");
    const normalizedPhone = newPhone.replace(/[\s()-]/g, "");
    const duplicate = [...customers, ...remoteCustomers].find(
      (c) =>
        c.status === "ACTIVE" &&
        (c.phone || "").replace(/[\s()-]/g, "") === normalizedPhone,
    );
    if (duplicate)
      throw new Error(
        `A customer with this mobile number already exists: ${duplicate.display_name || `${duplicate.first_name} ${duplicate.last_name || ""}`.trim()}. Select that customer instead.`,
      );
    const created = await createCustomer(token, {
      customer_code: customerCreationCode.current || (customerCreationCode.current = "CUST-" + crypto.randomUUID().slice(0, 12).toUpperCase()),
      first_name: newFirstName.trim(),
      last_name: newLastName.trim() || null,
      phone: newPhone.trim(),
    });
    setCustomers((current) => [created, ...current]);
    setCustomerId(created.id);
    setSelectedCustomer(created);
    setCustomerSearch(created.display_name || [created.first_name, created.last_name].filter(Boolean).join(" "));
    setNewCustomer(false);
    return created.id;
  }

  async function submitModal(event: FormEvent) {
    event.preventDefault();
    if (!token || !branchId || !allows(editing ? "APPOINTMENT_UPDATE" : "APPOINTMENT_CREATE", branchId)) {
      setError("Select a branch where you can save this visit.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const selectedServices: AppointmentServiceInput[] = serviceDrafts
        .filter((s) => s.branch_service_id)
        .map((s) => ({
          branch_service_id: s.branch_service_id,
          employee_ids: s.employee_ids,
          resource_ids: s.resource_ids,
        }));
      if (!selectedServices.length)
        throw new Error("Add at least one service.");
      if (
        settings.employee_assignment_required_at_booking &&
        selectedServices.some((s) => !s.employee_ids?.length)
      )
        throw new Error(
          "Appointment settings require an employee for every service.",
        );
      const scheduledStart = modalMode === "APPOINTMENT"
        ? editing && start === branchTimeInput(new Date(editing.scheduled_start), branchTimezone)
          ? editing.scheduled_start : branchInstant(start, branchTimezone)
        : null;
      const resolvedCustomerId = await resolveCustomer();
      if (modalMode === "WALK_IN") {
        await createWalkIn(token, {
          branch_id: branchId,
          customer_id: resolvedCustomerId,
          services: selectedServices,
          notes: notes.trim() || null,
        });
        setNotice("Walk-in added to the waiting queue.");
      } else {
        const body: AppointmentCreateInput = {
          branch_id: branchId,
          customer_id: resolvedCustomerId,
          scheduled_start: scheduledStart!,
          services: selectedServices,
          notes: notes.trim() || null,
        };
        if (editing) await editAppointment(token, editing.id, body);
        else await createAppointment(token, body);
        setNotice(
          editing
            ? "Appointment updated successfully."
            : "Appointment booked successfully.",
        );
      }
      setShowModal(false);
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function changeAppointmentStatus(
    item: Appointment,
    next: Appointment["status"],
  ) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await updateAppointmentStatus(token, item.id, next);
      setNotice(`${item.appointment_number} updated.`);
      await reload();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function changeServiceStatus(
    item: Appointment,
    service: AppointmentServiceLine,
    next: AppointmentServiceStatus,
  ) {
    let skipped_reason: string | undefined;
    if (next === "SKIPPED") {
      skipped_reason =
        window.prompt("Why is this service being skipped?") || "";
      if (!skipped_reason.trim() && settings.require_skip_reason) {
        setError("A reason is required when skipping a service.");
        return;
      }
    }
    setBusy(true);
    setError("");
    try {
      await updateAppointmentServiceStatus(
        token,
        item.id,
        service.id,
        next,
        skipped_reason,
      );
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function closeVisit(item: Appointment, checkoutAfterClose = false) {
    setBusy(true);
    setError("");
    try {
      await closeAppointment(token, item.id);
      setNotice(`${item.appointment_number} closed.`);
      await reload();
      if (checkoutAfterClose) onCheckout?.(item.id);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function assignEmployee(
    item: Appointment,
    service: AppointmentServiceLine,
    employeeIds: string[],
  ) {
    setBusy(true);
    setError("");
    try {
      await assignAppointmentServiceEmployees(
        token,
        item.id,
        service.id,
        employeeIds,
      );
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function assignResource(
    item: Appointment,
    service: AppointmentServiceLine,
    resourceIds: string[],
  ) {
    setBusy(true);
    setError("");
    try {
      await assignAppointmentServiceResources(
        token,
        item.id,
        service.id,
        resourceIds,
      );
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function updateQueue(
    item: WalkIn,
    next: WalkIn["status"],
    priority?: number,
  ) {
    setBusy(true);
    setError("");
    try {
      await updateWalkIn(token, item.id, next, undefined, priority);
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }
  async function submitConversion(event: FormEvent) {
    event.preventDefault();
    if (!conversionTarget) return;
    setBusy(true);
    setError("");
    try {
      await convertWalkIn(
        token,
        conversionTarget.id,
        branchInstant(conversionStart, context?.branches.find(b => b.id === conversionTarget.branch_id)?.timezone || branchTimezone),
      );
      setConversionTarget(null);
      setNotice(
        "Walk-in converted to a scheduled appointment. Queue history has been retained.",
      );
      await reload();
      await reloadWalkIns();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  const canCreate = !!branchId && allows("APPOINTMENT_CREATE", branchId);
  const canWalkIn = canCreate && settings.walk_ins_enabled;
  const attentionCount = unassignedCount + overdue.length;
  useEffect(() => {
    if (!initialAction || initialActionOpened.current || loading || !context) return;
    initialActionOpened.current = true;
    if (!context.branches.some(item => item.id === branchId) || !allows("APPOINTMENT_CREATE", branchId)) {
      setError("You cannot create a visit at this branch.");
      return;
    }
    if (!initialCustomerId) { openNew(initialAction); return; }
    const requestedBranch = branchId;
    setBusy(true);
    void (async () => {
      try {
        const customer = await apiRequest<Customer>("/customers/" + initialCustomerId, { token });
        if (customer.status !== "ACTIVE" || customer.merged_into_customer_id) throw new Error("Choose an active retained customer before rebooking.");
        const visits = initialRebookAppointmentId ? await apiRequest<Appointment[]>("/appointments?" + new URLSearchParams({ branch_id: requestedBranch, appointment_id: initialRebookAppointmentId }), { token }) : [];
        const currentServices = await getAppointmentServices(token, requestedBranch);
        if (!mounted.current || currentBranch.current !== requestedBranch) return;
        const previous = visits.find(x => x.id === initialRebookAppointmentId);
        if (initialRebookAppointmentId && (!previous || previous.customer_id !== customer.id)) throw new Error("The previous visit is unavailable in your permitted scope.");
        openNew(initialAction);
        setSelectedCustomer(customer); setCustomerId(customer.id);
        setCustomerSearch(customer.display_name || [customer.first_name, customer.last_name].filter(Boolean).join(" "));
        const completed = previous?.services.filter(x => x.status === "COMPLETED") || [];
        const available = completed.filter(x => currentServices.some(s => s.id === x.branch_service_id));
        if (available.length) setServiceDrafts(available.map(x => ({ branch_service_id: x.branch_service_id, employee_ids: [], resource_ids: [] })));
        setNotice(available.length < completed.length ? "Some previous services are no longer available. Review the services, current prices, date and staff before booking." : "Review the new date, current prices and staff before booking.");
      } catch (e) { if (mounted.current && currentBranch.current === requestedBranch) setError(messageOf(e)); }
      finally { if (mounted.current) setBusy(false); }
    })();
  }, [initialAction, initialCustomerId, initialRebookAppointmentId, loading, context, branchId]);


  return (
    <div className="space-y-5 pb-8">
      <section className="@container rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-start">
          <div>
            <p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">
              Salon daily operations
            </p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
              Appointments
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Manage scheduled visits, walk-ins and service delivery in one
              place.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {allows("APPOINTMENT_POLICY_MANAGE", branchId) && <button className={secondary} onClick={() => setShowSettings(true)}>
              ⚙ Branch Settings
            </button>}
            {canWalkIn && <button className={secondary} onClick={() => openNew("WALK_IN")}>
              ＋ New walk-in
            </button>}
            {canCreate && <button className={primary} onClick={() => openNew("APPOINTMENT")}>
              ＋ New appointment
            </button>}
          </div>
        </div>
        <div
          role="group"
          aria-label="Appointment calendar controls"
          className="mt-3 flex items-center gap-1.5 overflow-x-auto px-0.5 py-1 text-[13px] font-medium @min-[64rem]:gap-2 @min-[70rem]:gap-3 @min-[70rem]:text-sm"
        >
          {context && (
            <>
              <label className="flex min-w-40 max-w-[20rem] flex-1 items-center gap-1.5 @min-[64rem]:min-w-[14.5rem]">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 @max-[64rem]:sr-only">Branch</span>
                <select
                  aria-label="Branch"
                  className={`${calendarField} flex-1`}
                  value={branchId}
                  title={context.branches.find(b => b.id === branchId)?.name || "All accessible branches"}
                  onChange={(e) => setBranchId(e.target.value)}
                >
                  <option value="">All accessible branches</option>
                  {context.branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex shrink-0 items-center gap-1.5">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 @max-[64rem]:sr-only">Date</span>
                <input
                  type="date"
                  className={`${calendarField} w-32 @min-[64rem]:w-[8.5rem] @min-[70rem]:w-36`}
                  value={viewDate}
                  onChange={(event) => setSelectedDate(event.target.value)}
                />
              </label>
              <button
                type="button"
                className="h-10 shrink-0 rounded-xl border border-slate-200 bg-white px-2 text-slate-700 hover:bg-slate-50"
                onClick={() => setSelectedDate(todayKey)}
              >
                Today
              </button>
            </>
          )}
          <div
            className="ml-auto flex shrink-0 gap-1 @min-[70rem]:gap-2"
            role="tablist"
            aria-label="Appointment views"
          >
            {(
              [
                ["OVERVIEW", "Daily Dashboard"],
                ["APPOINTMENTS", "All Appointments"],
                [
                  "WALK_INS",
                  `Walk-in Queue${activeWalkIns.length ? ` (${activeWalkIns.length})` : ""}`,
                ],
                ["EMPLOYEE_STATUS", "Show Employee Status"],
              ] as [Tab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`h-10 whitespace-nowrap rounded-xl px-1.5 transition @min-[64rem]:px-2 @min-[70rem]:px-3 ${tab === key ? "bg-indigo-700 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {context && !branchId && (
          <p className="mt-2 text-sm text-slate-600">Select a branch to book or update a visit.</p>
        )}
        {queueError && <div role="status" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          Walk-in queue could not be refreshed. {queueError} <button className="underline" onClick={() => void reloadWalkIns()}>Retry</button>
        </div>}
        {scheduleError && <div role="status" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          Schedule could not be refreshed. {scheduleError} <button className="underline" onClick={() => void reload()}>Retry</button>
        </div>}
        {error && !showModal && !conversionTarget && (
          <div
            className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
            role="alert"
          >
            {error}
          </div>
        )}
        {notice && (
          <div
            className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800"
            role="status"
          >
            {notice}
          </div>
        )}
      </section>

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">
          Loading appointment operations…
        </div>
      ) : (
        <>
          {tab === "OVERVIEW" && (
            <>
              <div className="grid grid-cols-2 gap-3 xl:grid-cols-6">
                <Metric
                  label="Appointments"
                  value={todays.length}
                  caption="Scheduled on selected date"
                  icon="▦"
                  onClick={() => {
                    setTab("APPOINTMENTS");
                    setListFilter("ALL");
                  }}
                />
                <Metric
                  label="Walk-ins"
                  value={activeWalkIns.length}
                  caption="Waiting or active"
                  icon="↳"
                  onClick={() => setTab("WALK_INS")}
                />
                <Metric
                  label="Coming up"
                  value={comingUp.length}
                  caption="Customers due next"
                  icon="◷"
                  onClick={() => {
                    setTab("APPOINTMENTS");
                    setListFilter("CONFIRMED");
                  }}
                />
                <Metric
                  label="Checked in"
                  value={checkedIn.length}
                  caption="Arrived, not started"
                  icon="✓"
                  onClick={() => {
                    setTab("APPOINTMENTS");
                    setListFilter("CHECKED_IN");
                  }}
                />
                <Metric
                  label="In progress"
                  value={
                    inProgress.length +
                    activeWalkIns.filter((w) => w.status === "IN_SERVICE")
                      .length
                  }
                  caption="Appointments and walk-ins"
                  icon="✂"
                  onClick={() => {
                    setTab("APPOINTMENTS");
                    setListFilter("IN_PROGRESS");
                  }}
                />
                <Metric
                  label="Completed"
                  value={completedCount}
                  caption="Appointments closed"
                  icon="✓"
                  onClick={() => {
                    setTab("APPOINTMENTS");
                    setListFilter("COMPLETED");
                  }}
                />
              </div>
              <div className="space-y-4">
                <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">
                        Schedule for {selectedDateLabel}
                      </h2>
                      <p className="mt-1 text-sm text-slate-500">
                        Upcoming work first. Completed visits remain available
                        in the Completed filter.
                      </p>
                    </div>
                    <button
                      className={secondary}
                      onClick={() => {
                        setTab("APPOINTMENTS");
                        setListFilter("ALL");
                      }}
                    >
                      View all
                    </button>
                  </div>
                  <div className="mt-4 space-y-3">
                    {activeAppointments
                      .filter(
                        (a) =>
                          new Date(a.scheduled_start).getTime() >= Date.now() ||
                          ["CHECKED_IN", "IN_PROGRESS"].includes(a.status),
                      )
                      .sort(
                        (a, b) =>
                          new Date(a.scheduled_start).getTime() -
                          new Date(b.scheduled_start).getTime(),
                      )
                      .slice(0, 8)
                      .map((item) => (
                        <AppointmentCard
                          key={item.id}
                          item={item}
                          canUpdate={branchId === item.branch_id && allows("APPOINTMENT_UPDATE", item.branch_id)}
                          timezone={context?.branches.find(b => b.id === item.branch_id)?.timezone || branchTimezone}
                          onEdit={() => openEdit(item)}
                          onStatus={(next) =>
                            void changeAppointmentStatus(item, next)
                          }
                          onServiceStatus={(service, next) =>
                            void changeServiceStatus(item, service, next)
                          }
                          onAssign={(service, employeeId) =>
                            void assignEmployee(item, service, employeeId)
                          }
                          onAssignResource={(service, resourceIds) =>
                            void assignResource(item, service, resourceIds)
                          }
                          resources={resources}
                          canCheckout={allows("BILLING_CREATE", item.branch_id)}
                          onCheckout={() => onCheckout?.(item.id)}
                          onClose={() => void closeVisit(item)}
                          onCloseAndCheckout={() => void closeVisit(item, true)}
                          employees={employees}
                          settings={settings}
                          busy={busy}
                        />
                      ))}
                    {activeAppointments.length === 0 && (
                      <Empty
                        title="No active appointments on this date"
                        description="New appointments and walk-ins will appear here as they're added."
                        action={canCreate && <button
                            className={primary}
                            onClick={() => openNew("APPOINTMENT")}
                          >
                            Book appointment
                          </button>}
                      />
                    )}
                  </div>
                </section>
                <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">
                        Walk-in queue
                      </h2>
                      <p className="mt-1 text-sm text-slate-500">
                        Full-width queue for customers waiting without a
                        scheduled slot.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">
                        {activeWalkIns.length} waiting / active
                      </span>
                      {canWalkIn && <button
                        className={primary}
                        onClick={() => openNew("WALK_IN")}
                      >
                        ＋ New walk-in
                      </button>}
                    </div>
                  </div>
                  <div className="mt-4 grid gap-3 lg:grid-cols-2 2xl:grid-cols-3">
                    {activeWalkIns.map((w) => (
                      <WalkInCard
                        key={w.id}
                        item={w}
                        canUpdate={branchId === w.branch_id && allows("APPOINTMENT_UPDATE", w.branch_id)}
                        timezone={context?.branches.find(b => b.id === w.branch_id)?.timezone || branchTimezone}
                        onStatus={(next) => void updateQueue(w, next)}
                        onPriority={() =>
                          void updateQueue(w, w.status, w.priority ? 0 : 1)
                        }
                        onConvert={() => {
                          setError("");
                          setConversionTarget(w);
                          setConversionStart(
                            branchTimeInput(new Date(Date.now() + 60 * 60000), context?.branches.find(b => b.id === w.branch_id)?.timezone || branchTimezone),
                          );
                        }}
                        onServiceStatus={(service, next) => {
                          if (w.appointment)
                            void changeServiceStatus(
                              w.appointment,
                              service,
                              next,
                            );
                        }}
                        onAssign={(service, employeeId) => {
                          if (w.appointment)
                            void assignEmployee(
                              w.appointment,
                              service,
                              employeeId,
                            );
                        }}
                        onAssignResource={(service, resourceIds) => {
                          if (w.appointment)
                            void assignResource(
                              w.appointment,
                              service,
                              resourceIds,
                            );
                        }}
                        resources={resources}
                        employees={employees}
                        settings={settings}
                        busy={busy}
                      />
                    ))}
                    {activeWalkIns.length === 0 && (
                      <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500 lg:col-span-2 2xl:col-span-3">
                        No walk-ins in the queue.
                      </p>
                    )}
                  </div>
                  <button
                    className={`${secondary} mt-4`}
                    onClick={() => setTab("WALK_INS")}
                  >
                    Open full walk-in queue
                  </button>
                </section>
                <section className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 sm:p-5">
                  <div className="flex items-center justify-between gap-3">
                    <h2 className="font-bold text-slate-900">
                      Needs attention
                    </h2>
                    <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-800">
                      {attentionCount}
                    </span>
                  </div>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    {unassignedCount > 0 && (
                      <AttentionRow
                        title="Unassigned services"
                        description="Services still need an employee"
                        count={unassignedCount}
                        onClick={() => {
                          setTab("APPOINTMENTS");
                          setListFilter("ACTIVE");
                        }}
                      />
                    )}
                    {overdue.length > 0 && (
                      <AttentionRow
                        title="Overdue / pending"
                        description="Past appointments with unresolved services"
                        count={overdue.length}
                        onClick={() => {
                          setTab("APPOINTMENTS");
                          setListFilter("OVERDUE");
                        }}
                      />
                    )}
                    {attentionCount === 0 && (
                      <p className="text-sm text-slate-600">
                        Nothing needs immediate attention.
                      </p>
                    )}
                  </div>
                </section>
              </div>
            </>
          )}

          {tab === "EMPLOYEE_STATUS" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Employee Status
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Employee workload for {selectedDateLabel}, using the
                    selected branch.
                  </p>
                </div>
                <span className="rounded-full bg-indigo-50 px-3 py-1.5 text-sm font-semibold text-indigo-700">
                  {employeeStatusRows.length} employees
                </span>
              </div>
              <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[680px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Employee</th>
                      <th className="px-4 py-3">Assigned</th>
                      <th className="px-4 py-3">Working On</th>
                      <th className="px-4 py-3">Completed</th>
                      <th className="px-4 py-3">Current Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {employeeStatusRows.map((row) => (
                      <tr key={row.employee.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-semibold text-slate-800">
                          {row.employee.display_name ||
                            `${row.employee.first_name} ${row.employee.last_name || ""}`.trim()}
                        </td>
                        <td className="px-4 py-3">
                          <span className="inline-flex min-w-10 justify-center rounded-lg bg-amber-50 px-3 py-1.5 font-bold text-amber-800">
                            {row.assigned}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className="inline-flex min-w-10 justify-center rounded-lg bg-blue-50 px-3 py-1.5 font-bold text-blue-800">
                            {row.working}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className="inline-flex min-w-10 justify-center rounded-lg bg-emerald-50 px-3 py-1.5 font-bold text-emerald-800">
                            {row.completed}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${row.working ? "bg-blue-50 text-blue-700" : row.assigned ? "bg-amber-50 text-amber-700" : row.completed ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}
                          >
                            {row.working
                              ? "Working On"
                              : row.assigned
                                ? "Assigned"
                                : row.completed
                                  ? "Completed"
                                  : "Available"}
                          </span>
                        </td>
                      </tr>
                    ))}
                    {employeeStatusRows.length === 0 && (
                      <tr>
                        <td
                          colSpan={5}
                          className="px-4 py-8 text-center text-slate-500"
                        >
                          No employees or assigned services found for this
                          branch and date.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {tab === "APPOINTMENTS" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
              <div className="flex flex-col justify-between gap-3 md:flex-row md:items-end">
                <div>
                  {focusedVisit && <div className="mb-2 flex items-center gap-3 text-sm"><span>Selected visit</span><button className={secondary} onClick={() => setFocusedVisit("")}>Show day list</button></div>}
                  <h2 className="text-lg font-bold text-slate-900">
                    Appointment list
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Service statuses are tracked independently for each visit.
                  </p>
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    className={`${input} mt-0 sm:min-w-64`}
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search customer, mobile, service…"
                    aria-label="Search appointments"
                  />
                  <select
                    className={`${input} mt-0 sm:min-w-44`}
                    value={listFilter}
                    onChange={(e) => setListFilter(e.target.value)}
                  >
                    <option value="ACTIVE">Active appointments</option>
                    <option value="ALL">All appointments</option>
                    <option value="BOOKED">Booked</option>
                    <option value="CONFIRMED">Confirmed</option>
                    <option value="CHECKED_IN">Checked in</option>
                    <option value="IN_PROGRESS">In progress</option>
                    <option value="COMPLETED">Completed</option>
                    <option value="CANCELLED">Cancelled</option>
                    <option value="NO_SHOW">No-show</option>
                    <option value="OVERDUE">Overdue / pending</option>
                  </select>
                </div>
              </div>
              <div className="mt-4 space-y-3">
                {visibleRows
                  .filter(
                    (a) =>
                      listFilter !== "OVERDUE" ||
                      overdue.some((o) => o.id === a.id),
                  )
                  .map((item) => (
                    <AppointmentCard
                      key={item.id}
                      item={item}
                      canUpdate={branchId === item.branch_id && allows("APPOINTMENT_UPDATE", item.branch_id)}
                      timezone={context?.branches.find(b => b.id === item.branch_id)?.timezone || branchTimezone}
                      onEdit={() => openEdit(item)}
                      onStatus={(next) =>
                        void changeAppointmentStatus(item, next)
                      }
                      onServiceStatus={(service, next) =>
                        void changeServiceStatus(item, service, next)
                      }
                      onAssign={(service, employeeId) =>
                        void assignEmployee(item, service, employeeId)
                      }
                      onAssignResource={(service, resourceIds) =>
                        void assignResource(item, service, resourceIds)
                      }
                      resources={resources}
                      canCheckout={allows("BILLING_CREATE", item.branch_id)}
                      onCheckout={() => onCheckout?.(item.id)}
                      onClose={() => void closeVisit(item)}
                      onCloseAndCheckout={() => void closeVisit(item, true)}
                      employees={employees}
                      settings={settings}
                      busy={busy}
                    />
                  ))}
                {visibleRows.filter(
                  (a) =>
                    listFilter !== "OVERDUE" ||
                    overdue.some((o) => o.id === a.id),
                ).length === 0 && (
                  <Empty
                    title="No matching appointments"
                    description="Try another filter or create a new appointment."
                    action={canCreate && <button
                        className={primary}
                        onClick={() => openNew("APPOINTMENT")}
                      >
                        New appointment
                      </button>}
                  />
                )}
              </div>
            </section>
          )}

          {tab === "WALK_INS" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Walk-in waiting queue
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Arrival order is preserved. Priority changes are explicit
                    and auditable.
                  </p>
                </div>
                {canWalkIn && <button className={primary} onClick={() => openNew("WALK_IN")}>
                  ＋ Add walk-in
                </button>}
              </div>
              <div className="mt-4 grid gap-3">
                {activeWalkIns.map((w) => (
                  <WalkInCard
                    key={w.id}
                    item={w}
                    canUpdate={branchId === w.branch_id && allows("APPOINTMENT_UPDATE", w.branch_id)}
                    timezone={context?.branches.find(b => b.id === w.branch_id)?.timezone || branchTimezone}
                    onStatus={(next) => void updateQueue(w, next)}
                    onPriority={() =>
                      void updateQueue(w, w.status, w.priority ? 0 : 1)
                    }
                    onConvert={() => {
                      setError("");
                          setConversionTarget(w);
                      setConversionStart(
                        localDateTimeValue(new Date(Date.now() + 60 * 60000)),
                      );
                    }}
                    onServiceStatus={(service, next) => {
                      if (w.appointment)
                        void changeServiceStatus(w.appointment, service, next);
                    }}
                    onAssign={(service, employeeId) => {
                      if (w.appointment)
                        void assignEmployee(w.appointment, service, employeeId);
                    }}
                    onAssignResource={(service, resourceIds) => {
                      if (w.appointment)
                        void assignResource(
                          w.appointment,
                          service,
                          resourceIds,
                        );
                    }}
                    resources={resources}
                    employees={employees}
                    settings={settings}
                    busy={busy}
                  />
                ))}
                {activeWalkIns.length === 0 && (
                  <div>
                    <Empty
                      title="The queue is clear"
                      description="Register a walk-in when a customer arrives without an appointment."
                      action={canWalkIn && <button
                          className={primary}
                          onClick={() => openNew("WALK_IN")}
                        >
                          Register walk-in
                        </button>}
                    />
                  </div>
                )}
              </div>
              <div className="mt-6 border-t border-slate-100 pt-4">
                <h3 className="font-semibold text-slate-900">
                  Walk-in history · {viewDate}
                </h3>
                <div className="mt-3 space-y-2">
                  {walkInsForDate
                    .filter((w) =>
                      ["COMPLETED", "CONVERTED", "CANCELLED"].includes(
                        w.status,
                      ),
                    )
                    .map((w) => (
                      <div
                        key={w.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 p-3"
                      >
                        <div>
                          <p className="text-sm font-semibold text-slate-800">
                            Queue #{w.queue_number} · {w.customer_name}
                          </p>
                          <p className="text-xs text-slate-500">
                            Arrived {prettyTime(w.arrived_at, branchTimezone)}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          {statusPill(w.status)}
                          {allows("BILLING_CREATE", w.branch_id) &&
                            w.status === "COMPLETED" &&
                            w.appointment_id &&
                            w.appointment?.services.some(
                              (service) => service.status === "COMPLETED",
                            ) && (
                              <button
                                type="button"
                                className={secondary}
                                onClick={() => onCheckout?.(w.appointment_id!)}
                              >
                                Create invoice
                              </button>
                            )}
                        </div>
                      </div>
                    ))}
                  {walkInsForDate.every(
                    (w) =>
                      !["COMPLETED", "CONVERTED", "CANCELLED"].includes(
                        w.status,
                      ),
                  ) && (
                    <p className="text-sm text-slate-500">
                      No resolved walk-ins yet.
                    </p>
                  )}
                </div>
              </div>
            </section>
          )}
        </>
      )}

      {showSettings && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-4">
          <section role="dialog" aria-modal="true" aria-label="Branch settings" className="max-h-[90vh] w-full max-w-3xl overflow-auto rounded-2xl bg-white p-4">
            <button className={secondary} onClick={() => { setShowSettings(false); setSettingsVersion(version => version + 1); }}>Back to appointments</button>
            <AppointmentSettingsSection token={token} branchId={branchId} organizationDefaults={!branchId} readOnly={!allows("APPOINTMENT_POLICY_MANAGE", branchId)} />
          </section>
        </div>
      )}

      {showModal && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/40 p-0 backdrop-blur-[2px] sm:items-center sm:p-4"
          role="presentation"
          onMouseDown={(e) => {
            if (!busy && e.target === e.currentTarget) setShowModal(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="appointment-modal-title"
            className="max-h-[95vh] w-full max-w-5xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-2xl sm:rounded-2xl sm:p-6"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">
                  {modalMode === "WALK_IN"
                    ? "Walk-in queue"
                    : "Appointment management"}
                </p>
                <h2
                  id="appointment-modal-title"
                  className="mt-1 text-xl font-bold text-slate-900"
                >
                  {modalMode === "WALK_IN"
                    ? "Register walk-in"
                    : editing
                      ? "Edit appointment"
                      : "New appointment"}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Branch:{" "}
                  {context?.branches.find((b) => b.id === branchId)?.name ||
                    "Select a branch above"}
                </p>
              </div>
              <button
                className={secondary}
                type="button"
                disabled={busy} onClick={() => setShowModal(false)}
                aria-label="Close appointment modal"
              >
                ✕
              </button>
            </div>
            <form onSubmit={submitModal} className="mt-5 space-y-5">
              {notice && <p role="status" className="rounded-xl bg-indigo-50 p-3 text-sm text-indigo-800">{notice}</p>}
              {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</p>}
              <section>
                <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                  <label className="block flex-1 text-sm font-semibold text-slate-700">
                    Find customer by mobile number or name
                    <input
                      className={input}
                      value={customerSearch}
                      onChange={(e) => {
                        setCustomerSearch(e.target.value);
                        setCustomerId("");
                        setSelectedCustomer(null);
                        setNewCustomer(false);
                      }}
                      placeholder="Search mobile number, customer name or code"
                      autoFocus
                    />
                  </label>
                  {canCreateCustomer && <button
                    type="button"
                    className={`${secondary} shrink-0`}
                    onClick={() => {
                      setNewCustomer(true);
                      setCustomerId("");
                      setSelectedCustomer(null);
                      setNewFirstName("");
                      setNewLastName("");
                      setNewPhone(
                        customerSearch
                          .match(/[+\d][\d\s()-]{6,}/)?.[0]
                          ?.trim() || "",
                      );
                    }}
                  >
                    ＋ Add New Customer
                  </button>}
                </div>
                {customerSearch.trim() && (
                  <div className="mt-2 max-h-44 space-y-1 overflow-y-auto">
                    {customerMatches.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => {
                          setCustomerId(c.id);
                          setSelectedCustomer(c);
                          setCustomerSearch(
                            `${c.display_name || `${c.first_name} ${c.last_name || ""}`.trim()} · ${c.phone || c.customer_code}`,
                          );
                          setNewCustomer(false);
                        }}
                        className={`flex w-full items-center justify-between gap-3 rounded-xl border p-3 text-left text-sm ${customerId === c.id ? "border-indigo-300 bg-indigo-50" : "border-slate-100 hover:bg-slate-50"}`}
                      >
                        <span>
                          <span className="block font-semibold text-slate-800">
                            {c.display_name ||
                              `${c.first_name} ${c.last_name || ""}`.trim()}
                          </span>
                          <span className="text-xs text-slate-500">
                            {c.phone || "No mobile on file"} · {c.customer_code}
                          </span>
                        </span>
                        {customerId === c.id ? (
                          <span className="text-indigo-700">Selected ✓</span>
                        ) : (
                          <span className="text-slate-400">Select</span>
                        )}
                      </button>
                    ))}
                    {customerSearchError && <p role="alert" className="text-sm text-red-700">Customer search failed. {customerSearchError}</p>}
                    {customerMatches.length === 0 && !customerSearchError &&
                      !newCustomer &&
                      !customerId && (
                        <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-500">
                          No matching customer found. {canCreateCustomer && "Use Add New Customer to register one."}
                        </p>
                      )}
                  </div>
                )}
                {newCustomer && (
                  <div className="mt-3 grid gap-3 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3 sm:grid-cols-3">
                    <label className="text-sm font-medium text-slate-700">
                      First name
                      <input
                        required
                        className={input}
                        value={newFirstName}
                        onChange={(e) => setNewFirstName(e.target.value)}
                      />
                    </label>
                    <label className="text-sm font-medium text-slate-700">
                      Last name
                      <input
                        className={input}
                        value={newLastName}
                        onChange={(e) => setNewLastName(e.target.value)}
                      />
                    </label>
                    <label className="text-sm font-medium text-slate-700">
                      Mobile number
                      <input
                        required
                        className={input}
                        value={newPhone}
                        onChange={(e) => setNewPhone(e.target.value)}
                      />
                    </label>
                  </div>
                )}
              </section>
              <section>
                <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-end">
                  <h3 className="font-semibold text-slate-900 sm:mr-auto">
                    Services
                  </h3>
                  <label className="min-w-0 flex-1 text-sm font-medium text-slate-700">
                    Service
                    <select aria-label="Service"
                      className={input}
                      value={
                        serviceDrafts[serviceDrafts.length - 1]
                          ?.branch_service_id || ""
                      }
                      onChange={(e) =>
                        updateDraft(
                          serviceDrafts.length - 1,
                          "branch_service_id",
                          e.target.value,
                        )
                      }
                    >
                      <option value="">Select service to add</option>
                      {services.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.service_name} · {s.service_audience}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="min-w-0 flex-1 text-sm font-medium text-slate-700">
                    {employeeLabel}
                    <AssignmentDropdown
                      label={employeeLabel}
                      placeholder="Select employees"
                      empty="No employees available"
                      unavailable="Previously assigned staff"
                      options={employees.map(employeeOption)}
                      value={serviceDrafts.at(-1)?.employee_ids ?? []}
                      disabled={busy}
                      onChange={ids => updateDraft(serviceDrafts.length - 1, "employee_ids", ids)}
                    />
                  </div>
                  <div className="min-w-0 flex-1 text-sm font-medium text-slate-700">
                    Room / resource (optional)
                    <AssignmentDropdown
                      label="Room / resource (optional)"
                      placeholder="Select rooms or resources"
                      empty="No active resources"
                      unavailable="Previously assigned resource"
                      options={resources.map(resourceOption)}
                      value={serviceDrafts.at(-1)?.resource_ids ?? []}
                      disabled={busy}
                      onChange={ids => updateDraft(serviceDrafts.length - 1, "resource_ids", ids)}
                    />
                  </div>
                  <button
                    type="button"
                    className={`${primary} shrink-0`}
                    onClick={() => {
                      const last = serviceDrafts[serviceDrafts.length - 1];
                      if (last?.branch_service_id) addServiceRow();
                      else
                        setError("Choose a service before adding another row.");
                    }}
                  >
                    ＋ Add Service
                  </button>
                </div>
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <div className="min-w-[760px]">
                    <div className="grid grid-cols-[minmax(220px,2fr)_90px_minmax(150px,1.2fr)_110px_110px_76px] gap-3 bg-slate-50 px-3 py-3 text-xs font-bold uppercase tracking-wide text-slate-500">
                      <span>Service</span>
                      <span>Duration</span>
                      <span>Employee</span>
                      <span>Status</span>
                      <span className="text-right">Amount</span>
                      <span className="text-right">Action</span>
                    </div>
                    {serviceDrafts.map((draft, index) => {
                      const selected = services.find(
                        (service) => service.id === draft.branch_service_id,
                      );
                      const team = employees.filter((employee) => draft.employee_ids.includes(employee.id));
                      return (
                        <div
                          key={index}
                          className="grid grid-cols-[minmax(220px,2fr)_90px_minmax(150px,1.2fr)_110px_110px_76px] items-center gap-3 border-t border-slate-100 px-3 py-3 text-sm"
                        >
                          <div className="min-w-0">
                            <span className="block truncate font-semibold text-slate-800">
                              {selected?.service_name ||
                                "Choose a service above"}
                            </span>
                          </div>
                          <span className="text-slate-600">
                            {selected?.duration_minutes
                              ? `${selected.duration_minutes} min`
                              : "—"}
                          </span>
                          <span className="truncate text-slate-600">
                            {team.map(person => employeeOption(person).name).join(", ") || "Unassigned"}
                          </span>
                          <span>
                            <span className="rounded-full bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-700">
                              Pending
                            </span>
                          </span>
                          <span className="text-right font-semibold tabular-nums text-slate-900">
                            {selected ? `₹${selected.price}` : "—"}
                          </span>
                          <span className="text-right">
                            <button
                              type="button"
                              className="rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                              disabled={serviceDrafts.length === 1}
                              onClick={() => removeServiceRow(index)}
                            >
                              Remove
                            </button>
                          </span>
                        </div>
                      );
                    })}
                    <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-3 py-3">
                      <span className="text-xs text-slate-500">
                        {
                          serviceDrafts.filter((d) => d.branch_service_id)
                            .length
                        }{" "}
                        service(s) added
                      </span>
                      <span className="text-sm font-semibold text-slate-700">
                        Total amount{" "}
                        <strong className="ml-2 text-base text-slate-900">
                          ₹
                          {serviceDrafts
                            .reduce(
                              (total, draft) =>
                                total +
                                Number(
                                  services.find(
                                    (service) =>
                                      service.id === draft.branch_service_id,
                                  )?.price || 0,
                                ),
                              0,
                            )
                            .toFixed(2)}
                        </strong>
                      </span>
                    </div>
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-500">
                  Each service has its own employee assignment and status.
                  Employee assignment can be completed later. Service selection,
                  grid and amount summary are shared by appointments and
                  walk-ins.
                </p>
              </section>
              {modalMode === "APPOINTMENT" && (
                <label className="block text-sm font-semibold text-slate-700">
                  Appointment date & time
                  <input
                    required
                    type="datetime-local"
                    value={start}
                    onChange={(e) => setStart(e.target.value)}
                    className={input}
                  />
                </label>
              )}
              <label className="block text-sm font-semibold text-slate-700">
                Notes (optional)
                <textarea
                  className={input}
                  rows={2}
                  maxLength={4000}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Customer requests or service notes"
                />
              </label>
              <div className="flex flex-col-reverse justify-between gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center">
                <p className="text-xs text-slate-500">
                  Booking checks branch services and applicable availability
                  rules. Unassigned services remain visible for follow-up.
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className={secondary}
                    disabled={busy} onClick={() => setShowModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className={primary}
                    disabled={
                      busy ||
                      !allows(editing ? "APPOINTMENT_UPDATE" : "APPOINTMENT_CREATE", branchId) ||
                      (!customerId && !newCustomer) ||
                      !serviceDrafts.some((d) => d.branch_service_id)
                    }
                  >
                    {busy
                      ? "Saving…"
                      : modalMode === "WALK_IN"
                        ? "Add to queue"
                        : editing
                          ? "Save changes"
                          : "Book appointment"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {conversionTarget && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/40 p-0 sm:items-center sm:p-4">
          <form
            onSubmit={submitConversion}
            className="w-full max-w-md rounded-t-2xl bg-white p-5 shadow-2xl sm:rounded-2xl"
          >
            <h2 className="text-lg font-bold text-slate-900">
              Convert walk-in to appointment
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Queue #{conversionTarget.queue_number} ·{" "}
              {conversionTarget.customer_name}. Arrival history will be
              retained.
            </p>
            {error && <p role="alert" className="mt-2 text-red-700">{error}</p>}
            <label className="mt-4 block text-sm font-semibold text-slate-700">
              Appointment date & time
              <input
                required
                type="datetime-local"
                className={input}
                value={conversionStart}
                onChange={(e) => setConversionStart(e.target.value)}
              />
            </label>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                className={secondary}
                onClick={() => setConversionTarget(null)}
              >
                Cancel
              </button>
              <button type="submit" className={primary} disabled={busy}>
                {busy ? "Converting…" : "Convert appointment"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

function Metric({
  label,
  value,
  caption,
  icon,
  onClick,
}: {
  label: string;
  value: number;
  caption: string;
  icon: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-2xl border border-slate-200 bg-white p-4 text-left transition hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
          {label}
        </span>
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-slate-100 text-lg text-slate-600">
          {icon}
        </span>
      </div>
      <div className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
        {value}
      </div>
      <p className="mt-1 text-xs text-slate-500">{caption}</p>
    </button>
  );
}
function Empty({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-8 text-center">
      <div className="mx-auto grid h-11 w-11 place-items-center rounded-2xl bg-white text-xl text-slate-400 shadow-sm">
        ▦
      </div>
      <h3 className="mt-3 font-semibold text-slate-800">{title}</h3>
      <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
function AttentionRow({
  title,
  description,
  count,
  onClick,
}: {
  title: string;
  description: string;
  count: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center gap-3 text-left"
    >
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-amber-700">
        !
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold text-slate-800">
          {title}
        </span>
        <span className="block text-xs text-slate-600">{description}</span>
      </span>
      <span className="rounded-full bg-white px-2.5 py-1 text-xs font-bold text-slate-800">
        {count}
      </span>
    </button>
  );
}
function ServiceAssignments({ service, employees, resources, busy, onAssign, onAssignResource, walkIn = false }: {
  service: AppointmentServiceLine;
  employees: Employee[];
  resources: AppointmentResource[];
  busy: boolean;
  onAssign: (service: AppointmentServiceLine, employeeIds: string[]) => void;
  onAssignResource: (service: AppointmentServiceLine, resourceIds: string[]) => void;
  walkIn?: boolean;
}) {
  const assigned = service.employees.map(person => person.id).sort().join(",");
  const [selected, setSelected] = useState<string[]>(() => assigned ? assigned.split(",") : []);
  useEffect(() => { setSelected(assigned ? assigned.split(",") : []); }, [service.id, assigned]);
  const disabled = busy || ["COMPLETED", "SKIPPED"].includes(service.status);
  const resourceIds = service.resources?.map(resource => resource.id) ?? [];
  return (
    <>
      {!walkIn && <span className="text-xs font-medium text-slate-500">Employees</span>}
      <AssignmentDropdown
        compact
        label={`Assign staff to ${service.service_name}`}
        placeholder={disabled ? "Unassigned" : "Select employees"}
        empty="No employees available"
        unavailable="Previously assigned staff"
        options={employees.map(employeeOption)}
        value={selected}
        disabled={disabled}
        onChange={setSelected}
      />
      {[...selected].sort().join(",") !== assigned && (
        <button type="button" className={secondary} disabled={disabled}
          onClick={() => onAssign(service, selected)}>
          Apply team
        </button>
      )}
      {(resources.length > 0 || resourceIds.length > 0) && (
        <AssignmentDropdown
          compact
          label={`Assign room or resource to ${walkIn ? "walk-in " : ""}${service.service_name}`}
          placeholder="Room / resource"
          empty="No resources available"
          unavailable="Previously assigned resource"
          options={resources.map(resourceOption)}
          value={resourceIds}
          disabled={disabled}
          onChange={ids => onAssignResource(service, ids)}
        />
      )}
    </>
  );
}

function AppointmentCard({
  item,
  canUpdate,
  timezone,
  onEdit,
  onStatus,
  onServiceStatus,
  onAssign,
  onAssignResource,
  onCheckout,
  canCheckout,
  onClose,
  onCloseAndCheckout,
  employees,
  resources,
  settings,
  busy,
}: {
  item: Appointment;
  canUpdate: boolean;
  timezone: string;
  onEdit: () => void;
  onStatus: (next: Appointment["status"]) => void;
  onServiceStatus: (
    service: AppointmentServiceLine,
    next: AppointmentServiceStatus,
  ) => void;
  onAssign: (service: AppointmentServiceLine, employeeIds: string[]) => void;
  onAssignResource: (
    service: AppointmentServiceLine,
    resourceIds: string[],
  ) => void;
  onCheckout: () => void;
  canCheckout: boolean;
  onClose: () => void;
  onCloseAndCheckout: () => void;
  employees: Employee[];
  resources: AppointmentResource[];
  settings: SettingsForm;
  busy: boolean;
}) {
  const transitions: Partial<
    Record<Appointment["status"], Appointment["status"][]>
  > = {
    BOOKED: ["CONFIRMED", "CHECKED_IN", "CANCELLED", "NO_SHOW"],
    CONFIRMED: ["CHECKED_IN", "CANCELLED", "NO_SHOW"],
    CHECKED_IN: ["CANCELLED", "NO_SHOW"],
    IN_PROGRESS: ["CANCELLED"],
  };
  return (
    <article className="rounded-2xl border border-slate-200 p-4 transition hover:border-slate-300">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
        <div className="flex min-w-0 gap-3">
          <div className="w-20 shrink-0 rounded-xl bg-slate-50 p-2 text-center">
            <p className="text-sm font-bold text-slate-900">
              {prettyTime(item.scheduled_start, timezone)}
            </p>
            <p className="mt-1 text-[10px] font-semibold uppercase text-slate-400">
              {item.appointment_number}
            </p>
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-bold text-slate-900">{item.customer_name}</h3>
              {item.customer_phone && (
                <span className="text-xs text-slate-500">
                  {item.customer_phone}
                </span>
              )}
              {statusPill(item.status)}
              {item.booking_source === "WALK_IN" && (
                <span className="rounded-full bg-violet-50 px-2 py-1 text-[10px] font-bold uppercase text-violet-700">
                  Walk-in
                </span>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-600">{item.service_name}</p>
            <p className="mt-1 text-xs text-slate-500">
              {item.duration_minutes} min · ₹{item.price} · {item.branch_name}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canUpdate && <button
            className={secondary}
            onClick={onEdit}
            disabled={
              busy ||
              ["IN_PROGRESS", "COMPLETED", "CANCELLED", "NO_SHOW"].includes(
                item.status,
              )
            }
          >
            Edit
          </button>}
          {canUpdate && transitions[item.status]?.map((next) => (
            <button
              key={next}
              className={secondary}
              disabled={busy}
              onClick={() => onStatus(next)}
            >
              {next === "CHECKED_IN"
                ? "Check in"
                : next === "NO_SHOW"
                  ? "No-show"
                  : next === "CANCELLED"
                    ? "Cancel"
                    : "Confirm"}
            </button>
          ))}
          {canCheckout &&
            item.status === "COMPLETED" &&
            item.services.some((service) => service.status === "COMPLETED") && (
              <button className={primary} disabled={busy} onClick={onCheckout}>
                Create invoice
              </button>
            )}
        </div>
      </div>
      <div className="mt-4 space-y-2">
        {(item.services || []).map((service) => (
          <div key={service.id} className="rounded-xl bg-slate-50 p-3">
            <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-slate-800">
                    {service.service_name}
                  </span>
                  {statusPill(service.status)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {service.duration_minutes} min · ₹{service.price}
                </p>
              </div>
              {canUpdate && !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(item.status) ? <div className="flex flex-wrap items-center gap-2">
                <ServiceAssignments
                  service={service}
                  employees={employees}
                  resources={resources}
                  busy={busy}
                  onAssign={onAssign}
                  onAssignResource={onAssignResource}
                />
                {service.status === "PENDING" && (
                  <button
                    className="rounded-lg bg-blue-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                    disabled={
                      busy ||
                      (settings.employee_assignment_required_before_start &&
                        !service.employees.length)
                    }
                    title={
                      settings.employee_assignment_required_before_start &&
                      !service.employees.length
                        ? "Assign an employee before starting this service"
                        : ""
                    }
                    onClick={() => onServiceStatus(service, "IN_PROGRESS")}
                  >
                    Start
                  </button>
                )}
                {service.status === "IN_PROGRESS" && (
                  <button
                    className="rounded-lg bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                    disabled={busy}
                    onClick={() => onServiceStatus(service, "COMPLETED")}
                  >
                    Complete
                  </button>
                )}
                {["PENDING", "IN_PROGRESS"].includes(service.status) && (
                  <button
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-50"
                    disabled={busy}
                    onClick={() => onServiceStatus(service, "SKIPPED")}
                  >
                    Skip
                  </button>
                )}
              </div> : <span className="text-xs text-slate-600">{service.employees.length} staff · {service.resources?.length || 0} resources</span>}
            </div>
            {service.skipped_reason && (
              <p className="mt-2 text-xs text-amber-700">
                Skipped: {service.skipped_reason}
              </p>
            )}
          </div>
        ))}
        {canUpdate && item.services.length > 0 &&
          item.services.every((s) =>
            ["COMPLETED", "SKIPPED"].includes(s.status),
          ) &&
          !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(item.status) && (
            <div className="flex justify-end gap-2">
              <button className={secondary} disabled={busy} onClick={onClose}>
                Close appointment
              </button>
              {canCheckout &&
                item.services.some(
                  (service) => service.status === "COMPLETED",
                ) && (
                  <button
                    className={primary}
                    disabled={busy}
                    onClick={onCloseAndCheckout}
                  >
                    Close &amp; checkout
                  </button>
                )}
            </div>
          )}
      </div>
    </article>
  );
}
function WalkInCard({
  item,
  canUpdate,
  timezone,
  onStatus,
  onPriority,
  onConvert,
  onServiceStatus,
  onAssign,
  onAssignResource,
  employees,
  resources,
  settings,
  busy,
  compact = false,
}: {
  item: WalkIn;
  canUpdate: boolean;
  timezone: string;
  onStatus: (next: WalkIn["status"]) => void;
  onPriority: () => void;
  onConvert: () => void;
  onServiceStatus: (
    service: AppointmentServiceLine,
    next: AppointmentServiceStatus,
  ) => void;
  onAssign: (service: AppointmentServiceLine, employeeIds: string[]) => void;
  onAssignResource: (
    service: AppointmentServiceLine,
    resourceIds: string[],
  ) => void;
  employees: Employee[];
  resources: AppointmentResource[];
  settings: SettingsForm;
  busy: boolean;
  compact?: boolean;
}) {
  const waitingMinutes = Math.max(
    0,
    Math.floor((Date.now() - new Date(item.arrived_at).getTime()) / 60000),
  );
  const services = item.appointment?.services || [];
  const firstPendingService = services.find(
    (service) => service.status === "PENDING",
  );
  return (
    <article
      className={`rounded-2xl border border-slate-200 bg-white ${compact ? "p-3" : "p-4"}`}
    >
      <div className="flex items-start gap-3">
        <div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-indigo-50 text-sm font-bold text-indigo-700">
          W{String(item.queue_number).padStart(2, "0")}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-bold text-slate-900">{item.customer_name}</h3>
            {statusPill(item.status)}
          </div>
          <p className="mt-1 text-sm text-slate-600">
            {item.appointment?.service_name || "Services selected"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Arrived {prettyTime(item.arrived_at, timezone)} · Waiting{" "}
            {waitingMinutes} min
          </p>
        </div>
      </div>
      {services.length > 0 && (
        <div className="mt-3 space-y-2">
          {services.map((service) => (
            <div key={service.id} className="rounded-xl bg-slate-50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-slate-800">
                    {service.service_name}
                  </p>
                  <div className="mt-1">{statusPill(service.status)}</div>
                </div>
                {canUpdate && <div className="flex flex-wrap items-center gap-2">
                  <ServiceAssignments
                    service={service}
                    employees={employees}
                    resources={resources}
                    busy={busy}
                    onAssign={onAssign}
                    onAssignResource={onAssignResource}
                    walkIn
                  />
                  {service.status === "PENDING" && (
                    <button
                      className="rounded-lg bg-blue-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                      disabled={
                        busy ||
                        (settings.employee_assignment_required_before_start && !service.employees.length) ||
                        item.status !== "IN_SERVICE"
                      }
                      onClick={() => onServiceStatus(service, "IN_PROGRESS")}
                    >
                      Start
                    </button>
                  )}
                  {service.status === "IN_PROGRESS" && (
                    <button
                      className="rounded-lg bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                      disabled={busy}
                      onClick={() => onServiceStatus(service, "COMPLETED")}
                    >
                      Complete
                    </button>
                  )}
                  {["PENDING", "IN_PROGRESS"].includes(service.status) && (
                    <button
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-50"
                      disabled={busy}
                      onClick={() => onServiceStatus(service, "SKIPPED")}
                    >
                      Skip
                    </button>
                  )}
                </div>}
              </div>
            </div>
          ))}
        </div>
      )}
      {canUpdate && <div className="mt-3 flex flex-wrap gap-2">
        {item.status === "WAITING" && (
          <button
            className={secondary}
            disabled={busy}
            onClick={() => onStatus("ASSIGNED")}
          >
            Mark assigned
          </button>
        )}
        {settings.walkin_queue_order === "PRIORITY_FIFO" &&
          ["WAITING", "ASSIGNED"].includes(item.status) && (
            <button className={secondary} disabled={busy} onClick={onPriority}>
              {item.priority ? "Remove priority" : "Mark priority"}
            </button>
          )}
        {["WAITING", "ASSIGNED"].includes(item.status) && (
          <button
            className={primary}
            disabled={
              busy ||
              (settings.employee_assignment_required_before_start &&
                !!firstPendingService &&
                !firstPendingService.employees.length)
            }
            title={
              settings.employee_assignment_required_before_start &&
              firstPendingService &&
              !firstPendingService.employees.length
                ? "Assign an employee to the next service first"
                : ""
            }
            onClick={() => onStatus("IN_SERVICE")}
          >
            Start service
          </button>
        )}
        {settings.allow_walkin_conversion && ["WAITING", "ASSIGNED"].includes(item.status) && (
          <button className={secondary} disabled={busy} onClick={onConvert}>
            Convert to appointment
          </button>
        )}
        {item.status === "IN_SERVICE" && (
          <button
            className={secondary}
            disabled={
              busy ||
              services.some((s) => !["COMPLETED", "SKIPPED"].includes(s.status))
            }
            onClick={() => onStatus("COMPLETED")}
          >
            Complete visit
          </button>
        )}
        {["WAITING", "ASSIGNED"].includes(item.status) && (
          <button
            className={secondary}
            disabled={busy}
            onClick={() => onStatus("CANCELLED")}
          >
            Remove
          </button>
        )}
      </div>}
    </article>
  );
}
