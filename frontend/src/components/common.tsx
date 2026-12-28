"use client";

import {type ReactNode} from "react";
import Image from "next/image";
import Link from "next/link";
import {useTheme} from "next-themes";
import {AlertCircle,ArrowLeft,ArrowRight,CheckCircle2,Inbox,Info,Languages,Moon,RefreshCw,Sun,TriangleAlert,type LucideIcon} from "lucide-react";
import {Button} from "./ui/button";
import {useLang} from "@/lib/i18n";
import {initials,label} from "@/lib/format";
import {errorText} from "@/lib/api";
import {cn} from "@/lib/utils";

export function Brand(){return <div className="brand"><Image src="/orderflow.svg" alt="" width={33} height={33} priority/>OrderFlow</div>}

export function Preferences(){
  const {t,lang,setLang}=useLang();
  const {theme,setTheme}=useTheme();
  return <>
    <Button size="icon" variant="ghost" title={t("Переключить на английский","Switch to Russian")} aria-label={t("Переключить на английский","Switch to Russian")} onClick={()=>setLang(lang==="ru"?"en":"ru")}><Languages/></Button>
    <Button size="icon" variant="ghost" title={t("Сменить тему","Toggle theme")} aria-label={t("Сменить тему","Toggle theme")} onClick={()=>setTheme(theme==="dark"?"light":"dark")}>
      <Moon className="dark:hidden"/><Sun className="hidden dark:block"/>
    </Button>
  </>
}

export function Avatar({name,url,size=32}:{name:string;url?:string|null;size?:number}){
  const tone=["blue","violet","mint","sun","sky","rose"][Array.from(name).reduce((n,c)=>n+c.charCodeAt(0),0)%6];
  return <span aria-hidden className={"avatar avatar-"+tone} style={{width:size,height:size,fontSize:Math.round(size*.36)}}>
    {initials(name)}
    {url?.startsWith("https://")&&<Image src={url} alt="" width={size} height={size} unoptimized referrerPolicy="no-referrer" onError={e=>e.currentTarget.hidden=true}/>}
  </span>
}

export function Person({name,caption,href,icon=true}:{name:string;caption?:ReactNode;href?:string;icon?:boolean}) {
  const title=name||"—";
  const content=<>{icon&&<Avatar name={title}/>}<span className="min-w-0"><span className="block truncate font-medium">{title}</span>{caption&&<small className="block truncate">{caption}</small>}</span></>;
  return href?<Link href={href} className="person" title={title}>{content}</Link>:<span className="person" title={title}>{content}</span>;
}

export function Heading({title,subtitle,actions,back,extra}:{title:ReactNode;subtitle?:ReactNode;actions?:ReactNode;back?:string;extra?:ReactNode}){
  const {t}=useLang();
  return <header className="page-heading">
    <div className="row gap-3">
      {back&&<Button asChild size="icon" variant="outline"><Link href={back} aria-label={t("Назад к списку","Back to list")}><ArrowLeft/></Link></Button>}
      <div className="min-w-0"><div className="row flex-wrap"><h1>{title}</h1>{extra}</div>{subtitle&&<p>{subtitle}</p>}</div>
    </div>
    {actions&&<div className="row flex-wrap">{actions}</div>}
  </header>
}

export function Card({title,caption,actions,children,className,flush=false}:{title?:ReactNode;caption?:ReactNode;actions?:ReactNode;children:ReactNode;className?:string;flush?:boolean}){
  return <section className={cn("card",className)}>
    {(title||actions)&&<div className="card-title"><div className="min-w-0"><h2>{title}</h2>{caption&&<p>{caption}</p>}</div>{actions}</div>}
    {flush?children:<div className="card-content">{children}</div>}
  </section>;
}
export function More({href,children}:{href:string;children:ReactNode}){
  return <Button variant="link" size="sm" asChild><Link href={href}>{children}<ArrowRight/></Link></Button>;
}

