"use client";

import {useState} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {CalendarDays,Clock3,Plus,UserRound} from "lucide-react";
import {useFilters,useSession} from "@/lib/hooks";
import type {OrderDetail} from "@/lib/types";
import {Badge,Callout,Card,Definition,Empty,Heading,Person,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Activity} from "@/components/activity";
import {DataTable} from "@/components/table";
import {Operations,Duplicates,SyncOrder} from "./actions";
import {OrderForm,Totals} from "./form";
import {Payments} from "./payments";

function Items({order}:{order:OrderDetail}){
  const {price,date,t}=useSession();
  return <Card title={t("Состав заказа","Order items")} caption={date(order.start_date,"long")+" — "+date(order.end_date,"long")} flush>
    <DataTable compact caption={t("Позиции заказа","Order items")} rows={order.items.map(x=>({...x,id:x.equipment_id}))} columns={[
      {id:"name",title:t("Оборудование","Equipment"),render:x=><><Link className="cell-main" href={"/equipment/"+x.id}>{x.name}</Link><small>{x.sku}</small></>},
      {id:"qty",title:t("Кол-во","Qty"),render:x=>x.quantity,right:true},
      {id:"returned",title:t("Возврат","Returned"),render:x=>x.returned,right:true},
      {id:"price",title:t("За период","Unit price"),render:x=>price(x.unit_price,order.currency),right:true},
      {id:"total",title:t("Сумма","Amount"),render:x=><strong>{price(x.total,order.currency)}</strong>,right:true},
    ]}/>
    <div className="border-t border-border p-5"><div className="max-w-sm ml-auto"><Totals quote={order}/></div></div>
  </Card>;
}

function Details({order}:{order:OrderDetail}){
  const {t,date,text,manager,feature}=useSession();
  const client=order.customer;
  return <div className="stack">
    <Card title={t("Клиент","Customer")}>
      <div className="stack gap-3">
        <Person name={order.customer_name} href={manager?"/customers/"+order.customer_id:undefined} caption={client?.company}/>
        {client&&<Definition rows={[[t("Телефон","Phone"),client.phone],["Email",client.email]]}/>}
        <div className="soft-box"><small>{order.address?t("Доставка","Delivery"):t("Самовывоз","Pickup")}</small>{order.address&&<p>{order.address}</p>}</div>
      </div>
    </Card>
    <Card title={t("Ответственные","People and deadlines")}>
      <Definition rows={[
        [t("Менеджер","Manager"),order.manager_name],[t("Исполнитель","Assignee"),order.assignee_name||t("Не назначен","Not assigned")],
        [t("Приоритет","Priority"),<Status key="priority" value={order.priority}/>],
        [t("Дедлайн","Deadline"),<span key="deadline" className={order.overdue?"error-text":""}>{date(order.deadline,"full")}</span>],
        [t("Источник","Source"),text(order.source)],
      ]}/>
    </Card>
    <Payments order={order}/>
    {feature("crm")&&<Card title="CRM" actions={<SyncOrder id={order.id}/>}>
      <Definition rows={[[t("Сделка","Deal"),order.crm_id],[t("Внешний ID","External ID"),order.external_id]]}/>
    </Card>}
    <Card title={t("История статусов","Status history")}>
      <ol className="timeline">
        {order.history.map((entry,i)=><li key={i}>
          <Status value={entry.status}/>
          <small>{date(entry.created_at,"full")} · {entry.actor_name||t("Система","System")}</small>
          {entry.reason&&<p>{entry.reason}</p>}
        </li>)}
      </ol>
    </Card>
  </div>
}

export function Detail({order}:{order:OrderDetail}){
  const {t,manager,customer,date}=useSession();
  const {get,set}=useFilters();
  const router=useRouter();
  const [snapshot,freeze]=useState<OrderDetail>();
  const edit=get("action")==="edit"&&manager&&["new","clarification"].includes(order.status);
  const copy=get("action")==="copy"&&(manager||customer);
  if(edit||copy)return <OrderForm order={snapshot??order} copy={copy} onClose={()=>{freeze(undefined);set({action:""})}}/>;
  return <>
    <Heading back="/orders" title={order.number} extra={<><Status value={order.status}/>{order.overdue&&<Badge tone="red"><Clock3 size={12}/>{t("Просрочен","Overdue")}</Badge>}</>} subtitle={t("Создан","Created")+" "+date(order.created_at,"full")} actions={<Operations order={order} onEdit={copy=>{freeze(order);set({action:copy?"copy":"edit"});window.scrollTo(0,0)}}/>}/>
    <Duplicates order={order}/>
    {order.cancel_reason&&<Callout tone="warning">{t("Причина отмены","Cancellation reason")} · {order.cancel_reason}</Callout>}
    <div className="two-col">
      <div className="stack">
        <Items order={order}/>
        {order.notes&&<Card title={t("Комментарий к заказу","Order notes")}><p className="whitespace-pre-wrap">{order.notes}</p></Card>}
        {!customer&&<Card title={t("Связанные задачи","Linked tasks")} actions={manager&&!["completed","cancelled"].includes(order.status)&&<Button variant="link" size="sm" onClick={()=>router.push("/tasks/new?order_id="+order.id)}><Plus/>{t("Добавить","Add task")}</Button>} flush>
          {order.tasks.length?<div className="list flush">{order.tasks.map(task=><Link key={task.id} href={"/tasks/"+task.id}>
            <UserRound size={17} className="muted"/><div className="min-w-0 flex-1"><strong className="block truncate">{task.title}</strong><small>{task.assignee_name} · {date(task.deadline,"time")}</small></div>
            <Status value={task.status}/>
          </Link>)}</div>:<Empty icon={CalendarDays} title={t("Задач пока нет","No linked tasks")}/>}
        </Card>}
        <Activity entity="order" id={order.id}/>
      </div>
      <Details order={order}/>
    </div>
  </>;
}
