import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  ApiRequestError,
  getAppointmentSettings,
  saveAppointmentSettings,
  type AppointmentSettingsResponse,
} from "../../lib/api";
const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const primary =
  "rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50";
const secondary =
  "rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50";
type Form = {
  customer_booking_enabled: boolean;
  customer_reschedule_enabled: boolean;
  customer_cancel_enabled: boolean;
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
const defaults: Form = {
  customer_booking_enabled: false,
  customer_reschedule_enabled: true,
  customer_cancel_enabled: true,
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
const messageOf = (e: unknown) =>
  e instanceof ApiRequestError
    ? e.message
    : e instanceof Error
      ? e.message
      : "Something went wrong.";
export default function AppointmentSettingsSection({
  token,
  branchId,
  organizationDefaults = false,
  readOnly = false,
  onSaved,
}: {
  token: string;
  branchId: string;
  organizationDefaults?: boolean;
  readOnly?: boolean;
  onSaved?: () => void;
}) {
  const [settings, setSettings] = useState<Form>(defaults),
    [initial, setInitial] = useState<Form>(defaults),
    [response, setResponse] = useState<AppointmentSettingsResponse | null>(
      null,
    );
  const [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  useEffect(() => {
    if (!token || (!branchId && !organizationDefaults)) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setResponse(null);
    setError("");
    setNotice("");
    getAppointmentSettings(token, branchId || undefined)
      .then((result) => {
        if (!active) return;
        const next = {
          ...defaults,
          ...(result.effective_settings as Partial<Form>),
        };
        setResponse(result);
        setSettings(next);
        setInitial(next);
      })
      .catch((e) => {
        if (active) setError(messageOf(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, branchId, organizationDefaults]);
  function change<K extends keyof Form>(key: K, value: Form[K]) {
    setSettings((old) => ({ ...old, [key]: value }));
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!token || (!branchId && !organizationDefaults)) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload: Record<string, unknown> = {};
      (Object.keys(settings) as (keyof Form)[]).forEach((key) => {
        if (settings[key] !== initial[key]) payload[key] = settings[key];
      });
      const result = await saveAppointmentSettings(token, payload, branchId || undefined);
      const next = {
        ...defaults,
        ...(result.effective_settings as Partial<Form>),
      };
      setResponse(result);
      setSettings(next);
      setInitial(next);
      setNotice(organizationDefaults ? "Organization appointment defaults saved." : "Branch appointment settings saved.");
      onSaved?.();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  if (!branchId && !organizationDefaults)
    return (
      <section className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
        Select a branch to configure its appointment settings.
      </section>
    );
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
      <div className="mb-5">
        <h3 className="text-lg font-bold text-slate-900">
          {organizationDefaults ? "Organization appointment defaults" : "Appointment Settings"}
        </h3>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">
          {organizationDefaults ? "Defaults apply across branches unless an override is enabled." : "Set booking, queue and service policies for this branch."}
        </p>
      </div>
      {error && (
        <p
          role="alert"
          className="mb-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {notice}
        </p>
      )}
      {!organizationDefaults && response && !response.branch_overrides_allowed && (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          The organization has disabled branch overrides. These settings are
          read-only until branch overrides are permitted.
        </p>
      )}
      {loading ? (
        <p className="py-8 text-sm text-slate-500">
          Loading appointment settings…
        </p>
      ) : (
        <form onSubmit={save}>
          <fieldset className="space-y-6" disabled={readOnly || !response || (!organizationDefaults && !response.branch_overrides_allowed)}>
          {organizationDefaults && <Toggle label="Allow branch overrides" checked={settings.branch_overrides_allowed}
            onChange={(value) => change("branch_overrides_allowed", value)} />}
          <Group title="Customer self service" description="Invited customers can manage eligible appointments within the scheduling limits below. Payments remain at the salon.">
            <Toggle label="Allow new customer bookings" checked={settings.customer_booking_enabled} onChange={v => change("customer_booking_enabled", v)} />
            <Toggle label="Allow customer rescheduling before cutoff" checked={settings.customer_reschedule_enabled} onChange={v => change("customer_reschedule_enabled", v)} />
            <Toggle label="Allow customer cancellation before cutoff" checked={settings.customer_cancel_enabled} onChange={v => change("customer_cancel_enabled", v)} />
          </Group>
          <Group
            title="Booking & confirmation"
            description="Choose how bookings are confirmed and when employees must be assigned."
          >
            <Select
              label="Confirmation policy"
              value={settings.confirmation_mode}
              options={[
                ["AUTO_CONFIRM", "Automatically confirm after validation"],
                ["MANUAL_APPROVAL", "Require staff approval"],
              ]}
              onChange={(v) => change("confirmation_mode", v)}
            />
            <Toggle
              label="Require employee assignment at booking"
              description="Normally off; reception can book first and assign staff later."
              checked={settings.employee_assignment_required_at_booking}
              onChange={(v) =>
                change("employee_assignment_required_at_booking", v)
              }
            />
            <Toggle
              label="Require employee assignment before service starts"
              description="Prevents starting a service until an employee is assigned."
              checked={settings.employee_assignment_required_before_start}
              onChange={(v) =>
                change("employee_assignment_required_before_start", v)
              }
            />
          </Group>
          <Group
            title="Walk-ins & queue"
            description="Control walk-in registration and queue conversion."
          >
            <Toggle
              label="Enable walk-ins"
              description="Allow reception to register and manage walk-in customers."
              checked={settings.walk_ins_enabled}
              onChange={(v) => change("walk_ins_enabled", v)}
            />
            <Select
              label="Queue order"
              value={settings.walkin_queue_order}
              options={[
                ["FIFO", "Arrival order (first in, first out)"],
                ["PRIORITY_FIFO", "Priority first, then arrival order"],
              ]}
              onChange={(v) => change("walkin_queue_order", v)}
            />
            <Toggle
              label="Allow converting walk-ins to appointments"
              description="Preserve queue history when a walk-in is scheduled."
              checked={settings.allow_walkin_conversion}
              onChange={(v) => change("allow_walkin_conversion", v)}
            />
          </Group>
          <Group
            title="Scheduling & policies"
            description="Default scheduling limits and service completion rules."
          >
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <NumberField
                label="Slot interval (minutes)"
                value={settings.slot_interval_minutes}
                min={5}
                max={120}
                onChange={(v) => change("slot_interval_minutes", v)}
              />
              <NumberField
                label="Minimum advance notice (minutes)"
                value={settings.minimum_advance_minutes}
                min={0}
                max={10080}
                onChange={(v) => change("minimum_advance_minutes", v)}
              />
              <NumberField
                label="Maximum days in advance"
                value={settings.maximum_advance_days}
                min={1}
                max={730}
                onChange={(v) => change("maximum_advance_days", v)}
              />
              <NumberField
                label="Cancellation cut-off (minutes)"
                value={settings.cancellation_cutoff_minutes}
                min={0}
                max={10080}
                onChange={(v) => change("cancellation_cutoff_minutes", v)}
              />
              <NumberField
                label="Rescheduling cut-off (minutes)"
                value={settings.reschedule_cutoff_minutes}
                min={0}
                max={10080}
                onChange={(v) => change("reschedule_cutoff_minutes", v)}
              />
            </div>
            <Toggle
              label="Require a reason when skipping a service"
              checked={settings.require_skip_reason}
              onChange={(v) => change("require_skip_reason", v)}
            />
            <Toggle
              label="Automatically close appointment when all services are resolved"
              description="When off, authorized staff explicitly close the appointment."
              checked={settings.auto_close_when_services_resolved}
              onChange={(v) => change("auto_close_when_services_resolved", v)}
            />
            <Toggle
              label="Enable automatic reminders"
              description="Delivery requires a configured notification provider."
              checked={settings.reminders_enabled}
              onChange={(v) => change("reminders_enabled", v)}
            />
          </Group>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
            <p className="text-xs text-slate-500">
              Changes guide future actions; existing appointments are not
              rewritten.
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                className={secondary}
                onClick={() => setSettings(initial)}
                disabled={busy}
              >
                Discard changes
              </button>
              <button
                type="submit"
                className={primary}
                disabled={busy || !response || (!organizationDefaults && !response.branch_overrides_allowed)}
              >
                {busy ? "Saving…" : organizationDefaults ? "Save organization defaults" : "Save branch settings"}
              </button>
            </div>
          </div>
          </fieldset>
        </form>
      )}
    </section>
  );
}
function Group({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="space-y-4">
      <div className="border-b border-slate-100 pb-3">
        <h4 className="font-bold text-slate-900">{title}</h4>
        <p className="mt-1 text-sm text-slate-500">{description}</p>
      </div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}
function Toggle({
  label,
  description,
  checked,
  onChange,
}: {
  label: string;
  description?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-slate-100 p-3">
      <span>
        <span className="block text-sm font-semibold text-slate-800">
          {label}
        </span>
        {description && (
          <span className="mt-1 block text-xs text-slate-500">
            {description}
          </span>
        )}
      </span>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1 h-4 w-4 accent-indigo-700"
      />
    </label>
  );
}
function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: [string, string][];
  onChange: (v: string) => void;
}) {
  return (
    <label className="block text-sm font-semibold text-slate-700">
      {label}
      <select
        className={input}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </select>
    </label>
  );
}
function NumberField({
  label,
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (v: number) => void;
}) {
  return (
    <label className="block text-sm font-semibold text-slate-700">
      {label}
      <input
        type="number"
        className={input}
        value={value}
        min={min}
        max={max}
        onChange={(e) =>
          onChange(Math.max(min, Math.min(max, Number(e.target.value) || min)))
        }
      />
    </label>
  );
}
