"use client";

import {useState} from "react";
import Link from "next/link";
import {Link2,Save} from "lucide-react";
import {useLang} from "@/lib/i18n";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {amountInput,field} from "@/lib/forms";
import {patch,post,put} from "@/lib/api";
import type {Preferences} from "@/lib/types";
import {Avatar,Badge,Callout,Card,Definition,Heading,Resource,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Check,Field,Input,Select} from "@/components/ui/fields";
import {Security} from "./security";
import {Connections} from "./connect";

function SaveButton({busy,error}:{busy:boolean;error?:string}){
  const {t}=useLang();
  return <>{error&&<Callout tone="danger">{error}</Callout>}<Button className="self-start" busy={busy} type="submit"><Save/>{t("Сохранить","Save")}</Button></>;
}

function Profile(){
  const {me,t,text,date,org}=useSession();
  const {lang,setLang}=useLang();
  const {run,busy,error}=useAction();
  const [link,setLink]=useState<{token:string;expires_at:string}>();
  return <div className="equal-col">
    <Card title={t("Мой профиль","My profile")}>
      <form className="stack" onSubmit={e=>{e.preventDefault(); const values=new FormData(e.currentTarget);
        void run(()=>patch("/users/me",{name:field(values,"name"),avatar_url:field(values,"avatar_url")||null}))}}>
        <div className="row"><Avatar name={me.name} url={me.avatar_url} size={49}/><div className="min-w-0"><strong className="block truncate">{me.email}</strong><small>{text(me.role)}</small></div></div>
        <Field label={t("Имя","Name")}><Input name="name" required maxLength={150} defaultValue={me.name}/></Field>
        <Field label={t("URL аватара","Avatar URL")}><Input type="url" pattern="https://.+" name="avatar_url" maxLength={1024} defaultValue={me.avatar_url??""} placeholder="https://"/></Field>
        <Field label={t("Язык интерфейса","Interface language")}><Select value={lang} onChange={e=>setLang(e.target.value==="en"?"en":"ru")}><option value="ru">Русский</option><option value="en">English</option></Select></Field>
        <SaveButton busy={busy} error={error}/>
      </form>
    </Card>
    <div className="stack">
      <Card title={org.name}>
        <Definition rows={[[t("Роль","Role"),text(me.role)],[t("Валюта","Currency"),org.currency],[t("Часовой пояс","Time zone"),org.timezone]]}/>
      </Card>
      {org.features.telegram&&<Card title="Telegram">
        <div className="stack">
          {me.telegram_id?<p>ID · {me.telegram_id}</p>:me.demo?<><Callout>{t("В демо-режиме доступен локальный симулятор Telegram.","The demo includes a local Telegram simulator.")}</Callout><Button variant="outline" asChild><Link href="/telegram">{t("Открыть симулятор","Open simulator")}</Link></Button></>:<>
            <p className="muted text-[13px]">{t("Создайте одноразовую команду и отправьте её только боту своей организации.","Generate a one-time command and send it only to your organization’s bot.")}</p>
            {link&&<div className="soft-box"><code>/start {link.token}</code><small className="block mt-2">{t("До","Expires")} {date(link.expires_at,"full")}</small></div>}
            <Button variant="outline" busy={busy} onClick={()=>run(()=>post<{token:string;expires_at:string}>("/auth/telegram-link"),setLink,{message:false,refresh:false})}><Link2/>{t("Создать команду","Generate command")}</Button>
          </>}
        </div>
      </Card>}
    </div>
  </div>
}

