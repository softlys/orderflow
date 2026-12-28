"use client";

import {useState} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {ArrowRight,CalendarDays,CheckSquare2,Clock3,Columns3,Pencil,Plus,Rows3} from "lucide-react";
import {patch,post,put} from "@/lib/api";
import {dateTimeInput,toUtc} from "@/lib/format";
import {field,lines} from "@/lib/forms";
import {useAction,useData,useFilters,useSession} from "@/lib/hooks";
import {priorities,taskStates,type Page,type Task,type TaskState} from "@/lib/types";
import {Actions,Badge,Card,Definition,Heading,Person,Resource,Status,Switcher} from "@/components/common";
import {Activity} from "@/components/activity";
import {Button} from "@/components/ui/button";
import {Confirm,Dialog} from "@/components/ui/dialog";
import {Check,Field,Input,Select,Textarea} from "@/components/ui/fields";
import {OrderPicker,StaffPicker} from "@/components/pickers";
import {DataTable,ExportMenu,Filters,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {Board} from "@/components/board";
import {CalendarLabel,EventCalendar} from "./calendar";

function TaskForm({item,onClose,onSaved}:{item?:Task;onClose:()=>void;onSaved:(task:Task)=>void}){
  const {t,text,org}=useSession();
  const {get}=useFilters();
  const [employee,choose]=useState(item?.assignee_id||get("assignee_id"));
  const [order,select]=useState(item?.order_id||get("order_id"));
  const {run,busy,error}=useAction();
  return <Dialog open busy={busy} onClose={onClose} title={item?t("Изменить задачу","Edit task"):t("Новая задача","New task")} size="lg">
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      void run(async()=>{
        const checklist=lines(field(data,"checklist")).map(text=>({text,done:item?.checklist.find(x=>x.text===text)?.done??false}));
        if(!employee)throw new Error(t("Выберите исполнителя.","Select an assignee."));
        if(!field(data,"title"))throw new Error(t("Введите название задачи.","Enter a task title."));
        if(checklist.length>100||checklist.some(x=>x.text.length>200))throw new Error(t("До 100 пунктов по 200 символов.","Use up to 100 lines of 200 characters each."));
        const payload={assignee_id:employee,order_id:order||null,title:field(data,"title"),priority:field(data,"priority"),deadline:toUtc(field(data,"deadline"),org.timezone,t),description:field(data,"description"),checklist};
        return item?put<Task>("/tasks/"+item.id,{...payload,version:item.version}):post<Task>("/tasks",payload);
      },onSaved);
    }}>
      <div className="dialog-body form-grid">
        <Field label={t("Название","Title")} required className="span"><Input name="title" defaultValue={item?.title} required maxLength={200}/></Field>
        <StaffPicker title={t("Исполнитель","Assignee")} required value={employee} onChange={choose}/>
        <OrderPicker title={t("Связанный заказ","Related order")} value={order} onChange={select} optional/>
        <Field label={t("Приоритет","Priority")}><Select name="priority" defaultValue={item?.priority||"normal"}>{priorities.map(p=><option key={p} value={p}>{text(p)}</option>)}</Select></Field>
        <Field label={t("Дедлайн","Deadline")+" · "+org.timezone}><Input name="deadline" type="datetime-local" defaultValue={dateTimeInput(item?.deadline,org.timezone)}/></Field>
        <Field label={t("Описание","Description")}><Textarea name="description" rows={5} maxLength={4000} defaultValue={item?.description}/></Field>
        <Field label={t("Чек-лист","Checklist")} hint={t("По одному пункту на строку","One item per line")}><Textarea name="checklist" rows={5} defaultValue={item?.checklist.map(i=>i.text).join("\n")}/></Field>
      </div>
      <Actions onClose={onClose} busy={busy} error={error} submit={item?undefined:t("Создать задачу","Create task")}/>
    </form>
  </Dialog>;
}

