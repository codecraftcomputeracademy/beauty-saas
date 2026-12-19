import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../../lib/api";
import SettingsFormDialog from "./SettingsFormDialog";

type Resource = {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  resource_type: string;
  description: string | null;
  status: string;
};
type Schedule = {
  id?: string;
  day_of_week: number;
  starts_at: string;
  ends_at: string;
};
const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800";
const primary =
  "rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50";
const secondary =
  "rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-50";
const blank = {
  code: "",
  name: "",
  resource_type: "ROOM",
  description: "",
  status: "ACTIVE",
};
export default function ResourcesSection({
  token,
  branchId,
}: {
  token: string;
  branchId: string;
}) {
  const [resources, setResources] = useState<Resource[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [form, setForm] = useState<typeof blank | null>(null);
  const [formError, setFormError] = useState("");
  const [editingId, setEditingId] = useState("");
  const [schedule, setSchedule] = useState<Schedule[] | null>(null);
  const [scheduleError, setScheduleError] = useState("");
  const [permissions, setPermissions] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const canManage = permissions.includes("RESOURCE_MANAGE");

  const load = useCallback(async () => {
    if (!token || !branchId) return;
    const [rows, access] = await Promise.all([
      apiRequest<Resource[]>(
        `/branch-operations/branches/${branchId}/resources`,
        { token },
      ),
      apiRequest<{ permission_codes: string[] }>("/users/me/access", { token }),
    ]);
    setResources(rows);
    setPermissions(access.permission_codes);
    setSelectedId((old) =>
      rows.some((row) => row.id === old)
        ? old
        : rows.find((row) => row.status === "ACTIVE")?.id || "",
    );
  }, [token, branchId]);
  useEffect(() => {
    void load().catch((e) =>
      setError(e instanceof Error ? e.message : "Unable to load resources"),
    );
  }, [load]);
  const selected = resources.find((item) => item.id === selectedId);
  function selectResource(id: string) {
    if (id === selectedId) return;
    setSelectedId(id);
    setSchedule(null);
    setScheduleError("");
    setNotice("");
  }
  useEffect(() => {
    if (!selectedId) return;
    let current = true;
    void apiRequest<Schedule[]>(
      `/branch-operations/branches/${branchId}/resources/${selectedId}/weekly-schedule`,
      { token },
    )
      .then((rows) => {
        if (current) setSchedule(rows);
      })
      .catch((e) => {
        if (current) setScheduleError(e instanceof Error ? e.message : "Unable to load resource availability");
      });
    return () => { current = false; };
  }, [token, branchId, selectedId]);

  function openResource(item?: Resource) {
    setFormError("");
    setEditingId(item?.id ?? "");
    setForm(item ? {
      code: item.code,
      name: item.name,
      resource_type: item.resource_type,
      description: item.description || "",
      status: item.status,
    } : blank);
  }
  async function saveResource(event: FormEvent) {
    event.preventDefault();
    if (!form || busy) return;
    setBusy(true);
    setFormError("");
    setError("");
    setNotice("");
    try {
      const row = await apiRequest<Resource>(
        editingId
          ? `/branch-operations/branches/${branchId}/resources/${editingId}`
          : `/branch-operations/branches/${branchId}/resources`,
        {
          method: editingId ? "PATCH" : "POST",
          token,
          body: form,
        },
      );
      setForm(null);
      setResources((rows) => editingId
        ? rows.map((item) => item.id === row.id ? row : item)
        : [...rows, row]);
      if (!editingId) selectResource(row.id);
      setNotice(editingId ? "Resource updated." : "Resource created.");
      try {
        await load();
      } catch (e) {
        setError(`Saved, but unable to refresh resources. ${e instanceof Error ? e.message : ""}`);
      }
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Unable to save resource");
    } finally {
      setBusy(false);
    }
  }
  function updateDay(day: number, patch: Partial<Schedule> | null) {
    setSchedule((old) =>
      !old ? null : patch === null
        ? old.filter((row) => row.day_of_week !== day)
        : old.some((row) => row.day_of_week === day)
          ? old.map((row) =>
              row.day_of_week === day ? { ...row, ...patch } : row,
            )
          : [
              ...old,
              {
                day_of_week: day,
                starts_at: "09:00",
                ends_at: "18:00",
                ...patch,
              },
            ].sort((a, b) => a.day_of_week - b.day_of_week),
    );
  }
  async function saveSchedule() {
    if (!selected || !schedule || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await apiRequest<Schedule[]>(
        `/branch-operations/branches/${branchId}/resources/${selected.id}/weekly-schedule`,
        {
          method: "PUT",
          token,
          body: schedule.map(({ day_of_week, starts_at, ends_at }) => ({
            day_of_week,
            starts_at,
            ends_at,
          })),
        },
      );
      setSchedule(saved);
      setNotice("Resource availability saved.");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to save resource availability",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-4">
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div className="border-b border-slate-100 p-5">
            <h3 className="font-bold text-slate-900">Rooms & resources</h3>
            <p className="mt-1 text-sm text-slate-500">
              Set up rooms, chairs, equipment and other bookable resources for
              this branch.
            </p>
          </div>
          <div className="max-h-[55dvh] divide-y divide-slate-100 overflow-y-auto">
            {resources.map((item) => (
              <div
                key={item.id}
                className={`flex items-center gap-3 border-l-4 p-4 ${selectedId === item.id ? "border-l-indigo-600 bg-indigo-50" : "border-l-transparent"}`}
              >
                <button
                  type="button"
                  aria-pressed={selectedId === item.id}
                  disabled={busy}
                  onClick={() => selectResource(item.id)}
                  className="min-w-0 flex-1 text-left wrap-anywhere"
                >
                  <strong className="block text-sm text-slate-900">
                    {item.name}
                  </strong>
                  <span className="text-xs text-slate-500">
                    {item.code} · {item.resource_type} · {item.status}
                  </span>
                </button>
                {canManage && (
                  <button
                    type="button"
                    className={secondary}
                    disabled={busy}
                    onClick={() => openResource(item)}
                  >
                    Edit
                  </button>
                )}
              </div>
            ))}
            {!resources.length && (
              <p className="p-6 text-sm text-slate-500">
                No rooms or resources configured for this branch.
              </p>
            )}
          </div>
          {canManage && (
            <div className="border-t border-slate-100 p-4">
              <button type="button" className={primary} disabled={busy}
                onClick={() => openResource()}>
                + Add Resource
              </button>
            </div>
          )}
          {canManage && form && (
            <SettingsFormDialog
              title={editingId ? "Edit Resource" : "Add Resource"}
              busy={busy}
              error={formError}
              onCancel={() => setForm(null)}
              onSubmit={saveResource}
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-sm font-medium">
                  Code
                  <input
                    className={input}
                    required
                    maxLength={50}
                    value={form.code}
                    onChange={(e) => setForm({ ...form, code: e.target.value })}
                  />
                </label>
                <label className="text-sm font-medium">
                  Name
                  <input
                    className={input}
                    required
                    maxLength={150}
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                  />
                </label>
                <label className="text-sm font-medium">
                  Type
                  <input
                    className={input}
                    required
                    maxLength={50}
                    value={form.resource_type}
                    onChange={(e) =>
                      setForm({ ...form, resource_type: e.target.value })
                    }
                    placeholder="ROOM, CHAIR, EQUIPMENT"
                  />
                </label>
                <label className="text-sm font-medium">
                  Status
                  <select
                    className={input}
                    value={form.status}
                    onChange={(e) =>
                      setForm({ ...form, status: e.target.value })
                    }
                  >
                    <option value="ACTIVE">Active</option>
                    <option value="INACTIVE">Inactive</option>
                  </select>
                </label>
              </div>
              <label className="block text-sm font-medium">
                Description
                <input
                  className={input}
                  maxLength={500}
                  value={form.description}
                  onChange={(e) =>
                    setForm({ ...form, description: e.target.value })
                  }
                />
              </label>
            </SettingsFormDialog>
          )}
        </section>
        <section className="min-w-0 space-y-4 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <div>
            <h3 className="font-bold text-slate-900">Weekly availability</h3>
            <p className="mt-1 text-sm text-slate-500">
              {selected
                ? `Set when ${selected.name} can be booked. Appointment checks use this schedule.`
                : "Select a resource to configure its availability."}
            </p>
          </div>
          {selected && !schedule && (
            scheduleError
              ? <p role="alert" className="text-sm text-red-700">{scheduleError}</p>
              : <p className="text-sm text-slate-500">Loading availability…</p>
          )}
          {selected && schedule && (
            <>
              <div className="space-y-2 overflow-x-auto">
                {days.map((label, day) => {
                  const row = schedule.find((item) => item.day_of_week === day);
                  return (
                    <div
                      key={day}
                      className="grid items-center gap-3 rounded-xl border border-slate-100 p-3 sm:min-w-[29rem] sm:grid-cols-[minmax(90px,1fr)_auto_1fr_1fr]"
                    >
                      <span className="text-sm font-semibold text-slate-800">
                        {label}
                      </span>
                      <label className="flex items-center gap-2 text-xs text-slate-600">
                        <input
                          type="checkbox"
                          checked={!row}
                          disabled={!canManage}
                          onChange={(e) =>
                            updateDay(day, e.target.checked ? null : {})
                          }
                        />{" "}
                        Off
                      </label>
                      <input
                        aria-label={`${label} resource opens`}
                        className={input}
                        type="time"
                        disabled={!row || !canManage}
                        value={row?.starts_at || ""}
                        onChange={(e) =>
                          row && updateDay(day, { starts_at: e.target.value })
                        }
                      />
                      <input
                        aria-label={`${label} resource closes`}
                        className={input}
                        type="time"
                        disabled={!row || !canManage}
                        value={row?.ends_at || ""}
                        onChange={(e) =>
                          row && updateDay(day, { ends_at: e.target.value })
                        }
                      />
                    </div>
                  );
                })}
              </div>
              {canManage && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    className={primary}
                    disabled={busy}
                    onClick={() => void saveSchedule()}
                  >
                    {busy ? "Saving…" : "Save availability"}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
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
    </div>
  );
}
