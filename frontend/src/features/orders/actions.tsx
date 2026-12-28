"use client";

import {useState} from "react";
import Link from "next/link";
import {ArrowRight,CalendarPlus,Check,Copy,CornerUpLeft,MoreHorizontal,Pencil,RefreshCcw,UserRoundPlus,X} from "lucide-react";
import {post} from "@/lib/api";
import {useAction,useSession} from "@/lib/hooks";
import {field} from "@/lib/forms";
import {shiftDay} from "@/lib/format";
import type {OrderDetail,OrderState} from "@/lib/types";
import {Actions,Callout,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog,Confirm} from "@/components/ui/dialog";
import {Field,Input,Textarea} from "@/components/ui/fields";
import {Menu,MenuItem} from "@/components/ui/menu";
import {StaffPicker} from "@/components/pickers";

const verbs:Record<OrderState,[string,string]>={
  new:["В новые","Move to new"],clarification:["На уточнение","Request details"],confirmed:["Подтвердить заказ","Confirm order"],
  assigned:["Назначить","Assign"],preparing:["Начать подготовку","Start preparation"],ready:["Готов к выдаче","Mark ready"],
  delivering:["В доставку","Send out"],issued:["Выдать","Issue equipment"],awaiting_return:["Ожидать возврат","Await return"],
  returned:["Принять возврат","Record return"],completed:["Завершить заказ","Complete order"],cancelled:["Отменить заказ","Cancel order"]
};
type Operation=OrderState|"assign"|"extend"|"review";
type Args={order:OrderDetail};

function ReturnLines({order}:Args){
  const {t}=useSession();
  return <div className="stack gap-3">
    <Callout>{t("Введите фактическое количество. Для частичного возврата уменьшите его или укажите ноль.","Enter actual returned quantities. For partial returns, reduce the value or set a line to zero.")}</Callout>
    {order.items.filter(x=>x.returned<x.quantity).map(item=><div key={item.equipment_id} className="soft-box stack gap-2">
      <strong>{item.name}</strong>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t("Вернули","Returned")}><Input name={"qty-"+item.equipment_id} type="number" step={1} min={0} required max={item.quantity-item.returned} defaultValue={item.quantity-item.returned}/></Field>
        <Field label={t("Повреждено","Damaged")}><Input name={"damage-"+item.equipment_id} type="number" step={1} min={0} required max={item.quantity-item.returned} defaultValue={0}/></Field>
      </div>
    </div>)}
    <Field label={t("Комментарий","Comment")}><Textarea name="note" maxLength={1000}/></Field>
  </div>;
}

function OperationDialog({order,op,close}:Args&{op:Operation;close:()=>void}){
  const {t,date}=useSession();
  const [employee,choose]=useState("");
  const {run,busy,error}=useAction();
  const name=op==="assign"?t("Назначить исполнителя","Assign employee"):op==="extend"?t("Продлить аренду","Extend rental"):op==="review"?t("Подтвердить отдельный заказ","Keep both orders"):t(...verbs[op]);
  async function submit(data:FormData){
    const base="/orders/"+order.id+"/";
    const version=order.version;
    if(op==="assign")return post<OrderDetail>(base+"assign",{version,assignee_id:employee||null});
    if(op==="review")return post<OrderDetail>(base+"review",{version});
    if(op==="extend")return post<OrderDetail>("/rentals/"+order.id+"/extend",{version,end_date:field(data,"end_date")});
    if(op==="returned"){
      const lines=order.items.map(({equipment_id})=>({equipment_id,quantity:Number(data.get("qty-"+equipment_id)),damaged:Number(data.get("damage-"+equipment_id))}));
      if(lines.some(i=>i.damaged>i.quantity))throw new Error(t("Повреждённых единиц не может быть больше, чем возвращённых.","Damaged quantity cannot exceed returned quantity."));
      const items=lines.filter(x=>x.quantity>0);
      if(!items.length)throw new Error(t("Укажите хотя бы одну единицу.","Return at least one unit."));
      return post<OrderDetail>("/rentals/"+order.id+"/return",{version,items,note:field(data,"note")});
    }
    const reason=field(data,"reason");
    return post<OrderDetail>(base+"transition",{version,status:op,reason:reason||null});
  }
  return <Dialog open title={name} onClose={close} description={order.number} busy={busy}>
    <form onSubmit={e=>{e.preventDefault(); const data=new FormData(e.currentTarget);void run(()=>submit(data),close)}}>
      <div className="dialog-body stack">
        {op==="assign"?<>
          <StaffPicker title={t("Исполнитель","Assignee")} placeholder={t("Автоматический подбор","Automatic assignment")} value={employee} onChange={choose}/>
          {!employee&&<Callout>{t("Система учтёт график и текущую загрузку. Если свободных сотрудников нет, заказ останется в очереди.","Availability and workload will be checked. If no one is available, the order will stay in the queue.")}</Callout>}
        </>:op==="extend"?<>
          <p>{t("Текущая дата возврата","Current return date")} · {date(order.end_date,"long")}</p>
          <Field label={t("Новая дата возврата","New return date")} required><Input name="end_date" required type="date" min={shiftDay(order.end_date,1)}/></Field>
          <Callout>{t("Срок и стоимость аренды будут пересчитаны.","The rental period and total will be recalculated.")}</Callout>
        </>:op==="returned"?<ReturnLines order={order}/>:op==="review"?<Callout tone="warning">{t("Оба похожих заказа сохранятся. Подтвердите, что клиенту действительно нужны два заказа.","Both orders will be kept. Confirm that the customer wants two separate orders.")}</Callout>:<>
          <div className="row flex-wrap"><Status value={order.status}/><ArrowRight size={16}/><Status value={op}/></div>
          {op==="confirmed"&&<Callout>{t("Оборудование будет забронировано на весь срок аренды.","Equipment will be reserved for the whole rental period.")}</Callout>}
          {op==="issued"&&<Callout tone="warning">{t("Подтвердите фактическую выдачу всех позиций клиенту.","Confirm that the customer received all equipment.")}</Callout>}
          {op==="cancelled"&&<Callout tone="warning">{t("Резервы и открытые задачи будут отменены.","Reservations and open tasks will be cancelled.")}</Callout>}
          <Field label={op==="cancelled"?t("Причина отмены","Cancellation reason"):t("Комментарий","Comment")} required={op==="cancelled"}><Textarea name="reason" maxLength={1000} required={op==="cancelled"}/></Field>
        </>}
      </div>
      <Actions onClose={close} busy={busy} error={error} submit={op==="cancelled"?t("Подтвердить отмену","Confirm cancellation"):t("Подтвердить","Confirm")}/>
    </form>
  </Dialog>;
}

