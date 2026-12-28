"use client";

import {useState,useRef} from "react";
import {useRouter} from "next/navigation";
import {useQuery} from "@tanstack/react-query";
import {Calculator,CheckCircle2,Plus,Trash2,Truck,UserPlus} from "lucide-react";
import {api,post,put} from "@/lib/api";
import {useAction,useData,useDebounce,useFilters,useSession} from "@/lib/hooks";
import {amountInput,orderError} from "@/lib/forms";
import {dateTimeInput,shiftDay,toUtc} from "@/lib/format";
import {priorities,sources,type Customer,type OrderInput,type OrderDetail,type Quote,type LineInput} from "@/lib/types";
import type {Lead} from "@/lib/modules";
import {Button} from "@/components/ui/button";
import {Check,Field,Input,Select,Textarea} from "@/components/ui/fields";
import {Callout,Card,Definition,Empty,Heading,Resource} from "@/components/common";
import {StaffPicker,CustomerPicker,EquipmentPicker} from "@/components/pickers";
import {CustomerForm} from "../customers/form";

export function Totals({quote}:{quote:Quote}) {
  const {price,t}=useSession();
  const money=(v:string)=>price(v,quote.currency);
  return <div className="stack">
    <Definition rows={[
      [t("Аренда, дней","Rental days"),quote.days],
      [t("Позиции","Subtotal"),money(quote.subtotal)],
      [t("Доставка","Delivery"),money(quote.delivery_fee)],
      [t("Скидка","Discount"),money(quote.discount)],
    ]}/>
    <div className="between border-t border-border pt-3"><strong>{t("Итого","Total")}</strong><strong className="text-xl">{money(quote.total)}</strong></div>
    <div className="between"><small>{t("Залог отдельно","Refundable deposit")}</small><strong className="text-[13px]">{money(quote.deposit)}</strong></div>
  </div>;
}

function Estimate({input}:{input:OrderInput}){
  const {me,t,price}=useSession();
  const problem=orderError(input,t);
  const fingerprint=problem?"":JSON.stringify({...input,notes:""});
  const pending=useDebounce(fingerprint,400);
  const data=useQuery({
    queryKey:[me.member_id,"quote",pending],
    queryFn:({signal})=>api<Quote>("/orders/quote",{method:"POST",data:JSON.parse(pending),signal}),
    enabled:!!pending&&pending===fingerprint,staleTime:15_000,gcTime:0,retry:false,
  });
  return <Card title={t("Расчёт заказа","Order estimate")}>
    {problem?<Empty icon={Calculator} title={t("Предварительный расчёт","Estimated total")} hint={problem}/>:fingerprint!==pending?<small>{t("Обновляем…","Updating…")}</small>:<Resource query={data}>{quote=><div className="stack">
      <div className="list">{quote.items.map(item=><div key={item.equipment_id}>
        <div className="min-w-0 flex-1"><strong className="block truncate">{item.name}</strong>
          <small>{item.quantity} × {price(item.unit_price,quote.currency)}</small>
          <small className={item.available>=item.quantity?"success-text":"error-text"}>{t("Доступно","Available")} · {item.available}</small>
        </div><strong>{price(item.total,quote.currency)}</strong>
      </div>)}</div>
      <Totals quote={quote}/>
    </div>}</Resource>}
  </Card>;
}

function Lines({items,onChange,start,end}:{items:LineInput[];onChange:(items:LineInput[])=>void;start:string;end:string}){
  const {t}=useSession();
  const update=(index:number,patch:Partial<LineInput>)=>onChange(items.map((item,i)=>index===i?{...item,...patch}:item));
  const params=start&&end>start?{start,end}:{};
  return <Card title={t("Оборудование","Equipment")} actions={<Button variant="outline" size="sm" onClick={()=>onChange([...items,{equipment_id:"",quantity:1}])} disabled={items.length>=100}><Plus/>{t("Добавить позицию","Add item")}</Button>}>
    <div className="stack">{items.map((item,index)=><div className="order-line" key={index}>
      <EquipmentPicker required title={t("Позиция","Item")+" "+(index+1)} value={item.equipment_id} params={params} onChange={id=>update(index,{equipment_id:id})}/>
      <Field label={t("Кол-во","Qty")}><Input type="number" step={1} min={1} max={1_000_000} value={item.quantity||""} required onChange={e=>update(index,{quantity:Number(e.target.value)})}/></Field>
      {items.length>1&&<Button size="icon" variant="ghost" aria-label={t("Удалить позицию","Remove line")+" "+(index+1)} onClick={()=>onChange(items.filter((_,i)=>i!==index))}><Trash2/></Button>}
    </div>)}</div>
  </Card>;
}