function Org(){
  const {org,t}=useSession();
  const {run,busy,error}=useAction();
  const modules={imports:"DataBridge",leads:"LeadPilot",crm:"CRM",telegram:"Telegram"};
  return <form className="stack" onSubmit={e=>{e.preventDefault();const values=new FormData(e.currentTarget);
    const features=Object.fromEntries(Object.keys(modules).map(k=>[k,values.has(k)]));
    const data={name:field(values,"name"),currency:field(values,"currency").toUpperCase(),logo_url:field(values,"logo_url")||null,timezone:field(values,"timezone"),accent:field(values,"accent"),delivery_fee:amountInput(field(values,"delivery_fee")),reminder_minutes:Number(values.get("reminder_minutes")),max_rental_days:Number(values.get("max_rental_days")),auto_assign:values.has("auto_assign"),features};
    void run(()=>patch("/organizations/current",data));
  }}>
    <div className="equal-col">
      <Card title={t("Организация","Organization")}>
        <div className="stack">
          <Field label={t("Название","Name")}><Input name="name" required maxLength={150} defaultValue={org.name}/></Field>
          <Field label={t("URL логотипа","Logo URL")}><Input name="logo_url" type="url" pattern="https://.+" defaultValue={org.logo_url??""} placeholder="https://" maxLength={1024}/></Field>
          <Field label={t("Цвет акцента","Accent color")}><Input name="accent" type="color" defaultValue={org.accent}/></Field>
          <Field label={t("Часовой пояс","Time zone")}><Input name="timezone" list="zones" required defaultValue={org.timezone} maxLength={80}/></Field>
          <datalist id="zones">{["UTC",...Intl.supportedValuesOf("timeZone")].map(s=><option key={s} value={s}/>)}</datalist>
          <Field label={t("Валюта","Currency")} hint={t("Фиксируется после первого заказа.","Locked after the first order.")}><Input name="currency" defaultValue={org.currency} pattern="[A-Za-z]{3}" required maxLength={3}/></Field>
        </div>
      </Card>
      <div className="stack">
        <Card title={t("Аренда и распределение","Rental and assignment")}>
          <div className="stack">
            <Field label={t("Тариф доставки","Delivery fee")}><Input name="delivery_fee" inputMode="decimal" defaultValue={org.delivery_fee} required/></Field>
            <Field label={t("Максимальный срок аренды, дней","Max rental period in days")}><Input name="max_rental_days" type="number" min={1} max={3650} defaultValue={org.max_rental_days} required/></Field>
            <Field label={t("Напоминать за, мин","Reminder lead time in minutes")}><Input name="reminder_minutes" type="number" min={5} max={10080} defaultValue={org.reminder_minutes} required/></Field>
            <Check name="auto_assign" defaultChecked={org.auto_assign}>{t("Подбирать исполнителя при подтверждении","Auto-assign when confirming")}</Check>
          </div>
        </Card>
        <Card title={t("Модули","Modules")}><div className="form-grid">
          {Object.entries(modules).map(([k,name])=><Check key={k} name={k} defaultChecked={org.features[k as keyof typeof modules]}>{name}</Check>)}
        </div></Card>
      </div>
    </div>
    <SaveButton busy={busy} error={error}/>
  </form>;
}

function Notifications(){
  const {t}=useSession();
  const prefs=useData<Preferences>("/settings/notifications");
  const {busy,run,error}=useAction();
  return <Card className="max-w-xl" title={t("Каналы уведомлений","Notification channels")}>
    <Resource query={prefs}>{data=><form className="stack" onSubmit={e=>{e.preventDefault();const fields=new FormData(e.currentTarget);
      void run(()=>put("/settings/notifications",Object.fromEntries(["web","email","telegram","digest"].map(key=>[key,fields.has(key)]))))}}>
      <Check name="web" defaultChecked={data.web}>{t("В веб-панели","In the web app")}</Check>
      <Check name="email" defaultChecked={data.email}>Email</Check>
      <Check name="telegram" defaultChecked={data.telegram}>Telegram</Check>
      <Check name="digest" defaultChecked={data.digest}>{t("Ежедневная сводка","Daily digest")}</Check>
      <SaveButton busy={busy} error={error}/>
    </form>}</Resource>
  </Card>;
}

function Roles(){
  const {me,t,text,admin}=useSession();
  return <Card title={t("Мой доступ","My access")} caption={text(me.role)}>
    <div className="row flex-wrap">{me.permissions.map(item=><Badge key={item} tone="blue">{item}</Badge>)}</div>
    {admin&&<Button asChild variant="outline" className="mt-4"><Link href="/employees">{t("Изменить роли сотрудников","Manage staff roles")}</Link></Button>}
  </Card>
}

export default function Settings(){
  const {t,admin}=useSession();
  const {get,set}=useFilters();
  const tabs:[string,string][]=[["profile",t("Профиль","Profile")],["security",t("Безопасность","Security")],["notifications",t("Уведомления","Notifications")],["roles",t("Роли","Roles")]];
  if(admin)tabs.push(["organization",t("Организация","Organization")],["integrations",t("Интеграции","Integrations")]);
  const tab=tabs.find(([id])=>id===get("tab"))?.[0]??"profile";
  return <>
    <Heading title={t("Настройки","Settings")}/>
    <div><Switcher label={t("Параметры","Options")} items={tabs} value={tab} onChange={tab=>set({tab},true)}/></div>
    {tab==="profile"?<Profile/>:tab==="security"?<Security/>:tab==="notifications"?<Notifications/>:tab==="roles"?<Roles/>:tab==="organization"?<Org/>:<Connections/>}
  </>;
}
