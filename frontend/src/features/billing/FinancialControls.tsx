import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { apiRequest } from "../../lib/api";
import type { useFinancialCommand } from "./useFinancialCommand";

type Command = ReturnType<typeof useFinancialCommand>;
export const field = "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm";
export const action = "rounded-lg bg-indigo-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50";
const secondary = "rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:opacity-50";
const format = (value: string | number, currency: string) => new Intl.NumberFormat(undefined,{style:"currency",currency}).format(Number(value));
const message = (error: unknown) => error instanceof Error ? error.message : "Unable to save";
const fixed = (value: number) => (Math.round((value+Number.EPSILON)*100)/100).toFixed(2);
type Payment = {id:string;amount:string;returned_amount:string;method:string;reference:string|null};
type Credit = {id:string;kind:string;amount:string;tax_amount:string;reason:string;created_at:string;stock_returned:boolean};
type Return = {id:string;amount:string;method:string;reference:string|null;reason:string;created_at:string};
type Detail = {id:string;invoice_number:string;currency_code:string;total_amount:string;balance_carried_amount:string;transferred_amount:string;
  credited_amount:string;credited_tax_amount:string;paid_amount:string;balance_due:string;payments:Payment[];credits:Credit[];returns:Return[];
  benefit_purchase?:{account_id:string};benefits_restored?:boolean;
  lines:{product_id:string|null;package_account_id?:string;membership_account_id?:string}[]};
type Shared = {token:string;command:Command;onChanged:()=>Promise<void>;revision:number};

