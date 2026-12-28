"use client";
import Link from "next/link";
import {ArrowRight,Bell,Box,ClipboardList,Package} from "lucide-react";
import {useData,useSession} from "@/lib/hooks";
import type {Analytics,Notice,Order,Page,Task} from "@/lib/types";
import {Card,Empty,Heading,More,Person,Resource,Status} from "@/components/common";
import {DataTable} from "@/components/table";
import {Button} from "@/components/ui/button";
import {Distribution,Indicators,LoadBars,Period,Popularity,Revenue,usePeriod} from "./charts";

export function RecentOrders({orders}:{orders:Order[]}){
  const {t,date,price,manager}=useSession();
  return <Card title={t("Последние заказы","Recent orders")} actions={<More href="/orders">{t("К заказам","All orders")}</More>} flush>
    <DataTable compact caption={t("Последние заказы","Recent orders")} rows={orders} columns={[
      {id:"id",title:t("Заказ","Order"),render:o=><Link className="text-link" href={"/orders/"+o.id}>{o.number}</Link>},
      {id:"customer",title:t("Клиент","Customer"),render:o=><Person name={o.customer_name} href={manager?"/customers/"+o.customer_id:undefined}/>},
      {id:"date",title:t("Создан","Created"),render:o=><span className="muted">{date(o.created_at)}</span>},
      {id:"status",title:t("Статус","Status"),render:o=><Status value={o.status}/>},
      {id:"amount",title:t("Сумма","Amount"),render:o=><strong>{price(o.total,o.currency)}</strong>,right:true},
    ]}/>
  </Card>
}

function Alerts(){
  const {t,date}=useSession();
  const notices=useData<Page<Notice>>("/notifications",{size:4});
  return <Card title={t("Уведомления","Notifications")} actions={<More href="/notifications">{t("Все","All")}</More>} flush>
    <Resource query={notices}>{data=>data.items.length?<div className="list flush">
      {data.items.map(item=><Link href="/notifications" key={item.id}>
        <Bell size={16} className="muted"/><div className="min-w-0 flex-1"><strong className="block truncate">{item.title}</strong><small>{date(item.created_at,"time")}</small></div>
        {!item.read&&<span className="dot bg-primary"/>}
      </Link>)}
    </div>:<Empty icon={Bell} title={t("Пока нет уведомлений","No notifications yet")}/>}</Resource>
  </Card>
}

function BusinessOverview(){
  const {t,date}=useSession();
  const {start,end}=usePeriod();
  const report=useData<Analytics>("/analytics",{start,end});
  return <>
    <Heading title={<Greeting/>} subtitle={t("Обзор бизнеса","Business overview")+" · "+date(start)+" — "+date(end,"long")} actions={<><Period/><Button variant="outline" asChild><Link href="/analytics">{t("К отчёту","View report")}<ArrowRight/></Link></Button></>}/>
    <Resource query={report} rows={10}>{data=><>
      <Indicators data={data}/>
      <div className="insights-grid"><Revenue data={data}/><Distribution data={data}/></div>
      <div className="insights-grid"><RecentOrders orders={data.recent.slice(0,5)}/><LoadBars data={data} limit={5}/></div>
      <div className="insights-bottom">
        <Popularity title={t("Источники заказов","Order sources")} items={data.sources}/>
        <Popularity title={t("Популярное оборудование","Popular equipment")} items={data.equipment.slice(0,5)}/>
        <Alerts/>
      </div>
    </>}</Resource>
  </>;
}

function Greeting(){
  const {me,t}=useSession();
  return <>{t("Здравствуйте, ","Hello, ")}{me.name.split(" ")[0]}!</>;
}

function PersonalOverview(){
  const {customer,t,date,org}=useSession();
  const orders=useData<Page<Order>>("/orders",{size:5});
  const tasks=useData<Page<Task>>(customer?null:"/tasks",{size:6});
  return <>
    <Heading title={<Greeting/>} subtitle={org.name}/>
    <div className="grid-cards">
      {[[customer?"orders":"tasks",customer?t("Мои заказы","My orders"):t("Мои задачи","My tasks")],["equipment",t("Каталог оборудования","Equipment catalog")],["calendar",t("Календарь","Calendar")]].map(([path,title],i)=>{
        const Icon=[Package,Box,ClipboardList][i];
        return <Link key={path} href={"/"+path} className="card between p-5 hover:border-primary"><Icon className="text-primary"/><strong className="flex-1">{title}</strong><ArrowRight size={17}/></Link>
      })}
    </div>
    <Resource query={orders}>{data=><RecentOrders orders={data.items}/>}</Resource>
    <div className="equal-col">
      {!customer&&<Card title={t("Мои задачи","My tasks")} actions={<More href="/tasks">{t("Все задачи","All tasks")}</More>} flush>
        <Resource query={tasks}>{data=>data.items.length?<div className="list flush">{data.items.map(task=><Link key={task.id} href={"/tasks/"+task.id}>
          <div className="flex-1 min-w-0"><strong className="block truncate">{task.title}</strong><small>{date(task.deadline,"time")}</small></div><Status value={task.status}/>
        </Link>)}</div>:<Empty/>}</Resource>
      </Card>}
      <Alerts/>
    </div>
  </>;
}

export default function Dashboard(){
  const {can}=useSession();
  return can("analytics")?<BusinessOverview/>:<PersonalOverview/>;
}
