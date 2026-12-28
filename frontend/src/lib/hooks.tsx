"use client";

import {createContext,useContext,useState,useRef,useEffect,useCallback} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import {useSearchParams} from "next/navigation";
import {toast} from "sonner";
import {api,errorText,queryString,type Params} from "./api";
import {useLang} from "./i18n";
import {money,formattedDate,isoDay,label,type Amount} from "./format";
import type {Me} from "./types";

export const SessionContext=createContext<Me|null>(null);
export function useSession(){
  const me=useContext(SessionContext);
  if(!me)throw new Error("Missing session");
  const {t,locale,lang}=useLang();
  const org=me.organization;
  return {
    me,org,t,locale,lang,
    manager:["owner","administrator","manager"].includes(me.role),
    admin:["owner","administrator"].includes(me.role),customer:me.role==="customer",
    can:(p:string)=>me.permissions.includes(p),
    feature:(key:keyof typeof org.features)=>org.features[key]&&me.permissions.includes(key),
    price:(value:Amount|null|undefined,currency=org.currency)=>money(value,currency,locale),
    date:(value:string|null|undefined,format?:Parameters<typeof formattedDate>[3])=>formattedDate(value,org.timezone,locale,format),
    today:()=>isoDay(org.timezone),
    text:(value?:string|null)=>label(value,t),
  };
}
interface QueryOptions {interval?:number;stale?:number}
export function useData<T>(path:string|null,params:Params={},options:QueryOptions={}){
  const me=useContext(SessionContext);
  const url=(path??"")+queryString(params);
  return useQuery({
    queryKey:[me?.member_id??"session",path,url],
    queryFn:({signal})=>api<T>(url,{signal}),enabled:!!path,
    refetchInterval:options.interval||false,staleTime:options.stale??15_000,
  });
}

type ActionOptions={message?:string|false;refresh?:boolean};
export function useAction(){
  const client=useQueryClient();
  const {t}=useLang();
  const locked=useRef(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState<string>();
  const run=useCallback(async <T,>(fn:()=>Promise<T>,done?:(result:T)=>void,options:ActionOptions={})=>{
    if(locked.current)return;
    locked.current=true;
    setBusy(true);setError(undefined);
    try {
      const result=await fn();
      done?.(result);
      if(options.message!==false)toast.success(options.message||t("Изменения сохранены","Changes saved"));
      if(options.refresh!==false)await client.invalidateQueries({predicate:q=>q.queryKey[1]!=="/auth/config"});
    } catch (reason) {
      const message=errorText(reason,t);
      toast.error(message);
      setError(message);
    } finally {locked.current=false;setBusy(false)}
  },[client,t]);
  return {run,busy,error,clear:()=>setError(undefined)};
}

export function useFilters(){
  const search=useSearchParams();
  const set=useCallback((params:Params,reset=false)=>{
    const url=new URL(window.location.href);
    if(reset)url.search="";
    if(!("page" in params))url.searchParams.delete("page");
    for(const [key,value] of Object.entries(params)){
      if(value==null||value==="")url.searchParams.delete(key);
      else url.searchParams.set(key,String(value));
    }
    window.history.replaceState(null,"",url.pathname+url.search);
  },[]);
  const get=(key:string,fallback="")=>search.get(key)??fallback;
  const page=Math.max(1,Math.trunc(Number(get("page")))||1);
  const pick=(...keys:string[])=>Object.fromEntries(keys.map(key=>[key,get(key)]));
  return {search,set,get,page,pick};
}

export function useDebounce(value:string,delay=280) {
  const [result,set]=useState(value);
  useEffect(()=>{
    const timer=window.setTimeout(()=>set(value),delay);
    return ()=>window.clearTimeout(timer);
  },[delay,value]);
  return result;
}

export function broadcastSession(){
  if(!("BroadcastChannel" in window))return;
  const channel=new BroadcastChannel("orderflow:session");
  channel.postMessage("refresh");
  channel.close();
}
