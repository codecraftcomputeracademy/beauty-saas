import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import {
  ApiRequestError,
  createBranchHoliday,
  getBranchBusinessHours,
  listAccessibleOperationBranches,
  listBranchHolidays,
  saveBranchBusinessHours,
  setBranchHolidayStatus,
  updateBranchHoliday,
  type BranchBusinessHour,
  type BranchHoliday,
  type BranchOperationsBranch,
} from "../../lib/api";
import AppointmentSettingsSection from "./AppointmentSettingsSection";
import ResourcesSection from "./ResourcesSection";
import SettingsFormDialog from "./SettingsFormDialog";
import BillingSettingsSection from "./BillingSettingsSection";
const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const primary =
  "rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50";
const timeInput =
  "block w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm focus:border-indigo-500 disabled:bg-slate-50 disabled:text-slate-400";
const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const errorMessage = (e: unknown) =>
  e instanceof ApiRequestError
    ? e.message
    : e instanceof Error
      ? e.message
      : "Something went wrong.";
const blankHoliday = { holiday_date: "", name: "", reason: "" };
export default function BranchOperationsPage({
  initialSection = "hours",
  appointmentActionAllowed,
}: {
  appointmentActionAllowed: (code: string, branch: string) => boolean;
  initialSection?: "hours" | "holidays" | "appointments" | "resources" | "billing";
}) {
  const { session } = useAuth();
  const token = session?.access_token;
  const [branches, setBranches] = useState<BranchOperationsBranch[]>([]);
  const [branchId, setBranchId] = useState("");
  const [policyRevision, setPolicyRevision] = useState(0);
  const [hours, setHours] = useState<BranchBusinessHour[]>([]);
  const [holidays, setHolidays] = useState<BranchHoliday[]>([]);
  const [holidayForm, setHolidayForm] = useState<typeof blankHoliday | null>(null);
  const [holidayError, setHolidayError] = useState("");
  const [editingHolidayId, setEditingHolidayId] = useState("");
  const [section, setSection] = useState<
    "hours" | "holidays" | "appointments" | "resources" | "billing"
  >(initialSection);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const loadBranches = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const accessible = await listAccessibleOperationBranches(token);
      const rows = accessible.filter(branch => initialSection === "billing"
        ? appointmentActionAllowed("BILLING_POLICY_MANAGE",branch.id)
        : initialSection === "resources"
          ? appointmentActionAllowed("RESOURCE_VIEW",branch.id)||appointmentActionAllowed("RESOURCE_MANAGE",branch.id)
          : initialSection === "appointments" ? appointmentActionAllowed("APPOINTMENT_VIEW",branch.id)
          : appointmentActionAllowed("BRANCH_SCHEDULE_VIEW",branch.id));
      setBranches(rows);
      setBranchId((old) =>
        rows.some((x) => x.id === old) ? old : (rows[0]?.id ?? ""),
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, [token, initialSection, appointmentActionAllowed]);
  const loadBranchData = useCallback(async () => {
    if (!token || !branchId || (section === "resources" || section === "appointments" || section === "billing")) {
      setHours([]);
      setHolidays([]);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [h, hol] = await Promise.all([
        getBranchBusinessHours(token, branchId),
        listBranchHolidays(token, branchId),
      ]);
      setHours(h);
      setHolidays(hol);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, [token, branchId, section]);
  useEffect(() => {
    void loadBranches();
  }, [loadBranches]);
  useEffect(() => {
    void loadBranchData();
  }, [loadBranchData]);
  useEffect(() => setSection(initialSection), [initialSection]);
  function showScheduleSection(next: "hours" | "holidays" | "resources") {
    if (next !== section) setNotice("");
    setSection(next);
  }
  function updateHour(day: number, patch: Partial<BranchBusinessHour>) {
    setHours((old) =>
      old.map((row) =>
        row.day_of_week === day
          ? {
              ...row,
              ...patch,
              ...(patch.is_closed
                ? { opens_at: null, closes_at: null }
                : patch.is_closed === false
                  ? { opens_at: "09:00", closes_at: "18:00" }
                  : {}),
            }
          : row,
      ),
    );
  }
  async function saveHours() {
    if (!token || !branchId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setHours(await saveBranchBusinessHours(token, branchId, hours));
      setNotice("Operating hours saved successfully.");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  function openHoliday(item?: BranchHoliday) {
    setHolidayError("");
    setEditingHolidayId(item?.id ?? "");
    setHolidayForm(item ? {
      holiday_date: item.holiday_date,
      name: item.name,
      reason: item.reason ?? "",
    } : blankHoliday);
  }
  async function saveHoliday(event: FormEvent) {
    event.preventDefault();
    if (!token || !branchId || !holidayForm || busy) return;
    setBusy(true);
    setHolidayError("");
    setError("");
    setNotice("");
    try {
      const saved = editingHolidayId
        ? await updateBranchHoliday(token, branchId, editingHolidayId, holidayForm)
        : await createBranchHoliday(token, branchId, holidayForm);
      setHolidayForm(null);
      setHolidays((rows) => [saved, ...rows.filter((item) => item.id !== saved.id)]
        .sort((a, b) => b.holiday_date.localeCompare(a.holiday_date)));
      setNotice(editingHolidayId ? "Holiday updated." : "Holiday or closure added.");
      try {
        setHolidays(await listBranchHolidays(token, branchId));
      } catch (e) {
        setError(`Saved, but unable to refresh holidays. ${errorMessage(e)}`);
      }
    } catch (e) {
      setHolidayError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function toggleHoliday(item: BranchHoliday) {
    if (!token || !branchId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await setBranchHolidayStatus(
        token,
        branchId,
        item.id,
        item.status ? "INACTIVE" : "ACTIVE",
      );
      await loadBranchData();
      setNotice("Holiday status updated.");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const activeBranch = branches.find((x) => x.id === branchId);
  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-bold uppercase tracking-[.14em] text-indigo-700">
          Branch administration
        </p>
        <h2 className="mt-1 text-2xl font-bold text-slate-900">
          Branch Settings
        </h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
          Manage operating hours, holidays, closures and appointment behavior
          for the branch you administer. All changes are scoped to your
          authorised branch.
        </p>
      </header>
      {error && (
        <p
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
        >
          {notice}
        </p>
      )}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
        <label className="block max-w-xl text-sm font-semibold text-slate-700">
          Branch
          <select
            className={input}
            value={branchId}
            onChange={(e) => {
              setNotice("");
              setBranchId(e.target.value);
            }}
            disabled={branches.length < 2 || (section === "holidays" && busy)}
          >
            <option value="">Select authorised branch</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.code})
              </option>
            ))}
          </select>
        </label>
        {activeBranch && (
          <p className="mt-2 text-xs text-slate-500">
            Time zone: {activeBranch.timezone}
          </p>
        )}
      </section>
      {!loading && !branches.length && !error && (
        <section className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
          <strong>No branch assigned.</strong>
          <p className="mt-1">
            Ask the Organisation Administrator to assign your user the Branch
            Admin role for a branch and grant the branch schedule permissions.
          </p>
        </section>
      )}
      {branches.length > 0 && (
        <>
          <div
            className="flex flex-wrap gap-2"
            role="tablist"
            aria-label="Branch configuration sections"
          >
            {appointmentActionAllowed("BRANCH_SCHEDULE_VIEW",branchId)&&<button
              role="tab"
              aria-selected={section === "hours"}
              onClick={() => showScheduleSection("hours")}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold ${section === "hours" ? "bg-indigo-700 text-white" : "border border-slate-200 bg-white text-slate-700"}`}
            >
              Operating Hours & Weekly Offs
            </button>}
            {appointmentActionAllowed("BRANCH_SCHEDULE_VIEW",branchId)&&<button
              role="tab"
              aria-selected={section === "holidays"}
              onClick={() => showScheduleSection("holidays")}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold ${section === "holidays" ? "bg-indigo-700 text-white" : "border border-slate-200 bg-white text-slate-700"}`}
            >
              Holidays & Closures
            </button>}
            {appointmentActionAllowed("APPOINTMENT_VIEW", branchId) && <button
              role="tab"
              aria-selected={section === "appointments"}
              onClick={() => setSection("appointments")}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold ${section === "appointments" ? "bg-indigo-700 text-white" : "border border-slate-200 bg-white text-slate-700"}`}
            >
              Appointment Settings
            </button>}
            {(appointmentActionAllowed("RESOURCE_VIEW",branchId)||appointmentActionAllowed("RESOURCE_MANAGE",branchId))&&<button
              role="tab"
              aria-selected={section === "resources"}
              onClick={() => showScheduleSection("resources")}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold ${section === "resources" ? "bg-indigo-700 text-white" : "border border-slate-200 bg-white text-slate-700"}`}
            >
              Rooms & Resources
            </button>}
            {appointmentActionAllowed("BILLING_POLICY_MANAGE",branchId)&&<button role="tab" aria-selected={section==="billing"} onClick={()=>setSection("billing")} className={section==="billing"?primary:"rounded-xl border bg-white px-4 py-2.5 text-sm"}>Billing policies</button>}
          </div>
          {section === "billing" && appointmentActionAllowed("BILLING_POLICY_MANAGE",branchId) && <BillingSettingsSection key={branchId} branchId={branchId}/>}
          {section === "hours" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
              <h3 className="text-lg font-bold text-slate-900">
                Weekly schedule
              </h3>
              <p className="mt-1 mb-5 text-sm text-slate-500">
                One opening interval per day. Multiple intervals and overnight
                hours are not supported by the current data model.
              </p>
              {loading ? (
                <p className="py-8 text-sm text-slate-500">Loading schedule…</p>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table aria-label="Weekly schedule" className="w-full min-w-[34rem] table-fixed text-left text-sm">
                    <thead className="bg-slate-50 text-xs font-semibold text-slate-600">
                      <tr>
                        <th scope="col" className="w-32 px-3 py-2">Day</th>
                        <th scope="col" className="px-2 py-2">Opens At</th>
                        <th scope="col" className="px-2 py-2">Closes At</th>
                        <th scope="col" className="w-24 px-2 py-2 text-center">Weekly Off</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {days.map((label, day) => {
                        const row = hours.find((x) => x.day_of_week === day);
                        if (!row) return null;
                        return (
                          <tr key={day}>
                            <th scope="row" className="px-3 py-1.5 font-semibold text-slate-800">{label}</th>
                            <td className="px-2 py-1.5">
                              <input
                                aria-label={`${label} opening time`}
                                type="time"
                                disabled={row.is_closed}
                                value={row.opens_at ?? ""}
                                onChange={(e) => updateHour(day, { opens_at: e.target.value || null })}
                                className={timeInput}
                              />
                            </td>
                            <td className="px-2 py-1.5">
                              <input
                                aria-label={`${label} closing time`}
                                type="time"
                                disabled={row.is_closed}
                                value={row.closes_at ?? ""}
                                onChange={(e) => updateHour(day, { closes_at: e.target.value || null })}
                                className={timeInput}
                              />
                            </td>
                            <td className="px-2 py-1.5 text-center">
                              <input
                                aria-label={`${label} weekly off`}
                                type="checkbox"
                                checked={row.is_closed}
                                onChange={(e) => updateHour(day, { is_closed: e.target.checked })}
                                className="h-4 w-4 align-middle accent-indigo-700"
                              />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="mt-5 flex justify-end">
                <button
                  className={primary}
                  disabled={busy || loading || !hours.length}
                  onClick={() => void saveHours()}
                >
                  {busy ? "Saving…" : "Save operating hours"}
                </button>
              </div>
            </section>
          )}
          {section === "holidays" && (
            <>
              {holidayForm && (
                <SettingsFormDialog
                  title={editingHolidayId ? "Edit Holiday/Closure" : "Add Holiday/Closure"}
                  busy={busy}
                  error={holidayError}
                  onCancel={() => setHolidayForm(null)}
                  onSubmit={saveHoliday}
                >
                  <label className="block text-sm font-medium text-slate-700">
                    Date
                    <input
                      required
                      type="date"
                      value={holidayForm.holiday_date}
                      onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })}
                      className={input}
                    />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">
                    Name
                    <input
                      required
                      maxLength={100}
                      value={holidayForm.name}
                      onChange={(e) => setHolidayForm({ ...holidayForm, name: e.target.value })}
                      className={input}
                      placeholder="e.g. Diwali closure"
                    />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">
                    Reason / notes
                    <textarea
                      value={holidayForm.reason}
                      onChange={(e) => setHolidayForm({ ...holidayForm, reason: e.target.value })}
                      className={input}
                      rows={3}
                    />
                  </label>
                </SettingsFormDialog>
              )}
              <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-lg font-bold text-slate-900">
                    Branch holidays & closures
                  </h3>
                  <button type="button" className={primary} disabled={busy || loading || !branchId}
                    onClick={() => openHoliday()}>
                    + Add Holiday/Closure
                  </button>
                </div>
                {loading ? (
                  <p className="py-8 text-sm text-slate-500">
                    Loading holidays…
                  </p>
                ) : holidays.length === 0 ? (
                  <p className="mt-4 rounded-xl border border-dashed border-slate-300 p-5 text-sm text-slate-500">
                    No holidays or closures configured for this branch.
                  </p>
                ) : (
                  <div className="mt-3 divide-y divide-slate-100">
                    {holidays.map((item) => (
                      <div
                        key={item.id}
                        className="flex flex-wrap items-start justify-between gap-3 py-4"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <p className="font-semibold text-slate-800">
                              {item.name}
                            </p>
                            <span
                              className={`rounded-full px-2 py-0.5 text-xs font-semibold ${item.status ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}
                            >
                              {item.status ? "Active" : "Inactive"}
                            </span>
                          </div>
                          <p className="mt-1 text-sm text-slate-500">
                            {item.holiday_date}
                          </p>
                          {item.reason && (
                            <p className="mt-1 text-sm text-slate-500">
                              {item.reason}
                            </p>
                          )}
                        </div>
                        <div className="flex gap-2">
                          <button
                            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold"
                            disabled={busy}
                            onClick={() => openHoliday(item)}
                          >
                            Edit
                          </button>
                          <button
                            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold"
                            disabled={busy}
                            onClick={() => void toggleHoliday(item)}
                          >
                            {item.status ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          )}
          {section === "appointments" && token && appointmentActionAllowed("APPOINTMENT_VIEW", branchId) && (
            <div className="space-y-4">
              {appointmentActionAllowed("APPOINTMENT_POLICY_MANAGE", "") && <details className="rounded-2xl border border-slate-200 bg-white p-4">
                <summary className="cursor-pointer font-semibold text-slate-900">Organization appointment defaults</summary>
                <AppointmentSettingsSection token={token} branchId="" organizationDefaults onSaved={() => setPolicyRevision(value => value + 1)} />
              </details>}
              <AppointmentSettingsSection key={policyRevision} token={token} branchId={branchId} readOnly={!appointmentActionAllowed("APPOINTMENT_POLICY_MANAGE", branchId)} />
            </div>
          )}
          {section === "resources" && token && (
            <ResourcesSection key={branchId} token={token} branchId={branchId} />
          )}
        </>
      )}
    </div>
  );
}