const taskAction:Record<TaskState,[string,string]>={
  new:["Новая","New"],accepted:["Принять задачу","Accept task"],in_progress:["Начать","Start"],
  review:["Отправить на проверку","Submit for review"],done:["Завершить","Approve completion"],
  rework:["Вернуть на доработку","Request revision"],cancelled:["Отменить задачу","Cancel task"],
};

function Detail({task}:{task:Task}){
  const {manager,t,date}=useSession();
  const {run,busy}=useAction();
  const [edit,show]=useState<Task>();
  const [op,choose]=useState<TaskState>();
  const complete=task.checklist.filter(x=>x.done).length;
  const closed=["cancelled","done"].includes(task.status);
  const base="/tasks/"+task.id;
  return <>
    <Heading back="/tasks" title={task.title} extra={<><Status value={task.status}/>{task.overdue&&<Status value="overdue"/>}</>} actions={
      <>
        {manager&&!closed&&<Button variant="outline" onClick={()=>show(task)}><Pencil/>{t("Изменить","Edit")}</Button>}
        {task.transitions.map((status,i)=><Button key={status} variant={i||status==="cancelled"?"outline":"default"} disabled={busy||(status==="review"&&complete!==task.checklist.length)} onClick={()=>choose(status)}>{t(...taskAction[status])}</Button>)}
      </>
    }/>
    <div className="two-col">
      <div className="stack">
        <Card title={t("Описание","Description")}>
          <p className="whitespace-pre-wrap">{task.description||t("Описание не указано","No description")}</p>
          {!!task.checklist.length&&<div className="mt-5 border-t border-border pt-4 stack gap-3">
            <div className="between"><strong>{t("Чек-лист","Checklist")}</strong><Badge>{complete} / {task.checklist.length}</Badge></div>
            <div className="meter"><span style={{width:100*complete/task.checklist.length+"%"}}/></div>
            {task.checklist.map((line,index)=><Check key={index} checked={line.done} disabled={busy||closed||task.status==="review"} onChange={e=>{
              const checklist=task.checklist.map((x,i)=>i===index?{...x,done:e.target.checked}:x);
              void run(()=>patch(base+"/checklist",{version:task.version,checklist}),undefined,{message:false})
            }}><span className={line.done?"muted line-through":""}>{line.text}</span></Check>)}
          </div>}
        </Card>
        <Activity entity="task" id={task.id}/>
      </div>
      <Card title={t("Сведения о задаче","Task details")}>
        <Definition rows={[
          [t("Исполнитель","Assignee"),task.assignee_name],
          [t("Приоритет","Priority"),<Status key="priority" value={task.priority}/>],
          [t("Заказ","Order"),task.order_id?<Link key="order" className="text-link" href={"/orders/"+task.order_id}>{task.order_number}</Link>:null],
          [t("Дедлайн","Deadline"),date(task.deadline,"full")],
          [t("Создана","Created"),date(task.created_at,"full")],
          [t("Возвраты","Revisions"),task.rework],
        ]}/>
      </Card>
    </div>
    {edit&&<TaskForm item={edit} onClose={()=>show(undefined)} onSaved={()=>show(undefined)}/>}
    {op&&<Confirm open onClose={()=>choose(undefined)} title={t(...taskAction[op])} body={<div className="row"><Status value={task.status}/><ArrowRight size={16}/><Status value={op}/></div>} busy={busy} danger={op==="cancelled"} action={t("Подтвердить","Confirm")} onConfirm={()=>run(()=>post(base+"/transition",{version:task.version,status:op}),()=>choose(undefined))}/>}
  </>;
}

function Tile({task}:{task:Task}){
  const {date,t}=useSession();
  return <Link href={"/tasks/"+task.id} className="tile">
    <div className="between"><Status value={task.priority}/>{task.overdue&&<Badge tone="red"><Clock3 size={12}/>{t("Просрочена","Overdue")}</Badge>}</div>
    <p>{task.title}</p>
    <div className="row gap-2 text-xs muted flex-wrap">
      <CalendarDays size={14}/>{date(task.deadline,"time")}
      {!!task.checklist.length&&<><CheckSquare2 size={14}/>{task.checklist.filter(x=>x.done).length}/{task.checklist.length}</>}
    </div>
    <div className="foot"><Person name={task.assignee_name} caption={task.order_number}/></div>
  </Link>;
}

