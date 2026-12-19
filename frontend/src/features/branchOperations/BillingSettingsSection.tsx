import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../../lib/api";
import { useFinancialCommand } from "../billing/useFinancialCommand";
import { field, action } from "../billing/FinancialControls";

type Policy={default_tax_rate_percent:string;allow_credit_sales:boolean};
export default function BillingSettingsSection({branchId}:{branchId:string}) {
  const {session}=useAuth();
  const token=session?.access_token||"";
  const command=useFinancialCommand(token,session?.organization_id+"."+session?.user_id);
  const [policy,setPolicy]=useState<Policy|null>(null),[error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const load=useCallback(async()=>{setError("");setPolicy(null);try{setPolicy(await apiRequest<Policy>(`/billing/branches/${branchId}/settings`,{token}))}catch(e){setError(e instanceof Error?e.message:"Unable to load policy")}},[token,branchId]);
  useEffect(()=>{void load()},[load]);
  async function save(event:FormEvent){event.preventDefault();if(!policy)return;setBusy(true);setError("");setNotice("");try{
    await command.execute(`/billing/branches/${branchId}/settings`,policy,"Change branch billing policy");
    setNotice("Billing policy saved. New bills use these defaults.");
  }catch(e){setError(e instanceof Error?e.message:"Unable to save")}finally{setBusy(false)}}
  async function retry(){setBusy(true);setError("");try{await command.retry();setNotice("Original transaction confirmed.");await load()}catch(e){setError(e instanceof Error?e.message:"Unable to confirm transaction")}finally{setBusy(false)}}
  return <section className="space-y-4 rounded-xl border bg-white p-5">
    <h3 className="text-lg font-bold">Billing policies</h3><p className="text-sm text-slate-600">Applies to new bills at this branch. Price changes, discounts, tax overrides, refunds and day closing require separate permissions.</p>
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm text-emerald-800">{notice}</p>}
    {command.pending&&<div role="alert" className="rounded-lg bg-amber-50 p-3 text-sm"><p>Confirm pending transaction: {command.pending.label}</p><button type="button" className={action+" mt-2"} disabled={busy} onClick={()=>void retry()}>Retry pending transaction</button></div>}
    {policy&&<form onSubmit={save}><fieldset className="max-w-xl space-y-4" disabled={busy||Boolean(command.pending)}>
      <label className="block text-sm">Default bill tax (%)<input className={field} type="number" step="0.01" min="0" max="100" required value={policy.default_tax_rate_percent} onChange={e=>setPolicy({...policy,default_tax_rate_percent:e.target.value})}/></label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={policy.allow_credit_sales} onChange={e=>setPolicy({...policy,allow_credit_sales:e.target.checked})}/>Allow bills with an unpaid balance</label>
      <p className="text-xs text-slate-500">When disabled, the invoice must be fully covered by recorded tender and approved deposit applications. Existing balances remain collectible.</p>
      <button className={action}>Save billing policy</button>
    </fieldset></form>}
  </section>;
}
