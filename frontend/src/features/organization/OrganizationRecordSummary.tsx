import { useEffect, useState } from 'react'
import { apiRequest } from '../../lib/api'
type Kind='registrations'|'contacts'|'addresses'|'banking'
type Row=Record<string,unknown>&{id:string}
const labels:Record<Kind,string>={registrations:'Registrations & Licences',contacts:'Contacts',addresses:'Addresses',banking:'Banking Details'}
export default function OrganizationRecordSummary({token,kind,onEdit}:{token:string;kind:Kind;onEdit:()=>void}){
 const [rows,setRows]=useState<Row[]>([]);const [loading,setLoading]=useState(true);const [error,setError]=useState('')
 useEffect(()=>{let active=true;setLoading(true);apiRequest<Row[]>(`/organization/${kind}`,{token}).then(v=>{if(active)setRows(v)}).catch(e=>{if(active)setError(e instanceof Error?e.message:'Could not load records')}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[kind,token])
 const title=(r:Row)=>String(r.name??r.registration_type??r.bank_name??r.address_type??'Record')
 const subtitle=(r:Row)=>String(r.registration_number??r.account_number_masked??r.email??r.city??r.address_line_1??'')
 return <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-lg font-bold text-slate-900">{labels[kind]}</h3><p className="mt-1 text-sm text-slate-500">Saved organisation information</p></div><button type="button" onClick={onEdit} className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50">Edit</button></div>{loading?<p className="mt-4 text-sm text-slate-500">Loading…</p>:error?<p role="alert" className="mt-4 text-sm text-red-600">{error}</p>:rows.length?<div className="mt-4 grid gap-3 sm:grid-cols-2">{rows.map(r=><div key={r.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3"><p className="text-sm font-semibold text-slate-800">{title(r)}</p><p className="mt-1 text-xs text-slate-500">{subtitle(r)}</p>{kind==='banking'&&<p className="mt-1 text-xs text-slate-500">Account: {String(r.account_number_masked??'Hidden')}</p>}</div>)}</div>:<p className="mt-4 rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">No information has been added yet.</p>}</section>
}