export function Operations({order,onEdit}:Args&{onEdit:(copy:boolean)=>void}){
  const {t,manager,customer}=useSession();
  const [op,choose]=useState<Operation>();
  const editable=manager&&["new","clarification"].includes(order.status);
  const assignable=manager&&["confirmed","assigned"].includes(order.status);
  const extend=manager&&["confirmed","assigned","preparing","ready","delivering","issued","awaiting_return"].includes(order.status);
  const transitions=order.transitions.filter(s=>s!=="cancelled"&&s!=="assigned");
  const main=transitions.includes("confirmed")?"confirmed":transitions.includes("returned")?"returned":transitions[0];
  const assignPrimary=assignable&&!order.assignee_id;
  const cancel=order.transitions.includes("cancelled");
  const menu=manager||customer||cancel||transitions.length>1;
  return <>
    {editable&&<Button variant="outline" onClick={()=>onEdit(false)}><Pencil/>{t("Изменить","Edit")}</Button>}
    {assignPrimary?<Button onClick={()=>choose("assign")}><UserRoundPlus/>{t("Назначить исполнителя","Assign employee")}</Button>:
      main&&<Button onClick={()=>choose(main)}>{main==="returned"?<CornerUpLeft/>:<Check/>}{t(...verbs[main])}</Button>}
    {menu&&<Menu trigger={<Button variant="outline" size="icon" aria-label={t("Действия с заказом","Order actions")}><MoreHorizontal/></Button>}>
      {assignable&&!assignPrimary&&<MenuItem onSelect={()=>choose("assign")}><UserRoundPlus/>{t("Переназначить","Reassign")}</MenuItem>}
      {transitions.filter(s=>s!==main||assignPrimary).map(s=><MenuItem key={s} onSelect={()=>choose(s)}><ArrowRight/>{t(...verbs[s])}</MenuItem>)}
      {extend&&<MenuItem onSelect={()=>choose("extend")}><CalendarPlus/>{t("Продлить аренду","Extend rental")}</MenuItem>}
      {(manager||customer)&&<MenuItem onSelect={()=>onEdit(true)}><Copy/>{t("Копировать заказ","Copy order")}</MenuItem>}
      {cancel&&<MenuItem danger onSelect={()=>choose("cancelled")}><X/>{t("Отменить заказ","Cancel order")}</MenuItem>}
    </Menu>}
    {op&&<OperationDialog order={order} op={op} close={()=>choose(undefined)}/>}
  </>;
}

export function Duplicates({order}:Args){
  const {manager,t}=useSession();
  const [review,show]=useState(false);
  if(!order.possible_duplicate_id||!manager||order.status==="cancelled")return null;
  return <div className="between flex-wrap soft-box">
    <span>{t("Найден","Found a")} <Link href={"/orders/"+order.possible_duplicate_id} className="text-link">{t("похожий заказ","similar order")}</Link>. {t("Проверьте, нужны ли обе заявки.","Check whether both requests are needed.")}</span>
    <Button variant="outline" size="sm" onClick={()=>show(true)}>{t("Это отдельный заказ","Keep both orders")}</Button>
    {review&&<OperationDialog op="review" order={order} close={()=>show(false)}/>}
  </div>
}

export function SyncOrder({id}:{id:string}){
  const {t,feature}=useSession();
  const {busy,run}=useAction();
  const [open,show]=useState(false);
  if(!feature("crm"))return null;
  return <>
    <Button size="sm" variant="outline" onClick={()=>show(true)}><RefreshCcw/>{t("Синхронизировать","Sync")}</Button>
    <Confirm open={open} title={t("Передать заказ в CRM?","Send to CRM?")} body={t("Контакт клиента, сумма и статус будут переданы подключённому провайдеру CRM.","The customer contact, amount and stage will be sent to your configured CRM.")} onClose={()=>show(false)} busy={busy} action={t("Синхронизировать","Sync")} onConfirm={()=>run(()=>post("/integrations/crm/sync",{order_id:id}),()=>show(false),{message:t("Запрос передан в CRM","CRM sync requested")})}/>
  </>;
}
