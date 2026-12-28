"use client";

import {useState} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {ArrowRight,CopyCheck,FilePlus,Merge,Pencil,Plus} from "lucide-react";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {post} from "@/lib/api";
import type {Customer,Order,Page} from "@/lib/types";
import {Badge,Card,Definition,Empty,Heading,Person,Resource,Status} from "@/components/common";
import {Activity} from "@/components/activity";
import {Button} from "@/components/ui/button";
import {Confirm} from "@/components/ui/dialog";
import {Input,Field,Select} from "@/components/ui/fields";
import {StaffPicker} from "@/components/pickers";
import {DataTable,ExportMenu,Filters,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {CustomerForm} from "./form";

const states=["active","vip","archived"];
const full=(item:Customer)=>[item.name,item.last_name].filter(Boolean).join(" ");

function List(){
  const {price,date,t,text,feature}=useSession();
  const {get,set,pick,page}=useFilters();
  const filter=pick("q","tag","manager_id","status","sort","direction");
  const [selected,select]=useState<string[]>([]);
  const [status,change]=useState("archived");
  const [confirm,ask]=useState(false);
  const {run,busy}=useAction();
  const query=useData<Page<Customer>>("/customers",{...filter,page,size:get("size", "20")});
  const visible=(query.data?.items??[]).filter(c=>selected.includes(c.id)).map(c=>c.id);
  return <>
    <Heading title={t("Клиенты","Customers")} extra={query.data&&<Badge>{query.data.total}</Badge>} actions={<>
      {feature("imports")&&<Button variant="outline" asChild><Link href="/imports?entity=customers"><FilePlus/>{t("Импорт","Import")}</Link></Button>}
      <ExportMenu entity="customers" params={filter}/>
      <Button asChild><Link href="/customers/new"><Plus/>{t("Новый клиент","New customer")}</Link></Button>
    </>}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Имя, компания, телефон или email","Name, company, phone or email")}/>
        <FilterSelect name="status" title={t("Все статусы","All statuses")} options={states}/>
        <Filters fields={["tag","manager_id"]}>
          <Field label={t("Тег","Tag")}><Input maxLength={64} value={get("tag")} onChange={e=>set({tag:e.target.value})}/></Field>
          <StaffPicker managers title={t("Менеджер","Manager")} placeholder={t("Все менеджеры","All managers")} value={get("manager_id")} onChange={v=>set({manager_id:v})}/>
        </Filters>
      </div>
      {visible.length>0&&<div className="bulk-bar">
        <span>{t("Выбрано","Selected")} · {visible.length}</span>
        <div className="row flex-wrap">
          <Select aria-label={t("Новый статус","New status")} value={status} onChange={e=>change(e.target.value)}>{states.map(s=><option key={s} value={s}>{text(s)}</option>)}</Select>
          <Button size="sm" onClick={()=>ask(true)}>{t("Применить","Apply")}</Button>
          <Button size="sm" variant="ghost" onClick={()=>select([])}>{t("Снять выбор","Clear")}</Button>
        </div>
      </div>}
      <Resource query={query}>{data=><>
        <DataTable caption={t("Клиенты","Customers")} rows={data.items} selected={visible} onSelect={select} columns={[
          {id:"name",title:t("Клиент","Customer"),render:c=><Person href={"/customers/"+c.id} name={full(c)} caption={c.company}/>,sort:"name"},
          {id:"contact",title:t("Контакты","Contact"),render:c=><div>{c.phone||c.email}{c.phone&&c.email&&<small>{c.email}</small>}</div>},
          {id:"status",title:t("Статус","Status"),render:c=><Status value={c.status}/>},
          {id:"tags",title:t("Теги","Tags"),render:c=>c.tags.length?<div className="row gap-1">{c.tags.slice(0,1).map(tag=><Badge key={tag}><span className="truncate max-w-24">{tag}</span></Badge>)}{c.tags.length>1&&<small>+{c.tags.length-1}</small>}</div>:"—"},
          {id:"orders",title:t("Заказы","Orders"),render:c=>c.orders_count,right:true},
          {id:"amount",title:t("Сумма","Order value"),render:c=><strong>{price(c.total)}</strong>,right:true},
          {id:"since",title:t("Создан","Created"),render:c=><span className="muted">{date(c.created_at,"long")}</span>,sort:"created_at"},
          {id:"open",title:"",render:c=><Button variant="ghost" size="tiny" asChild><Link aria-label={t("Открыть","Open")+" "+full(c)} href={"/customers/"+c.id}><ArrowRight/></Link></Button>},
        ]}/>
        <Pagination data={data} resize/>
      </>}</Resource>
    </Card>
    <Confirm open={confirm} onClose={()=>ask(false)} title={t("Изменить статус клиентов?","Update customer status?")} body={visible.length+" → "+text(status)} action={t("Изменить","Update")} danger={status==="archived"} busy={busy} onConfirm={()=>run(()=>post("/customers/bulk",{ids:visible,status}),()=>{ask(false);select([])})}/>
  </>;
}

function Duplicates({item}:{item:Customer}){
  const {t}=useSession();
  const data=useData<Customer[]>("/customers/"+item.id+"/duplicates");
  const [duplicate,choose]=useState<Customer>();
  const {run,busy}=useAction();
  return <Card title={t("Похожие карточки","Possible duplicates")}>
    <Resource query={data} rows={1}>{items=>items.length?<div className="list">
      {items.map(c=><div key={c.id} className="justify-between flex-wrap">
        <Person name={full(c)} caption={c.phone||c.email} href={"/customers/"+c.id}/>
        <Button size="sm" variant="outline" onClick={()=>choose(c)}><Merge/>{t("Объединить","Merge")}</Button>
      </div>)}
    </div>:<div className="row muted text-[13px]"><CopyCheck size={17}/>{t("Совпадений нет","No matches")}</div>}</Resource>
    {duplicate&&<Confirm open onClose={()=>choose(undefined)} title={t("Объединить карточки?","Merge customer records?")} busy={busy} danger action={t("Объединить","Merge")} body={<div className="stack">
      <p>{t("Заказы и история перейдут в основную карточку. Проверьте контакты. Действие необратимо.","Orders and activity will move to the primary record. Check the contacts. This cannot be undone.")}</p>
      <div className="soft-box"><small>{t("Основная карточка","Primary customer")}</small><p>{full(item)} · {item.phone} · {item.email}</p></div>
      <div className="soft-box"><small>{t("Дубликат","Duplicate")}</small><p>{full(duplicate)} · {duplicate.phone} · {duplicate.email}</p></div>
    </div>} onConfirm={()=>run(()=>post("/customers/"+item.id+"/merge",{duplicate_id:duplicate.id}),()=>choose(undefined))}/>}
  </Card>;
}

function CustomerInfo({item}:{item:Customer}){
  const {t,price,date,text}=useSession();
  const [editing,show]=useState(false);
  const [page,setPage]=useState(1);
  const orders=useData<Page<Order>>("/orders",{customer_id:item.id,page,size:10});
  return <>
    <Heading back="/customers" title={full(item)} extra={<Status value={item.status}/>} subtitle={item.company||item.email} actions={<>
      <Button variant="outline" onClick={()=>show(true)}><Pencil/>{t("Изменить","Edit")}</Button>
      {item.status!=="archived"&&<Button asChild><Link href={"/orders/new?customer_id="+item.id}><Plus/>{t("Заказ клиенту","Create order")}</Link></Button>}
    </>}/>
    <div className="two-col">
      <div className="stack">
        <Card title={t("История заказов","Order history")} flush>
          <div className="order-totals mx-4 mb-4 border-0 pt-0">
            <div><small>{t("Заказы","Orders")}</small><strong>{item.orders_count}</strong></div>
            <div><small>{t("Сумма","Value")}</small><strong>{price(item.total)}</strong></div>
            <div><small>{t("Средний чек","Avg. order")}</small><strong>{price(item.average)}</strong></div>
          </div>
          <Resource query={orders}>{data=><>
            <DataTable rows={data.items} empty={<Empty title={t("У клиента пока нет заказов","This customer has no orders")}/>} caption={t("История заказов","Order history")} columns={[
              {id:"number",title:t("Заказ","Order"),render:o=><Link className="text-link" href={"/orders/"+o.id}>{o.number}</Link>},
              {id:"status",title:t("Статус","Status"),render:o=><Status value={o.status}/>},
              {id:"date",title:t("Дата","Date"),render:o=>date(o.created_at,"long")},
              {id:"total",title:t("Сумма","Value"),render:o=>price(o.total,o.currency),right:true},
            ]}/>
            <Pagination data={data} onPage={setPage}/>
          </>}</Resource>
        </Card>
        <Activity entity="customer" id={item.id}/>
      </div>
      <div className="stack">
        <Card title={t("О клиенте","Customer profile")}>
          <Definition rows={[
            [t("Компания","Company"),item.company],[t("Телефон","Phone"),item.phone],["Email",item.email],
            ["Telegram",item.telegram_username?"@"+item.telegram_username:null],["Telegram ID",item.telegram_id],
            [t("Менеджер","Manager"),item.manager_name],[t("Источник","Source"),text(item.source)],
            [t("Регистрация","Registered"),date(item.created_at,"long")],[t("Активность","Last active"),date(item.last_activity,"full")],
            [t("Адреса","Addresses"),item.addresses.join(" · ")],
          ]}/>
          {!!item.tags.length&&<div className="row mt-4 flex-wrap">{item.tags.map(tag=><Badge key={tag} tone="blue"><span className="truncate">{tag}</span></Badge>)}</div>}
          {item.notes&&<p className="soft-box mt-4 whitespace-pre-wrap">{item.notes}</p>}
        </Card>
        <Duplicates item={item}/>
      </div>
    </div>
    {editing&&<CustomerForm item={item} onClose={()=>show(false)} onSaved={()=>show(false)}/>}
  </>;
}

export default function Customers({id}:{id?:string}){
  const router=useRouter();
  const query=useData<Customer>(id&&id!=="new"?"/customers/"+id:null);
  if(id&&id!=="new")return <Resource query={query}>{item=><CustomerInfo item={item}/>}</Resource>;
  return <><List/>{id==="new"&&<CustomerForm onClose={()=>router.replace("/customers")} onSaved={item=>router.replace("/customers/"+item.id)}/>}</>;
}
