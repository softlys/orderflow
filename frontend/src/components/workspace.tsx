"use client";

import {useEffect,type CSSProperties} from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {LockKeyhole} from "lucide-react";
import {SessionContext,useData,useSession} from "@/lib/hooks";
import {setOrganization} from "@/lib/api";
import {navigation,routeAllowed,type NavItem} from "@/lib/navigation";
import type {Me} from "@/lib/types";
import {Auth,type AuthConfig} from "@/features/auth";
import {Button} from "./ui/button";
import {Empty,Failure,Loading,ScreenLoader} from "./common";
import {Shell} from "./shell";

const Dashboard=dynamic(()=>import("@/features/insights/dashboard"),{loading:()=> <Loading/>});
const Analytics=dynamic(()=>import("@/features/insights/report"),{loading:()=> <Loading/>});
const Orders=dynamic(()=>import("@/features/orders"),{loading:()=> <Loading/>});
const Customers=dynamic(()=>import("@/features/customers"),{loading:()=> <Loading/>});
const Tasks=dynamic(()=>import("@/features/tasks"),{loading:()=> <Loading/>});
const Inventory=dynamic(()=>import("@/features/equipment"),{loading:()=> <Loading/>});
const Team=dynamic(()=>import("@/features/team"),{loading:()=> <Loading/>});
const Calendar=dynamic(()=>import("@/features/calendar"),{loading:()=> <Loading/>});
const Imports=dynamic(()=>import("@/features/imports"),{loading:()=> <Loading/>});
const Leads=dynamic(()=>import("@/features/leads"),{loading:()=> <Loading/>});
const CRM=dynamic(()=>import("@/features/crm"),{loading:()=> <Loading/>});
const Telegram=dynamic(()=>import("@/features/telegram"),{loading:()=> <Loading/>});
const Settings=dynamic(()=>import("@/features/settings"),{loading:()=> <Loading/>});
const Journal=dynamic(()=>import("@/features/journal"),{loading:()=> <Loading/>});

function Page({item,id}:{item:NavItem;id?:string}){
  switch(item.key){
    case "overview":return <Dashboard/>;
    case "orders":return <Orders id={id}/>;
    case "customers":return <Customers id={id}/>;
    case "tasks":return <Tasks id={id}/>;
    case "equipment":return <Inventory id={id}/>;
    case "employees":return <Team id={id}/>;
    case "calendar":return <Calendar/>;
    case "imports":return <Imports id={id}/>;
    case "leads":return <Leads id={id}/>;
    case "crm":return <CRM/>;
    case "telegram":return <Telegram/>;
    case "analytics":return <Analytics/>;
    case "settings":return <Settings/>;
    default:return <Journal type={item.key}/>;
  }
}

function CurrentPage({path}:{path:string[]}){
  const {me,t}=useSession();
  const [route="overview",id]=path;
  const nav=navigation(me,t).flatMap(group=>group.items);
  const item=nav.find(item=>item.key===route);
  if(!item||!item.visible||path.length>2||!routeAllowed(item.key,id,me)){
    return <Shell current={nav[0]}>
      <Empty icon={LockKeyhole} title={t("Страница недоступна","Page unavailable")} hint={t("Проверьте ссылку и права доступа.","Check the link and your access permissions.")} action={<Button asChild><Link href="/">{t("К обзору","Overview")}</Link></Button>}/>
    </Shell>
  }
  return <Shell current={item} id={id}><Page item={item} id={id}/></Shell>;
}

function Authenticated({path}:{path:string[]}){
  const session=useData<Me>("/auth/me",{}, {stale:30_000});
  const me=session.data;
  useEffect(()=>{setOrganization(me?.org_id);return ()=>setOrganization()},[me?.org_id]);
  if(session.error)return <Failure error={session.error} retry={session.refetch}/>;
  if(!me)return <ScreenLoader/>;
  const accent=me.organization.accent;
  const custom=/^#[0-9a-f]{6}$/i.test(accent);
  const theme=custom?{"--accent":accent,"--on-accent":contrast(accent)} as CSSProperties:undefined;
  return <SessionContext.Provider value={me}><div style={theme}>
    <CurrentPage key={me.member_id} path={path[0]==="login"?[]:path}/>
  </div></SessionContext.Provider>;
}

function contrast(hex:string) {
  const [r,g,b]=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);
  return r*.2126+g*.7152+b*.0722>.179?"#000":"#fff";
}

export function Workspace(){
  const config=useData<AuthConfig>("/auth/config",{}, {stale:60_000});
  const path=usePathname().split("/").filter(Boolean);
  useEffect(()=>{
    const listener=()=>window.location.reload();
    const expired=()=>window.location.replace("/login");
    const channel="BroadcastChannel" in window?new BroadcastChannel("orderflow:session"):null;
    channel?.addEventListener("message",listener);
    window.addEventListener("orderflow:expire",expired);
    return ()=>{channel?.close();window.removeEventListener("orderflow:expire",expired)};
  },[]);
  if(config.error)return <Failure error={config.error} retry={config.refetch}/>;
  if(!config.data)return <ScreenLoader/>;
  if(!config.data.authenticated||["reset","invite"].includes(path[0]))return <Auth path={path[0]} config={config.data}/>;
  return <Authenticated path={path}/>;
}