function List(){
  const {t,manager,date}=useSession();
  const {get,set,page,pick}=useFilters();
  const mode=get("view","table");
  const extra=["assignee_id","priority","overdue"];
  const filters=pick("q","status","sort","direction",...extra);
  const table=mode!=="board"&&mode!=="calendar";
  const data=useData<Page<Task>>(table?"/tasks":null,{...filters,page,size:get("size","20")});
  return <>
    <Heading title={t("Задачи","Tasks")} extra={data.data&&<Badge>{data.data.total}</Badge>} actions={<>
      <Switcher label={t("Вид задач","Task view")} value={mode} onChange={view=>set({view})} items={[["table",<span key="table" className="row gap-1"><Rows3/>{t("Список","List")}</span>],["board",<span key="board" className="row gap-1"><Columns3/>{t("Канбан","Kanban")}</span>],["calendar",<CalendarLabel key="calendar"/>]]}/>
      {manager&&<><ExportMenu entity="tasks" params={filters}/><Button asChild><Link href="/tasks/new"><Plus/>{t("Новая задача","New task")}</Link></Button></>}
    </>}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Поиск по задачам","Search tasks")}/>
        <FilterSelect name="status" title={t("Все статусы","All statuses")} options={taskStates}/>
        <Filters fields={extra}>
          {manager&&<StaffPicker title={t("Исполнитель","Assignee")} value={get("assignee_id")} placeholder={t("Все сотрудники","All team members")} onChange={v=>set({assignee_id:v})}/>}
          <FilterSelect name="priority" title={t("Все приоритеты","All priorities")} options={priorities}/>
          <Check checked={get("overdue")==="true"} onChange={e=>set({overdue:e.target.checked||undefined})}>{t("Просроченные","Overdue only")}</Check>
        </Filters>
      </div>
      {table&&<Resource query={data}>{result=><>
        <DataTable caption={t("Задачи","Tasks")} rows={result.items} columns={[
          {id:"title",title:t("Задача","Task"),sort:"title",render:x=><Link className="cell-main" title={x.title} href={"/tasks/"+x.id}>{x.title}</Link>},
          {id:"assignee",title:t("Исполнитель","Assignee"),render:x=><Person name={x.assignee_name}/>},
          {id:"status",title:t("Статус","Status"),sort:"status",render:x=><Status value={x.status}/>},
          {id:"priority",title:t("Приоритет","Priority"),sort:"priority",render:x=><Status value={x.priority}/>},
          {id:"deadline",title:t("Дедлайн","Deadline"),sort:"deadline",render:x=><span className={x.overdue?"error-text":""}>{date(x.deadline,"time")}</span>},
          {id:"order",title:t("Заказ","Order"),render:x=>x.order_id?<Link className="text-link" href={"/orders/"+x.order_id}>{x.order_number}</Link>:"—"},
        ]}/>
        <Pagination data={result} resize/>
      </>}</Resource>}
    </Card>
    {mode==="board"&&<Board<Task> path="/tasks" statuses={taskStates} filters={filters} render={task=><Tile key={task.id} task={task}/>}/>}
    {mode==="calendar"&&<EventCalendar type="tasks" filters={filters}/>}
  </>;
}

export default function Tasks({id}:{id?:string}){
  const router=useRouter();
  const query=useData<Task>(id&&id!=="new"?"/tasks/"+id:null);
  if(id&&id!=="new")return <Resource query={query}>{task=><Detail task={task}/>}</Resource>;
  return <><List/>{id==="new"&&<TaskForm onClose={()=>router.replace("/tasks")} onSaved={task=>router.replace("/tasks/"+task.id)}/>}</>;
}
