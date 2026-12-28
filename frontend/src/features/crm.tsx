"use client";

import {useState} from "react";
import Link from "next/link";
import {Pencil,RefreshCw,Settings2} from "lucide-react";
import {patch,post,put} from "@/lib/api";
import {field} from "@/lib/forms";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {orderStates,type Page} from "@/lib/types";
import type {CRMConfig,Deal,SyncJob} from "@/lib/modules";
import {Actions,Badge,Callout,Card,Heading,Resource,Status,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Check,Field,Input} from "@/components/ui/fields";
import {Confirm,Dialog} from "@/components/ui/dialog";
import {DataTable,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {OrderPicker} from "@/components/pickers";

const path="/integrations/crm";
function Configuration({config,close}:{config:CRMConfig;close:()=>void}){
  const {t,text}=useSession();
  const {busy,run,error}=useAction();
  const names:Record<string,string>={number:t("Номер заказа","Order number"),address:t("Адрес","Address"),start_date:t("Выдача","Pickup"),end_date:t("Возврат","Return"),source:t("Источник","Source")};
  return <Dialog size="lg" open busy={busy} onClose={close} title={t("Сопоставление CRM","CRM mappings")}>
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      const fields=Object.fromEntries(Object.keys(names).filter(k=>field(data,k)).map(k=>[k,field(data,k)]));
      const stages=Object.fromEntries(orderStates.map(k=>[k,field(data,k)]));
      void run(()=>put(path,{fields,stages,auto_sync:data.has("auto_sync"),responsible_id:Number(data.get("responsible_id"))||null}),close);
    }}>
      <div className="dialog-body stack">
        <Check name="auto_sync" defaultChecked={config.auto_sync}>{t("Автоматически синхронизировать заказы","Automatically sync orders")}</Check>
        <Field label={t("ID ответственного в CRM","CRM assignee ID")}><Input name="responsible_id" type="number" min={1} max={2147483647} defaultValue={config.responsible_id??""}/></Field>
        <h3>{t("Стадии сделки","Deal stages")}</h3>
        <div className="form-grid">{orderStates.map(key=><Field key={key} label={text(key)}><Input name={key} maxLength={80} required pattern="[a-zA-Z0-9_:\\-]+" defaultValue={config.stages[key]}/></Field>)}</div>
        <h3>{t("Дополнительные поля Bitrix24","Bitrix24 custom fields")}</h3>
        <div className="form-grid">{Object.entries(names).map(([k,v])=><Field key={k} label={v}><Input name={k} pattern="ufCrm[A-Za-z0-9_]+" defaultValue={config.fields[k]} placeholder="ufCrm…"/></Field>)}</div>
      </div>
      <Actions onClose={close} busy={busy} error={error}/>
    </form>
  </Dialog>;
}

function ManualSync({close}:{close:()=>void}){
  const {t}=useSession();
  const [id,choose]=useState("");
  const {run,busy,error}=useAction();
  return <Dialog open busy={busy} onClose={close} title={t("Синхронизация заказа","Sync order")}>
    <form onSubmit={e=>{e.preventDefault();void run(async()=>{
      if(!id)throw new Error(t("Выберите заказ","Select an order"));
      return post(path+"/sync",{order_id:id});
    },close,{message:t("Синхронизация запрошена","Sync requested")})}}>
      <div className="dialog-body stack">
        <OrderPicker title={t("Заказ","Order")} value={id} onChange={choose} required/>
        <Callout>{t("Контакты клиента, статус и сумма заказа передаются подключённой CRM.","Customer contact, stage and order value will be shared with the configured CRM.")}</Callout>
      </div>
      <Actions onClose={close} busy={busy} error={error} submit={t("Синхронизировать","Sync")}/>
    </form>
  </Dialog>
}

