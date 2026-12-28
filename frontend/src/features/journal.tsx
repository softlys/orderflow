"use client";

import {useState} from "react";
import Link from "next/link";
import {Bell,Check,CheckCheck,ChevronRight,Settings} from "lucide-react";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {post} from "@/lib/api";
import {safeLink} from "@/lib/forms";
import type {Audit,Notice,Page} from "@/lib/types";
import {Badge,Card,Empty,Heading,Resource} from "@/components/common";
import {ActionLabel} from "@/components/activity";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";
import {DataTable,FilterSelect,Pagination,SearchFilter} from "@/components/table";

function Notifications(){
  const {t,date}=useSession();
  const {pick,page}=useFilters();
  const {busy,run}=useAction();
  const data=useData<Page<Notice>>("/notifications",{...pick("status","q"),page},{interval:60_000});
  const unread=useData<Page<Notice>>("/notifications",{status:"unread",size:1},{interval:60_000});
  const mark=(id?:string)=>run(()=>post("/notifications/read",id?{ids:[id]}:{}),undefined,{message:false});
  return <>
    <Heading title={t("Уведомления","Notifications")} extra={unread.data&&unread.data.total>0&&<Badge tone="blue">{unread.data.total}</Badge>} actions={<>
      <Button asChild size="icon" variant="outline"><Link href="/settings?tab=notifications" aria-label={t("Настроить уведомления","Notification settings")}><Settings/></Link></Button>
      <Button variant="outline" onClick={()=>mark()} disabled={!unread.data?.total||busy}><CheckCheck/>{t("Прочитать все","Mark all as read")}</Button>
    </>}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Поиск по уведомлениям","Search notifications")}/>
        <FilterSelect name="status" title={t("Все сообщения","All messages")} options={[{id:"unread",name:t("Непрочитанные","Unread")},{id:"read",name:t("Прочитанные","Read")}]}/>
      </div>
      <Resource query={data}>{result=><>
        {result.items.length?<div className="list flush border-t border-border">
          {result.items.map(n=><div key={n.id} className={n.read?"":"notification-new"}>
            <Badge tone={n.read?"gray":"blue"}><Bell size={16}/></Badge>
            <div className="min-w-0 flex-1">
              <strong>{n.title}</strong>
              <p className="muted mt-1 whitespace-pre-wrap">{n.body}</p>
              <div className="row gap-3 mt-2"><small>{date(n.created_at,"full")}</small>{safeLink(n.link)&&<Link className="text-link" href={safeLink(n.link)} onClick={()=>{if(!n.read)void mark(n.id)}}>{t("Открыть","Open")}</Link>}</div>
            </div>
            {!n.read&&<Button size="icon" variant="ghost" aria-label={t("Отметить прочитанным","Mark as read")} title={t("Прочитано","Mark as read")} onClick={()=>mark(n.id)} disabled={busy}><Check/></Button>}
          </div>)}
        </div>:<Empty icon={Bell} title={t("Уведомлений нет","No notifications")}/>}
        <Pagination data={result}/>
      </>}</Resource>
    </Card>
  </>;
}

function AuditLog(){
  const {t,date,text}=useSession();
  const {pick,page,get}=useFilters();
  const [detail,choose]=useState<Audit>();
  const data=useData<Page<Audit>>("/audit",{...pick("status","q","direction","sort"),page,size:get("size","20")});
  return <>
    <Heading title={t("История действий","Activity log")} subtitle={t("Действия пользователей и автоматические операции организации","User activity and automated operations in this organization")}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Сотрудник, действие или объект","Staff, action or entity")}/>
        <FilterSelect name="status" title={t("Все объекты","All entities")} options={["order","task","customer","equipment","lead","organization","membership","payment","import"]}/>
      </div>
      <Resource query={data}>{result=><>
        <DataTable caption={t("История действий","Activity log")} rows={result.items} columns={[
          {id:"time",title:t("Время","Time"),sort:"created_at",render:x=>date(x.created_at,"full")},
          {id:"author",title:t("Автор","Actor"),render:x=>x.actor_name||t("Система","System")},
          {id:"action",title:t("Действие","Action"),sort:"action",render:x=><button type="button" className="text-link" onClick={()=>choose(x)}><ActionLabel action={x.action}/></button>},
          {id:"entity",title:t("Объект","Entity"),sort:"entity",render:x=><Badge>{text(x.entity)}</Badge>},
          {id:"id",title:"ID",render:x=><code>{x.entity_id?.slice(0,8)}</code>},
          {id:"open",title:"",render:x=><Button variant="ghost" size="tiny" aria-label={t("Детали","Details")} onClick={()=>choose(x)}><ChevronRight/></Button>},
        ]}/>
        <Pagination data={result} resize/>
      </>}</Resource>
    </Card>
    {detail&&<Dialog open onClose={()=>choose(undefined)} title={<ActionLabel action={detail.action}/>} description={date(detail.created_at,"full")}>
      <div className="dialog-body stack">
        <p>{text(detail.entity)} · {detail.entity_id}</p><small>{detail.actor_name} · {detail.action}</small>
        <pre className="soft-box whitespace-pre-wrap">{JSON.stringify(detail.details,null,2)}</pre>
      </div>
    </Dialog>}
  </>;
}

export default function Journal({type}:{type:"notifications"|"audit"}){
  return type==="notifications"?<Notifications/>:<AuditLog/>;
}
