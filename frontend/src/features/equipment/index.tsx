"use client";

import {useState} from "react";
import Link from "next/link";
import Image from "next/image";
import {useRouter} from "next/navigation";
import {AirVent,Boxes,Cable,Drill,HardHat,LampDesk,LayoutGrid,Pencil,Plus,Rows3,Speaker,SprayCan,Wrench,Zap} from "lucide-react";
import {useData,useFilters,useSession} from "@/lib/hooks";
import {shiftDay} from "@/lib/format";
import {queryString} from "@/lib/api";
import {equipmentStates,type Category,type Equipment,type Movement,type Page} from "@/lib/types";
import {Badge,Card,Definition,Empty,Heading,Resource,Status,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Check,Field,Input} from "@/components/ui/fields";
import {DataTable,ExportMenu,Filters,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {RentalCalendar} from "../calendar";
import {EquipmentForm,Service} from "./form";

const designs=[
  [/генер|generat/i,Zap,"amber"],
  [/инструм|tool/i,Drill,"violet"],
  [/компресс|compress/i,AirVent,"cyan"],
  [/свет|light/i,LampDesk,"amber"],
  [/клинин|уборк|clean/i,SprayCan,"green"],
  [/стро|construction/i,HardHat,"blue"],
  [/свар|weld/i,Cable,"red"],
  [/меропр|event|звук/i,Speaker,"violet"],
] as const;

function EquipmentIcon({item}:{item:Equipment}){
  const design=designs.find(([test])=>test.test(item.category));
  const Icon=design?.[1]??Boxes;
  return <span className="equipment-icon badge" data-tone={design?.[2]??"blue"}>
    <Icon size={24}/>
    {item.image_url?.startsWith("https://")&&<Image src={item.image_url} width={66} height={66} alt="" unoptimized referrerPolicy="no-referrer" onError={e=>e.currentTarget.hidden=true}/>}
  </span>;
}

function DateInputs(){
  const {get,set}=useFilters();
  const {t,today}=useSession();
  const start=get("start")||today();
  const valid=Number.isFinite(Date.parse(start));
  const next=shiftDay(valid?start:today(),1);
  return <>
    <Field label={t("Выдача","Pickup")}><Input type="date" value={start} onChange={e=>{
      const value=e.target.value||today();
      set({start:value,...(value>=get("end")?{end:shiftDay(value,1)}:{})});
    }}/></Field>
    <Field label={t("Возврат","Return")}><Input type="date" value={get("end")||next} min={next} onChange={e=>set({end:e.target.value||next})}/></Field>
  </>;
}

function Free({item}:{item:Equipment}){
  const {t}=useSession();
  return <span className="row gap-1.5"><span className={item.available?"success-text":"warning-text"}>{item.available}</span> / {item.quantity} <span className="muted">{t("свободно","available")}</span></span>
}

function Listing(){
  const {manager,t,price,can,customer}=useSession();
  const {get,set,pick,page}=useFilters();
  const filters=pick("q","category_id","status","available_only","start","end","sort","direction");
  const table=get("view")==="table";
  const categories=useData<Category[]>("/categories");
  const query=useData<Page<Equipment>>("/equipment",{...filters,page,size:get("size",table?"20":"12")});
  const link=(item:Equipment)=>"/equipment/"+item.id+queryString(pick("start","end"));
  return <>
    <Heading title={t("Оборудование","Equipment")} extra={query.data&&<Badge>{query.data.total}</Badge>} actions={<>
      <Switcher label={t("Вид каталога","Catalog view")} value={table?"table":"grid"} onChange={view=>set({view,size:""})} items={[["grid",<span key="grid" className="row gap-1"><LayoutGrid/>{t("Каталог","Catalog")}</span>],["table",<span key="table" className="row gap-1"><Rows3/>{t("Таблица","Table")}</span>]]}/>
      {manager&&<ExportMenu entity="equipment" params={filters}/>}
      {can("equipment.write")&&<Button asChild><Link href="/equipment/new"><Plus/>{t("Добавить","Add equipment")}</Link></Button>}
    </>}/>
    <Card flush><div className="toolbar">
      <SearchFilter placeholder={t("Название или SKU","Name or SKU")}/>
      <FilterSelect name="category_id" title={t("Все категории","All categories")} options={categories.data??[]}/>
      <Filters fields={["start","end","status"]}>
        {!customer&&<FilterSelect name="status" title={t("Любое состояние","All conditions")} options={equipmentStates}/>}
        <DateInputs/>
      </Filters>
      <span className="spacer"/>
      <Check checked={get("available_only")==="true"} onChange={e=>set({available_only:e.target.checked||undefined})}>{t("Только доступные","Available only")}</Check>
    </div></Card>
    <Resource query={query} rows={8}>{data=>table?<Card flush>
      <DataTable caption={t("Оборудование","Equipment")} rows={data.items} columns={[
        {id:"name",title:t("Наименование","Name"),sort:"name",render:i=><><Link className="cell-main" href={link(i)}>{i.name}</Link><small>{i.sku}</small></>},
        {id:"category",title:t("Категория","Category"),render:i=>i.category},
        {id:"status",title:t("Состояние","Condition"),sort:"status",render:i=><Status value={i.status}/>},
        {id:"qty",title:t("Остаток","Stock"),sort:"quantity",render:i=><Free item={i}/>},
        {id:"daily",title:t("За сутки","Daily"),sort:"daily_rate",render:i=>price(i.daily_rate),right:true},
        {id:"weekly",title:t("За неделю","Weekly"),sort:"weekly_rate",render:i=>price(i.weekly_rate),right:true},
        {id:"deposit",title:t("Залог","Deposit"),sort:"deposit",render:i=>price(i.deposit),right:true}
      ]}/>
      <Pagination data={data} resize/>
    </Card>:<>
      {data.items.length?<div className="grid-cards">
        {data.items.map(item=><Link className="card equipment-card" key={item.id} href={link(item)}>
          <div className="between"><EquipmentIcon item={item}/><Status value={item.status}/></div>
          <div><small>{item.sku} · {item.category}</small><h3>{item.name}</h3></div>
          <div className="between flex-wrap border-t border-border pt-3">
            <span><strong>{price(item.daily_rate)}</strong><small>{t(" / сут."," / day")}</small></span>
            <Free item={item}/>
          </div>
        </Link>)}
      </div>:<Card><Empty title={t("Ничего не найдено","No matches")}/></Card>}
      <Card flush><Pagination data={data}/></Card>
    </>}</Resource>
  </>;
}

function Details({item}:{item:Equipment}){
  const {can,t,price,date,text,today,manager,customer}=useSession();
  const {get}=useFilters();
  const [edit,show]=useState(false);
  const [repair,service]=useState(false);
  const start=get("start")||today();
  const end=get("end")||shiftDay(Number.isFinite(Date.parse(start))?start:today(),1);
  const free=useData<{available:number;quantity:number}>("/equipment/"+item.id+"/availability",{start,end});
  const admin=can("equipment.write");
  const history=useData<Movement[]>(admin?"/equipment/"+item.id+"/movements":null);
  return <>
    <Heading title={item.name} extra={<Status value={item.status}/>} subtitle={item.category+" · "+item.sku} back="/equipment" actions={<>
      {admin&&item.damaged>0&&<Button variant="outline" onClick={()=>service(true)}><Wrench/>{t("Из ремонта","Repair")}</Button>}
      {admin&&<Button variant="outline" onClick={()=>show(true)}><Pencil/>{t("Изменить","Edit")}</Button>}
    </>}/>
    <div className="two-col">
      <div className="stack">
        <Card title={t("Карточка оборудования","Equipment details")}>
          <div className="stack">
            <div className="row items-start"><EquipmentIcon item={item}/><p className="whitespace-pre-wrap">{item.description||item.category}</p></div>
            <Definition rows={[
              [t("Общее количество","Total stock"),item.quantity],
              ...(!customer?[[t("Повреждено","Damaged"),item.damaged],[t("Местоположение","Location"),item.location],[t("Серийный номер","Serial number"),item.serial_number],[t("Обслуживание","Last service"),date(item.last_service,"long")]] as [string,string|number|null][]:[]),
              ...Object.entries(item.specs),
            ]}/>
          </div>
        </Card>
        {!customer&&<RentalCalendar equipment={item.id}/>}
      </div>
      <div className="stack">
        <Card title={t("Условия аренды","Rental terms")}>
          <div className="stack">
            <Definition rows={[[t("За сутки","Daily"),price(item.daily_rate)],[t("За неделю","Weekly"),price(item.weekly_rate)],[t("Залог","Deposit"),price(item.deposit)]]}/>
            <div className="grid grid-cols-2 gap-2"><DateInputs/></div>
            <Resource query={free} rows={1}>{result=><>
              <div className="between soft-box"><span>{t("Доступно на весь срок","Available for the period")}</span><strong>{result.available} / {result.quantity}</strong></div>
              {result.available>0&&(manager||customer)&&<Button asChild><Link href={"/orders/new"+queryString({equipment_id:item.id,start,end})}><Plus/>{t("Оформить заказ","Create order")}</Link></Button>}
            </>}</Resource>
          </div>
        </Card>
        {admin&&<Card title={t("Движение оборудования","Inventory history")}>
          <Resource query={history}>{rows=>rows.length?<ol className="timeline max-h-96 overflow-auto">{rows.map(move=><li key={move.id}>
            <strong>{text(move.kind)} · {move.quantity}</strong><small>{date(move.created_at,"full")}</small>{move.note&&<p>{move.note}</p>}
            {move.order_id&&manager&&<Link className="text-link" href={"/orders/"+move.order_id}>{t("Открыть заказ","Open order")}</Link>}
          </li>)}</ol>:<Empty/>}</Resource>
        </Card>}
      </div>
    </div>
    {edit&&<EquipmentForm item={item} onClose={()=>show(false)} onSaved={()=>show(false)}/>}
    {repair&&<Service item={item} close={()=>service(false)}/>}
  </>;
}

export default function Inventory({id}:{id?:string}){
  const router=useRouter();
  const query=useData<Equipment>(id&&id!=="new"?"/equipment/"+id:null);
  if(id&&id!=="new")return <Resource query={query}>{item=><Details item={item}/>}</Resource>;
  return <><Listing/>{id==="new"&&<EquipmentForm onClose={()=>router.replace("/equipment")} onSaved={item=>router.replace("/equipment/"+item.id)}/>}</>;
}
