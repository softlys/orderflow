"use client";

import Link from "next/link";
import {useState} from "react";
import {AlertCircle,CalendarDays,Clock3,Columns3,Rows3,UserRound} from "lucide-react";
import {post} from "@/lib/api";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {orderStates,priorities,paymentStates,sources,type Order,type OrderDetail,type Page} from "@/lib/types";
import {Actions,Badge,Card,Heading,Person,Resource,Status,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";
import {Check,Field,Input,Select,Textarea} from "@/components/ui/fields";
import {StaffPicker} from "@/components/pickers";
import {Columns,DataTable,ExportMenu,Filters,FilterSelect,Pagination,SavedViews,SearchFilter,type Column} from "@/components/table";
import {Board} from "@/components/board";
import {CalendarLabel,EventCalendar} from "../calendar";
import {Detail} from "./detail";
import {OrderForm} from "./form";

function Batch({items,clear}:{items:Order[];clear:()=>void}){
  const {t,text}=useSession();
  const [status,choose]=useState("");
  const [open,show]=useState(false);
  const {busy,run,error}=useAction();
  const allowed=orderStates.filter(value=>items.every(row=>row.transitions.includes(value)));
  const current=allowed.find(x=>x===status)??allowed[0];
  return <div className="bulk-bar">
    <span>{t("Выбрано","Selected")} · {items.length}</span>
    <div className="row flex-wrap">
      {allowed.length?<Button size="sm" onClick={()=>show(true)}>{t("Изменить статус","Update status")}</Button>:<span>{t("Нет общего перехода","No shared transitions")}</span>}
      <Button size="sm" variant="ghost" onClick={clear}>{t("Снять выбор","Clear")}</Button>
    </div>
    <Dialog open={open} onClose={()=>show(false)} title={t("Изменить статус заказов","Update order status")} busy={busy}>
      <form onSubmit={e=>{e.preventDefault();const reason=new FormData(e.currentTarget).get("reason")||null;
        void run(()=>post("/orders/bulk",{orders:items.map(({id,version})=>({id,version})),status:current,reason}),()=>{show(false);clear()})}}>
        <div className="dialog-body stack">
          <p>{items.map(x=>x.number).join(", ")}</p>
          <Field label={t("Новый статус","New status")}><Select value={current} onChange={e=>choose(e.target.value)}>{allowed.map(key=><option key={key} value={key}>{text(key)}</option>)}</Select></Field>
          {current==="cancelled"&&<Field label={t("Причина отмены","Cancellation reason")}><Textarea name="reason" maxLength={1000} required/></Field>}
        </div>
        <Actions onClose={()=>show(false)} busy={busy} error={error} submit={t("Подтвердить изменение","Confirm changes")}/>
      </form>
    </Dialog>
  </div>;
}

function OrderTile({item}:{item:Order}){
  const {price,date,t}=useSession();
  return <Link className="tile" href={"/orders/"+item.id}>
    <div className="between">
      <span className="text-xs muted">{item.number}</span>
      {item.overdue?<Badge tone="red"><Clock3 size={12}/>{t("Срок","Late")}</Badge>:["high","urgent"].includes(item.priority)?<Status value={item.priority}/>:null}
    </div>
    <p>{item.customer_name}</p>
    <div className="row gap-1.5 muted text-xs"><CalendarDays size={14}/>{date(item.start_date)} — {date(item.end_date)}</div>
    <strong>{price(item.total,item.currency)}</strong>
    <div className="foot row">
      {item.assignee_name?<Person name={item.assignee_name}/>:<><UserRound size={15}/>{t("Без исполнителя","Unassigned")}</>}
    </div>
  </Link>;
}

function List(){
  const {t,text,date,price,manager}=useSession();
  const {get,set,page,pick}=useFilters();
  const [selection,choose]=useState<string[]>([]);
  const mode=get("view","table");
  const extra=["source","priority","payment_status","manager_id","assignee_id","overdue","unassigned","start","end"];
  const filters=pick("q","status","sort","direction",...extra);
  const table=mode!=="board"&&mode!=="calendar";
  const query=useData<Page<Order>>(table?"/orders":null,{...filters,page,size:get("size","20")});
  const visible=(query.data?.items??[]).filter(row=>selection.includes(row.id));
  const cols:Column<Order>[]=[
    {id:"number",title:t("Заказ","Order"),sort:"number",render:o=><div className="row gap-1.5">
      <Link href={"/orders/"+o.id} className="text-link">{o.number}</Link>
      {o.possible_duplicate_id&&manager&&<span className="warning-text" title={t("Возможный дубликат","Possible duplicate")}><AlertCircle size={14}/></span>}
    </div>},
    {id:"customer",title:t("Клиент","Customer"),render:o=><Person name={o.customer_name} caption={text(o.source)} href={manager?"/customers/"+o.customer_id:undefined}/>},
    {id:"status",title:t("Статус","Status"),sort:"status",render:o=><><Status value={o.status}/>{o.overdue&&<small className="error-text">{t("Просрочен","Overdue")}</small>}</>},
    {id:"rental",title:t("Период аренды","Rental period"),sort:"start_date",render:o=><span>{date(o.start_date)} — {date(o.end_date)}</span>},
    {id:"assignee",title:t("Исполнитель","Assignee"),render:o=>o.assignee_name?<Person name={o.assignee_name} icon={false}/>:<span className="muted">—</span>},
    {id:"paid",title:t("Оплата","Payment"),render:o=><Status value={o.payment_status}/>},
    {id:"total",title:t("Сумма","Amount"),sort:"total",right:true,render:o=><strong>{price(o.total,o.currency)}</strong>},
    {id:"created",title:t("Создан","Created"),sort:"created_at",render:o=><span className="muted">{date(o.created_at)}</span>},
  ];
  const hidden=get("hidden","created").split(",");
  return <>
    <Heading title={t("Заказы","Orders")} extra={table&&query.data&&<Badge>{query.data.total}</Badge>} actions={<>
      <Switcher label={t("Вид заказов","Order view")} value={mode} onChange={view=>{choose([]);set({view})}} items={[["table",<span key="list" className="row gap-1.5"><Rows3/>{t("Таблица","Table")}</span>],["board",<span key="board" className="row gap-1.5"><Columns3/>{t("Канбан","Kanban")}</span>],["calendar",<CalendarLabel key="calendar"/>]]}/>
      {manager&&<ExportMenu entity="orders" params={filters}/>}
    </>}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Номер заказа или клиент","Order number or customer")}/>
        <FilterSelect name="status" title={t("Все статусы","All statuses")} options={orderStates}/>
        <Filters fields={extra}>
          <FilterSelect name="source" title={t("Все источники","All sources")} options={sources}/>
          <FilterSelect name="priority" title={t("Все приоритеты","All priorities")} options={priorities}/>
          <FilterSelect name="payment_status" title={t("Любая оплата","All payment states")} options={paymentStates}/>
          {manager&&<>
            <StaffPicker managers title={t("Менеджер","Manager")} value={get("manager_id")} placeholder={t("Все","All")} onChange={v=>set({manager_id:v})}/>
            <StaffPicker title={t("Исполнитель","Assignee")} value={get("assignee_id")} placeholder={t("Все","All")} onChange={v=>set({assignee_id:v})}/>
            <Check checked={get("unassigned")==="true"} onChange={e=>set({unassigned:e.target.checked||undefined})}>{t("Без исполнителя","Unassigned")}</Check>
          </>}
          <Check checked={get("overdue")==="true"} onChange={e=>set({overdue:e.target.checked||undefined})}>{t("Просроченные","Overdue")}</Check>
          {mode!=="calendar"&&<>
            <Field label={t("Аренда с","Rental from")}><Input type="date" value={get("start")} onChange={e=>set({start:e.target.value})}/></Field>
            <Field label={t("По","To")}><Input type="date" min={get("start")} value={get("end")} onChange={e=>set({end:e.target.value})}/></Field>
          </>}
        </Filters>
        <span className="spacer"/>
        {table&&<Columns columns={cols}/>}
        <SavedViews/>
      </div>
      {visible.length>0&&table&&<Batch items={visible} clear={()=>choose([])}/>}
      {table&&<Resource query={query}>{data=><>
        <DataTable caption={t("Заказы","Orders")} rows={data.items} columns={cols.filter((c,i)=>!i||!hidden.includes(c.id))} selected={visible.map(o=>o.id)} onSelect={manager?choose:undefined}/>
        <Pagination data={data} resize/>
      </>}</Resource>}
    </Card>
    {mode==="board"&&<Board<Order> statuses={orderStates} path="/orders" filters={filters} render={o=><OrderTile item={o} key={o.id}/>}/>}
    {mode==="calendar"&&<EventCalendar type="orders" filters={filters}/>}
  </>;
}

export default function Orders({id}:{id?:string}){
  const query=useData<OrderDetail>(id&&id!=="new"?"/orders/"+id:null);
  if(!id)return <List/>;
  if(id==="new")return <OrderForm/>;
  return <Resource query={query}>{order=><Detail order={order}/>}</Resource>;
}
