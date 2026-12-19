import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../../lib/api";

type Kind = "MEMBERSHIP" | "PACKAGE";
type Branch = { id: string; name: string; currency_code: string };
type Service = { id: string; name: string; code: string };
type Component = { service_id: string; service_name?: string; service_code?: string; quantity: number; allocated_value: string };
type Definition = { kind: Kind; name: string; description: string; currency_code: string; validity_days: number; price: string; discount_percent: string; eligible_branch_ids: string[]; components: Component[]; eligible_branches?: { id: string; name: string }[] };
type Plan = { id: string; code: string; kind: Kind; status: string; revision: number; version_id: string; version_revision: number; definition: Definition; created_at: string; reason?: string };
type Context = { organization_access: boolean; can_manage: boolean; branches: Branch[] };
type Listing = { items: Plan[]; total: number; can_manage: boolean };
type Editor = { original: Plan | null; code: string; definition: Definition; reason: string };
const input = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm disabled:bg-slate-100";
const button = "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold disabled:opacity-50";
const primary = "rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50";
const panel = "rounded-xl border border-slate-200 bg-white p-4 sm:p-5";
const message = (error: unknown) => error instanceof Error ? error.message : "Unable to load plans.";
const money = (value: string, currency: string) => new Intl.NumberFormat(undefined, { style: "currency", currency }).format(Number(value));
const cents = (value: string) => { const [whole, fraction = ""] = value.split("."); return Number(whole || 0) * 100 + Number(fraction.padEnd(2, "0")); };

function payloadDefinition(definition: Definition) {
  return { kind: definition.kind, name: definition.name, description: definition.description,
    currency_code: definition.currency_code, validity_days: definition.validity_days, price: definition.price,
    discount_percent: definition.kind === "MEMBERSHIP" ? definition.discount_percent : "0",
    eligible_branch_ids: definition.eligible_branch_ids,
    components: definition.components.map(({ service_id, quantity, allocated_value }) => ({ service_id, quantity, allocated_value })) };
}

