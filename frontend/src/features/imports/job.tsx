"use client";

import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {Download,FileCheck2,RefreshCcw} from "lucide-react";
import {api,download,post} from "@/lib/api";
import {useAction,useData,useSession} from "@/lib/hooks";
import type {ImportJob,Problem} from "@/lib/modules";
import type {Page} from "@/lib/types";
import {Badge,Callout,Card,Resource,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Confirm} from "@/components/ui/dialog";
import {DataTable,Pagination} from "@/components/table";

export function useModeNames(){
  const {t}=useSession();
  return {create:t("Только новые записи","Create only"),update:t("Обновить существующие","Update existing only"),skip:t("Пропустить дубликаты","Skip duplicates"),upsert:t("Создать и обновить","Create and update"),validate:t("Только проверка","Validate only")};
}

export function JobStatus({status}:{status:string}){
  const {t}=useSession();
  return <Status value={status}>{status==="ready"?t("Проверено","Validated"):undefined}</Status>;
}

function Errors({id}:{id:string}){
  const [page,go]=useState(1);
  const {t}=useSession();
  const data=useData<Page<Problem>>("/imports/"+id+"/errors",{page,size:20});
  const {busy,run}=useAction();
  return <Card title={t("Проблемные строки","Rows requiring attention")} actions={<Button variant="outline" size="sm" busy={busy} onClick={()=>run(()=>download("/imports/"+id+"/errors.xlsx","import-errors.xlsx"),undefined,{refresh:false,message:false})}><Download/>{t("Скачать ошибки","Download errors")}</Button>} flush>
    <Resource query={data}>{result=><>
      <DataTable caption={t("Проблемные строки","Rows requiring attention")} rows={result.items.map((row,i)=>({...row,id:String(i)}))} columns={[
        {id:"row",title:t("Строка","Row"),render:r=>r.row},
        {id:"field",title:t("Поле","Field"),render:r=><Badge>{r.field}</Badge>},
        {id:"value",title:t("Значение","Value"),render:r=>r.value||"—",className:"wrap"},
        {id:"message",title:t("Ошибка","Error"),render:r=><span className="error-text">{r.message}</span>,className:"wrap"},
        {id:"fix",title:t("Рекомендация","Suggestion"),render:r=>r.suggestion,className:"wrap"},
      ]}/>
      <Pagination data={result} onPage={go}/>
    </>}</Resource>
  </Card>
}

export function Job({id,duplicate=false,back}:{id:string;duplicate?:boolean;back?:()=>void}){
  const {t,me,text,date}=useSession();
  const {busy,run}=useAction();
  const modes=useModeNames();
  const [confirm,ask]=useState(false);
  const data=useQuery({
    queryKey:[me.member_id,"import-job",id],
    queryFn:({signal})=>api<ImportJob>("/imports/"+id,{signal}),
    refetchInterval:query=>["validating","queued","processing"].includes(query.state.data?.status??"")?1_500:false,
  });
  return <Resource query={data}>{job=>{
    const processing=["validating","queued","processing"].includes(job.status);
    const ready=job.status==="ready";
    const percent=job.total?Math.round(job.processed/job.total*100):0;
    const canConfirm=ready&&job.mode!=="validate"&&job.valid>0&&!duplicate;
    const counts=[[t("Всего строк","Rows"),job.total],[t("Корректные","Valid"),job.valid],[t("Ошибки","Invalid"),job.invalid],[t("Дубликаты","Duplicates"),job.duplicates]];
    if(!ready&&!processing)counts.push([t("Создано","Created"),job.created],[t("Обновлено","Updated"),job.updated],[t("Пропущено","Skipped"),job.skipped]);
    return <>
      <Card title={job.filename} caption={[date(job.created_at,"full"),text(job.entity),modes[job.mode],job.sheet].filter(Boolean).join(" · ")} actions={<JobStatus status={job.status}/>}>
        <div className="stack">
          <div className="metrics-grid">{counts.map(([name,value])=><div key={name}><small>{name}</small><strong>{value}</strong></div>)}</div>
          {processing&&<>
            <div className="between"><strong>{text(job.status)}</strong><small>{job.processed} / {job.total} · {percent}%</small></div>
            <div className="meter" role="progressbar" aria-label={t("Прогресс","Progress")} aria-valuenow={percent}><span style={{width:percent+"%"}}/></div>
          </>}
          {job.message&&<Callout tone={job.status==="failed"?"danger":"info"}>{job.message}</Callout>}
          {ready&&<Callout tone={job.invalid||duplicate?"warning":"info"}>{duplicate?t("Лист уже импортирован.","This sheet has been imported."):job.mode==="validate"?t("Режим проверки. Данные не изменены.","Validation only. No records have changed."):job.valid?t("Импортируются только корректные строки.","Only valid rows will be imported."):t("Нет подходящих строк для записи.","No rows are ready to import.")}</Callout>}
          <div className="row flex-wrap">
            {back&&ready&&<Button variant="outline" onClick={back}>{t("К сопоставлению","Back to mapping")}</Button>}
            {canConfirm&&<Button onClick={()=>ask(true)}><FileCheck2/>{t("Подтвердить импорт","Confirm import")}</Button>}
            <Button size="sm" variant="ghost" onClick={()=>data.refetch()} busy={data.isFetching}><RefreshCcw/>{t("Обновить","Refresh")}</Button>
          </div>
        </div>
      </Card>
      {!processing&&(job.invalid>0||job.duplicates>0)&&<Errors id={id}/>}
      <Confirm open={confirm} onClose={()=>ask(false)} title={t("Записать данные?","Apply import?")} body={<p>{modes[job.mode]} · {text(job.entity)} · {job.valid} {t("строк","rows")}</p>} action={t("Запустить импорт","Start import")} busy={busy} onConfirm={()=>run(()=>post("/imports/"+id+"/confirm"),()=>ask(false),{message:t("Импорт запущен","Import started")})}/>
    </>
  }}</Resource>
}
