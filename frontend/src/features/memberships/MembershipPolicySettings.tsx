import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../../lib/api";

type Value = string | number | boolean;
type Values = Record<string, Value>;
type Field = { key: string; category: string; label: string; help: string; type: "boolean" | "select" | "number"; min?: number; max?: number; step?: string; options?: { value: string; label: string }[] };
type Policy = { revision: number; organization_revision: number; values: Values; organization_values: Values; overrides: Values; overridable_keys: string[]; suppressed_overrides: string[]; catalog: Field[]; invariants: string[]; can_edit: boolean };
type Context = { organization_access: boolean; organization_can_edit: boolean; branches: { id: string; name: string; currency_code: string }[] };
type History = { has_more: boolean; items: { id: string; revision: number; organization_revision: number; values: Values; override_grants: Record<string, number>; reason: string; actor_user_id: string; created_at: string }[] };
const input = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm disabled:bg-slate-100 disabled:text-slate-600";
const button = "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold disabled:opacity-50";
const primary = "rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50";
const message = (error: unknown) => error instanceof Error ? error.message : "Unable to load policies.";

export default function MembershipPolicySettings({ branchMode = false }: { branchMode?: boolean }) {
  const { session } = useAuth();
  const token = session?.access_token || "";
  const [context, setContext] = useState<Context | null>(null);
  const [branch, setBranch] = useState("");
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [values, setValues] = useState<Values>({});
  const [allowed, setAllowed] = useState<string[]>([]);
  const [overrides, setOverrides] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [dirty, setDirty] = useState(false);
  const [history, setHistory] = useState<History | null>(null);
  const [historyOffset, setHistoryOffset] = useState(0);
  const sequence = useRef(0);
  const historySequence = useRef(0);
  const query = branchMode ? "?branch_id=" + encodeURIComponent(branch) : "";
  const apply = useCallback((data: Policy) => {
    setPolicy(data); setValues(data.values); setAllowed(data.overridable_keys);
    setOverrides(Object.keys(data.overrides)); setReason(""); setDirty(false);
  }, []);

  useEffect(() => {
    let current = true;
    setContext(null); setError(""); setLoading(true);
    apiRequest<Context>("/memberships/policies/context", { token }).then(data => {
      if (!current) return;
      setContext(data);
      if (branchMode) setBranch(data.branches[0]?.id || "");
      if ((!branchMode && !data.organization_access) || (branchMode && !data.branches.length)) {
        setError("No policy access is available for this scope."); setLoading(false);
      }
    }).catch(e => { if (current) { setError(message(e)); setLoading(false); } });
    return () => { current = false; };
  }, [token, branchMode]);

  const reload = useCallback(async () => {
    if (!context || (branchMode ? !branch : !context.organization_access)) return;
    const current = ++sequence.current;
    ++historySequence.current;
    setPolicy(null); setLoading(true); setBusy(false); setHistory(null); setHistoryOffset(0); setError("");
    try {
      const data = await apiRequest<Policy>("/memberships/policies" + query, { token });
      if (current === sequence.current) apply(data);
    } catch (e) { if (current === sequence.current) setError(message(e)); }
    finally { if (current === sequence.current) setLoading(false); }
  }, [token, context, branchMode, branch, query, apply]);
  useEffect(() => { void reload(); return () => { ++sequence.current; ++historySequence.current; }; }, [reload]);
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);
  const discard = () => !dirty || window.confirm("Discard unsaved policy changes?");
  const change = (key: string, value: Value) => { setValues(old => ({ ...old, [key]: value })); setDirty(true); setNotice(""); };
  function toggle(key: string, enabled: boolean, organization: boolean) {
    const setter = organization ? setAllowed : setOverrides;
    setter(old => enabled ? [...old.filter(item => item !== key), key] : old.filter(item => item !== key));
    if (!organization && !enabled && policy) setValues(old => ({ ...old, [key]: policy.organization_values[key] }));
    setDirty(true); setNotice("");
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!policy?.can_edit || busy) return;
    const current = sequence.current;
    setBusy(true); setError(""); setNotice("");
    const payload = {
      expected_revision: policy.revision,
      expected_organization_revision: policy.organization_revision,
      values: branchMode ? Object.fromEntries(overrides.map(key => [key, values[key]])) : values,
      ...(branchMode ? {} : { overridable_keys: allowed }),
      reason,
    };
    try {
      const data = await apiRequest<Policy>("/memberships/policies" + query, { token, method: "PUT", body: payload });
      if (current !== sequence.current) return;
      apply(data); setHistory(null); setHistoryOffset(0);
      setNotice("Policy revision " + data.revision + " saved. Existing purchases retain their original terms.");
    } catch (e) { if (current === sequence.current) setError(message(e)); }
    finally { if (current === sequence.current) setBusy(false); }
  }
  async function loadHistory(offset = 0) {
    const current = ++historySequence.current;
    setBusy(true); setError("");
    try {
      const result = await apiRequest<History>("/memberships/policies/history" + (query || "?") + (query ? "&" : "") + "offset=" + offset, { token });
      if (current === historySequence.current) { setHistory(result); setHistoryOffset(offset); }
    } catch (e) { if (current === historySequence.current) setError(message(e)); }
    finally { if (current === historySequence.current) setBusy(false); }
  }
  const groups = policy ? [...new Set(policy.catalog.map(field => field.category))] : [];
  const labelFor = (key: string, value: Value) => {
    const field = policy?.catalog.find(item => item.key === key);
    if (typeof value === "boolean") return value ? "Yes" : "No";
    return field?.options?.find(option => option.value === value)?.label || String(value);
  };
  return <div className="space-y-5">
    <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h2 className="text-xl font-bold text-slate-900">{branchMode ? "Branch membership policies" : "Membership & package policies"}</h2>
          <p className="mt-1 text-sm text-slate-600">{branchMode ? "Inherit organization defaults or override settings the organization permits." : "Set organization defaults and choose which settings branches may override."}</p></div>
        <button className={button} type="button" disabled={busy || loading} onClick={() => { if (discard()) void reload(); }}>Reload policies</button>
      </div>
      {branchMode && context && <label className="mt-4 flex max-w-xl items-center gap-3 text-sm font-semibold">Branch
        <select aria-label="Policy branch" className={input} value={branch} disabled={busy} onChange={e => { if (discard()) { setBranch(e.target.value); setDirty(false); setNotice(""); } }}>
          {context.branches.map(item => <option key={item.id} value={item.id}>{item.name} · {item.currency_code}</option>)}
        </select></label>}
      {policy && <p className="mt-3 text-xs text-slate-500">Organization revision {policy.organization_revision}{branchMode ? " · Branch revision " + policy.revision : ""} · {policy.can_edit ? "Authorized policy editor" : "Read-only access"}</p>}
    </section>
    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
    {notice && <div role="status" className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900">{notice}</div>}
    {loading && <p role="status">Loading policy settings…</p>}
    {policy && <form onSubmit={save} className="space-y-4">
      {policy.suppressed_overrides.length > 0 && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Some previous overrides are no longer authorized. Organization values apply until an allowed override is explicitly reviewed and saved again.</p>}
      {groups.map((group, index) => <details key={group} open={index === 0} className="rounded-xl border border-slate-200 bg-white">
        <summary className="cursor-pointer px-5 py-4 font-semibold text-slate-900">{group}</summary>
        <div className="divide-y divide-slate-100 px-5">
          {policy.catalog.filter(field => field.category === group).map(field => {
            const enabled = !branchMode || overrides.includes(field.key);
            const permitted = !branchMode || allowed.includes(field.key);
            const disabled = busy || !policy.can_edit || !enabled || !permitted;
            const id = "policy-" + field.key;
            return <div key={field.key} className="grid gap-3 py-4 lg:grid-cols-[minmax(0,1fr)_minmax(220px,0.7fr)]">
              <div><label htmlFor={id} className="text-sm font-semibold text-slate-900">{field.label}</label><p id={id + "-help"} className="mt-1 text-sm text-slate-500">{field.help}</p>
                {branchMode && <p className="mt-1 text-xs text-slate-500">Organization default: {labelFor(field.key, policy.organization_values[field.key])}</p>}
              </div>
              <div className="space-y-2">
                {field.type === "boolean" ? <label className="flex min-h-11 items-center gap-3 text-sm">
                  <input id={id} aria-describedby={id + "-help"} type="checkbox" disabled={disabled} checked={values[field.key] === true} onChange={e => change(field.key, e.target.checked)} />{values[field.key] === true ? "Enabled" : "Disabled"}
                </label> : field.type === "select" ? <select id={id} className={input} aria-describedby={id + "-help"} disabled={disabled} value={String(values[field.key])} onChange={e => change(field.key, e.target.value)}>
                  {field.options?.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
                </select> : <input id={id} className={input} aria-describedby={id + "-help"} type="number" required min={field.min} max={field.max} step={field.step} disabled={disabled} value={String(values[field.key])}
                  onChange={e => change(field.key, field.step === "1" && e.target.value !== "" ? Number(e.target.value) : e.target.value)} />}
                <label className="flex items-start gap-2 text-xs text-slate-600">
                  <input className="mt-0.5" type="checkbox" aria-label={(branchMode ? "Override at branch: " : "Allow branch override: ") + field.label}
                    disabled={busy || !policy.can_edit || !permitted} checked={branchMode ? overrides.includes(field.key) : allowed.includes(field.key)}
                    onChange={e => toggle(field.key, e.target.checked, !branchMode)} />
                  {branchMode ? permitted ? "Override at this branch" : "Locked by the organization" : "Allow branch override"}
                </label>
              </div>
            </div>;
          })}
        </div>
      </details>)}
      <details className="rounded-xl border border-slate-200 bg-white px-5 py-4"><summary className="cursor-pointer font-semibold">Validity, renewals & retained terms</summary>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-600">{policy.invariants.map(rule => <li key={rule}>{rule}</li>)}</ul>
      </details>
      {policy.can_edit && <div className="rounded-xl border border-slate-200 bg-white p-5">
        <label className="block text-sm font-semibold" htmlFor="policy-reason">Reason for change</label>
        <textarea id="policy-reason" className={input + " mt-2"} required minLength={3} maxLength={500} rows={2} disabled={busy} value={reason} onChange={e => { setReason(e.target.value); setDirty(true); }} placeholder="Explain the policy decision for the audit history." />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-slate-500">Changes govern new purchases and renewals. Existing purchase terms stay intact.</p>
          <button className={primary} disabled={busy || !dirty}>{busy ? "Saving…" : "Save policies"}</button></div>
      </div>}
    </form>}
    {policy && <section className="rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="font-semibold">Policy change history</h3><button type="button" className={button} disabled={busy} onClick={() => void loadHistory(0)}>View history</button></div>
      {history && <div className="mt-4 max-h-96 space-y-3 overflow-auto">
        {history.items.length === 0 && <p className="text-sm text-slate-500">No saved revisions. Organization defaults currently apply.</p>}
        {history.items.map(item => <details className="rounded-lg border border-slate-200 p-3" key={item.id}>
          <summary className="cursor-pointer text-sm font-semibold">Revision {item.revision} · {new Date(item.created_at).toLocaleString()} · {item.reason}</summary>
          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">{Object.entries(item.values).map(([key, value]) => <div key={key}><dt className="text-slate-500">{policy.catalog.find(field => field.key === key)?.label || key}</dt><dd>{labelFor(key, value)}</dd></div>)}</dl>
          <p className="mt-3 text-xs text-slate-500">Actor: {item.actor_user_id} · Organization revision: {item.organization_revision}</p>
          <p className="mt-1 text-xs text-slate-500">{branchMode ? "Override settings recorded: " : "Branch overrides permitted: "}{Object.keys(item.override_grants).map(key => policy.catalog.find(field => field.key === key)?.label || key).join(", ") || "None"}</p>
        </details>)}
        <div className="flex gap-3"><button className={button} type="button" disabled={busy || historyOffset === 0} onClick={() => void loadHistory(Math.max(0, historyOffset - 25))}>Previous</button><button className={button} type="button" disabled={busy || !history.has_more} onClick={() => void loadHistory(historyOffset + 25)}>Next</button></div>
      </div>}
    </section>}
  </div>;
}
