import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { useAuth } from "../auth/AuthContext";
import {
  apiRequest,
  createConfigRole,
  getConfigRolePermissions,
  listConfigPermissions,
  saveConfigRolePermissions,
  setConfigRoleStatus,
  updateConfigRole,
  type ConfigPermission,
  type ConfigRole,
} from "../../lib/api";

const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const primary =
  "rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50";
const secondary =
  "rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50";

type RoleForm = { code: string; name: string; description: string };
const emptyRole: RoleForm = { code: "", name: "", description: "" };

export default function RolesPermissionsPage({ organizationGrants }: { organizationGrants: string[] }) {
  const canManage = organizationGrants.includes("ROLE_MANAGE");
  const canCompose = organizationGrants.includes("ROLE_PERMISSION_MANAGE");
  const { session } = useAuth();
  const token = session?.access_token ?? "";
  const [roles, setRoles] = useState<ConfigRole[]>([]);
  const [permissions, setPermissions] = useState<ConfigPermission[]>([]);
  const [roleId, setRoleId] = useState("");
  const [loadedRoleId, setLoadedRoleId] = useState("");
  const [permissionIds, setPermissionIds] = useState<string[]>([]);
  const [openModules, setOpenModules] = useState<string[]>([]);
  const [roleForm, setRoleForm] = useState<RoleForm>(emptyRole);
  const [roleModalOpen, setRoleModalOpen] = useState(false);
  const [editingRoleId, setEditingRoleId] = useState<string | null>(null);
  const [roleStatus, setRoleStatus] = useState<"ACTIVE" | "INACTIVE">("ACTIVE");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [roleRows, permissionRows] = await Promise.all([
        apiRequest<ConfigRole[]>("/role-assignments/roles", { token }),
        listConfigPermissions(token),
      ]);
      setRoles(roleRows);
      setPermissions(permissionRows);
      setRoleId((current) =>
        current && roleRows.some((r) => r.id === current)
          ? current
          : (roleRows.find((r) => r.role_type === "CUSTOM")?.id ??
            roleRows[0]?.id ??
            ""),
      );
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load roles and permissions",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);

  const selectedRole = roles.find((role) => role.id === roleId) ?? null;
  const groupedPermissions = useMemo(() => {
    const groups = new Map<string, ConfigPermission[]>();
    for (const permission of permissions) {
      const module = permission.module?.trim() || "Other permissions";
      groups.set(module, [...(groups.get(module) ?? []), permission]);
    }
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [permissions]);

  useEffect(() => {
    if (selectedRole?.role_type === "CUSTOM") {
      setRoleForm({
        code: selectedRole.code,
        name: selectedRole.name,
        description: selectedRole.description ?? "",
      });
    }
  }, [
    selectedRole?.id,
    selectedRole?.name,
    selectedRole?.description,
    selectedRole?.role_type,
  ]);

  useEffect(() => {
    setLoadedRoleId("");
    setPermissionIds([]);
    if (!token || !selectedRole || selectedRole.role_type !== "CUSTOM") {
      setPermissionIds([]);
      return;
    }
    let current = true;
    getConfigRolePermissions(token, selectedRole.id)
      .then((rows) => {
        if (current) {
          setPermissionIds(rows.flatMap((row) => (row.id ? [row.id] : [])));
          setLoadedRoleId(selectedRole.id);
        }
      })
      .catch((e) => {
        if (current)
          setError(
            e instanceof Error ? e.message : "Unable to load role permissions",
          );
      });
    return () => {
      current = false;
    };
  }, [token, selectedRole?.id, selectedRole?.role_type]);

  function openCreateRole() {
    setEditingRoleId(null);
    setRoleForm(emptyRole);
    setRoleStatus("ACTIVE");
    setRoleModalOpen(true);
    setError("");
    setNotice("");
  }
  function openEditRole(role: ConfigRole) {
    if (role.role_type !== "CUSTOM") return;
    setEditingRoleId(role.id);
    setRoleForm({
      code: role.code,
      name: role.name,
      description: role.description ?? "",
    });
    setRoleStatus(role.status === "ACTIVE" ? "ACTIVE" : "INACTIVE");
    setRoleModalOpen(true);
    setError("");
    setNotice("");
  }
  async function saveRole(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (editingRoleId) {
        const current = roles.find((role) => role.id === editingRoleId);
        await updateConfigRole(token, editingRoleId, {
          name: roleForm.name.trim(),
          description: roleForm.description || null,
        });
        if (current && current.status !== roleStatus)
          await setConfigRoleStatus(token, editingRoleId, roleStatus);
        setRoleModalOpen(false);
        await load();
        setRoleId(editingRoleId);
        setNotice("Role updated.");
      } else {
        const role = await createConfigRole(token, {
          code: roleForm.code.trim().toUpperCase(),
          name: roleForm.name.trim(),
          description: roleForm.description || null,
        });
        if (roleStatus === "INACTIVE")
          await setConfigRoleStatus(token, role.id, "INACTIVE");
        setRoleModalOpen(false);
        await load();
        setRoleId(role.id);
        setNotice("Custom role created. Configure its permissions below.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to save role");
    } finally {
      setBusy(false);
    }
  }
  async function savePermissions() {
    if (
      !token ||
      !selectedRole ||
      selectedRole.role_type !== "CUSTOM" ||
      selectedRole.status !== "ACTIVE" || loadedRoleId !== selectedRole.id || !canCompose
    )
      return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveConfigRolePermissions(token, selectedRole.id, permissionIds);
      setNotice("Permissions saved for this role.");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to save role permissions",
      );
    } finally {
      setBusy(false);
    }
  }
  function togglePermission(id: string) {
    setPermissionIds((current) =>
      current.includes(id)
        ? current.filter((value) => value !== id)
        : [...current, id],
    );
  }
  function toggleModule(module: string) {
    setOpenModules((current) =>
      current.includes(module)
        ? current.filter((value) => value !== module)
        : [...current, module],
    );
  }
  function toggleModulePermissions(rows: ConfigPermission[]) {
    const ids = rows.flatMap((row) =>
      row.registered && row.id ? [row.id] : [],
    );
    const allSelected =
      ids.length > 0 && ids.every((id) => permissionIds.includes(id));
    setPermissionIds((current) =>
      allSelected
        ? current.filter((id) => !ids.includes(id))
        : [...new Set([...current, ...ids])],
    );
  }

  const customRoles = roles.filter((role) => role.role_type === "CUSTOM");
  const systemRoles = roles.filter((role) => role.role_type !== "CUSTOM");
  const activeCustomRoles = customRoles.filter(
    (role) => role.status === "ACTIVE",
  ).length;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">
            Organization settings
          </p>
          <h2 className="mt-1 text-2xl font-bold text-slate-900">
            Roles &amp; Permissions
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
            Create organization roles, choose the permissions each role grants,
            and review protected system roles.
          </p>
        </div>
        {canManage && <button type="button" onClick={openCreateRole} className={primary}>
          ＋ Create custom role
        </button>}
      </header>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          <p className="font-semibold">Could not complete the request</p>
          <p className="mt-1">{error}</p>
        </div>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
        >
          {notice}
        </p>
      )}

      {roleModalOpen && (
        <div
          className="fixed inset-0 z-[70] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy)
              setRoleModalOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="role-modal-title"
            className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
          >
            <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-5">
              <div>
                <p className="text-xs font-bold uppercase tracking-[.12em] text-indigo-700">
                  Role management
                </p>
                <h3
                  id="role-modal-title"
                  className="mt-1 text-xl font-bold text-slate-900"
                >
                  {editingRoleId ? "Edit custom role" : "Create custom role"}
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Manage role details and activation in one place.
                </p>
              </div>
              <button
                type="button"
                aria-label="Close role editor"
                disabled={busy}
                onClick={() => setRoleModalOpen(false)}
                className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xl text-slate-500 hover:bg-slate-100"
              >
                ×
              </button>
            </header>
            <form onSubmit={saveRole} className="overflow-y-auto px-6 py-5">
              <div className="grid gap-5 md:grid-cols-2">
                <label className="text-sm font-medium text-slate-700">
                  Role name
                  <input
                    className={input}
                    required
                    maxLength={150}
                    autoFocus
                    value={roleForm.name}
                    onChange={(e) =>
                      setRoleForm((current) => ({
                        ...current,
                        name: e.target.value,
                      }))
                    }
                    placeholder="Receptionist"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  Role code
                  <input
                    className={`${input} ${editingRoleId ? "bg-slate-50" : ""}`}
                    required
                    maxLength={100}
                    readOnly={Boolean(editingRoleId)}
                    value={roleForm.code}
                    onChange={(e) =>
                      setRoleForm((current) => ({
                        ...current,
                        code: e.target.value
                          .toUpperCase()
                          .replace(/[^A-Z0-9_]/g, "_"),
                      }))
                    }
                    placeholder="RECEPTIONIST"
                  />
                  <span className="mt-1 block text-xs text-slate-500">
                    {editingRoleId
                      ? "Role codes are fixed after creation."
                      : "Use a unique code with letters, numbers and underscores."}
                  </span>
                </label>
                <label className="text-sm font-medium text-slate-700 md:col-span-2">
                  Description
                  <textarea
                    className={input}
                    rows={3}
                    value={roleForm.description}
                    onChange={(e) =>
                      setRoleForm((current) => ({
                        ...current,
                        description: e.target.value,
                      }))
                    }
                    placeholder="Describe the purpose and scope of this role."
                  />
                </label>
                <label className="flex items-center justify-between gap-4 rounded-xl border border-slate-200 p-4 md:col-span-2">
                  <span>
                    <span className="block text-sm font-semibold text-slate-800">
                      Role activation
                    </span>
                    <span className="mt-1 block text-xs text-slate-500">
                      Inactive roles cannot be assigned or used to grant access.
                    </span>
                  </span>
                  <input
                    type="checkbox"
                    className="h-5 w-5 accent-indigo-700"
                    checked={roleStatus === "ACTIVE"}
                    onChange={(e) =>
                      setRoleStatus(e.target.checked ? "ACTIVE" : "INACTIVE")
                    }
                  />
                </label>
              </div>
              {error && (
                <p
                  role="alert"
                  className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
                >
                  {error}
                </p>
              )}
              <footer className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-4">
                <button
                  type="button"
                  className={secondary}
                  disabled={busy}
                  onClick={() => setRoleModalOpen(false)}
                >
                  Cancel
                </button>
                <button disabled={busy} className={primary}>
                  {busy
                    ? "Saving…"
                    : editingRoleId
                      ? "Save role"
                      : "Create role"}
                </button>
              </footer>
            </form>
          </section>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Total roles" value={roles.length} />
        <Stat label="Active custom roles" value={activeCustomRoles} />
        <Stat label="Available permissions" value={permissions.length} />
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(280px,.72fr)_minmax(0,1.7fr)]">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="mb-4">
            <h3 className="text-base font-bold text-slate-900">
              Role catalogue
            </h3>
            <p className="mt-1 text-sm text-slate-500">
              Select a role to review or edit its access.
            </p>
          </div>
          {loading ? (
            <p
              className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500"
              role="status"
            >
              Loading roles…
            </p>
          ) : (
            <>
              <div className="space-y-2">
                {customRoles.length ? (
                  customRoles.map((role) => (
                    <button
                      key={role.id}
                      type="button"
                      onClick={() => {
                        setRoleId(role.id);
                        setRoleForm({
                          code: role.code,
                          name: role.name,
                          description: role.description ?? "",
                        });
                        setNotice("");
                        setError("");
                      }}
                      className={`w-full rounded-xl border p-3 text-left transition ${roleId === role.id ? "border-violet-300 bg-violet-50 ring-1 ring-violet-100" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"}`}
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          {role.name}
                        </span>
                        <span
                          className={`rounded-full px-2 py-1 text-xs ${role.status === "ACTIVE" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}
                        >
                          {role.status}
                        </span>
                      </span>
                      <span className="mt-1 block text-xs text-slate-500">
                        {role.code}
                      </span>
                      {role.description && (
                        <span className="mt-2 block text-xs leading-5 text-slate-500">
                          {role.description}
                        </span>
                      )}
                    </button>
                  ))
                ) : (
                  <p className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">
                    No custom roles yet.
                  </p>
                )}
              </div>
              {systemRoles.length > 0 && (
                <div className="mt-6 border-t border-slate-100 pt-5">
                  <h4 className="text-sm font-bold text-slate-800">
                    Protected system roles
                  </h4>
                  <p className="mt-1 text-xs leading-5 text-slate-500">
                    These roles are system-managed and cannot be edited or
                    deactivated here.
                  </p>
                  <div className="mt-3 space-y-2">
                    {systemRoles.map((role) => (
                      <button
                        key={role.id}
                        type="button"
                        onClick={() => {
                          setRoleId(role.id);
                          setRoleForm({
                            code: role.code,
                            name: role.name,
                            description: role.description ?? "",
                          });
                          setError("");
                          setNotice("");
                        }}
                        className={`w-full rounded-xl border p-3 text-left ${roleId === role.id ? "border-violet-300 bg-violet-50" : "border-slate-200 bg-slate-50"}`}
                      >
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-800">
                            {role.name}
                          </span>
                          <span className="rounded-full bg-slate-200 px-2 py-1 text-xs text-slate-600">
                            Protected
                          </span>
                        </span>
                        <span className="mt-1 block text-xs text-slate-500">
                          {role.code} · {role.status}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </section>

        <section className="space-y-5">
          {selectedRole ? (
            <>
              <div className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                      {selectedRole.role_type === "CUSTOM"
                        ? "Custom role"
                        : "System role"}
                    </p>
                    <h3 className="mt-1 text-lg font-bold text-slate-900">
                      {selectedRole.name}
                    </h3>
                    <p className="mt-1 text-sm text-slate-500">
                      {selectedRole.code} · {selectedRole.status}
                    </p>
                    {selectedRole.description && (
                      <p className="mt-2 text-sm leading-5 text-slate-600">
                        {selectedRole.description}
                      </p>
                    )}
                  </div>
                  {selectedRole.role_type === "CUSTOM" && canManage ? (
                    <button
                      type="button"
                      onClick={() => openEditRole(selectedRole)}
                      className={secondary}
                    >
                      Edit role
                    </button>
                  ) : (
                    <span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600">
                      {selectedRole.role_type === "CUSTOM" ? "Read only" : "Protected"}
                    </span>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-base font-bold text-slate-900">
                      Module permissions
                    </h3>
                    <p className="mt-1 text-sm text-slate-500">
                      Expand a module to review or change its permissions.
                      Categories start collapsed.
                    </p>
                  </div>
                  <span className="rounded-full bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800">
                    {permissionIds.length} selected
                  </span>
                </div>
                {selectedRole.role_type !== "CUSTOM" ? (
                  <p className="mt-4 text-sm text-slate-500">
                    System role permissions are protected.
                  </p>
                ) : selectedRole.status !== "ACTIVE" ? (
                  <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
                    Activate this role before changing its permissions.
                  </p>
                ) : (
                  <>
                    <div className="mt-4 space-y-2">
                      {groupedPermissions.map(([module, rows]) => {
                        const open = openModules.includes(module);
                        const selectableIds = rows.flatMap((row) =>
                          row.registered && row.id ? [row.id] : [],
                        );
                        const selectedCount = selectableIds.filter((id) =>
                          permissionIds.includes(id),
                        ).length;
                        return (
                          <section
                            key={module}
                            className="overflow-hidden rounded-xl border border-slate-200"
                          >
                            <div className="flex items-center gap-2 bg-slate-50">
                              <button
                                type="button"
                                aria-expanded={open}
                                onClick={() => toggleModule(module)}
                                className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left"
                              >
                                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-white text-slate-500">
                                  {open ? "−" : "+"}
                                </span>
                                <span className="min-w-0 flex-1">
                                  <span className="block font-semibold text-slate-800">
                                    {module}
                                  </span>
                                  <span className="mt-0.5 block text-xs text-slate-500">
                                    {rows.length} permission
                                    {rows.length === 1 ? "" : "s"} ·{" "}
                                    {selectedCount} selected
                                  </span>
                                </span>
                              </button>
                              {open && canCompose && (
                                <button
                                  type="button"
                                  disabled={busy || loadedRoleId !== selectedRole.id || selectableIds.length === 0}
                                  onClick={() => toggleModulePermissions(rows)}
                                  className="mr-3 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-40"
                                >
                                  {selectedCount === selectableIds.length &&
                                  selectableIds.length > 0
                                    ? "Clear module"
                                    : "Select module"}
                                </button>
                              )}
                            </div>
                            {open && (
                              <div className="divide-y divide-slate-100 border-t border-slate-200">
                                {rows.map((permission) => (
                                  <div
                                    key={permission.code}
                                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                                  >
                                    <label
                                      className={`flex min-w-0 flex-1 gap-3 ${permission.registered ? "cursor-pointer" : "cursor-default"}`}
                                    >
                                      <input
                                        type="checkbox"
                                        className="mt-1 accent-indigo-700"
                                        disabled={
                                          !canCompose || loadedRoleId !== selectedRole.id || !permission.registered || busy
                                        }
                                        checked={Boolean(
                                          permission.id &&
                                          permissionIds.includes(permission.id),
                                        )}
                                        onChange={() =>
                                          permission.id &&
                                          togglePermission(permission.id)
                                        }
                                      />
                                      <span>
                                        <span className="block text-sm font-semibold text-slate-800">
                                          {permission.name}
                                        </span>
                                        <span className="mt-1 block text-xs text-slate-500">
                                          {permission.code}
                                          {permission.description
                                            ? ` · ${permission.description}`
                                            : ""}
                                        </span>
                                      </span>
                                    </label>
                                    {!permission.registered && (
                                      <span className="text-xs text-slate-500">
                                        Available after system provisioning
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}
                          </section>
                        );
                      })}
                    </div>
                    {canCompose && <div className="mt-5 flex justify-end border-t border-slate-100 pt-4">
                      <button
                        type="button"
                        disabled={busy || loadedRoleId !== selectedRole.id}
                        onClick={() => void savePermissions()}
                        className={primary}
                      >
                        {busy ? "Saving…" : "Save permissions"}
                      </button>
                    </div>}
                  </>
                )}
              </div>
            </>
          ) : (
            <section className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-indigo-50 text-xl text-indigo-700">
                ⚿
              </div>
              <h3 className="mt-4 font-bold text-slate-900">Select a role</h3>
              <p className="mt-1 text-sm text-slate-500">
                Choose a role from the catalogue to manage its permissions.
              </p>
            </section>
          )}
        </section>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
    </section>
  );
}
