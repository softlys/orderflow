"use client";

import {useState} from "react";
import Link from "next/link";
import {Pencil,Plus,UserPlus} from "lucide-react";
import {patch,post} from "@/lib/api";
import {field,lines} from "@/lib/forms";
import {useSession,useAction,useData,useFilters} from "@/lib/hooks";
import {roles,type Page,type Employee,type Task} from "@/lib/types";
import {Actions,Badge,Card,Definition,Heading,Person,Resource,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";
import {Check,Field,Input,Select} from "@/components/ui/fields";
import {DataTable,FilterSelect,Pagination,SearchFilter} from "@/components/table";

function Invitation({onClose}:{onClose:()=>void}){
  const {me,t,text}=useSession();
  const {run,busy,error}=useAction();
  const allowed=roles.filter(r=>r!=="owner"&&(me.role==="owner"||r!=="administrator"));
  return <Dialog open busy={busy} onClose={onClose} title={t("Пригласить в команду","Invite to workspace")} description={t("Одноразовая ссылка придёт на почту приглашённого пользователя.","The recipient will receive a one-time email link.")}>
    <form onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      void run(()=>post("/auth/invitations",Object.fromEntries(data)),onClose,{message:t("Приглашение создано","Invitation created")})}}>
      <div className="dialog-body stack">
        <Field label="Email" required><Input name="email" type="email" required autoComplete="off" maxLength={320}/></Field>
        <Field label={t("Роль","Role")}><Select name="role" defaultValue="employee">{allowed.map(role=><option key={role} value={role}>{text(role)}</option>)}</Select></Field>
      </div>
      <Actions onClose={onClose} busy={busy} error={error} submit={t("Пригласить","Invite")}/>
    </form>
  </Dialog>;
}