export function InvoiceCorrections({token,command,onChanged,revision,invoiceId,canCorrect,canReturnStock,canRestoreBenefits=false}:
  Shared & {invoiceId:string;canCorrect:boolean;canReturnStock:boolean;canRestoreBenefits?:boolean}) {
  const [data,setData]=useState<Detail|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [mode,setMode]=useState("CREDIT"),[amount,setAmount]=useState(""),[reason,setReason]=useState(""),[paymentId,setPaymentId]=useState("");
  const [reference,setReference]=useState(""),[stock,setStock]=useState(false);
  const [restore,setRestore]=useState(false);
  const [allocations,setAllocations]=useState<Record<string,{amount:string;reference:string}>>({});
  useEffect(()=>{let active=true;setData(null);setError("");setAmount("");setReason("");setStock(false);setRestore(false);setAllocations({});
    apiRequest<Detail>("/billing/invoices/"+invoiceId,{token}).then(value=>{if(active)setData(value)}).catch(e=>{if(active)setError(message(e))});
    return ()=>{active=false};
  },[token,invoiceId,revision]);
  if(!data)return <p role={error ? "alert":undefined} className="text-sm">{error || "Loading correction history…"}</p>;
  const available=data.payments.filter(p=>Number(p.amount)>Number(p.returned_amount||0));
  const remaining=Number(data.total_amount)-Number(data.balance_carried_amount)-Number(data.credited_amount);
  const hasBenefits=data.lines.some(l=>l.package_account_id||l.membership_account_id);
  const canRestore=hasBenefits&&!data.benefits_restored&&canRestoreBenefits;
  const refund=Math.max(0,Number(amount||0)-Number(data.balance_due));
  async function submit(event:FormEvent) {
    event.preventDefault();if(!data)return;setBusy(true);setError("");
    try {
      const path=mode==="RESTORE" ? "/billing/invoices/"+invoiceId+"/restore-benefits" : mode==="REVERSE" ? `/billing/invoices/${invoiceId}/payments/${paymentId}/reverse` : `/billing/invoices/${invoiceId}/credits`;
      const body=mode==="RESTORE" ? {reason} : mode==="REVERSE" ? {amount,reason,reference:reference||null} : {kind:mode,amount,reason,return_all_retail:stock,...(restore?{restore_benefits:true}:{}),
        returns:Object.entries(allocations).filter(([,v])=>Number(v.amount)>0).map(([id,v])=>({payment_id:id,amount:v.amount,reference:v.reference||null}))};
      await command.execute(path,body,mode==="REVERSE"?"Reverse recorded payment":mode==="VOID"?"Void unpaid invoice":"Credit invoice");
      await onChanged();
    } catch(e){setError(message(e))} finally{setBusy(false)}
  }
  return <section className="space-y-3 border-t pt-4">
    <h4 className="font-semibold">Credits & payment returns</h4>
    <div className="flex flex-wrap gap-4 text-sm"><span>Credits: {format(data.credited_amount,data.currency_code)}</span><span>Tax credited: {format(data.credited_tax_amount,data.currency_code)}</span></div>
    {(data.credits.length>0 || data.returns.length>0) && <div className="billing-receipt max-h-56 overflow-auto text-sm"><h5 className="font-bold">Correction history · {data.invoice_number}</h5>
      {data.credits.map(c=><div key={c.id} className="border-b py-2"><strong>{c.kind} {format(c.amount,data.currency_code)}</strong><p>{c.reason}{c.stock_returned?" · Retail stock returned":""}</p><small>{new Date(c.created_at).toLocaleString()} · {c.id}</small></div>)}
      {data.returns.map(r=><div key={r.id} className="border-b py-2"><strong>{r.method==="DEPOSIT"?"Wallet restored":"Payment returned"} {format(r.amount,data.currency_code)} · {r.method}</strong><p>{r.reason} {r.reference}</p><small>{new Date(r.created_at).toLocaleString()} · {r.id}</small></div>)}
      <button type="button" className={secondary+" mt-2"} onClick={()=>window.print()}>Print correction history</button>
    </div>}
    {data.benefit_purchase && <p className="rounded-xl bg-indigo-50 p-3 text-sm">Plan purchase corrections follow the purchased cancellation and funding policy. Open this customer’s Memberships &amp; packages workspace to cancel or correct a payment.</p>}
    {canCorrect && !data.benefit_purchase && <details><summary className="cursor-pointer py-2 font-semibold text-indigo-700">Correct this invoice</summary>
      <form onSubmit={submit} className="space-y-3 rounded-xl bg-slate-50 p-3">
        <label className="block text-sm">Action<select className={field} value={mode} onChange={e=>{setMode(e.target.value);setAmount("");setStock(false);setRestore(false);setAllocations({})}}>
          <option value="CREDIT">Reduce bill / return sale</option><option value="REVERSE">Reverse recorded payment</option><option value="VOID">Void full unpaid bill</option>
          {canRestore&&remaining===0&&Number(data.balance_carried_amount)===0&&<option value="RESTORE">Restore original benefits on corrected / zero-charge bill</option>}
        </select></label>
        <p className="text-xs text-slate-600">{mode==="REVERSE"?"Reversing a payment reopens the amount due. The sale remains unchanged.":"The original bill stays on record. Any paid amount above the corrected charge must be returned to its original tender."}</p>
        {mode!=="REVERSE" && Number(data.transferred_amount)>0 && <p role="alert" className="text-sm text-amber-800">This bill transferred debt to another invoice. Transfer-chain corrections are not available here.</p>}
        {mode==="REVERSE" && <label className="block text-sm">Original payment<select required className={field} value={paymentId} onChange={e=>setPaymentId(e.target.value)}><option value="">Select payment</option>{available.map(p=><option key={p.id} value={p.id}>{p.method} · {format(Number(p.amount)-Number(p.returned_amount||0),data.currency_code)} remaining</option>)}</select></label>}
        {mode!=="RESTORE"&&<label className="block text-sm">{mode==="REVERSE"?"Return amount":"Credit amount"}<input required className={field} type="number" min="0.01" step="0.01" max={mode==="REVERSE"?undefined:remaining} value={amount} onChange={e=>setAmount(e.target.value)}/></label>}
        {mode==="RESTORE"? <p className="text-sm">Restores original quantities and benefit-use history once. No cash receipt or refund is created.</p> : mode==="REVERSE" ? <label className="block text-sm">Refund reference<input className={field} maxLength={100} required={available.some(p=>p.id===paymentId&&!["CASH","DEPOSIT"].includes(p.method))} value={reference} onChange={e=>setReference(e.target.value)}/></label> : <>
          <p className="text-sm font-semibold">Return required: {format(refund,data.currency_code)}</p>
          {refund>0 && <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead><tr><th>Original tender</th><th>Return amount</th><th>Refund reference</th></tr></thead><tbody>
            {available.map(p=><tr key={p.id}><td className="pr-2">{p.method}<br/>{format(Number(p.amount)-Number(p.returned_amount||0),data.currency_code)}</td>
              <td><input aria-label={`Return amount for ${p.method}`} className={field} type="number" min="0" step="0.01" max={Number(p.amount)-Number(p.returned_amount||0)} value={allocations[p.id]?.amount||""} onChange={e=>setAllocations(old=>({...old,[p.id]:{reference:old[p.id]?.reference||"",amount:e.target.value}}))}/></td>
              <td><input aria-label={`Refund reference for ${p.method}`} className={field} maxLength={100} required={Number(allocations[p.id]?.amount)>0&&!["CASH","DEPOSIT"].includes(p.method)} value={allocations[p.id]?.reference||""} onChange={e=>setAllocations(old=>({...old,[p.id]:{amount:old[p.id]?.amount||"",reference:e.target.value}}))}/></td></tr>)}
          </tbody></table><p className="mt-1">Deposit tender is restored to the customer wallet.</p></div>}
          {canReturnStock && data.lines.some(l=>l.product_id) && <label className="flex gap-2 text-sm"><input type="checkbox" checked={stock} onChange={e=>setStock(e.target.checked)}/>All sold retail items physically returned (full bill credit only)</label>}
        </>}
        {canRestore&&["CREDIT","VOID"].includes(mode)&&Number(amount)===remaining&&Number(data.balance_carried_amount)===0&&<label className="flex gap-2 text-sm"><input type="checkbox" checked={restore} onChange={e=>setRestore(e.target.checked)}/>Restore the original membership/package benefits after this full correction</label>}
        {data.benefits_restored&&<p className="text-sm text-indigo-700">Original benefits have already been restored.</p>}
        <label className="block text-sm">Reason<input required minLength={3} maxLength={250} className={field} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        <button className={action} disabled={busy||Boolean(command.pending)||(mode!=="REVERSE"&&Number(data.transferred_amount)>0)||(["CREDIT","VOID"].includes(mode)&&fixed(Object.values(allocations).reduce((sum,v)=>sum+Number(v.amount||0),0))!==fixed(refund))}>{busy?"Saving…":"Record correction"}</button>
      </form>
    </details>}
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  </section>;
}

