"use client";

import {useState} from "react";
import Link from "next/link";
import {ExternalLink,Mail,MessageCircle,PlugZap,Send,Workflow,type LucideIcon} from "lucide-react";
import {post} from "@/lib/api";
import {useSession,useData,useAction} from "@/lib/hooks";
import type {AIInfo,CRMConfig,TelegramInfo} from "@/lib/modules";
import {Badge,Card,Callout,Resource} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Confirm} from "@/components/ui/dialog";

interface Probe{ok:boolean;message:string}

function Integration({title,mode,configured,path,icon:Icon,link}:{title:string;mode:string;configured:boolean;path:string;icon:LucideIcon;link?:string}){
  const {t,text,me}=useSession();
  const [result,display]=useState<Probe>();
  const [confirm,ask]=useState(false);
  const {run,busy,error}=useAction();
  function test(){
    void run(()=>post<Probe>(path+"/test"),data=>{display(data);ask(false)},{refresh:false,message:false});
  }
  return <Card title={<span className="row"><Icon size={18}/>{title}</span>} actions={<Badge dot tone={configured?"green":"gray"}>{configured?t("Настроено","Configured"):t("Не настроено","Not configured")}</Badge>}>
    <div className="stack">
      <p className="muted text-[13px]">{text(mode)}{["simulator","local"].includes(mode)?" · "+t("демонстрация","demo"):""}</p>
      <div className="row flex-wrap">
        {(configured||mode==="simulator")&&<Button variant="outline" size="sm" busy={busy} onClick={()=>path.endsWith("email")?ask(true):test()}><PlugZap/>{t("Проверить","Test connection")}</Button>}
        {link&&<Button size="sm" asChild variant="link"><Link href={link}>{t("Открыть","Open")}<ExternalLink/></Link></Button>}
      </div>
      {error?<Callout tone="danger">{error}</Callout>:result&&<Callout tone={result.ok?"success":"warning"}>{result.message}</Callout>}
    </div>
    <Confirm open={confirm} onClose={()=>ask(false)} title={t("Отправить тестовое письмо?","Send a test email?")} body={me.email} action={t("Отправить","Send")} busy={busy} onConfirm={test}/>
  </Card>;
}
export function Connections(){
  const {me,t,feature,org}=useSession();
  const mail=useData<{configured:boolean;mode:string}>("/integrations/email");
  const telegram=useData<TelegramInfo>(org.features.telegram?"/telegram/status":null);
  const ai=useData<AIInfo>(feature("leads")?"/ai":null);
  const crm=useData<CRMConfig>(feature("crm")?"/integrations/crm":null);
  return <div className="stack">
    <Callout>{t("Секреты и адреса API задаются в окружении сервера. Здесь можно проверить подключение.","Provider credentials and endpoints are managed on the server. Test a configured connection below.")}</Callout>
    <div className="equal-col">
      {org.features.telegram&&<Resource query={telegram}>{item=><Integration title="Telegram" mode={item.mode} configured={item.configured} path="/telegram" icon={Send} link={me.demo?"/telegram":undefined}/>}</Resource>}
      {feature("crm")&&<Resource query={crm}>{item=><Integration title="CRM · Bitrix24" mode={item.provider} configured={item.configured} path="/integrations/crm" icon={Workflow} link="/crm"/>}</Resource>}
      {feature("leads")&&<Resource query={ai}>{item=><Integration title="LeadPilot" mode={item.provider} configured={item.configured} path="/ai" icon={MessageCircle} link="/leads"/>}</Resource>}
      <Resource query={mail}>{item=><Integration title="Email" mode={item.mode} configured={item.configured} path="/integrations/email" icon={Mail}/>}</Resource>
    </div>
    <Button asChild variant="outline" className="self-start"><Link href="/audit">{t("Журнал событий","Activity log")}</Link></Button>
  </div>
}
