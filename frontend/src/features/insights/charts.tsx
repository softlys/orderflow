"use client";

import {useId,useState} from "react";
import Link from "next/link";
import {Area,AreaChart,Bar,BarChart,CartesianGrid,Pie,PieChart,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts";
import {ArrowDownRight,ArrowUpRight,CalendarRange,ChevronDown,Minus,Package,Wallet,Clock3,CheckCheck,ChartNoAxesColumn,ChartSpline,type LucideIcon} from "lucide-react";
import {useFilters,useSession} from "@/lib/hooks";
import {shiftDay} from "@/lib/format";
import type {Analytics,Count} from "@/lib/types";
import {Badge,Card,Empty,More,Person,Switcher,type Tone} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Field,Input} from "@/components/ui/fields";
import {PopoverBox} from "@/components/ui/menu";

export function usePeriod(){
  const {get}=useFilters();
  const {today}=useSession();
  const end=get("end",today());
  const start=get("start",shiftDay(today(),-29));
  return {start,end};
}

export function Period(){
  const {date,t,today}=useSession();
  const {set}=useFilters();
  const {start,end}=usePeriod();
  const periods:[number,string][]=[[1,t("Сегодня","Today")],[7,t("7 дней","7 days")],[30,t("30 дней","30 days")],[90,t("90 дней","90 days")]];
  const current=periods.find(([n])=>end===today()&&start===shiftDay(today(),1-n));
  return <PopoverBox trigger={<Button variant="outline"><CalendarRange/>{current?.[1]??(date(start)+" — "+date(end))}<ChevronDown/></Button>}>
    <div className="stack gap-3">
      <div className="grid grid-cols-2 gap-1">{periods.map(([n,name])=><Button variant={current?.[0]===n?"soft":"ghost"} size="sm" key={n} onClick={()=>set({start:shiftDay(today(),1-n),end:today()})}>{name}</Button>)}</div>
      <form className="stack gap-2" key={start+end} onSubmit={e=>{e.preventDefault(); const data=new FormData(e.currentTarget);set({start:String(data.get("start")),end:String(data.get("end"))})}}>
        <Field label={t("Начало","From")}><Input type="date" name="start" defaultValue={start} required onChange={e=>{const target=e.target.form?.elements.namedItem("end");if(target instanceof HTMLInputElement)target.min=e.target.value}}/></Field>
        <Field label={t("Конец","To")}><Input type="date" name="end" min={start} defaultValue={end} required/></Field>
        <Button size="sm" type="submit">{t("Применить","Apply")}</Button>
      </form>
    </div>
  </PopoverBox>
}

export function Delta({value,prior,inverse=false}:{value:number;prior:number;inverse?:boolean}){
  const {t,locale}=useSession();
  const delta=prior===0?null:(value-prior)*100/Math.abs(prior);
  if(delta==null)return <Badge>{t("Нет базы","No baseline")}</Badge>;
  const Icon=delta>0?ArrowUpRight:delta<0?ArrowDownRight:Minus;
  return <Badge tone={delta===0?"gray":(delta>0)!==inverse?"green":"red"}>
    <Icon size={13}/>{Math.abs(delta).toLocaleString(locale,{maximumFractionDigits:1})}%
  </Badge>
}

export function Indicators({data}:{data:Analytics}){
  const {t,price,locale}=useSession();
  const {metrics:m,previous:p}=data;
  const items:[keyof typeof m,string,LucideIcon,Tone,string][]=[
    ["revenue",t("Выручка","Revenue"),Wallet,"blue",price(m.revenue)],
    ["orders",t("Всего заказов","Total orders"),Package,"violet",m.orders.toLocaleString(locale)],
    ["completed",t("Завершено","Completed"),CheckCheck,"green",m.completed.toLocaleString(locale)],
    ["overdue",t("Просрочено","Overdue"),Clock3,"amber",m.overdue.toLocaleString(locale)],
  ];
  return <div className="kpis">{items.map(([id,title,Icon,tone,value])=>
    <div key={id} className="card kpi">
      <div className="between"><span>{title}</span><Badge tone={tone}><Icon size={16}/></Badge></div>
      <strong className={value.length>12?"long":undefined}>{value}</strong>
      <div className="row gap-2"><Delta value={Number(m[id])} prior={Number(p[id])} inverse={id==="overdue"}/><small>{t("к пред. периоду","vs prior period")}</small></div>
    </div>
  )}</div>;
}

