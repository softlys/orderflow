"use client";

import {useState} from "react";
import {useSearchParams} from "next/navigation";
import {useForm} from "react-hook-form";
import {z} from "zod";
import {zodResolver} from "@hookform/resolvers/zod";
import {ArrowRight,Eye,EyeOff,FlaskConical,KeyRound,LockKeyhole,ShieldCheck} from "lucide-react";
import {useLang,type Translate} from "@/lib/i18n";
import {label} from "@/lib/format";
import {broadcastSession,useAction} from "@/lib/hooks";
import {post} from "@/lib/api";
import {Button} from "@/components/ui/button";
import {Field,Input,Select} from "@/components/ui/fields";
import {Brand,Preferences,Callout} from "@/components/common";

export interface AuthConfig {registration:boolean;demo:boolean;authenticated:boolean}
type Mode="login"|"register"|"forgot"|"invite"|"reset";
const demoRoles=["owner","manager","employee","customer"] as const;

export function credentialsSchema(mode:Mode,t:Translate){
  const name=t("Укажите имя","Enter your name");
  const min=t("Не менее 12 символов","Use at least 12 characters");
  const validEmail=z.email(t("Введите корректный email","Enter a valid email address"));
  return z.object({
    name:mode==="register"||mode==="invite"?z.string().trim().min(1,name):z.string().optional(),
    organization:mode==="register"?z.string().trim().min(1,t("Укажите название","Enter the organization name")):z.string().optional(),
    email:["login","register","forgot"].includes(mode)?z.string().trim().pipe(validEmail):z.string().optional(),
    password:mode==="forgot"?z.string().optional():mode==="login"?z.string().min(1,t("Введите пароль","Enter your password")):z.string().min(12,min),
  });
}

