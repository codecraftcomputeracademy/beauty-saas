import { useEffect, useRef, useState } from "react";
import { apiRequest } from "../../lib/api";
import type { BenefitAccount, BenefitPreview } from "../memberships/benefitTypes";

type Selection={scope:string;member:string;packages:Record<string,{id:string;quantity:number}>};
export function useBillingBenefits(token:string,branch:string,customer:string,allowed:boolean,body:Record<string,unknown>) {
  const scope=branch+":"+customer;
  const [selection,setSelection]=useState<Selection>({scope:"",member:"",packages:{}});
  const current=selection.scope===scope?selection:{scope,member:"",packages:{}};
  const [accounts,setAccounts]=useState<{scope:string;items:BenefitAccount[];total:number}>({scope:"",items:[],total:0});
  const [loadError,setLoadError]=useState(""),[reload,setReload]=useState(0),[offset,setOffset]=useState(0);
  const [loading,setLoading]=useState(false);
  const key=useRef(crypto.randomUUID());
  useEffect(()=>{setOffset(0)},[scope]);
  useEffect(()=>{
    let active=true;setLoadError("");
    if(!allowed||!branch||!customer){setLoading(false);return}
    setLoading(true);
    apiRequest<{items:BenefitAccount[];total:number}>("/memberships/accounts?"+new URLSearchParams({
      branch_id:branch,customer_id:customer,limit:"100",offset:String(offset)}),{token})
      .then(data=>{if(active)setAccounts(old=>({scope,total:data.total,items:offset&&old.scope===scope?[...old.items,...data.items]:data.items}))})
      .catch(e=>{if(active)setLoadError(e instanceof Error?e.message:"Unable to load benefits")})
      .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[token,scope,branch,customer,allowed,offset,reload]);
  const selected=allowed&&selection.scope===scope?current:{scope,member:"",packages:{}};
  const lines=(body.lines as {branch_service_id:string;appointment_service_id?:string;quantity:number}[]||[]).map(line=>{
    const choice=selected.packages[line.appointment_service_id||line.branch_service_id];
    return {...line,...(choice?{package_account_id:choice.id,package_quantity:choice.quantity}:{})};
  });
  const hasBenefits=Boolean(selected.member||lines.some(line=>"package_account_id" in line));
  const payload={...body,lines,...(selected.member?{membership_account_id:selected.member}:{})};
  const signature=JSON.stringify({...payload,idempotency_key:key.current});
  const [result,setResult]=useState<{signature:string;data?:BenefitPreview;error?:string}>({signature:""});
  useEffect(()=>{
    if(!hasBenefits)return;
    let active=true;
    const timer=window.setTimeout(()=>void apiRequest<BenefitPreview>("/billing/benefit-preview",{token,method:"POST",body:JSON.parse(signature)})
      .then(data=>{if(active)setResult({signature,data})})
      .catch(e=>{if(active)setResult({signature,error:e instanceof Error?e.message:"Unable to review benefits"})}),200);
    return()=>{active=false;window.clearTimeout(timer)};
  },[token,signature,hasBenefits,reload]);
  const preview=hasBenefits&&result.signature===signature?result.data:undefined;
  const error=hasBenefits&&result.signature===signature?result.error:undefined;
  return {accounts:accounts.scope===scope?accounts.items:[],total:accounts.scope===scope?accounts.total:0,loadError,loading,
    member:selected.member,packages:selected.packages,payload,hasBenefits,preview,error,
    blocked:hasBenefits&&!preview,refresh:()=>{setOffset(0);setResult({signature:""});setReload(x=>x+1)},more:()=>setOffset(x=>x+100),
    chooseMember:(member:string)=>setSelection({...current,member}),
    choosePackage:(line:string,id:string,quantity:number)=>setSelection(old=>{
      const prior=old.scope===scope?old:{scope,member:"",packages:{}};
      const packages={...prior.packages};if(id)packages[line]={id,quantity};else delete packages[line];
      return {...prior,packages};
    }),
    clear:()=>setSelection({scope,member:"",packages:{}})
  };
}
