"use client";

import {useRef,useState} from "react";
import Link from "next/link";
import {ArrowRight,FileSpreadsheet,FolderOpen,UploadCloud} from "lucide-react";
import {post} from "@/lib/api";
import {useAction,useData,useSession,useFilters} from "@/lib/hooks";
import {entities,type ImportEntity,type ImportJob,type Preview} from "@/lib/modules";
import type {Page} from "@/lib/types";
import {Callout,Card,Heading,Resource,Switcher} from "@/components/common";
import {Button} from "@/components/ui/button";
import {DataTable,FilterSelect,Pagination,SearchFilter} from "@/components/table";
import {Job,JobStatus,useModeNames} from "./job";
import {MappingEditor} from "./mapping";

function History(){
  const {t,date,text}=useSession();
  const {page,pick}=useFilters();
  const modes=useModeNames();
  const data=useData<Page<ImportJob>>("/imports",{...pick("status","q"),page,size:10});
  return <Card title={t("История импортов","Import history")} actions={<div className="row flex-wrap">
    <SearchFilter placeholder={t("Название файла","File name")}/>
    <FilterSelect name="status" title={t("Все статусы","All statuses")} options={["validating","ready","queued","processing","completed","failed"].map(id=>({id,name:id==="ready"?t("Проверено","Validated"):text(id)}))}/>
  </div>} flush>
    <Resource query={data}>{result=><>
      <DataTable caption={t("История импортов","Import history")} rows={result.items} columns={[
        {id:"file",title:t("Файл","File"),render:j=><Link className="row" href={"/imports/"+j.id}><FileSpreadsheet size={16} className="success-text"/><span className="cell-main hover:underline">{j.filename}</span></Link>},
        {id:"date",title:t("Дата","Date"),render:j=>date(j.created_at,"full")},
        {id:"type",title:t("Данные","Data"),render:j=><>{text(j.entity)}<small>{modes[j.mode]}</small></>},
        {id:"status",title:t("Статус","Status"),render:j=><JobStatus status={j.status}/>},
        {id:"rows",title:t("Строк","Rows"),render:j=>j.total,right:true},
        {id:"invalid",title:t("Ошибок","Errors"),render:j=><span className={j.invalid?"error-text":""}>{j.invalid}</span>,right:true},
        {id:"open",title:"",render:j=><Button variant="ghost" size="tiny" asChild><Link aria-label={t("Открыть","Open")} href={"/imports/"+j.id}><ArrowRight/></Link></Button>},
      ]}/>
      <Pagination data={result}/>
    </>}</Resource>
  </Card>;
}

function Upload(){
  const {t,text}=useSession();
  const {busy,run,error}=useAction();
  const {get,set}=useFilters();
  const entity=entities.find(x=>x===get("entity"))??"customers";
  const [file,select]=useState<File>();
  const [preview,load]=useState<Preview>();
  const [review,check]=useState(false);
  const [over,setOver]=useState(false);
  const input=useRef<HTMLInputElement>(null);
  function scan(item:File,sheet?:string,row?:string){
    void run(async()=>{
      if(!/\.(xlsx|csv)$/i.test(item.name)||!item.size||item.size>10*1024*1024)throw new Error(t("Выберите непустой XLSX или CSV до 10 МБ.","Choose a nonempty XLSX or CSV up to 10 MB."));
      const values=new FormData();
      values.set("file",item);values.set("entity",entity);
      if(sheet)values.set("sheet",sheet);
      if(row)values.set("header_row",row);
      return post<Preview>("/imports/preview",values);
    },result=>{select(item);load(result);check(false)},{refresh:false,message:false});
  }
  return <>
    <Heading title="DataBridge" subtitle={t("Импорт и проверка таблиц Excel и CSV","Import and validate Excel and CSV sheets")} actions={preview&&<Button variant="outline" onClick={()=>{load(undefined);select(undefined);check(false)}}><FolderOpen/>{t("Другой файл","Choose another file")}</Button>}/>
    {error&&<Callout tone="danger">{error}</Callout>}
    {preview&&file?review?<Job id={preview.id} duplicate={!!preview.duplicate_id} back={()=>check(false)}/>:<MappingEditor data={preview} key={preview.id} onRescan={(sheet,row)=>scan(file,sheet,row)} busy={busy} onValidate={()=>check(true)}/>:<>
      <Card title={t("Загрузить таблицу","Upload a spreadsheet")} actions={<Switcher label={t("Тип данных","Data type")} items={entities.map(k=>[k,text(k)])} value={entity} onChange={(entity:ImportEntity)=>set({entity})}/>}>
        <div className="dropzone" data-over={over} onDragOver={e=>{e.preventDefault();setOver(true)}} onDragLeave={()=>setOver(false)} onDrop={e=>{e.preventDefault();setOver(false);const file=e.dataTransfer.files[0];if(file&&!busy)scan(file)}}>
          <span><UploadCloud size={25}/></span>
          <div><h3>{t("Перетащите файл сюда","Drop your file here")}</h3><p>{t("XLSX или CSV до 10 МБ, не больше 10 000 строк","XLSX or CSV up to 10 MB and 10,000 rows")}</p></div>
          <input ref={input} hidden type="file" accept=".xlsx,.csv" aria-label={t("Таблица","Spreadsheet")} onChange={e=>{const file=e.target.files?.[0]; if(file)scan(file);e.target.value=""}}/>
          <Button busy={busy} onClick={()=>input.current?.click()}>{t("Выбрать файл","Choose file")}</Button>
        </div>
      </Card>
      <History/>
    </>}
  </>
}
export default function Imports({id}:{id?:string}){
  const {t}=useSession();
  return id?<><Heading title={t("Результат импорта","Import result")} back="/imports"/><Job id={id}/></>:<Upload/>;
}