export type DepositReceipt = {id:string;amount:string;remaining_amount:string;method:string;reference:string|null;created_at:string};
export function DepositRefund({receipts,currency,command,onChanged}: {receipts:DepositReceipt[];currency:string;command:Command;onChanged:()=>Promise<void>}) {
  const [id,setId]=useState(""),[amount,setAmount]=useState(""),[reason,setReason]=useState(""),[reference,setReference]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const source=receipts.find(r=>r.id===id);
  async function submit(event:FormEvent){event.preventDefault();setError("");setBusy(true);try{
    await command.execute("/billing/deposit-receipts/"+id+"/refunds",{amount,reason,reference:reference||null},"Refund deposit receipt");
    setId("");setAmount("");await onChanged();
  }catch(e){setError(message(e))}finally{setBusy(false)}}
  return <details className="mt-3 rounded-lg border p-3"><summary className="cursor-pointer text-sm font-semibold">Refund a deposit receipt</summary>
    <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
      <label className="text-sm sm:col-span-2">Original receipt<select required className={field} value={id} onChange={e=>setId(e.target.value)}><option value="">Select receipt</option>{receipts.filter(r=>Number(r.remaining_amount)>0).map(r=><option key={r.id} value={r.id}>{new Date(r.created_at).toLocaleDateString()} · {r.method} · {format(r.remaining_amount,currency)} remaining · {r.reference||r.id.slice(0,8)}</option>)}</select></label>
      <label className="text-sm">Amount<input required className={field} type="number" min="0.01" max={source?.remaining_amount} step="0.01" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
      <label className="text-sm">Refund reference<input className={field} maxLength={100} required={!!source&&source.method!=="CASH"} value={reference} onChange={e=>setReference(e.target.value)}/></label>
      <label className="text-sm sm:col-span-2">Reason<input required minLength={3} maxLength={250} className={field} value={reason} onChange={e=>setReason(e.target.value)}/></label>
      <p className="text-xs sm:col-span-2">Refunds use the original tender and cannot exceed the available branch deposit.</p>
      {error&&<p role="alert" className="text-sm text-red-700 sm:col-span-2">{error}</p>}
      <button className={action} disabled={busy||Boolean(command.pending)||!source}>Record deposit refund</button>
    </form>
  </details>;
}

