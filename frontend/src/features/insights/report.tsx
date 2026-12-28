"use client";

import {useData,useFilters,useSession} from "@/lib/hooks";
import {orderStates,sources,type Analytics,type Category} from "@/lib/types";
import {Card,Heading,Resource,Person} from "@/components/common";
import {DataTable,ExportMenu,FilterSelect} from "@/components/table";
import {StaffPicker} from "@/components/pickers";
import {Button} from "@/components/ui/button";
import {Distribution,Indicators,Period,Popularity,Revenue,usePeriod} from "./charts";

function Metrics({data}:{data:Analytics}){
  const {price,t,locale}=useSession();
  const m=data.metrics;
  const number=(n:number)=>Number(n).toLocaleString(locale,{maximumFractionDigits:1});
  const metrics=[
    [t("Сумма заказов","Order value"),price(m.total)],
    [t("Подтверждено","Confirmed value"),price(m.confirmed)],
    [t("Средний чек","Avg. order value"),price(m.average)],
    [t("Залоги","Deposits"),price(m.deposits)],
    [t("Новые клиенты","New customers"),m.new_customers],
    [t("Повторные клиенты","Returning customers"),m.repeat_customers],
    [t("Обращения → заказы","Leads → orders"),m.leads+" → "+m.converted],
    [t("Конверсия","Conversion"),number(m.conversion)+"%"],
    [t("Доля просрочек","Overdue orders"),number(m.overdue_pct)+"%"],
    [t("Время обработки","Processing time"),number(m.avg_hours)+t(" ч"," h")],
    [t("Задачи в срок","Tasks on time"),number(m.on_time_pct)+"%"],
    [t("Использование парка","Equipment utilization"),number(m.utilization)+"%"]
  ];
  return <Card title={t("Показатели периода","Period metrics")}><div className="metrics-grid">
    {metrics.map(([key,value])=><div key={key}><small>{key}</small><strong>{value}</strong></div>)}
  </div></Card>;
}

export default function Report(){
  const {t,date}=useSession();
  const {pick,set,get}=useFilters();
  const period=usePeriod();
  const filters=pick("source","status","assignee_id","category_id");
  const params={...period,...filters};
  const data=useData<Analytics>("/analytics",params);
  const categories=useData<Category[]>("/categories");
  return <>
    <Heading title={t("Аналитика","Analytics")} subtitle={date(period.start,"long")+" — "+date(period.end,"long")} actions={<><Period/><ExportMenu entity="analytics" params={params}/></>}/>
    <div className="report-filters">
      <FilterSelect name="source" title={t("Все источники","All sources")} options={sources}/>
      <FilterSelect name="status" title={t("Все статусы","All statuses")} options={orderStates}/>
      <FilterSelect name="category_id" title={t("Все категории","All categories")} options={categories.data??[]}/>
      <StaffPicker title={t("Исполнитель","Assignee")} placeholder={t("Все сотрудники","All team members")} value={get("assignee_id")} onChange={id=>set({assignee_id:id})}/>
      {Object.values(filters).some(Boolean)&&<Button size="sm" variant="ghost" onClick={()=>set(period,true)}>{t("Сбросить","Reset")}</Button>}
    </div>
    <Resource query={data} rows={10}>{report=><>
      <Indicators data={report}/>
      <div className="insights-grid"><Revenue data={report}/><Distribution data={report}/></div>
      <Metrics data={report}/>
      <div className="insights-bottom">
        <Popularity title={t("Источники","Sources")} items={report.sources}/>
        <Popularity title={t("Категории","Categories")} items={report.categories}/>
        <Popularity title={t("Спрос и загрузка","Demand and utilization")} items={report.equipment.slice(0,8)}/>
      </div>
      <Card title={t("Эффективность сотрудников","Team performance")} flush>
        <DataTable caption={t("Эффективность сотрудников","Team performance")} rows={report.employees} columns={[
          {id:"name",title:t("Сотрудник","Employee"),render:e=><Person name={e.name} href={"/employees/"+e.id}/>},
          {id:"total",title:t("Всего задач","Tasks"),render:e=>e.stats.total,right:true},
          {id:"active",title:t("В работе","Open"),render:e=>e.stats.active,right:true},
          {id:"done",title:t("Завершено","Completed"),render:e=>e.stats.completed,right:true},
          {id:"rate",title:t("В срок","On time"),render:e=>e.stats.on_time_pct+"%",right:true},
          {id:"overdue",title:t("Просрочено","Overdue"),render:e=><span className={e.stats.overdue?"error-text":""}>{e.stats.overdue}</span>,right:true},
          {id:"rework",title:t("На доработку","Rework"),render:e=>e.stats.rework,right:true},
          {id:"time",title:t("Ср. время, ч","Avg. time, h"),render:e=>e.stats.avg_hours,right:true}
        ]}/>
      </Card>
    </>}</Resource>
  </>;
}