function Deals({config}:{config:CRMConfig}){
  const {t,date,price}=useSession();
  const {pick,page}=useFilters();
  const query=useData<Page<Deal>>(path+"/deals",{...pick("status","q"),page});
  const [edit,select]=useState<Deal>();
  const {busy,run,error}=useAction();
  return <Card flush>
    <div className="toolbar">
      <SearchFilter placeholder={t("Заказ, клиент или ID сделки","Order, customer or deal ID")}/>
      <FilterSelect name="status" title={t("Все стадии","All stages")} options={[...new Set(Object.values(config.stages))]}/>
    </div>
    <Resource query={query}>{data=><>
      <DataTable rows={data.items} caption={t("Сделки","Deals")} columns={[
        {id:"number",title:t("Заказ","Order"),render:d=><Link className="text-link" href={"/orders/"+d.order_id}>{d.number}</Link>},
        {id:"customer",title:t("Клиент","Customer"),render:d=>d.customer_name},
        {id:"external",title:t("ID сделки","Deal ID"),render:d=><code>{d.external_id}</code>},
        {id:"stage",title:t("Стадия","Stage"),render:d=><div className="row"><Badge tone="blue">{d.stage}</Badge>{config.provider==="local"&&<Button size="tiny" variant="ghost" aria-label={t("Изменить стадию","Change stage")} onClick={()=>select(d)}><Pencil/></Button>}</div>},
        {id:"date",title:t("Обновлено","Updated"),render:d=>date(d.updated_at,"time")},
        {id:"value",title:t("Сумма","Amount"),render:d=><strong>{price(d.amount,d.currency)}</strong>,right:true},
      ]}/>
      <Pagination data={data}/>
    </>}</Resource>
    {edit&&<Dialog open title={edit.number} busy={busy} onClose={()=>select(undefined)}>
      <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);void run(()=>patch(path+"/deals/"+edit.id,{stage:field(data,"stage")}),()=>select(undefined))}}>
        <div className="dialog-body">
          <Field label={t("Стадия локальной сделки","Local deal stage")}><Input name="stage" maxLength={80} list="crm-stages" pattern="[a-zA-Z0-9_:\\-]+" defaultValue={edit.stage} required/></Field>
          <datalist id="crm-stages">{[...new Set(Object.values(config.stages))].map(s=><option key={s} value={s}/>)}</datalist>
        </div>
        <Actions onClose={()=>select(undefined)} busy={busy} error={error}/>
      </form>
    </Dialog>}
  </Card>
}

function Journal(){
  const {t,date,text}=useSession();
  const {page,pick}=useFilters();
  const query=useData<Page<SyncJob>>(path+"/jobs",{...pick("status","q","sort","direction"),page},{interval:15000});
  const [retry,choose]=useState<SyncJob>();
  const {busy,run}=useAction();
  return <Card flush>
    <div className="toolbar"><SearchFilter placeholder={t("Номер заказа или ID","Order number or ID")}/><FilterSelect name="status" title={t("Все статусы","All statuses")} options={["queued","processing","completed","failed"]}/></div>
    <Resource query={query}>{data=><>
      <DataTable rows={data.items} caption={t("Журнал синхронизации","Sync log")} columns={[
        {id:"created",title:t("Создано","Created"),sort:"created_at",render:j=>date(j.created_at,"full")},
        {id:"direction",title:t("Направление","Direction"),render:j=>text(j.direction)},
        {id:"order",title:t("Заказ","Order"),sort:"number",render:j=>j.order_id?<Link href={"/orders/"+j.order_id} className="text-link">{j.number||j.order_id}</Link>:j.external_id||"—"},
        {id:"status",title:t("Статус","Status"),sort:"status",render:j=><Status value={j.status}/>},
        {id:"attempts",title:t("Попытки","Attempts"),sort:"attempts",render:j=>j.attempts},
        {id:"error",title:t("Ошибка","Error"),className:"wrap",render:j=>j.error||"—"},
        {id:"retry",title:"",render:j=>j.status==="failed"&&<Button variant="outline" size="sm" onClick={()=>choose(j)}><RefreshCw/>{t("Повторить","Retry")}</Button>},
      ]}/>
      <Pagination data={data}/>
    </>}</Resource>
    {retry&&<Confirm open onClose={()=>choose(undefined)} title={t("Повторить синхронизацию?","Retry sync?")} body={retry.number||retry.external_id} action={t("Повторить","Retry")} busy={busy} onConfirm={()=>run(()=>post(path+"/jobs/"+retry.id+"/retry"),()=>choose(undefined))}/>}
  </Card>
}

export default function CRM(){
  const {t,admin}=useSession();
  const config=useData<CRMConfig>(path);
  const {get,set}=useFilters();
  const [dialog,open]=useState<"settings"|"manual">();
  const jobs=get("view")==="jobs";
  return <Resource query={config}>{item=><>
    <Heading title="CRM" extra={<Badge tone={item.provider==="local"?"violet":item.configured?"green":"gray"} dot>{item.provider==="local"?t("Демо CRM","Demo CRM"):item.provider==="bitrix24"?"Bitrix24":t("Отключено","Disabled")}</Badge>} actions={<>
      {admin&&item.configured&&<Button variant="outline" onClick={()=>open("settings")}><Settings2/>{t("Сопоставление","Mappings")}</Button>}
      {item.configured&&<Button onClick={()=>open("manual")}><RefreshCw/>{t("Синхронизировать","Sync order")}</Button>}
    </>}/>
    {item.provider==="local"&&<Callout>{t("Сделки хранятся в этой организации. Данные не отправляются в Bitrix24.","Deals are stored in this workspace. No data is sent to Bitrix24.")}</Callout>}
    <div><Switcher label="CRM" value={jobs?"jobs":"deals"} onChange={view=>set({view},true)} items={[["deals",t("Сделки","Deals")],["jobs",t("Журнал синхронизации","Sync log")]]}/></div>
    {jobs?<Journal/>:<Deals config={item}/>}
    {dialog==="settings"&&<Configuration config={item} close={()=>open(undefined)}/>}
    {dialog==="manual"&&<ManualSync close={()=>open(undefined)}/>}
  </>}</Resource>
}