function useDays(){
  const {lang}=useSession();
  return lang==="ru"?["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
}

function Edit({employee:e,close}:{employee:Employee;close:()=>void}){
  const {t,text,me,org}=useSession();
  const {run,busy,error}=useAction();
  const [active,enable]=useState(e.active);
  const [role,choose]=useState<string>(e.role);
  const days=useDays();
  const canEdit=e.id!==me.member_id&&e.role!=="owner";
  const allowed=roles.filter(r=>r===e.role||r!=="owner"&&r!=="customer"&&(r!=="administrator"||me.role==="owner"));
  return <Dialog size="md" open title={e.name} busy={busy} onClose={close}>
    <form onSubmit={event=>{event.preventDefault();const data=new FormData(event.currentTarget);
      void run(async()=>{
        const schedule={days:data.getAll("days").map(Number),start:field(data,"start"),end:field(data,"end")};
        if(schedule.start>=schedule.end)throw new Error(t("Конец смены должен быть позже начала.","Shift end must be later than shift start."));
        return patch("/employees/"+e.id,{role,active,available:data.has("available"),specializations:lines(field(data,"skills"),/[,;\n]/),schedule});
      },close)}}>
      <div className="dialog-body form-grid">
        <Field label={t("Роль","Role")}><Select disabled={!canEdit} value={role} onChange={event=>choose(event.target.value)}>{allowed.map(r=><option key={r} value={r}>{text(r)}</option>)}</Select></Field>
        <Field label={t("Специализации через запятую","Specialties, comma separated")}><Input name="skills" defaultValue={e.specializations.join(", ")}/></Field>
        <fieldset className="span"><legend className="mb-2 text-[13px] font-medium">{t("Дни смены","Work days")} · {org.timezone}</legend>
          <div className="row gap-3 flex-wrap">{days.map((name,i)=><Check name="days" value={i} key={i} defaultChecked={e.schedule.days.includes(i)}>{name}</Check>)}</div>
        </fieldset>
        <Field label={t("Начало","From")}><Input name="start" type="time" required defaultValue={e.schedule.start}/></Field>
        <Field label={t("Конец","To")}><Input name="end" type="time" required defaultValue={e.schedule.end}/></Field>
        <Check name="available" defaultChecked={e.available}>{t("Доступен для задач","Available for tasks")}</Check>
        <Check disabled={!canEdit} checked={active} onChange={event=>enable(event.target.checked)}>{t("Аккаунт активен","Account active")}</Check>
        {(!active||role!==e.role)&&<Check required className="span error-text">{t("Подтверждаю изменение доступа и завершение сессий сотрудника.","I confirm the change of access and termination of the employee’s sessions.")}</Check>}
      </div>
      <Actions onClose={close} busy={busy} error={error}/>
    </form>
  </Dialog>
}

function Availability({item}:{item:Employee}){
  const {t}=useSession();
  if(!item.active)return <Status value="blocked"/>;
  return <Badge tone={item.available?"green":"gray"} dot>{item.available?t("Доступен","Available"):t("Недоступен","Unavailable")}</Badge>;
}

function Details({item:e}:{item:Employee}){
  const {t,text,me,admin,date,org}=useSession();
  const [page,setPage]=useState(1);
  const [editing,show]=useState(false);
  const days=useDays();
  const canEdit=admin&&(me.role==="owner"||e.id===me.member_id||!["owner","administrator"].includes(e.role));
  const tasks=useData<Page<Task>>("/tasks",{assignee_id:e.id,page,size:10});
  const s=e.stats;
  return <>
    <Heading back="/employees" title={e.name} extra={<Availability item={e}/>} subtitle={text(e.role)+" · "+e.email} actions={<>
      {canEdit&&<Button variant="outline" onClick={()=>show(true)}><Pencil/>{t("Изменить","Edit")}</Button>}
      {e.active&&<Button asChild><Link href={"/tasks/new?assignee_id="+e.id}><Plus/>{t("Назначить задачу","Assign task")}</Link></Button>}
    </>}/>
    <div className="two-col">
      <Card title={t("Задачи сотрудника","Assigned tasks")} flush>
        <Resource query={tasks}>{data=><>
          <DataTable caption={t("Задачи сотрудника","Assigned tasks")} rows={data.items} columns={[
            {id:"title",title:t("Задача","Task"),render:x=><Link className="cell-main" href={"/tasks/"+x.id}>{x.title}</Link>},
            {id:"status",title:t("Статус","Status"),render:x=><Status value={x.status}/>},
            {id:"deadline",title:t("Дедлайн","Deadline"),render:x=><span className={x.overdue?"error-text":""}>{date(x.deadline,"time")}</span>},
          ]}/>
          <Pagination data={data} onPage={setPage}/>
        </>}</Resource>
      </Card>
      <div className="stack">
        <Card title={t("График","Work schedule")} caption={org.timezone}>
          <div className="row flex-wrap gap-1">{days.map((name,i)=><Badge key={i} tone={e.schedule.days.includes(i)?"blue":"gray"}>{name}</Badge>)}</div>
          <p className="mt-3 text-sm">{e.schedule.start} — {e.schedule.end}</p>
          {!!e.specializations.length&&<p className="muted text-[13px] mt-3">{e.specializations.join(", ")}</p>}
        </Card>
        <Card title={t("Статистика","Performance")}>
          <Definition rows={[
            [t("Всего задач","Assigned"),s.total],[t("Активных","Open"),s.active],[t("Выполнено","Completed"),s.completed],[t("Просрочено","Overdue"),s.overdue],[t("В срок","On time"),s.on_time_pct+"%"],[t("Среднее время","Avg. duration"),s.avg_hours+t(" ч"," h")],[t("Доработки","Revisions"),s.rework],
          ]}/>
        </Card>
      </div>
    </div>
    {editing&&<Edit employee={e} close={()=>show(false)}/>}
  </>;
}

function List(){
  const {admin,t,text}=useSession();
  const [open,invite]=useState(false);
  const {pick,page,get}=useFilters();
  const data=useData<Page<Employee>>("/employees",{page,size:get("size","20"),...pick("status","q")});
  return <>
    <Heading title={t("Сотрудники","Team")} extra={data.data&&<Badge>{data.data.total}</Badge>} actions={admin&&<Button onClick={()=>invite(true)}><UserPlus/>{t("Пригласить","Invite")}</Button>}/>
    <Card flush>
      <div className="toolbar">
        <SearchFilter placeholder={t("Имя или email","Name or email")}/>
        <FilterSelect name="status" title={t("Вся команда","All team members")} options={[...roles.filter(r=>r!=="customer"),"active","blocked"]}/>
      </div>
      <Resource query={data}>{result=><>
        <DataTable rows={result.items} caption={t("Сотрудники","Team")} columns={[
          {id:"name",title:t("Сотрудник","Employee"),render:e=><Person name={e.name} caption={e.email} href={"/employees/"+e.id}/>},
          {id:"role",title:t("Роль","Role"),render:e=>text(e.role)},
          {id:"available",title:t("Доступность","Availability"),render:e=><Availability item={e}/>},
          {id:"schedule",title:t("Смена","Shift"),render:e=>e.schedule.start+" — "+e.schedule.end},
          {id:"tasks",title:t("Активные","Open"),render:e=>e.stats.active,right:true},
          {id:"overdue",title:t("Просрочено","Overdue"),render:e=><span className={e.stats.overdue?"error-text":""}>{e.stats.overdue}</span>,right:true},
          {id:"rate",title:t("В срок","On time"),render:e=>e.stats.on_time_pct+"%",right:true},
        ]}/>
        <Pagination data={result} resize/>
      </>}</Resource>
    </Card>
    {open&&<Invitation onClose={()=>invite(false)}/>}
  </>;
}

export default function Team({id}:{id?:string}){
  const query=useData<Employee>(id?"/employees/"+id:null);
  return id?<Resource query={query}>{item=><Details item={item}/>}</Resource>:<List/>;
}