export default function BenefitPlansPage({ kind }: { kind: Kind }) {
  const { session } = useAuth();
  const token = session?.access_token || "";
  const [context, setContext] = useState<Context | null>(null);
  const [branch, setBranch] = useState("");
  const [search, setSearch] = useState("");
  const [archived, setArchived] = useState(false);
  const [offset, setOffset] = useState(0);
  const [listing, setListing] = useState<Listing | null>(null);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [accessRetry, setAccessRetry] = useState(0);
  const [serviceSearch, setServiceSearch] = useState("");
  const [serviceOffset, setServiceOffset] = useState(0);
  const [services, setServices] = useState<Service[]>([]);
  const [moreServices, setMoreServices] = useState(false);
  const [history, setHistory] = useState<{ items: Plan[]; has_more: boolean } | null>(null);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [historyPlan, setHistoryPlan] = useState<Plan | null>(null);
  const sequence = useRef(0);
  const historySequence = useRef(0);
  const editorTitle = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    setContext(null); setListing(null); setEditor(null); setError("");
    apiRequest<Context>("/memberships/plans/context", { token }).then(data => {
      if (active) { setContext(data); setBranch(data.organization_access ? "" : data.branches[0]?.id || ""); }
    }).catch(e => { if (active) setError(message(e)); });
    return () => { active = false; ++sequence.current; ++historySequence.current; };
  }, [token, accessRetry]);

  useEffect(() => {
    if (!context || (!context.organization_access && !branch)) return;
    const current = ++sequence.current;
    setListing(null); setError("");
    const timer = window.setTimeout(() => {
      const query = new URLSearchParams({ kind, search, offset: String(offset), include_archived: String(archived) });
      if (branch) query.set("branch_id", branch);
      apiRequest<Listing>("/memberships/plans?" + query, { token }).then(data => {
        if (current === sequence.current) setListing(data);
      }).catch(e => { if (current === sequence.current) setError(message(e)); });
    }, 200);
    return () => { window.clearTimeout(timer); ++sequence.current; };
  }, [token, context, branch, kind, search, archived, offset, reloadKey]);

  useEffect(() => {
    if (!editor || kind !== "PACKAGE") return;
    let active = true;
    setServices([]); setMoreServices(false);
    const timer = window.setTimeout(() => {
      apiRequest<{ services: Service[]; has_more: boolean }>("/memberships/plans/lookups?search=" + encodeURIComponent(serviceSearch) + "&offset=" + serviceOffset, { token })
        .then(data => { if (active) { setServices(data.services); setMoreServices(data.has_more); } })
        .catch(e => { if (active) setError(message(e)); });
    }, 200);
    return () => { active = false; window.clearTimeout(timer); };
  }, [token, !!editor, kind, serviceSearch, serviceOffset]);

  useEffect(() => { if (editor) editorTitle.current?.focus(); }, [!!editor]);
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);
  const discard = () => !dirty || window.confirm("Discard unsaved plan changes?");
  const change = (values: Partial<Definition>) => {
    setEditor(old => old ? { ...old, definition: { ...old.definition, ...values } } : old);
    setDirty(true); setNotice("");
  };
  function open(plan: Plan | null) {
    if (!context?.can_manage || !discard()) return;
    setEditor({ original: plan, code: plan?.code || "", reason: "", definition: plan ? structuredClone(plan.definition) :
      { kind, name: "", description: "", currency_code: context.branches[0]?.currency_code || "INR", validity_days: 90,
        price: "0", discount_percent: kind === "MEMBERSHIP" ? "10" : "0", eligible_branch_ids: [], components: [] } });
    setDirty(false); setError(""); setNotice(""); setHistory(null); setHistoryPlan(null); ++historySequence.current;
  }
  function close() { if (!busy && discard()) { setEditor(null); setDirty(false); setError(""); } }
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!editor || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const original = editor.original;
      const body = { definition: payloadDefinition(editor.definition), reason: editor.reason,
        ...(original ? { expected_revision: original.revision } : { code: editor.code }) };
      const saved = await apiRequest<Plan>("/memberships/plans" + (original ? "/" + original.id : ""), { token, method: original ? "PUT" : "POST", body });
      setEditor({ original: saved, code: saved.code, definition: saved.definition, reason: "" });
      setDirty(false); setNotice("Plan version " + saved.version_revision + " saved. Existing purchases retain their original terms.");
      setReloadKey(value => value + 1);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  async function statusChange() {
    if (!editor?.original || busy || dirty || editor.reason.trim().length < 3) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const status = editor.original.status === "ACTIVE" ? "ARCHIVED" : "ACTIVE";
      const saved = await apiRequest<Plan>("/memberships/plans/" + editor.original.id + "/status", { token, method: "PUT",
        body: { expected_revision: editor.original.revision, status, reason: editor.reason } });
      setEditor({ original: saved, code: saved.code, definition: saved.definition, reason: "" });
      setNotice(status === "ARCHIVED" ? "Plan archived. Published history and existing purchases are retained." : "Plan reactivated.");
      setReloadKey(value => value + 1);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  const loadHistory = useCallback(async (plan: Plan, pageOffset = 0) => {
    const current = ++historySequence.current;
    setHistoryPlan(plan); setHistory(null); setError("");
    try {
      const result = await apiRequest<{ items: Plan[]; has_more: boolean }>("/memberships/plans/" + plan.id + "/versions?offset=" + pageOffset, { token });
      if (current === historySequence.current) { setHistory(result); setHistoryOffset(pageOffset); }
    } catch (e) { if (current === historySequence.current) setError(message(e)); }
  }, [token]);

  const definition = editor?.definition;
  const allocation = definition?.components.reduce((sum, item) => sum + cents(item.allocated_value), 0) || 0;
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 ref={editorTitle} tabIndex={-1} className="text-xl font-bold text-slate-900">{editor ? (editor.original ? "Edit " : "Create ") + (kind === "MEMBERSHIP" ? "membership plan" : "service package") : kind === "MEMBERSHIP" ? "Membership plans" : "Service packages"}</h2>
        <p className="mt-1 text-sm text-slate-600">Prepare eligible branches, benefits and terms. Policy settings govern payment, cancellation and pauses.</p></div>
      {editor ? <button className={button} disabled={busy} onClick={close}>Back to plans</button> : context?.can_manage && <button className={primary} onClick={() => open(null)}>Create {kind === "MEMBERSHIP" ? "membership" : "package"}</button>}
    </div>
    {error && <div role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}{!context && <button className={button + " ml-3"} onClick={() => setAccessRetry(value => value + 1)}>Retry access</button>}</div>}
    {notice && <div role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}
    {editor && definition ? <form onSubmit={event => void save(event)} className="space-y-4">
      <fieldset disabled={busy} className={panel + " grid gap-4 sm:grid-cols-2 xl:grid-cols-4"}>
        <label className="text-sm font-semibold">Plan code<input className={input} required pattern="[A-Z0-9_]{1,50}" maxLength={50} disabled={!!editor.original} value={editor.code} onChange={event => { setEditor({ ...editor, code: event.target.value.toUpperCase() }); setDirty(true); }}/></label>
        <label className="text-sm font-semibold sm:col-span-2">Plan name<input className={input} required minLength={2} maxLength={150} value={definition.name} onChange={event => change({ name: event.target.value })}/></label>
        <label className="text-sm font-semibold">Validity (days)<input className={input} required type="number" min={1} max={3650} step={1} value={definition.validity_days} onChange={event => change({ validity_days: Number(event.target.value) })}/></label>
        <label className="text-sm font-semibold">Currency<select aria-label="Currency" className={input} value={definition.currency_code} onChange={event => change({ currency_code: event.target.value, eligible_branch_ids: [] })}>
          {[...new Set([definition.currency_code, ...(context?.branches.map(item => item.currency_code) || [])])].map(currency => <option key={currency}>{currency}</option>)}</select></label>
        <label className="text-sm font-semibold">{kind === "MEMBERSHIP" ? "Membership price" : "Package price"}<input className={input} required type="number" min="0" max="9999999999.99" step="0.01" value={definition.price} onChange={event => change({ price: event.target.value })}/></label>
        {kind === "MEMBERSHIP" && <label className="text-sm font-semibold">Discount on all services (%)<input className={input} required type="number" min="0.01" max="100" step="0.01" value={definition.discount_percent} onChange={event => change({ discount_percent: event.target.value })}/></label>}
        <label className="text-sm font-semibold sm:col-span-2 xl:col-span-4">Description<textarea className={input} rows={2} maxLength={2000} value={definition.description} onChange={event => change({ description: event.target.value })}/></label>
      </fieldset>
      <fieldset disabled={busy} className={panel}><legend className="px-1 text-sm font-bold">Eligible branches</legend>
        <p className="mb-3 text-sm text-slate-600">Choose the branches where this plan may be sold and used. All must use {definition.currency_code}.</p>
        <div className="flex flex-wrap gap-3">{context?.branches.filter(item => item.currency_code === definition.currency_code).map(item => <label key={item.id} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm">
          <input type="checkbox" checked={definition.eligible_branch_ids.includes(item.id)} onChange={event => change({ eligible_branch_ids: event.target.checked ? [...definition.eligible_branch_ids, item.id] : definition.eligible_branch_ids.filter(id => id !== item.id) })}/>{item.name}</label>)}</div>
        {definition.eligible_branch_ids.filter(id => !context?.branches.some(item => item.id === id)).map(id => <label key={id} className="mt-3 flex items-center gap-2 text-sm text-amber-800">
          <input type="checkbox" checked onChange={() => change({ eligible_branch_ids: definition.eligible_branch_ids.filter(value => value !== id) })}/>
          {definition.eligible_branches?.find(item => item.id === id)?.name || id} (inactive — remove before publishing)</label>)}
        {definition.eligible_branch_ids.some(id => !context?.branches.some(item => item.id === id)) && <p className="mt-2 text-sm text-amber-800">This version includes an inactive branch. Select current branches before publishing.</p>}
      </fieldset>
      {kind === "PACKAGE" && <section className={panel + " space-y-3"}><h3 className="font-bold">Included services</h3>
        <p className="text-sm text-slate-600">Allocate the package price across services. Each allocated amount covers all visits in that row.</p>
        <label className="flex flex-wrap items-center gap-3 text-sm font-semibold">Find a service<input className={input + " max-w-lg"} placeholder="Search by name or code" value={serviceSearch} onChange={event => { setServiceSearch(event.target.value); setServiceOffset(0); }}/></label>
        <div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto">{services.map(service => <button key={service.id} type="button" className={button} disabled={busy || definition.components.some(item => item.service_id === service.id)} onClick={() => change({ components: [...definition.components, { service_id: service.id, service_name: service.name, service_code: service.code, quantity: 1, allocated_value: "0" }] })}>+ {service.name} · {service.code}</button>)}</div>
        <div className="flex gap-2"><button type="button" className={button} disabled={!serviceOffset} onClick={() => setServiceOffset(value => value - 25)}>Previous services</button><button type="button" className={button} disabled={!moreServices} onClick={() => setServiceOffset(value => value + 25)}>More services</button></div>
        <div className="overflow-auto"><table className="w-full min-w-[540px] text-left text-sm"><thead className="bg-slate-50"><tr>{["Service", "Visits", "Allocated amount", "Action"].map(label => <th className="p-3" key={label}>{label}</th>)}</tr></thead>
          <tbody>{definition.components.map((item, index) => <tr key={item.service_id} className="border-t border-slate-100"><td className="p-3 font-medium">{item.service_name || item.service_id}</td>
            <td className="w-28 p-2"><input aria-label={"Visits for " + item.service_name} className={input} disabled={busy} type="number" required min="1" max="1000" step="1" value={item.quantity} onChange={event => change({ components: definition.components.map((row, i) => i === index ? { ...row, quantity: Number(event.target.value) } : row) })}/></td>
            <td className="w-44 p-2"><input aria-label={"Allocated amount for " + item.service_name} className={input} disabled={busy} type="number" required min="0" max="9999999999.99" step="0.01" value={item.allocated_value} onChange={event => change({ components: definition.components.map((row, i) => i === index ? { ...row, allocated_value: event.target.value } : row) })}/></td>
            <td className="p-2"><button className={button} type="button" disabled={busy} aria-label={"Remove " + item.service_name} onClick={() => change({ components: definition.components.filter((_, i) => i !== index) })}>Remove</button></td></tr>)}</tbody></table></div>
        <p role="status" className={"text-sm font-semibold " + (allocation === cents(definition.price) ? "text-emerald-800" : "text-amber-800")}>Allocated {money((allocation / 100).toFixed(2), definition.currency_code)} of {money(definition.price, definition.currency_code)}</p>
      </section>}
      <section className={panel + " space-y-3"}>
        <label className="block text-sm font-semibold">Reason for change<input className={input} disabled={busy} required minLength={3} maxLength={500} value={editor.reason} onChange={event => setEditor({ ...editor, reason: event.target.value })}/></label>
        <div className="flex flex-wrap items-center gap-3"><button className={primary} disabled={busy || !definition.eligible_branch_ids.length || (kind === "PACKAGE" && (!definition.components.length || allocation !== cents(definition.price)))}>Save plan version</button>
          {editor.original && <><span className="text-xs text-slate-500">Version {editor.original.version_revision} · {editor.original.status.toLowerCase()}</span>
            <button type="button" className={button} disabled={busy || dirty || editor.reason.trim().length < 3} onClick={() => void statusChange()}>{editor.original.status === "ACTIVE" ? "Archive plan" : "Reactivate plan"}</button>
            <span className="text-xs text-slate-500">To change status, enter a reason with no unsaved term changes.</span></>}
        </div>
      </section>
    </form> : <>
      <div className={panel + " flex flex-wrap items-center gap-3"}>
        <label className="flex min-w-52 flex-1 items-center gap-2 text-sm font-semibold">Search<input className={input} placeholder="Plan name or code" value={search} onChange={event => { setSearch(event.target.value); setOffset(0); }}/></label>
        <label className="flex items-center gap-2 text-sm font-semibold">Branch<select aria-label="Branch" className={input} value={branch} onChange={event => { setBranch(event.target.value); setOffset(0); }}>{context?.organization_access && <option value="">All branches</option>}{context?.branches.map(item => <option key={item.id} value={item.id}>{item.name} · {item.currency_code}</option>)}</select></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={archived} onChange={event => { setArchived(event.target.checked); setOffset(0); }}/>Include archived</label>
        <button className={button} onClick={() => setReloadKey(value => value + 1)}>Reload plans</button>
      </div>
      {listing ? <section className={panel}>
        <div className="max-h-[55vh] overflow-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{["Plan", "Price", "Benefits", "Validity", "Status", "Actions"].map(label => <th className="p-3" key={label}>{label}</th>)}</tr></thead>
          <tbody>{listing.items.map(plan => <tr key={plan.id} className="border-t border-slate-100"><td className="p-3"><strong>{plan.definition.name}</strong><div className="mt-1 text-xs text-slate-500">{plan.code} · Version {plan.version_revision}</div></td>
            <td className="p-3">{money(plan.definition.price, plan.definition.currency_code)}</td><td className="p-3">{kind === "MEMBERSHIP" ? plan.definition.discount_percent + "% on all services" : plan.definition.components.reduce((sum, item) => sum + item.quantity, 0) + " service visits"}</td><td className="p-3">{plan.definition.validity_days} days</td><td className="p-3">{plan.status.toLowerCase()}</td>
            <td className="p-3"><div className="flex gap-2">{listing.can_manage && <button className={button} onClick={() => open(plan)}>Edit</button>}{context?.organization_access && <button className={button} onClick={() => void loadHistory(plan)}>History</button>}
              {!context?.organization_access && <details><summary className="cursor-pointer font-semibold">View benefits</summary><p className="mt-2">{plan.definition.description}</p>{plan.definition.components.map(item => <p key={item.service_id}>{item.service_name} · {item.quantity} visits</p>)}</details>}</div></td></tr>)}</tbody></table></div>
        {!listing.items.length && <p className="p-6 text-center text-sm text-slate-500">No plans match these filters.</p>}
        <div className="mt-4 flex items-center justify-between gap-3 text-sm"><span>{listing.total} plans</span><div className="flex gap-2"><button className={button} disabled={!offset} onClick={() => setOffset(value => Math.max(0, value - 25))}>Previous</button><button className={button} disabled={offset + 25 >= listing.total} onClick={() => setOffset(value => value + 25)}>Next</button></div></div>
      </section> : !error && <p role="status" className="p-5 text-sm">Loading plans…</p>}
      {historyPlan && <section className={panel + " space-y-3"}><div className="flex items-center justify-between gap-3"><h3 className="font-bold">{historyPlan.definition.name} — published history</h3><button className={button} onClick={() => { ++historySequence.current; setHistoryPlan(null); setHistory(null); }}>Close history</button></div>
        {history?.items.map(version => <details key={version.version_id} className="rounded-lg border border-slate-200 p-3"><summary className="cursor-pointer text-sm font-semibold">Version {version.version_revision} · {money(version.definition.price, version.definition.currency_code)} · {new Date(version.created_at).toLocaleString()}</summary>
          <p className="mt-3 text-sm">{version.reason}</p><p className="mt-2 text-sm">{version.definition.validity_days} days · {version.kind === "MEMBERSHIP" ? version.definition.discount_percent + "% on all services" : "Prepaid service visits"}</p>
          <p className="mt-2 text-sm">Branches: {version.definition.eligible_branches?.map(item => item.name).join(", ")}</p>{version.definition.components.map(item => <p className="mt-1 text-sm" key={item.service_id}>{item.service_name} · {item.quantity} visits · {money(item.allocated_value, version.definition.currency_code)}</p>)}</details>)}
        {!history && <p role="status">Loading history…</p>}
        {history && <div className="flex gap-2"><button className={button} disabled={!historyOffset} onClick={() => void loadHistory(historyPlan, historyOffset - 25)}>Earlier page</button><button className={button} disabled={!history.has_more} onClick={() => void loadHistory(historyPlan, historyOffset + 25)}>Older versions</button></div>}
      </section>}
    </>}
  </div>;
}
