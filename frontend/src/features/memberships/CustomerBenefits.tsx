import { lazy, Suspense, useEffect, useState, type FormEvent } from "react";
import { apiRequest, type Customer } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";
import { useFinancialCommand } from "../billing/useFinancialCommand";
import type { BenefitAccount, BenefitQuote } from "./benefitTypes";
import { Feedback, Pager, input, primary, secondary, messageOf } from "../clients/customerUi";

const BillingPage=lazy(()=>import("../billing/BillingPage"));
type Branch={id:string;name:string;currency_code:string;can_sell:boolean};
type Plan={id:string;code:string;definition:BenefitQuote["definition"] & {price:string;currency_code:string}};
type Cancellation={quote_hash:string;revision:number;credit:string;tax_credit:string;refund:string;currency_code:string;
  original_payments:{id:string;method:string;available_amount:string;reference:string|null}[]};
type History={id:string;event_type:string;quantity_delta:number;created_at:string;reason:string|null;net_value:string;tax_value:string};
const money=(value:string|number,currency:string)=>new Intl.NumberFormat(undefined,{style:"currency",currency}).format(Number(value));

export function CustomerBenefits({customer,token,allows,onInvoice}:{
  customer:Customer;token:string;allows:(code:string,branch:string)=>boolean;onInvoice?:(id:string,branch:string)=>void;
}) {
  const {session}=useAuth();
  const command=useFinancialCommand(token,session?.organization_id+"."+session?.user_id);
  const [branches,setBranches]=useState<Branch[]>([]),[branch,setBranch]=useState("");
  const [rows,setRows]=useState<{items:BenefitAccount[];total:number}>({items:[],total:0});
  const [page,setPage]=useState(1),[refresh,setRefresh]=useState(0),[loading,setLoading]=useState(false);
  const [error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const [plans,setPlans]=useState<{items:Plan[];total:number}>({items:[],total:0}),[search,setSearch]=useState(""),[planPage,setPlanPage]=useState(1);
  const [showPlans,setShowPlans]=useState(false),[quote,setQuote]=useState<BenefitQuote|null>(null),[pay,setPay]=useState(false);
  const [selected,setSelected]=useState<BenefitAccount|null>(null),[mode,setMode]=useState(""),[reason,setReason]=useState(""),[days,setDays]=useState("1");
  const [eligible,setEligible]=useState<string[]>([]),[cancellation,setCancellation]=useState<Cancellation|null>(null);
  const [refunds,setRefunds]=useState<Record<string,{amount:string;reference:string}>>({});
  const [history,setHistory]=useState<{items:History[];total:number}>({items:[],total:0}),[historyPage,setHistoryPage]=useState(1);
  const [paymentId,setPaymentId]=useState(""),[reverseAmount,setReverseAmount]=useState(""),[reverseReference,setReverseReference]=useState("");
  const [contextError,setContextError]=useState("");
  const [contextRetry,setContextRetry]=useState(0);
  useEffect(()=>{
    let active=true;setContextError("");
    apiRequest<{branches:Branch[]}>("/memberships/accounts/context",{token}).then(data=>{
      if(active){setBranches(data.branches);setBranch(old=>data.branches.some(b=>b.id===old)?old:data.branches[0]?.id||"")}
    }).catch(e=>{if(active)setContextError(messageOf(e))});
    return()=>{active=false};
  },[token,contextRetry]);
  useEffect(()=>{
    if(!branch)return;
    let active=true;setLoading(true);setError("");
    apiRequest<typeof rows>("/memberships/accounts?"+new URLSearchParams({branch_id:branch,customer_id:customer.id,offset:String((page-1)*25),limit:"25"}),{token})
      .then(data=>{if(active)setRows(data)}).catch(e=>{if(active)setError(messageOf(e))}).finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[token,branch,customer.id,page,refresh]);
  const canSell=customer.status==="ACTIVE"&&!customer.merged_into_customer_id&&Boolean(branches.find(b=>b.id===branch)?.can_sell);
  useEffect(()=>{
    if(!showPlans||!canSell)return;
    let active=true;setPlans({items:[],total:0});setError("");
    const timer=setTimeout(()=>void apiRequest<typeof plans>("/memberships/plans?"+new URLSearchParams({
      branch_id:branch,search,offset:String((planPage-1)*25),limit:"25"}),{token})
      .then(data=>{if(active)setPlans(data)}).catch(e=>{if(active)setError(messageOf(e))}),200);
    return()=>{active=false;clearTimeout(timer)};
  },[showPlans,canSell,branch,token,search,planPage]);
  useEffect(()=>{
    if(!selected||mode!=="HISTORY")return;
    let active=true;setError("");
    apiRequest<typeof history>(`/memberships/accounts/${selected.id}/history?`+new URLSearchParams({
      branch_id:branch,offset:String((historyPage-1)*25),limit:"25"}),{token})
      .then(data=>{if(active)setHistory(data)}).catch(e=>{if(active)setError(messageOf(e))});
    return()=>{active=false};
  },[selected,mode,branch,token,historyPage]);
  function clearForm(){setSelected(null);setMode("");setReason("");setCancellation(null);setRefunds({});setError("")}
  async function review(plan:Plan){
    setBusy(true);setError("");
    try{setQuote(await apiRequest<BenefitQuote>("/memberships/accounts/quote",{token,method:"POST",body:{branch_id:branch,customer_id:customer.id,plan_id:plan.id}}))}
    catch(e){setError(messageOf(e))}finally{setBusy(false)}
  }
  async function open(account:BenefitAccount,next:string){
    setSelected(account);setMode(next);setReason("");setError("");setDays("1");setEligible(account.eligible_branch_ids);
    setHistoryPage(1);setHistory({items:[],total:0});setCancellation(null);setPaymentId("");setReverseAmount("");setReverseReference("");
    if(next==="CANCEL"||next==="REVERSE"){
      setBusy(true);
      try{
        const result=await apiRequest<Cancellation>(`/memberships/accounts/${account.id}/cancellation-quote`,{token});
        setCancellation(result);
        let remaining=Math.round(Number(result.refund)*100);
        const allocation:typeof refunds={};
        for(const p of result.original_payments){
          const cents=Math.min(remaining,Math.round(Number(p.available_amount)*100));remaining-=cents;
          allocation[p.id]={amount:(cents/100).toFixed(2),reference:""};
        }
        setRefunds(allocation);
      }catch(e){setError(messageOf(e))}finally{setBusy(false)}
    }
  }
  async function save(event:FormEvent){
    event.preventDefault();if(!selected)return;setBusy(true);setError("");
    const body:Record<string,unknown>={expected_revision:selected.revision,reason};
    let action=mode.toLowerCase();
    if(mode==="PAUSE")body.days=Number(days);
    if(mode==="BRANCHES")body.eligible_branch_ids=eligible;
    if(mode==="CANCEL"){
      if(!cancellation){setBusy(false);return}
      body.expected_revision=cancellation.revision;body.quote_hash=cancellation.quote_hash;
      body.returns=Object.entries(refunds).filter(([,x])=>Number(x.amount)>0).map(([payment_id,x])=>({payment_id,amount:x.amount,reference:x.reference||null}));
    }
    if(mode==="REVERSE"){action="reverse-payment";body.expected_revision=cancellation?.revision;body.payment_id=paymentId;body.amount=reverseAmount;body.reference=reverseReference||null}
    try{
      await command.execute(`/memberships/accounts/${selected.id}/${action}`,body,"Customer benefit "+mode.toLowerCase());
      clearForm();setNotice("Customer benefit updated. Original history is retained.");setRefresh(x=>x+1);
    }catch(e){setError(messageOf(e))}finally{setBusy(false)}
  }
  async function retry(){
    setBusy(true);setError("");
    try{await command.retry();clearForm();setNotice("Original transaction confirmed.");setRefresh(x=>x+1)}
    catch(e){setError(messageOf(e))}finally{setBusy(false)}
  }
  if(quote&&pay)return <Suspense fallback={<p>Loading payment workspace…</p>}><BillingPage
    initialBenefitQuote={quote} initialBranchId={quote.branch_id} allows={allows}
    onClosePurchase={()=>{setQuote(null);setPay(false);setRefresh(x=>x+1)}}/></Suspense>;
  return <div className="space-y-4">
    <Feedback error={error||contextError} notice={notice}/>
    {contextError&&<button className={secondary} onClick={()=>setContextRetry(x=>x+1)}>Retry branch access</button>}
    {command.pending&&<div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm">
      <p>Confirm pending transaction: {command.pending.label}</p><button className={secondary} disabled={busy} onClick={()=>void retry()}>Retry pending transaction</button>
    </div>}
    <fieldset disabled={busy||Boolean(command.pending)} className="space-y-4 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 className="font-bold">Memberships &amp; packages</h4>
        <label className="flex items-center gap-2 text-sm">Branch<select aria-label="Benefit branch" className={input} value={branch}
          onChange={e=>{setBranch(e.target.value);setRows({items:[],total:0});setPage(1);clearForm();setQuote(null);setShowPlans(false)}}>
          {branches.map(b=><option key={b.id} value={b.id}>{b.name} · {b.currency_code}</option>)}</select></label>
      </div>
      <div className="flex flex-wrap gap-2">
        {canSell&&<button className={primary} onClick={()=>{setShowPlans(x=>!x);clearForm()}}>{showPlans?"Hide available plans":"Purchase or renew a plan"}</button>}
        <button className={secondary} onClick={()=>{clearForm();setRefresh(x=>x+1)}}>Refresh accounts</button>
      </div>
      {quote&&!pay&&<section className="space-y-3 rounded-xl border border-indigo-200 bg-indigo-50 p-4">
        <h5 className="font-bold">Review purchase · {quote.definition.name}</h5>
        <p className="text-sm">{quote.definition.validity_days} days · {quote.definition.kind==="MEMBERSHIP"?quote.definition.discount_percent+"% discount on all services":"Prepaid service visits"}</p>
        <p className="text-sm">Eligible branches: {quote.definition.eligible_branch_ids.map(id=>branches.find(b=>b.id===id)?.name||"Other eligible branch").join(", ")}</p>
        {quote.definition.components.map(c=><p key={c.service_id} className="text-sm">{c.service_name} × {c.quantity}</p>)}
        <p className="text-sm">Activation: {quote.definition.kind==="MEMBERSHIP"?(quote.policy.values.membership_full_payment_required?"after full payment":"after the first payment"):String(quote.policy.values.package_activation).replaceAll("_"," ").toLowerCase()}.</p>
        <p className="text-sm">Cancellation policy: {String(quote.policy.values[quote.definition.kind==="MEMBERSHIP"?"membership_refund":"package_refund"]).replaceAll("_"," ").toLowerCase()}. Existing purchases retain these terms.</p>
        <p className="font-semibold">{money(quote.subtotal,quote.currency_code)} + tax {money(quote.tax_amount,quote.currency_code)} = {money(quote.total_amount,quote.currency_code)}</p>
        <button className={primary} onClick={()=>setPay(true)}>Accept terms &amp; proceed to payment</button>{" "}
        <button className={secondary} onClick={()=>setQuote(null)}>Cancel review</button>
      </section>}
      {showPlans&&canSell&&!quote&&<section className="space-y-3 rounded-xl border p-3">
        <label className="text-sm">Search available plans<input aria-label="Search available plans" className={input} value={search} onChange={e=>{setSearch(e.target.value);setPlanPage(1)}}/></label>
        <div className="max-h-72 overflow-auto"><table className="w-full min-w-[460px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{["Plan","Duration","Price",""].map(x=><th key={x} className="p-2">{x}</th>)}</tr></thead>
          <tbody>{plans.items.map(p=><tr key={p.id} className="border-t"><td className="p-2"><strong>{p.definition.name}</strong><p className="text-xs">{p.code} · {p.definition.kind}</p></td><td className="p-2">{p.definition.validity_days} days</td><td className="p-2">{money(p.definition.price,p.definition.currency_code)}</td><td className="p-2"><button className={secondary} onClick={()=>void review(p)}>Review purchase</button></td></tr>)}</tbody></table></div>
        {!plans.total&&<p className="text-sm">No eligible plans found.</p>}<Pager page={planPage} total={plans.total} loading={busy} onChange={setPlanPage}/>
      </section>}
      {loading?<p role="status">Loading customer benefits…</p>:<div className="max-h-[48vh] overflow-auto rounded-xl border">
        <table className="w-full min-w-[660px] text-left text-sm"><thead className="sticky top-0 bg-slate-50"><tr>{["Plan","Status / term","Benefits remaining","Actions"].map(x=><th key={x} className="p-3">{x}</th>)}</tr></thead>
          <tbody>{rows.items.map(a=><tr key={a.id} className="border-t align-top"><td className="p-3"><strong>{a.plan_name}</strong><p className="text-xs">{a.kind} · {a.currency_code}</p></td>
            <td className="p-3">{a.status.replaceAll("_"," ")}<p className="text-xs">{a.started_on||"Not activated"} → {a.expires_on||"Pending"}</p>{!a.eligible_here&&<p className="text-xs text-amber-800">Not eligible at this branch</p>}</td>
            <td className="p-3">{a.kind==="MEMBERSHIP"?a.discount_percent+"% on services":a.components.map(c=><p key={c.service_id}>{c.service_name}: {c.remaining_quantity}</p>)}</td>
            <td className="p-3"><div className="flex max-w-64 flex-wrap gap-1">
              <button className={secondary} onClick={()=>void open(a,"HISTORY")}>History</button>
              {a.purchase_invoice&&onInvoice&&<button className={secondary} onClick={()=>onInvoice(a.purchase_invoice!.id,a.purchase_invoice!.branch_id)}>Purchase bill</button>}
              {a.can_manage&&a.status==="ACTIVE"&&a.rules[a.kind==="MEMBERSHIP"?"membership_pause_allowed":"package_pause_allowed"]===true&&<button className={secondary} onClick={()=>void open(a,"PAUSE")}>Pause</button>}
              {a.can_manage&&a.status==="PAUSED"&&<button className={secondary} onClick={()=>void open(a,"RESUME")}>Resume</button>}
              {a.can_override_branches&&<button className={secondary} onClick={()=>void open(a,"BRANCHES")}>Eligible branches</button>}
              {a.can_cancel&&<><button className={secondary} onClick={()=>void open(a,"CANCEL")}>Cancel / refund</button><button className={secondary} onClick={()=>void open(a,"REVERSE")}>Correct payment</button></>}
            </div></td></tr>)}</tbody></table>
        {!rows.total&&<p className="p-4 text-sm text-slate-500">No purchased benefits in this branch scope.</p>}
      </div>}
      <Pager page={page} total={rows.total} loading={loading} onChange={setPage}/>
      {selected&&mode==="HISTORY"&&<section className="space-y-2 rounded-xl border p-3">
        <h5 className="font-semibold">{selected.plan_name} · history at the selected branch</h5>
        {history.items.map(e=><div key={e.id} className="border-b py-2 text-sm">{e.event_type.replaceAll("_"," ")} · {new Date(e.created_at).toLocaleString()}{e.quantity_delta?` · ${e.quantity_delta} visits`:""}<p>{e.reason}</p></div>)}
        {!history.total&&<p className="text-sm">No activity at this branch.</p>}<Pager page={historyPage} total={history.total} loading={busy} onChange={setHistoryPage}/>
        <button className={secondary} onClick={clearForm}>Close history</button>
      </section>}
      {selected&&mode&&mode!=="HISTORY"&&<form onSubmit={save} className="space-y-3 rounded-xl border p-4">
        <h5 className="font-bold">{mode==="REVERSE"?"Correct original payment":mode.replaceAll("_"," ")} · {selected.plan_name}</h5>
        {mode==="PAUSE"&&<label className="block text-sm">Pause days<input aria-label="Pause days" required type="number" min="1" max="365" step="1" className={input} value={days} onChange={e=>setDays(e.target.value)}/></label>}
        {mode==="BRANCHES"&&<div className="space-y-2">{branches.filter(b=>b.currency_code===selected.currency_code).map(b=><label key={b.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={eligible.includes(b.id)} onChange={e=>setEligible(old=>e.target.checked?[...old,b.id]:old.filter(id=>id!==b.id))}/>{b.name}</label>)}</div>}
        {mode==="CANCEL"&&cancellation&&<>
          <p className="rounded-xl bg-amber-50 p-3 text-sm">Credit {money(cancellation.credit,cancellation.currency_code)} · Tax credit {money(cancellation.tax_credit,cancellation.currency_code)} · Return to original payments {money(cancellation.refund,cancellation.currency_code)}. Any remaining original debt is corrected first.</p>
          <div className="overflow-auto"><table className="w-full min-w-[450px] text-left text-sm"><thead><tr>{["Original tender","Available","Return amount","Refund reference"].map(x=><th key={x} className="p-2">{x}</th>)}</tr></thead><tbody>{cancellation.original_payments.map(p=><tr key={p.id}><td className="p-2">{p.method}</td><td className="p-2">{money(p.available_amount,cancellation.currency_code)}</td><td className="p-2"><input aria-label={"Refund amount "+p.method} type="number" min="0" max={p.available_amount} step=".01" className={input} value={refunds[p.id]?.amount||"0"} onChange={e=>setRefunds(old=>({...old,[p.id]:{...old[p.id],amount:e.target.value}}))}/></td><td className="p-2"><input aria-label={"Refund reference "+p.method} className={input} maxLength={100} required={Number(refunds[p.id]?.amount)>0&&!["CASH","DEPOSIT"].includes(p.method)} value={refunds[p.id]?.reference||""} onChange={e=>setRefunds(old=>({...old,[p.id]:{...old[p.id],reference:e.target.value}}))}/></td></tr>)}</tbody></table></div>
        </>}
        {mode==="REVERSE"&&cancellation&&<div className="grid gap-2 sm:grid-cols-3">
          <label className="text-sm">Original payment<select aria-label="Original benefit payment" required className={input} value={paymentId} onChange={e=>setPaymentId(e.target.value)}><option value="">Select payment</option>{cancellation.original_payments.map(p=><option key={p.id} value={p.id}>{p.method} · {p.available_amount} {selected.currency_code}</option>)}</select></label>
          <label className="text-sm">Amount<input required className={input} type="number" min=".01" step=".01" value={reverseAmount} onChange={e=>setReverseAmount(e.target.value)}/></label>
          <label className="text-sm">Return reference<input className={input} value={reverseReference} maxLength={100} onChange={e=>setReverseReference(e.target.value)}/></label>
          <p className="text-xs sm:col-span-3">Correcting a payment reopens debt and may suspend benefits until funding is restored.</p>
        </div>}
        <label className="block text-sm">Reason<textarea aria-label="Benefit change reason" required minLength={3} maxLength={250} className={input} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        <button className={primary} disabled={busy||(["CANCEL","REVERSE"].includes(mode)&&!cancellation)}>Confirm reviewed change</button>{" "}
        <button type="button" className={secondary} onClick={clearForm}>Cancel</button>
      </form>}
    </fieldset>
  </div>;
}
