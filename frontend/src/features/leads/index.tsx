"use client";

import {useState} from "react";
import Link from "next/link";
import {ArrowRight,Clipboard,FilePlus2,MessageCircleMore,Pencil,Plus} from "lucide-react";
import {useData,useAction,useSession,useFilters} from "@/lib/hooks";
import type {Page,Employee} from "@/lib/types";
import type {Lead,AIInfo} from "@/lib/modules";
import {Badge,Callout,Card,Definition,Empty,Heading,Resource,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";
import {DataTable,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {OrderForm} from "../orders/form";
import {SyncOrder} from "../orders/actions";
import {EditLead,NewLead,ProviderName,useIntents} from "./form";

function Detail({item}:{item:Lead}){
  const {date,t,price,text}=useSession();
  const [dialog,open]=useState<"edit"|"order">();
  const {run,busy}=useAction();
  const manager=useData<Employee>(item.manager_id?"/employees/"+item.manager_id:null);
  const names=useIntents();
  const x=item.extraction;
  return <>
    <Heading title="LeadPilot" back="/leads" extra={<><ProviderName provider={item.provider}/><Status value={item.status}/></>} subtitle={date(item.created_at,"full")+" · "+text(item.source)} actions={item.order_id?<>
      <SyncOrder id={item.order_id}/>
      <Button asChild><Link href={"/orders/"+item.order_id}>{t("Открыть заказ","Open order")}<ArrowRight/></Link></Button>
    </>:<>
      <Button variant="outline" onClick={()=>open("edit")}><Pencil/>{t("Изменить","Edit")}</Button>
      <Button onClick={()=>open("order")}><FilePlus2/>{t("Подготовить заказ","Prepare order")}</Button>
    </>}/>
    {item.warning&&<Callout tone="warning">{item.warning}</Callout>}
    <div className="equal-col">
      <div className="stack">
        <Card title={t("Сообщение клиента","Customer message")} caption={item.customer_name||t("Клиент ещё не выбран","No customer selected")}>
          <p className="soft-box leading-6 whitespace-pre-wrap">{item.message}</p>
          <div className="row mt-4 flex-wrap">
            <Badge tone="blue">{names[x.intent]}</Badge>
            <Status value={x.priority}/>
            {item.input_tokens+item.output_tokens>0&&<small>{t("Токены","Tokens")} · {item.input_tokens+item.output_tokens}</small>}
          </div>
        </Card>
        <Card title={t("Данные обращения","Extracted information")}>
          <Definition rows={[
            [t("Менеджер","Manager"),manager.data?.name],
            [t("Срок аренды","Rental period"),x.rental_days?x.rental_days+t(" дн."," days"):null],
            [t("Бюджет","Budget"),price(x.budget,x.currency)],
            [t("Доставка","Delivery"),x.delivery_required==null?null:x.delivery_required?t("Да","Yes"):t("Самовывоз","Pickup")],
            [t("Предварительная дата","Tentative date"),date(x.delivery_date,"long")]
          ]}/>
          {!!x.items.length&&<div className="list mt-4">{x.items.map((row,i)=><div className="justify-between" key={i}><strong>{row.product}</strong><Badge>{row.quantity??"?"} {t("шт.","units")}</Badge></div>)}</div>}
        </Card>
        <Card title={t("Черновик ответа","Reply draft")} caption={t("Клиенту ничего не отправлено","Nothing has been sent to the customer")} actions={item.draft_reply&&<Button variant="outline" size="sm" busy={busy} onClick={()=>run(()=>navigator.clipboard.writeText(item.draft_reply),undefined,{message:t("Скопировано","Copied"),refresh:false})}><Clipboard/>{t("Копировать","Copy")}</Button>}>
          <p className="text-[13px] leading-5 whitespace-pre-wrap">{item.draft_reply||"—"}</p>
        </Card>
      </div>
      <div className="stack">
        <Card title={t("Что уточнить","Missing information")}>
          {item.questions.length?<div className="stack gap-2">{item.questions.map((q,i)=><Callout key={i} tone="warning">{q}</Callout>)}</div>:<Callout tone="success">{t("Данные заполнены. Проверьте их перед оформлением.","The fields are filled. Review them before creating an order.")}</Callout>}
        </Card>
        <Card title={t("Варианты из каталога","Catalog suggestions")} caption={t("Цены за сутки. Наличие проверяется на даты аренды.","Daily rates. Availability is checked for the rental dates.")}>
          {item.suggestions.length?<div className="list">{item.suggestions.map((row,i)=><Link key={row.equipment_id+i} href={"/equipment/"+row.equipment_id}>
            <div className="min-w-0 flex-1"><strong>{row.name}</strong><small>{row.sku} · {row.product}</small></div>
            <span>{price(row.daily_rate)}</span><ArrowRight size={14}/>
          </Link>)}</div>:<Empty title={t("Нет точных совпадений","No exact matches")} hint={t("Оборудование можно выбрать в заказе.","Choose the equipment when preparing the order.")}/>}
        </Card>
      </div>
    </div>
    {dialog==="edit"&&<EditLead item={item} close={()=>open(undefined)}/>}
    {dialog==="order"&&<Dialog size="xl" title={t("Черновик заказа","Draft order")} open onClose={()=>open(undefined)}>
      <div className="dialog-body"><OrderForm lead={item} onClose={()=>open(undefined)}/></div>
    </Dialog>}
  </>;
}

function Inbox(){
  const {t,date}=useSession();
  const {get,pick,page}=useFilters();
  const [open,show]=useState(false);
  const names=useIntents();
  const query=useData<Page<Lead>>("/leads",{page,size:get("size","20"),...pick("status","q")});
  const config=useData<AIInfo>("/ai");
  return <>
    <Heading title="LeadPilot" subtitle={t("Входящие обращения и черновики заказов","Incoming inquiries and draft orders")} extra={config.data&&<ProviderName provider={config.data.provider}/>} actions={<Button onClick={()=>show(true)} disabled={!config.data}><Plus/>{t("Новое обращение","New inquiry")}</Button>}/>
    {config.error&&<Callout tone="danger">{t("Не удалось загрузить параметры провайдера.","Could not load provider settings.")}</Callout>}
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Поиск по обращениям","Search inquiries")}/>
        <FilterSelect name="status" title={t("Все статусы","All statuses")} options={["review","converted"]}/>
      </div>
      <Resource query={query}>{data=><>
        <DataTable caption={t("Обращения","Inquiries")} rows={data.items} empty={<Empty title={t("Обращений пока нет","No inquiries yet")} icon={MessageCircleMore}/>} columns={[
          {id:"message",title:t("Обращение","Inquiry"),className:"wrap",render:l=><Link className="line-clamp-2 font-medium hover:text-primary" href={"/leads/"+l.id}>{l.message}</Link>},
          {id:"customer",title:t("Клиент","Customer"),render:l=>l.customer_name||"—"},
          {id:"intent",title:t("Намерение","Intent"),render:l=>names[l.extraction.intent]},
          {id:"status",title:t("Статус","Status"),render:l=><Status value={l.status}/>},
          {id:"provider",title:t("Обработка","Provider"),render:l=><ProviderName provider={l.provider}/>},
          {id:"created",title:t("Получено","Received"),render:l=>date(l.created_at,"time")},
          {id:"open",title:"",render:l=><Button asChild size="tiny" variant="ghost"><Link href={"/leads/"+l.id} aria-label={t("Открыть","Open")}><ArrowRight/></Link></Button>},
        ]}/>
        <Pagination data={data} resize/>
      </>}</Resource>
    </Card>
    {open&&config.data&&<NewLead close={()=>show(false)} provider={config.data.provider}/>}
  </>;
}
export default function Leads({id}:{id?:string}){
  const query=useData<Lead>(id?"/leads/"+id:null);
  return id?<Resource query={query}>{lead=><Detail item={lead}/>}</Resource>:<Inbox/>;
}