function AuthFields({mode,setMode,config}:{mode:Mode;setMode:(mode:Mode)=>void;config:AuthConfig}){
  const {t}=useLang();
  const [shown,show]=useState(false);
  const [role,setRole]=useState<string>("owner");
  const [done,setDone]=useState(false);
  const {run,busy,error}=useAction();
  const token=useSearchParams().get("token");
  const {register,handleSubmit,formState:{errors}}=useForm({resolver:zodResolver(credentialsSchema(mode,t)),shouldUnregister:true});
  const headings={
    login:t("Вход в OrderFlow","Sign in to OrderFlow"),
    register:t("Создание организации","Create an organization"),
    forgot:t("Восстановление пароля","Recover your password"),
    invite:t("Приглашение в команду","Join your team"),
    reset:t("Новый пароль","New password"),
  };
  const hints={
    login:t("Введите данные рабочего аккаунта.","Enter your work account details."),
    register:t("Вы станете владельцем нового пространства.","You will own this new workspace."),
    forgot:t("Отправим ссылку для сброса пароля на вашу почту.","We’ll send a reset link to your inbox."),
    invite:t("Укажите своё имя и задайте пароль. Если у вас есть аккаунт, введите текущий пароль.","Enter your name and set a password. If you have an account, use your current password."),
    reset:t("Задайте новый пароль для входа в аккаунт.","Set a new password to sign in."),
  };
  function complete(){
    broadcastSession();
    const path=window.location.pathname;
    if(path==="/reset"||path==="/invite"||path==="/login"||mode!=="login")window.location.replace("/");
    else window.location.reload();
  }
  const submit=handleSubmit(data=>{
    const route=mode==="invite"?"accept":mode;
    const payload=mode==="reset"||mode==="invite"?{...data,token}:data;
    void run(()=>post("/auth/"+route,payload),()=>{
      if(mode==="forgot"||mode==="reset")setDone(true);
      else complete();
    },{refresh:false,message:false});
  });
  const passwordTitle=shown?t("Скрыть пароль","Hide password"):t("Показать пароль","Show password");
  const missing=(mode==="reset"||mode==="invite")&&!token;
  return <div className="auth-fields">
    <div><h1>{headings[mode]}</h1><p className="muted mt-2">{hints[mode]}</p></div>
    {done?<Callout tone="success">{mode==="forgot"?t("Если аккаунт существует, письмо со ссылкой уже отправлено.","If the account exists, we’ve sent a reset link."):t("Пароль изменён. Войдите с новым паролем.","Password changed. Sign in with your new password.")}</Callout>:
    missing?<Callout tone="warning">{t("Откройте полную ссылку из письма.","Open the full link from your email.")}</Callout>:
    <form className="stack" onSubmit={submit} noValidate>
      {mode==="register"&&<Field label={t("Организация","Organization")} error={errors.organization?.message}><Input {...register("organization")} autoComplete="organization" maxLength={120}/></Field>}
      {(mode==="register"||mode==="invite")&&<Field label={t("Ваше имя","Your name")} error={errors.name?.message}><Input {...register("name")} autoComplete="name" maxLength={120}/></Field>}
      {["login","register","forgot"].includes(mode)&&<Field label={t("Электронная почта","Email")} error={errors.email?.message}><Input type="email" placeholder="name@example.com" autoComplete="email" {...register("email")}/></Field>}
      {mode!=="forgot"&&<div>
        <div className="between mb-1.5 text-[13px] font-medium"><label htmlFor="password">{t("Пароль","Password")}</label>
          {mode==="login"&&!config.demo&&<button type="button" className="text-link" onClick={()=>setMode("forgot")}>{t("Забыли пароль?","Forgot password?")}</button>}
        </div>
        <div className="password-input"><Input id="password" type={shown?"text":"password"} {...register("password")} autoComplete={mode==="login"||mode==="invite"?"current-password":"new-password"} maxLength={128}/>
          <Button size="tiny" variant="ghost" aria-label={passwordTitle} onClick={()=>show(!shown)}>{shown?<EyeOff/>:<Eye/>}</Button>
        </div>
        {errors.password?<small className="error-text" role="alert">{errors.password.message}</small>:mode!=="login"&&<small>{t("Не менее 12 символов","At least 12 characters")}</small>}
      </div>}
      {error&&<Callout tone="danger">{error}</Callout>}
      <Button type="submit" busy={busy} size="lg">
        {mode==="login"?t("Войти","Sign in"):mode==="forgot"?t("Отправить ссылку","Send link"):mode==="register"?t("Создать организацию","Create organization"):mode==="invite"?t("Принять приглашение","Accept invitation"):t("Обновить пароль","Update password")}
        <ArrowRight/>
      </Button>
    </form>}
    {mode==="login"&&config.demo&&<section className="auth-demo">
      <div className="row"><FlaskConical size={17}/><h3>{t("Демо-режим","Demo mode")}</h3></div>
      <p>{t("Познакомьтесь с Rentora на вымышленных данных.","Explore Rentora with fictional business data.")}</p>
      <div className="row"><Select aria-label={t("Демо-роль","Demo role")} className="flex-1" value={role} onChange={e=>setRole(e.target.value)}>
        {demoRoles.map(r=><option key={r} value={r}>{label(r,t)}</option>)}
      </Select>
      <Button variant="outline" busy={busy} onClick={()=>run(()=>post("/auth/demo",{role}),complete,{refresh:false,message:false})}>{t("Войти в демо","Try demo")}<ArrowRight/></Button></div>
    </section>}
    {mode==="login"?(config.registration&&<p className="text-center text-[13px] muted">{t("Нет рабочего пространства?","No workspace yet?")} <button type="button" className="text-link" onClick={()=>setMode("register")}>{t("Создать","Get started")}</button></p>):<Button variant="link" onClick={()=>setMode("login")}>{t("Вернуться ко входу","Back to sign in")}</Button>}
  </div>;
}

export function Auth({config,path}:{config:AuthConfig;path:string}){
  const {t}=useLang();
  const [mode,setMode]=useState<Mode>(path==="invite"||path==="reset"?path:"login");
  return <main className="auth">
    <aside className="auth-cover">
      <Brand/>
      <div className="auth-message">
        <div className="eyebrow">ORDERFLOW &nbsp; / &nbsp; {t("РАБОЧЕЕ ПРОСТРАНСТВО","WORKSPACE")}</div>
        <h2>{t("От первой заявки до возврата оборудования","From first inquiry to equipment return")}</h2>
        <p>{t("Заказы, клиенты и загрузка команды в одном рабочем пространстве.","Manage orders, customers and team workloads in a single workspace.")}</p>
        <div className="auth-flow" aria-hidden>{[KeyRound,ShieldCheck,LockKeyhole].map((Icon,i)=><span key={i}><Icon size={26}/></span>)}</div>
      </div>
      <div className="text-xs opacity-85">OrderFlow &nbsp;·&nbsp; Business Automation Platform</div>
    </aside>
    <div className="auth-panel">
      <div className="auth-bar"><div className="lg:hidden"><Brand/></div><div className="row gap-1"><Preferences/></div></div>
      <AuthFields key={mode} mode={mode} setMode={setMode} config={config}/>
    </div>
  </main>;
}
