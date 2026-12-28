"use client";

import {useState} from "react";
import Link from "next/link";
import {useQuery} from "@tanstack/react-query";
import {CalendarDays,ChevronLeft,ChevronRight} from "lucide-react";
import {api,queryString,type Params} from "@/lib/api";
import {shiftDay,isoDay} from "@/lib/format";
import {useData,useSession,useFilters} from "@/lib/hooks";
import type {Order,Task,Reservation,Page} from "@/lib/types";
import {Card,Heading,Resource,Status,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";

interface Entry {id:string;title:string;href:string;start:string;end:string;status:string;overdue:boolean}
type MonthKind="orders"|"tasks";

export function calendarRange(month:string){
  const first=month+"-01";
  const start=shiftDay(first,-((new Date(first).getUTCDay()+6)%7));
  const next=shiftDay(first,32).slice(0,7)+"-01";
  const last=shiftDay(next,-1);
  const end=shiftDay(last,6-((new Date(last).getUTCDay()+6)%7));
  const length=Math.round((Date.parse(end)-Date.parse(start))/86_400_000)+1;
  return {start,end,days:Array.from({length},(_,i)=>shiftDay(start,i))};
}
function useMonth(){
  const {today}=useSession();
  const {get,set}=useFilters();
  const requested=get("month");
  const month=/^\d{4}-(0[1-9]|1[0-2])$/.test(requested)?requested:today().slice(0,7);
  const range=calendarRange(month);
  function move(delta:number){
    const target=delta?shiftDay(month+"-01",delta<0?-1:32):today();
    set({month:target.slice(0,7)});
  }
  return {month,...range,move};
}

function Month({entries}:{entries:Entry[]}){
  const {month,days,move}=useMonth();
  const {t,date,today,locale}=useSession();
  const [detail,choose]=useState<string>();
  const byDay=(day:string)=>entries.filter(e=>e.start<=day&&e.end>=day);
  return <Card flush title={<span className="capitalize">{date(month+"-01","month")}</span>} actions={<div className="row gap-1">
    <Button size="tiny" variant="outline" aria-label={t("Предыдущий месяц","Previous month")} onClick={()=>move(-1)}><ChevronLeft/></Button>
    <Button size="sm" variant="ghost" onClick={()=>move(0)}>{t("Сегодня","Today")}</Button>
    <Button size="tiny" variant="outline" aria-label={t("Следующий месяц","Next month")} onClick={()=>move(1)}><ChevronRight/></Button>
  </div>}>
    <div className="calendar-grid">
      {days.slice(0,7).map(day=><div className="weekday capitalize" key={"w"+day}>{new Intl.DateTimeFormat(locale,{weekday:"short",timeZone:"UTC"}).format(new Date(day))}</div>)}
      {days.map(day=>{
        const events=byDay(day);
        return <div key={day} className={"day-cell"+(day===today()?" today":"")+(day.startsWith(month)?"":" other")}>
          <span className="day-number">{Number(day.slice(-2))}</span>
          {events.slice(0,3).map(e=><Link className="calendar-event" key={e.id} href={e.href} title={e.title} aria-invalid={e.overdue||undefined}><span className="truncate">{e.title}</span></Link>)}
          {events.length>3&&<button type="button" className="day-extra" onClick={()=>choose(day)}>+ {events.length-3} {t("ещё","more")}</button>}
          {events.length>0&&<button type="button" className={"day-summary"+(events.some(x=>x.overdue)?" overdue":"")} onClick={()=>choose(day)} aria-label={date(day,"long")+" · "+events.length}>{events.length}</button>}
        </div>
      })}
    </div>
    {!entries.length&&<p className="p-4 text-center text-[13px] muted">{t("На этот период ничего не запланировано.","No events in this period.")}</p>}
    {detail&&<Dialog open title={date(detail,"long")} onClose={()=>choose(undefined)}>
      <div className="dialog-body list">{byDay(detail).map(e=><Link href={e.href} key={e.id} className="justify-between">
        <span className="min-w-0"><strong className="block truncate">{e.title}</strong><small>{date(e.start)}{e.start!==e.end?" — "+date(e.end):""}</small></span><Status value={e.status}/>
      </Link>)}</div>
    </Dialog>}
  </Card>;
}

export function RentalCalendar({equipment}:{equipment:string}){
  const {start,end}=useMonth();
  const data=useData<Reservation[]>("/reservations",{start,end,equipment_id:equipment});
  return <Resource query={data}>{result=><Month entries={result.filter(r=>r.status!=="cancelled").map(r=>({id:r.id,title:r.number+" × "+r.quantity,href:"/orders/"+r.order_id,start:r.start_date,end:shiftDay(r.end_date,-1),status:r.status,overdue:false}))}/>}</Resource>;
}

export function EventCalendar({type,filters={}}:{type:MonthKind;filters?:Params}){
  const {start,end}=useMonth();
  const {me,org}=useSession();
  const query=useQuery({
    queryKey:[me.member_id,"calendar",type,start,end,filters],
    queryFn:async({signal})=>{
      const result:Entry[]=[];
      let page=1;
      let total=0;
      do{
        const items=await api<Page<Task|Order>>("/"+type+queryString({...filters,start,end,page,size:100}),{signal});
        for(const item of items.items){
          if("title" in item){
            if(!item.deadline)continue;
            const day=isoDay(org.timezone,new Date(item.deadline));
            result.push({id:item.id,title:item.title,href:"/tasks/"+item.id,start:day,end:day,status:item.status,overdue:item.overdue});
          }else if(item.status!=="cancelled"||filters.status==="cancelled"){
            result.push({id:item.id,title:item.number+" · "+item.customer_name,href:"/orders/"+item.id,start:item.start_date,end:shiftDay(item.end_date,-1),status:item.status,overdue:item.overdue});
          }
        }
        total=items.total;
        if(!items.items.length)break;
      }while(page++*100<total);
      return result;
    },
    staleTime:15_000,
  });
  return <Resource query={query} rows={8}>{items=><Month entries={items}/>}</Resource>;
}

export default function Calendar(){
  const {t,customer}=useSession();
  const {get,set}=useFilters();
  const type=get("view")==="tasks"&&!customer?"tasks":"orders";
  return <>
    <Heading title={t("Календарь","Calendar")} subtitle={type==="tasks"?t("Дедлайны задач","Task deadlines"):t("Дни аренды без даты возврата и отменённых заказов","Rental days excluding the return day and cancelled orders")} actions={!customer&&<Switcher label={t("События","Events")} items={[["orders",t("Заказы","Orders")],["tasks",t("Задачи","Tasks")]]} value={type} onChange={view=>set({view})}/>}/>
    <EventCalendar type={type}/>
  </>;
}

export function CalendarLabel(){
  const {t}=useSession();
  return <><CalendarDays/>{t("Календарь","Calendar")}</>;
}
