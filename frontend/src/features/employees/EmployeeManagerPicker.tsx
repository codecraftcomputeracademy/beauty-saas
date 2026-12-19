import {useEffect, useState} from "react"
import {getEmployee, getEmployeeDirectory, type Employee} from "../../lib/api"

export function EmployeeManagerPicker({token, value, exclude, onChange}: {token: string; value: string; exclude?: string; onChange: (id: string) => void}) {
  const [query,setQuery]=useState(""),[items,setItems]=useState<Employee[]>([]),[selected,setSelected]=useState<Employee|null>(null),[error,setError]=useState("");
  useEffect(() => {
    let active=true;
    if(value) void getEmployee(token,value).then(item=>{if(active)setSelected(item)}).catch(e=>{if(active)setError(e.message)});
    else setSelected(null);
    return()=>{active=false};
  },[token,value]);
  useEffect(() => {
    let active=true;
    const timer=setTimeout(()=>{void getEmployeeDirectory(token,query,0,"ACTIVE").then(page=>{if(active){setItems(page.items);setError("")}}).catch(e=>{if(active)setError(e.message)})},200);
    return()=>{active=false;clearTimeout(timer)};
  },[token,query]);
  const options=items.filter(item=>item.id!==exclude);
  if(selected && !options.some(item=>item.id===selected.id))options.unshift(selected);
  return <div className="text-sm font-medium text-slate-700">
    <label>Find reporting manager<input className="mt-1 w-full rounded-xl border border-slate-200 p-2.5" placeholder="Search employee name or code" value={query} onChange={e=>setQuery(e.target.value)}/></label>
    <label className="mt-2 block">Reporting manager<select className="mt-1 w-full rounded-xl border border-slate-200 p-2.5" value={value} onChange={e=>onChange(e.target.value)}>
      <option value="">No reporting manager</option>{options.map(item=><option key={item.id} value={item.id}>{item.display_name || [item.first_name,item.last_name].filter(Boolean).join(" ")} · {item.employee_code}</option>)}
    </select></label>{error&&<p role="alert">{error}</p>}
  </div>
}