interface Props {order?:OrderDetail;copy?:boolean;lead?:Lead;onClose?:()=>void}
export function OrderForm({order,copy=false,lead,onClose}:Props){
  const {org,me,manager,customer,t,today,text}=useSession();
  const {get}=useFilters();
  const router=useRouter();
  const edit=!!order&&!copy;
  const [delivery,setDelivery]=useState(!!(order?.address||lead?.extraction.delivery_required));
  const [adding,addCustomer]=useState(false);
  const [deadline,setDeadline]=useState(edit?dateTimeInput(order.deadline,org.timezone):"");
  const [draft,setDraft]=useState<OrderInput>(()=>{
    const start=edit?order.start_date:lead?.extraction.delivery_date||get("start")||today();
    const items=order?.items.map(x=>({equipment_id:x.equipment_id,quantity:x.quantity}))??
      lead?.suggestions.filter((s,i,array)=>array.findIndex(x=>x.equipment_id===s.equipment_id)===i).slice(0,1).map(s=>({equipment_id:s.equipment_id,quantity:s.quantity??1}));
    const startValid=/^\d{4}-\d{2}-\d{2}$/.test(start)&&Number.isFinite(Date.parse(start));
    return {
      customer_id:me.customer_id||order?.customer_id||lead?.customer_id||get("customer_id"),
      items:items?.length?items:[{equipment_id:get("equipment_id"),quantity:1}],
      start_date:startValid?start:today(),
      end_date:edit?order.end_date:get("end")||shiftDay(startValid?start:today(),lead?.extraction.rental_days||order?.days||1),
      manager_id:manager?order?.manager_id??lead?.manager_id??me.member_id:null,
      source:edit?order.source:lead?"lead":"web",
      address:order?.address??"",delivery_fee:order?.delivery_fee??org.delivery_fee,
      discount:edit?order.discount:"0",priority:customer?"normal":order?.priority??lead?.extraction.priority??"normal",
      deadline:null,notes:order?.notes??"",external_id:edit?order.external_id:null,
    };
  });
  const update=(changes:Partial<OrderInput>)=>setDraft(current=>({...current,...changes}));
  const request:OrderInput={...draft,discount:amountInput(draft.discount)||"0",delivery_fee:delivery?amountInput(draft.delivery_fee)||"0":"0",address:delivery?draft.address.trim():""};
  const customerInfo=useData<Customer>(manager&&draft.customer_id?"/customers/"+draft.customer_id:null);
  const {busy,run,error}=useAction();
  const attempt=useRef<{fingerprint:string;key:string}|null>(null);
  const back=order?"/orders/"+order.id:"/orders";
  const close=()=>onClose?onClose():router.push(back);
  function save(){
    void run(async()=>{
      const issue=orderError(request,t);
      if(issue)throw new Error(issue);
      if(delivery&&!request.address)throw new Error(t("Укажите адрес доставки.","Enter a delivery address."));
      const value={...request,deadline:toUtc(deadline,org.timezone,t)};
      if(edit)return (await put<OrderDetail>("/orders/"+order.id,{...value,version:order.version})).id;
      if(lead){
        const result=await post<Lead>("/leads/"+lead.id+"/confirm",value);
        if(!result.order_id)throw new Error(t("Обращение не подтверждено.","The request was not approved."));
        return result.order_id;
      }
      const fingerprint=JSON.stringify(value);
      if(attempt.current?.fingerprint!==fingerprint)attempt.current={fingerprint,key:crypto.randomUUID()};
      return (await post<OrderDetail>(copy&&order?"/orders/"+order.id+"/copy":"/orders",value,attempt.current.key)).id;
    },id=>router.replace("/orders/"+id),{message:edit?t("Заказ обновлён","Order updated"):t("Заказ создан","Order created")});
  }
  return <>
    {!lead&&<Heading title={edit?t("Редактирование заказа","Edit order"):copy?t("Копия заказа","Copy order"):t("Новый заказ","New order")} subtitle={order?.number} back={back}/>}
    <form className="two-col order-form" onSubmit={e=>{e.preventDefault();save()}}>
      <div className="stack">
        {lead&&<Callout>{t("Проверьте клиента, позиции и даты. Заявка попадёт в заказы только после подтверждения.","Review the customer, items and dates. The order will be created after confirmation.")}</Callout>}
        <Card title={t("Детали аренды","Rental details")} actions={manager&&<Button size="sm" variant="link" onClick={()=>addCustomer(true)}><UserPlus/>{t("Создать клиента","Add customer")}</Button>}>
          <div className="form-grid">
            {manager&&<>
              <div className="span"><CustomerPicker title={t("Клиент","Customer")} required value={draft.customer_id} onChange={id=>update({customer_id:id})}/></div>
              <StaffPicker managers title={t("Менеджер","Manager")} value={draft.manager_id} onChange={id=>update({manager_id:id||null})}/>
              <Field label={t("Приоритет","Priority")}><Select value={draft.priority} onChange={e=>update({priority:e.target.value as OrderInput["priority"]})}>{priorities.map(p=><option key={p} value={p}>{text(p)}</option>)}</Select></Field>
            </>}
            <Field label={t("Дата выдачи","Pickup date")} required><Input type="date" value={draft.start_date} required onChange={e=>{const start=e.target.value;update({start_date:start,...(start&&start>=draft.end_date?{end_date:shiftDay(start,1)}:{})})}}/></Field>
            <Field label={t("Дата возврата","Return date")} required hint={t("День возврата не оплачивается","The return day is not billed")}><Input type="date" value={draft.end_date} min={draft.start_date?shiftDay(draft.start_date,1):undefined} required onChange={e=>update({end_date:e.target.value})}/></Field>
            {manager&&<>
              <Field label={t("Дедлайн","Deadline")+" · "+org.timezone}><Input type="datetime-local" value={deadline} onChange={e=>setDeadline(e.target.value)}/></Field>
              <Field label={t("Источник","Source")}><Select value={draft.source} disabled={!!lead} onChange={e=>update({source:e.target.value})}>{[...new Set([...sources,draft.source])].map(s=><option key={s} value={s}>{text(s)}</option>)}</Select></Field>
            </>}
          </div>
        </Card>
        <Lines items={draft.items} onChange={items=>update({items})} start={draft.start_date} end={draft.end_date}/>
        <Card title={t("Доставка и условия","Delivery and terms")}>
          <div className="form-grid">
            <Check checked={delivery} className="span" onChange={e=>setDelivery(e.target.checked)}><span className="row gap-2"><Truck size={16}/>{t("Доставка клиенту","Delivery to customer")}</span></Check>
            {delivery&&<>
              <Field label={t("Адрес доставки","Delivery address")} className="span" required><Input maxLength={500} required value={draft.address} list="delivery-addresses" onChange={e=>update({address:e.target.value})}/></Field>
              <datalist id="delivery-addresses">{customerInfo.data?.addresses.map(v=><option key={v} value={v}/>)}</datalist>
              <Field label={t("Стоимость доставки","Delivery fee")+" · "+org.currency}><Input inputMode="decimal" disabled={customer} value={draft.delivery_fee} onChange={e=>update({delivery_fee:e.target.value})}/></Field>
            </>}
            {manager&&<Field label={t("Скидка","Discount")+" · "+org.currency}><Input inputMode="decimal" value={draft.discount} onChange={e=>update({discount:e.target.value})}/></Field>}
            <Field label={t("Комментарий к заказу","Order notes")} className="span"><Textarea maxLength={4000} value={draft.notes} onChange={e=>update({notes:e.target.value})}/></Field>
          </div>
        </Card>
      </div>
      <div className="stack estimate">
        <Estimate input={request}/>
        {error&&<Callout tone="danger">{error}</Callout>}
        {lead&&<Check required>{t("Клиент, позиции и даты проверены","I have checked the customer, items and dates")}</Check>}
        <Button type="submit" busy={busy} size="lg"><CheckCircle2/>{edit?t("Сохранить заказ","Save order"):lead?t("Подтвердить заказ","Confirm order"):t("Создать заказ","Create order")}</Button>
        <Button variant="outline" disabled={busy} onClick={close}>{t("Отмена","Cancel")}</Button>
      </div>
    </form>
    {adding&&<CustomerForm onClose={()=>addCustomer(false)} onSaved={item=>{update({customer_id:item.id});addCustomer(false)}}/>}
  </>;
}
