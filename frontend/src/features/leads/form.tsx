"use client";

import {useRef,useState} from "react";
import {Plus,Trash2} from "lucide-react";
import {useRouter} from "next/navigation";
import {post,patch} from "@/lib/api";
import {amountInput,field} from "@/lib/forms";
import {useSession,useAction} from "@/lib/hooks";
import {intents,type Lead,type AIProvider} from "@/lib/modules";
import {Actions,Badge,Callout} from "@/components/common";
import {CustomerPicker,StaffPicker} from "@/components/pickers";
import {Dialog} from "@/components/ui/dialog";
import {Button} from "@/components/ui/button";
import {Field,Input,Select,Textarea} from "@/components/ui/fields";

export function ProviderName({provider}:{provider:AIProvider}){
  const {t}=useSession();
  const names={local:t("Локальные правила","Local rules"),openai:"OpenAI",anthropic:"Anthropic Claude",disabled:t("AI отключён","AI disabled")};
  return <Badge tone={provider==="local"?"violet":provider==="disabled"?"gray":"blue"} dot>{names[provider]}</Badge>;
}

export function useIntents(){
  const {t}=useSession();
  return {rental_request:t("Заявка на аренду","Rental request"),price_request:t("Запрос цены","Pricing question"),support:t("Поддержка","Support"),other:t("Другое","Other")};
}

export function NewLead({close,provider}:{close:()=>void;provider:AIProvider}){
  const {t}=useSession();
  const {busy,run,error}=useAction();
  const router=useRouter();
  const [customer,choose]=useState("");
  const [message,set]=useState("");
  const [manager,select]=useState("");
  const attempt=useRef<{value:string;key:string}|null>(null);
  return <Dialog open title={t("Новое обращение","New inquiry")} busy={busy} onClose={close}>
    <form onSubmit={e=>{e.preventDefault(); const data={message:message.trim(),customer_id:customer||null,manager_id:manager||null};
      const value=JSON.stringify(data);
      if(attempt.current?.value!==value)attempt.current={value,key:crypto.randomUUID()};
      void run(async()=>{
        if(!data.message)throw new Error(t("Введите обращение.","Enter a message."));
        return post<Lead>("/leads",data,attempt.current?.key);
      },lead=>{close();router.push("/leads/"+lead.id)},{message:t("Обращение принято","Inquiry received")})}}>
      <div className="dialog-body stack">
        <CustomerPicker optional title={t("Клиент","Customer")} value={customer} onChange={choose}/>
        <StaffPicker managers title={t("Менеджер","Manager")} value={manager} onChange={select}/>
        <Field label={t("Сообщение клиента","Customer message")} required><Textarea value={message} onChange={e=>set(e.target.value)} rows={6} maxLength={4000} required placeholder={t("Нужны три генератора на пять дней…","We need three generators for five days…")}/></Field>
        <ProviderName provider={provider}/>
        {["openai","anthropic"].includes(provider)&&<Callout tone="warning">{t("Текст пойдёт внешней модели. Исключите персональные данные.","The message will go to an external provider. Remove personal data.")}</Callout>}
      </div>
      <Actions onClose={close} error={error} busy={busy} submit={provider==="disabled"?t("Принять вручную","Save manually"):t("Разобрать обращение","Process inquiry")}/>
    </form>
  </Dialog>;
}

export function EditLead({item,close}:{item:Lead;close:()=>void}){
  const {t,text}=useSession();
  const x=item.extraction;
  const [customer,choose]=useState(item.customer_id??"");
  const [manager,select]=useState(item.manager_id??"");
  const [items,setItems]=useState(x.items);
  const names=useIntents();
  const {run,busy,error}=useAction();
  return <Dialog size="lg" open title={t("Проверить данные","Review details")} busy={busy} onClose={close}>
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      const method=field(data,"delivery");
      const extraction={intent:field(data,"intent"),items,rental_days:Number(data.get("days"))||null,budget:amountInput(field(data,"budget"))||null,currency:field(data,"currency").toUpperCase(),delivery_required:method?method==="yes":null,delivery_date:field(data,"date")||null,priority:field(data,"priority")};
      void run(()=>patch("/leads/"+item.id,{customer_id:customer||null,manager_id:manager||null,extraction,draft_reply:field(data,"reply")||undefined}),close);
    }}>
      <div className="dialog-body form-grid">
        <CustomerPicker optional title={t("Клиент","Customer")} value={customer} onChange={choose}/>
        <StaffPicker managers title={t("Менеджер","Manager")} value={manager} onChange={select}/>
        <Field label={t("Тип обращения","Intent")}><Select name="intent" defaultValue={x.intent}>{intents.map(k=><option key={k} value={k}>{names[k]}</option>)}</Select></Field>
        <Field label={t("Приоритет","Priority")}><Select name="priority" defaultValue={x.priority}>{["normal","high"].map(k=><option key={k} value={k}>{text(k)}</option>)}</Select></Field>
        <Field label={t("Срок аренды, дней","Rental days")}><Input name="days" type="number" defaultValue={x.rental_days??""} min={1} max={3650}/></Field>
        <Field label={t("Способ получения","Delivery method")}><Select name="delivery" defaultValue={x.delivery_required==null?"":x.delivery_required?"yes":"no"}>
          <option value="">{t("Не указан","Unknown")}</option><option value="yes">{t("Доставка","Delivery")}</option><option value="no">{t("Самовывоз","Pickup")}</option>
        </Select></Field>
        <Field label={t("Бюджет","Budget")}><Input name="budget" inputMode="decimal" defaultValue={x.budget??""}/></Field>
        <Field label={t("Валюта","Currency")}><Input name="currency" defaultValue={x.currency} maxLength={3} pattern="[a-zA-Z]{3}" required/></Field>
        <Field label={t("Предполагаемая дата","Tentative date")}><Input name="date" type="date" defaultValue={x.delivery_date??""}/></Field>
        <div className="between span"><strong>{t("Запрошенные позиции","Requested items")}</strong><Button size="sm" variant="outline" disabled={items.length>=20} onClick={()=>setItems([...items,{product:"",quantity:null}])}><Plus/>{t("Добавить","Add item")}</Button></div>
        {items.map((entry,i)=><div className="order-line span" key={i}>
          <Field label={t("Товар","Product")}><Input value={entry.product} required maxLength={120} onChange={e=>setItems(items.map((v,k)=>k===i?{...v,product:e.target.value}:v))}/></Field>
          <Field label={t("Кол-во","Qty")}><Input type="number" value={entry.quantity??""} min={1} max={10_000} onChange={e=>setItems(items.map((v,k)=>k===i?{...v,quantity:Number(e.target.value)||null}:v))}/></Field>
          <Button size="icon" variant="ghost" aria-label={t("Удалить позицию","Remove item")} onClick={()=>setItems(items.filter((_,k)=>k!==i))}><Trash2/></Button>
        </div>)}
        <Field label={t("Черновик ответа","Reply draft")} className="span"><Textarea name="reply" rows={4} maxLength={4000} defaultValue={item.draft_reply}/></Field>
      </div>
      <Actions busy={busy} onClose={close} error={error}/>
    </form>
  </Dialog>;
}
