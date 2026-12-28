"use client";

import {useState} from "react";
import {useAction,useSession} from "@/lib/hooks";
import {customerInput} from "@/lib/forms";
import {post,put} from "@/lib/api";
import {sources,type Customer} from "@/lib/types";
import {Actions} from "@/components/common";
import {Dialog} from "@/components/ui/dialog";
import {Field,Input,Select,Textarea} from "@/components/ui/fields";
import {StaffPicker} from "@/components/pickers";

export function CustomerForm({item,onClose,onSaved}:{item?:Customer;onClose:()=>void;onSaved:(c:Customer)=>void}){
  const {t,text}=useSession();
  const [manager,select]=useState(item?.manager_id??"");
  const {busy,run,error}=useAction();
  return <Dialog size="lg" open title={item?t("Редактировать клиента","Edit customer"):t("Новый клиент","New customer")} onClose={onClose} busy={busy}>
    <form onSubmit={e=>{
      e.preventDefault();const values=new FormData(e.currentTarget);
      void run(async()=>{
        const payload=customerInput(values,manager,t);
        return item?put<Customer>("/customers/"+item.id,payload):post<Customer>("/customers",payload);
      },onSaved);
    }}>
      <div className="dialog-body form-grid">
        <Field label={t("Имя","First name")} required><Input name="name" defaultValue={item?.name} autoComplete="off" maxLength={150} required/></Field>
        <Field label={t("Фамилия","Last name")}><Input name="last_name" defaultValue={item?.last_name} maxLength={100}/></Field>
        <Field label={t("Телефон","Phone")} hint={t("Укажите телефон или email","Enter a phone number or email")}><Input name="phone" type="tel" defaultValue={item?.phone??""} maxLength={40}/></Field>
        <Field label="Email"><Input name="email" type="email" defaultValue={item?.email??""} maxLength={320}/></Field>
        <Field label={t("Компания","Company")}><Input name="company" defaultValue={item?.company} maxLength={180}/></Field>
        <Field label="Telegram"><Input name="telegram_username" defaultValue={item?.telegram_username} placeholder="@username" maxLength={100}/></Field>
        <Field label={t("Источник","Source")}><Select name="source" defaultValue={item?.source??"web"}>{[...new Set([...sources,"phone","email",item?.source??"web"])].map(key=><option key={key} value={key}>{text(key)}</option>)}</Select></Field>
        <StaffPicker managers title={t("Менеджер","Manager")} value={manager} onChange={select}/>
        <Field label={t("Статус","Status")}><Select name="status" defaultValue={item?.status??"active"}>{["active","vip","archived"].map(k=><option value={k} key={k}>{text(k)}</option>)}</Select></Field>
        <Field label={t("Теги через запятую","Tags, separated by commas")}><Input name="tags" defaultValue={item?.tags.join(", ")}/></Field>
        <Field label={t("Адреса доставки","Delivery addresses")} hint={t("По одному адресу на строку","One address per line")}><Textarea name="addresses" defaultValue={item?.addresses.join("\n")}/></Field>
        <Field label={t("Заметки","Notes")}><Textarea name="notes" defaultValue={item?.notes} maxLength={4000}/></Field>
      </div>
      <Actions onClose={onClose} busy={busy} error={error} submit={item?undefined:t("Создать клиента","Create customer")}/>
    </form>
  </Dialog>;
}
