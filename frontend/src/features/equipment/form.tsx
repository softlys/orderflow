"use client";

import {useState} from "react";
import {useSession,useAction,useData} from "@/lib/hooks";
import {post,put} from "@/lib/api";
import {amountInput,field,lines} from "@/lib/forms";
import {equipmentStates,type Equipment,type Category} from "@/lib/types";
import {Actions} from "@/components/common";
import {Dialog} from "@/components/ui/dialog";
import {Field,Input,Select,Textarea} from "@/components/ui/fields";

export function EquipmentForm({item,onClose,onSaved}:{item?:Equipment;onClose:()=>void;onSaved:(item:Equipment)=>void}){
  const {t,org,text}=useSession();
  const categories=useData<Category[]>("/categories");
  const {busy,run,error}=useAction();
  const [retire,ask]=useState(false);
  return <Dialog size="lg" open title={item?t("Изменить оборудование","Edit equipment"):t("Добавить оборудование","Add equipment")} busy={busy} onClose={onClose}>
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      void run(async()=>{
        const entries=lines(field(data,"specs")).map(line=>{
          const i=line.indexOf("=");
          if(i<1||!line.slice(i+1).trim())throw new Error(t("Характеристики указывайте в формате «параметр = значение».","Use “parameter = value” for specifications."));
          return [line.slice(0,i).trim(),line.slice(i+1).trim()];
        });
        if(new Set(entries.map(([name])=>name)).size!==entries.length)throw new Error(t("Название характеристики должно быть уникальным.","Use unique specification names."));
        const payload={name:field(data,"name"),sku:field(data,"sku"),category:field(data,"category"),quantity:Number(data.get("quantity")),
          daily_rate:amountInput(field(data,"daily_rate")),weekly_rate:amountInput(field(data,"weekly_rate"))||null,
          deposit:amountInput(field(data,"deposit"))||"0",status:field(data,"status"),description:field(data,"description"),
          location:field(data,"location"),serial_number:field(data,"serial_number")||null,specs:Object.fromEntries(entries),
          last_service:field(data,"last_service")||null,image_url:field(data,"image_url")||null};
        if(payload.quantity>1&&payload.serial_number)throw new Error(t("Серийный номер относится к одной единице.","A serial number identifies one unit only."));
        if([payload.daily_rate,payload.weekly_rate??"0",payload.deposit].some(s=>!/^\d{1,12}(?:\.\d{1,2})?$/.test(s)))throw new Error(t("Проверьте тарифы и залог.","Check rates and deposit."));
        return item?put<Equipment>("/equipment/"+item.id,payload):post<Equipment>("/equipment",payload);
      },onSaved);
    }}>
      <div className="dialog-body form-grid">
        <Field label={t("Наименование","Name")} required><Input name="name" required maxLength={200} defaultValue={item?.name}/></Field>
        <Field label="SKU" required><Input name="sku" required maxLength={64} defaultValue={item?.sku}/></Field>
        <Field label={t("Категория","Category")} required hint={t("Выберите или введите новую","Choose or enter a new category")}><Input name="category" required list="categories" maxLength={120} autoComplete="off" defaultValue={item?.category}/></Field>
        <datalist id="categories">{categories.data?.map(c=><option key={c.id} value={c.name}/>)}</datalist>
        <Field label={t("Количество","Quantity")} required><Input name="quantity" required type="number" min={0} step={1} max={1_000_000} defaultValue={item?.quantity??1}/></Field>
        <Field required label={t("За сутки","Daily rate")+" · "+org.currency}><Input name="daily_rate" required inputMode="decimal" defaultValue={item?.daily_rate}/></Field>
        <Field label={t("За неделю","Weekly rate")+" · "+org.currency}><Input name="weekly_rate" inputMode="decimal" defaultValue={item?.weekly_rate??""} placeholder={t("По дневному тарифу","7 × daily rate")}/></Field>
        <Field label={t("Залог","Deposit")+" · "+org.currency}><Input name="deposit" inputMode="decimal" defaultValue={item?.deposit??"0"}/></Field>
        <Field label={t("Состояние","Condition")}><Select name="status" defaultValue={item?.status??"available"} onChange={e=>ask(e.target.value==="retired"&&item?.status!=="retired")}>{equipmentStates.map(key=><option key={key} value={key}>{text(key)}</option>)}</Select></Field>
        {retire&&<label className="check span error-text"><input type="checkbox" required/>{t("Подтверждаю списание оборудования","Confirm equipment retirement")}</label>}
        <Field label={t("Местоположение","Location")}><Input name="location" maxLength={200} defaultValue={item?.location}/></Field>
        <Field label={t("Серийный номер","Serial number")}><Input name="serial_number" maxLength={100} defaultValue={item?.serial_number??""}/></Field>
        <Field label={t("Последнее обслуживание","Last service")}><Input name="last_service" type="date" defaultValue={item?.last_service??""}/></Field>
        <Field label={t("Ссылка на изображение","Image URL")}><Input name="image_url" type="url" pattern="https://.+" maxLength={1024} placeholder="https://" defaultValue={item?.image_url??""}/></Field>
        <Field label={t("Описание","Description")}><Textarea name="description" maxLength={4000} defaultValue={item?.description}/></Field>
        <Field label={t("Характеристики","Specifications")} hint={t("Параметр = значение, по одному на строку","Parameter = value, one per line")}><Textarea name="specs" maxLength={4000} defaultValue={Object.entries(item?.specs??{}).map(([k,v])=>k+" = "+v).join("\n")}/></Field>
      </div>
      <Actions onClose={onClose} busy={busy} error={error} submit={item?undefined:t("Добавить оборудование","Add equipment")}/>
    </form>
  </Dialog>;
}

export function Service({item,close}:{item:Equipment;close:()=>void}){
  const {t}=useSession();
  const {run,busy,error}=useAction();
  return <Dialog open title={t("Вернуть из ремонта","Return from repair")} busy={busy} onClose={close}>
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      void run(()=>post("/equipment/"+item.id+"/service",{quantity:Number(data.get("quantity")),note:field(data,"note")}),close)}}>
      <div className="dialog-body stack">
        <Field label={t("Отремонтировано единиц","Repaired units")}><Input type="number" name="quantity" min={1} max={item.damaged} required defaultValue={item.damaged}/></Field>
        <Field label={t("Работы","Service notes")}><Textarea name="note" maxLength={1000}/></Field>
      </div>
      <Actions onClose={close} busy={busy} error={error}/>
    </form>
  </Dialog>;
}
