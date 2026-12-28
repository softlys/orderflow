"use client";

import {useState,useId} from "react";
import {Popover} from "radix-ui";
import {Check,ChevronsUpDown,X} from "lucide-react";
import {useData,useDebounce,useSession} from "@/lib/hooks";
import type {Customer,Employee,Equipment,Order,Page} from "@/lib/types";
import type {Params} from "@/lib/api";
import {Button} from "./ui/button";
import {SearchBox,Select} from "./ui/fields";
import {Empty,Resource} from "./common";

type PickerProps={value?:string|null;onChange:(id:string)=>void;title:string;optional?:boolean;required?:boolean;disabled?:boolean};

export function Picker<T extends {id:string}>({value,onChange,title,optional,path,format,params,required,disabled}:{path:string;format:(item:T)=>string;params?:Params}&PickerProps){
  const [open,show]=useState(false); const optionsId=useId();
  const [search,change]=useState("");
  const [recent,remember]=useState<T>();
  const q=useDebounce(search);
  const {t}=useSession();
  const result=useData<Page<T>>(open?path:null,{...params,q,size:30});
  const cached=recent?.id===value?recent:result.data?.items.find(i=>i.id===value);
  const detail=useData<T>(value&&!cached?path+"/"+value:null);
  const row=cached??detail.data;
  const label=row?format(row):value?"…":t("Выберите из списка","Choose an option");
  return <div className="field">
    <span>{title}{required&&<span className="error-text"> *</span>}</span>
    <div className="row gap-1">
      <Popover.Root open={open} onOpenChange={show}>
        <Popover.Trigger asChild><button type="button" disabled={disabled} className="input picker-trigger" aria-label={title} aria-expanded={open} aria-required={required} role="combobox" aria-controls={open?optionsId:undefined}>
          <span className={value?"truncate":"truncate hint"}>{label}</span><ChevronsUpDown size={15}/>
        </button></Popover.Trigger>
        <Popover.Portal><Popover.Content sideOffset={5} collisionPadding={10} align="start" className="menu picker-menu">
          <SearchBox value={search} onChange={change} placeholder={t("Поиск","Search")+" · "+title.toLowerCase()} autoFocus/>
          <Resource query={result} rows={2}>{data=>
            <div className="picker-options" role="listbox" id={optionsId} aria-label={title}>{data.items.length?data.items.map(item=>
              <button type="button" key={item.id} role="option" aria-selected={value===item.id} onClick={()=>{remember(item);onChange(item.id);show(false);change("")}}>
                <span>{format(item)}</span>{value===item.id&&<Check size={16}/>}
              </button>):<Empty title={t("Совпадений нет","No matches")}/>}
              {data.total>data.items.length&&<small className="block p-2">{t("Уточните запрос, чтобы увидеть больше результатов.","Refine your search to see more results.")}</small>}
            </div>}
          </Resource>
        </Popover.Content></Popover.Portal>
      </Popover.Root>
      {value&&optional&&<Button size="tiny" disabled={disabled} variant="ghost" aria-label={t("Снять выбор","Clear selection")} onClick={()=>onChange("")}><X/></Button>}
    </div>
    {detail.error&&<small className="error-text">{t("Не удалось загрузить запись","Could not load record")}</small>}
  </div>;
}

export function CustomerPicker(props:PickerProps) {
  return <Picker<Customer> path="/customers" format={c=>[c.name,c.last_name,c.company?"· "+c.company:"",c.phone||c.email].filter(Boolean).join(" ")} {...props}/>;
}
export function OrderPicker(props:PickerProps){
  return <Picker<Order> path="/orders" format={o=>o.number+" · "+o.customer_name} {...props}/>;
}
export function EquipmentPicker({params,...props}:PickerProps&{params?:Params}){
  const {price,t}=useSession();
  return <Picker<Equipment> path="/equipment" params={params} format={e=>e.name+" · "+e.sku+" · "+price(e.daily_rate)+t("/сут","/day")} {...props}/>;
}

export function StaffPicker({value,onChange,title,required,disabled,managers=false,placeholder}:{managers?:boolean;placeholder?:string}&PickerProps){
  const {text,t}=useSession();
  const team=useData<Page<Employee>>("/employees",{size:100});
  return <label className="field">
    <span>{title}{required&&<span className="error-text"> *</span>}</span>
    <Select disabled={disabled||team.isPending} required={required} value={value??""} onChange={e=>onChange(e.target.value)}>
      <option value="">{placeholder??t("Не назначен","Not assigned")}</option>
      {team.data?.items.filter(e=>e.id===value||e.active&&(!managers||["manager","owner","administrator"].includes(e.role))).map(e=><option key={e.id} value={e.id}>{e.name} · {text(e.role)}</option>)}
    </Select>
    {team.error&&<small className="error-text">{t("Не удалось загрузить сотрудников","Could not load employees")}</small>}
  </label>
}