const tenders=["CASH","CARD","UPI","BANK_TRANSFER","OTHER"];
type Snapshot={fingerprint:string;currency_code:string;expected_tenders:Record<string,string>;invoice_count:number;invoiced_sales:string;credits:string;payment_returns:string;deposit_receipts:string;deposit_refunds:string};
type Close={id:string;revision:number;business_date:string;closed_at:string;reopened_at:string|null;reopen_reason:string|null;reason:string|null;opening_float:string;counted:Record<string,string>;variance:Record<string,string>;snapshot:Snapshot};
type Preview={snapshot:Snapshot;closes:Close[]};
export function DailyClose({token,command,onChanged,revision,branchId,timezone,canClose}:Shared&{branchId:string;timezone:string;canClose:boolean}){
  const [day,setDay]=useState(()=>new Intl.DateTimeFormat("en-CA",{timeZone:timezone}).format(new Date()));
  const [data,setData]=useState<Preview|null>(null),[opening,setOpening]=useState("0"),[counted,setCounted]=useState<Record<string,string>>({}),[reason,setReason]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const loadSequence=useRef(0);
  const refresh=useCallback(async()=>{const seq=++loadSequence.current;setError("");setData(null);try{
    const value=await apiRequest<Preview>(`/billing/branches/${branchId}/reconciliation?business_date=${day}`,{token});
    if(seq===loadSequence.current){setData(value);setCounted({})}
  }catch(e){if(seq===loadSequence.current)setError(message(e))}},[token,branchId,day]);
  useEffect(()=>{void refresh()},[refresh,revision]);
  const active=data?.closes.find(c=>!c.reopened_at);
  async function submit(event:FormEvent){event.preventDefault();if(!data)return;setBusy(true);setError("");try{
    await command.execute(active?`/billing/closes/${active.id}/reopen`:`/billing/branches/${branchId}/close/${day}`,
      active?{reason}:{preview_fingerprint:data.snapshot.fingerprint,opening_float:opening,counted,reason:reason||null},
      active?"Reopen business day":"Close business day");
    setReason("");await onChanged();
  }catch(e){setError(message(e))}finally{setBusy(false)}}
  return <section className="space-y-3 rounded-xl border bg-white p-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-bold">Daily reconciliation & close</h3><p className="text-xs text-slate-500">{timezone} · Manual tender totals, including refunds</p></div>
      <label className="text-sm">Business date<input aria-label="Closing business date" type="date" required className={field} value={day} onChange={e=>setDay(e.target.value)}/></label>
      <button type="button" className={secondary} disabled={busy} onClick={()=>void refresh()}>Refresh totals</button></div>
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
    {data&&<form onSubmit={submit} className="space-y-3">
      <p className="text-sm">{active?"Closed":"Open"} · {data.snapshot.invoice_count} bills · Sales {format(data.snapshot.invoiced_sales,data.snapshot.currency_code)} · Credits {format(data.snapshot.credits,data.snapshot.currency_code)}</p>
      {!active&&<label className="block max-w-xs text-sm">Opening cash float<input className={field} type="number" min="0" step="0.01" required value={opening} onChange={e=>setOpening(e.target.value)} disabled={!canClose}/></label>}
      <div className="overflow-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50"><tr><th className="p-2">Tender</th><th className="p-2">Expected</th><th className="p-2">Counted / recorded</th><th className="p-2">Variance</th></tr></thead><tbody>{tenders.map(method=>{
        const expected=Number((active?.snapshot||data.snapshot).expected_tenders[method])+(method==="CASH"?Number(active?.opening_float||opening):0);
        const actual=active?.counted[method]??counted[method]??"";
        return <tr key={method}><td className="p-2">{method.replaceAll("_"," ")}</td><td className="p-2">{format(expected,data.snapshot.currency_code)}</td>
          <td className="p-2">{active?format(actual,data.snapshot.currency_code):<input aria-label={`Counted ${method}`} className={field} type="number" step="0.01" min={method==="CASH"?"0":undefined} required disabled={!canClose} value={actual} onChange={e=>setCounted(old=>({...old,[method]:e.target.value}))}/>}</td>
          <td className="p-2">{actual!==""?format(Number(actual)-expected,data.snapshot.currency_code):"—"}</td></tr>})}</tbody></table></div>
      {canClose&&<><label className="block text-sm">{active?"Reopening reason":"Variance / closing note"}<input className={field} required={!!active} minLength={active?3:undefined} maxLength={250} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        <button className={action} disabled={busy||Boolean(command.pending)}>{active?"Reopen day":"Close day"}</button></>}
    </form>}
    {!!data?.closes.length&&<details><summary className="cursor-pointer text-sm font-semibold">Close history ({data.closes.length})</summary>{data.closes.map(c=><div key={c.id} className="mt-2 border-t py-2 text-sm">Revision {c.revision} · {new Date(c.closed_at).toLocaleString()} · {c.reopened_at?"Reopened":"Closed"}<p>{c.reason} {c.reopen_reason}</p><small>{c.id}</small></div>)}</details>}
  </section>;
}