export function Revenue({data}:{data:Analytics}){
  const {t,locale,date,price}=useSession();
  const id=useId().replaceAll(":","");
  const [mode,choose]=useState<"revenue"|"orders">("revenue");
  const isMoney=mode==="revenue";
  const points=data.series.map(x=>({...x,revenue:Number(x.revenue)}));
  const names={revenue:t("Выручка","Revenue"),orders:t("Заказы","Orders")};
  const nf=new Intl.NumberFormat(locale,{notation:"compact",maximumFractionDigits:1});
  const axes=<>
    <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4"/>
    <XAxis dataKey="date" tickLine={false} axisLine={false} tick={{fontSize:11,fill:"var(--subtle)"}} tickMargin={12} minTickGap={23} interval="preserveStartEnd" tickFormatter={v=>date(v)}/>
    <YAxis width={72} tickLine={false} axisLine={false} tick={{fontSize:11,fill:"var(--subtle)"}} allowDecimals={false} tickFormatter={v=>nf.format(v)}/>
    <Tooltip cursor={isMoney?{stroke:"var(--accent)",strokeDasharray:"4 3"}:{fill:"var(--muted)"}} contentStyle={{background:"var(--card)",borderColor:"var(--border)",borderRadius:9,fontSize:12,boxShadow:"var(--shadow)"}} itemStyle={{color:"var(--foreground)"}} labelFormatter={v=>date(String(v),"long")} formatter={v=>[isMoney?price(Number(v)):String(v),names[mode]]}/>
  </>;
  const margin={top:9,right:7,bottom:9,left:0};
  return <Card className="trend" title={t("Динамика","Performance")} actions={
    <Switcher label={t("Показатель","Metric")} value={mode} onChange={choose} items={[["revenue",<span key="revenue" className="row gap-1.5"><ChartSpline/>{names.revenue}</span>],["orders",<span key="orders" className="row gap-1.5"><ChartNoAxesColumn/>{names.orders}</span>]]}/>
  }>
    <div className="row gap-3 flex-wrap mb-2">
      <strong className="trend-value">{isMoney?price(data.metrics.revenue):data.metrics.orders}</strong>
      <small>{isMoney?t("Средний чек","Avg. order"):t("Новые","New")} <b>{isMoney?price(data.metrics.average):data.metrics.new}</b></small>
    </div>
    {points.length?<div className="trend-plot" role="group" aria-label={names[mode]}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        {isMoney?<AreaChart data={points} margin={margin}>
          <defs><linearGradient id={id} x1={0} x2={0} y1={0} y2={1}><stop offset="2%" stopColor="var(--accent)" stopOpacity={.23}/><stop offset="100%" stopColor="var(--accent)" stopOpacity={.014}/></linearGradient></defs>
          {axes}
          <Area dataKey="revenue" type="monotone" stroke="var(--accent)" strokeWidth={2.6} fill={"url(#"+id+")"} dot={points.length===1} activeDot={{stroke:"var(--card)",strokeWidth:2,r:5}} isAnimationActive={false}/>
        </AreaChart>:<BarChart data={points} margin={margin}>{axes}<Bar dataKey="orders" fill="var(--accent)" radius={[4,4,0,0]} maxBarSize={38} isAnimationActive={false}/></BarChart>}
      </ResponsiveContainer>
    </div>:<Empty/>}
  </Card>;
}

const palette=["#4864ed","#30b69b","#9a7af1","#ecac47","#699fe8","#f27580","#8693a9"];
export function Distribution({data}:{data:Analytics}){
  const {t,text}=useSession();
  const sorted=[...data.statuses].filter(x=>x.count>0).sort((a,b)=>b.count-a.count);
  const items=(sorted.length>6?[...sorted.slice(0,5),{name:t("Другие","Other"),count:sorted.slice(5).reduce((n,x)=>n+x.count,0)}]:sorted).map((s,i)=>({...s,fill:palette[i]}));
  return <Card className="distribution" title={t("Статусы заказов","Order status")} actions={<More href="/orders">{t("Все заказы","View all")}</More>}>
    {items.length?<div className="ring-row">
      <div className="status-wheel" aria-hidden>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <PieChart><Pie paddingAngle={1.6} data={items} dataKey="count" nameKey="name" startAngle={90} endAngle={-270} innerRadius="74%" outerRadius="97%" cornerRadius={3} stroke="none" isAnimationActive={false}/></PieChart>
        </ResponsiveContainer>
        <div><strong>{data.metrics.orders}</strong><small>{t("Всего","Total")}</small></div>
      </div>
      <div className="legend">{items.map(item=><div key={item.name} className="row">
        <span className="dot" style={{background:item.fill}}/><span className="flex-1 truncate" title={text(item.name)}>{text(item.name)}</span><strong>{item.count}</strong>
      </div>)}</div>
    </div>:<Empty/>}
    <div className="order-totals">
      <div><small>{t("Новые","New")}</small><strong>{data.metrics.new}</strong></div>
      <div><small>{t("Активные","Active")}</small><strong>{data.metrics.active}</strong></div>
      <div><small>{t("Отменены","Cancelled")}</small><strong>{data.metrics.cancelled}</strong></div>
    </div>
  </Card>
}

export function LoadBars({data,limit}:{data:Analytics;limit?:number}){
  const {t}=useSession();
  const employees=[...data.employees].filter(e=>e.active).sort((a,b)=>b.stats.active-a.stats.active).slice(0,limit);
  const max=Math.max(1,...employees.map(e=>e.stats.active));
  return <Card title={t("Загрузка команды","Team workload")} caption={t("Активные задачи на сотрудника","Active tasks per employee")} actions={<More href="/employees">{t("Команда","Team")}</More>}>
    {employees.length?<div className="workload">{employees.map((e,i)=><div className="between" key={e.id}>
      <Person name={e.name} href={"/employees/"+e.id}/>
      <div className="meter"><span style={{width:e.stats.active/max*100+"%",background:palette[i%palette.length]}}/></div>
      <strong>{e.stats.active}</strong>
    </div>)}</div>:<Empty/>}
  </Card>;
}

export function Popularity({title,items}:{title:string;items:(Count&{id?:string;utilization?:number})[]}){
  const {text,locale}=useSession();
  const max=Math.max(1,...items.map(x=>x.count));
  return <Card title={title}>{items.length?<div className="stack gap-4 py-1">
    {items.map((item,i)=><div key={item.id??item.name} className="stack gap-1.5 text-[13px]">
      <div className="between">
        {item.id?<Link className="truncate hover:underline" href={"/equipment/"+item.id}>{item.name}</Link>:<span className="truncate">{text(item.name)}</span>}
        <strong className="shrink-0">{item.count}{item.utilization!=null&&<small> · {Number(item.utilization).toLocaleString(locale,{maximumFractionDigits:1})}%</small>}</strong>
      </div>
      <div className="meter"><span style={{width:item.count/max*100+"%",background:palette[i%palette.length]}}/></div>
    </div>)}
  </div>:<Empty/>}</Card>;
}