export type Tone="green"|"red"|"amber"|"blue"|"violet"|"cyan"|"gray";
const stateColors: Record<string,Tone>={
  new:"blue",clarification:"amber",confirmed:"cyan",assigned:"violet",preparing:"blue",ready:"green",delivering:"violet",
  issued:"blue",awaiting_return:"amber",returned:"cyan",completed:"green",cancelled:"gray",
  accepted:"cyan",in_progress:"blue",review:"violet",rework:"amber",done:"green",converted:"green",
  available:"green",reserved:"blue",rented:"violet",maintenance:"amber",damaged:"red",retired:"gray",
  paid:"green",partial:"amber",unpaid:"gray",refunded:"violet",overdue:"red",urgent:"red",high:"amber",
  active:"green",vip:"violet",archived:"gray",blocked:"red",failed:"red",queued:"amber",processing:"blue",validating:"blue",
  enabled:"green",disabled:"gray",payment:"green",refund:"red",deposit:"blue",deposit_return:"violet"
};
export function toneFor(status:string):Tone{return stateColors[status]??"gray"}
export function Badge({children,tone="gray",dot=false,className}:{children:ReactNode;tone?:Tone;dot?:boolean;className?:string}){
  return <span className={cn("badge",className)} data-tone={tone}>{dot&&<span className="dot"/>}{children}</span>
}
export function Status({value,children}:{value:string;children?:ReactNode}){
  const {t}=useLang();
  return <Badge tone={toneFor(value)} dot>{children??label(value,t)}</Badge>
}
export function Callout({children,tone="info"}:{children:ReactNode;tone?:"warning"|"danger"|"info"|"success"}){
  const Icon={warning:TriangleAlert,danger:AlertCircle,info:Info,success:CheckCircle2}[tone];
  return <div className="callout" data-tone={tone} role={tone==="danger"?"alert":undefined}><Icon/><div className="min-w-0">{children}</div></div>;
}

export function Empty({title,hint,icon:Icon=Inbox,action}:{title?:ReactNode;hint?:ReactNode;icon?:LucideIcon;action?:ReactNode}) {
  const {t}=useLang();
  return <div className="empty"><span><Icon size={22}/></span><strong>{title??t("Пока нет записей","No records yet")}</strong>{hint&&<p>{hint}</p>}{action}</div>;
}

export function Failure({error,retry}:{error:unknown;retry?:()=>void}){
  const {t}=useLang();
  return <div role="alert"><Empty icon={AlertCircle} title={t("Не удалось загрузить данные","Could not load data")} hint={errorText(error,t)} action={retry&&<Button variant="outline" size="sm" onClick={()=>retry()}><RefreshCw/>{t("Повторить","Retry")}</Button>}/></div>;
}

export function Loading({rows=4}:{rows?:number}){
  const {t}=useLang();
  return <div className="stack gap-3 p-5" role="status" aria-label={t("Загрузка","Loading")}>
    {Array.from({length:rows},(_,i)=><div className="skeleton h-8" style={{width:i===0?"56%":i===rows-1?"82%":"100%"}} key={i}/>)}
  </div>
}

export function ScreenLoader(){
  const {t}=useLang();
  return <div className="centered min-h-dvh" role="status" aria-label={t("Загрузка","Loading")}><Brand/><span className="skeleton h-1.5 w-36"/></div>;
}

export function Resource<T>({query,children,rows}:{query:{data:T|undefined;error:unknown;refetch:()=>void};children:(value:T)=>ReactNode;rows?:number}){
  if(query.error)return <Failure error={query.error} retry={query.refetch}/>;
  if(query.data===undefined)return <Loading rows={rows}/>;
  return children(query.data);
}

export function Definition({rows}:{rows:[ReactNode,ReactNode][]}){
  return <dl className="definition">{rows.map(([key,value],i)=><div key={i}><dt>{key}</dt><dd>{value==null||value===""?"—":value}</dd></div>)}</dl>;
}

export function Actions({onClose,busy,submit,error}:{onClose:()=>void;busy:boolean;submit?:string;error?:string}){
  const {t}=useLang();
  return <div className="form-actions">
    {error&&<div className="w-full"><Callout tone="danger">{error}</Callout></div>}
    <Button variant="outline" onClick={onClose} disabled={busy}>{t("Отмена","Cancel")}</Button>
    <Button type="submit" busy={busy}>{submit??t("Сохранить","Save")}</Button>
  </div>;
}

export function Switcher<T extends string>({items,value,onChange,label}:{items:[T,ReactNode][];value:string;onChange:(k:T)=>void;label:string}){
  return <div className="segment" role="group" aria-label={label}>{items.map(([id,text])=><button type="button" key={id} aria-pressed={value===id} onClick={()=>onChange(id)}>{text}</button>)}</div>;
}
