"use client";

import {useRef,useState} from "react";
import {Download,FileText,LockKeyhole,Paperclip,Send} from "lucide-react";
import {download,post} from "@/lib/api";
import {fileLabel} from "@/lib/forms";
import {useAction,useData,useSession} from "@/lib/hooks";
import type {Activity as ActivityData,Audit} from "@/lib/types";
import {Badge,Callout,Card,Empty,Person,Resource,Switcher} from "./common";
import {Button} from "./ui/button";
import {Check,Textarea} from "./ui/fields";

export function ActionLabel({action}:{action:string}){
  const {t,text}=useSession();
  const labels:Record<string,string>={
    created:t("Создание","Created"),create:t("Создание","Created"),updated:t("Изменение","Updated"),update:t("Изменение","Updated"),
    status:t("Изменение статуса","Status change"),transition:t("Изменение статуса","Status change"),assigned:t("Назначение","Assignment"),
    confirmed:t("Подтверждение","Confirmation"),merged:t("Объединение","Merge"),reviewed:t("Проверка","Review"),cancelled:t("Отмена","Cancellation"),
    comment:t("Комментарий","Comment"),attached:t("Добавлен файл","File added"),login:t("Вход","Sign in"),
    return:t("Возврат","Return"),extended:t("Продление","Extension"),voided:t("Аннулирование","Void"),
    completed:t("Завершение","Completion"),accepted:t("Принято","Accepted"),checked:t("Проверено","Checked"),role:t("Роль","Role")
  };
  return <>{action.split(".").map(key=>labels[key]??text(key)).join(" · ")}</>;
}

export function Timeline({history}:{history:Audit[]}){
  const {date,t}=useSession();
  return history.length?<ol className="timeline">
    {history.map(item=><li key={item.id}>
      <strong><ActionLabel action={item.action}/></strong>
      <small>{item.actor_name||t("Система","System")} · {date(item.created_at,"full")}</small>
      {item.details&&Object.keys(item.details).length>0&&<details className="mt-1.5 text-xs"><summary className="cursor-pointer muted">{t("Детали","Details")}</summary><pre className="soft-box mt-2 whitespace-pre-wrap">{JSON.stringify(item.details,null,2)}</pre></details>}
    </li>)}
  </ol>:<Empty/>;
}

function Comments({items,path}:{items:ActivityData["comments"];path:string}){
  const {customer,date,t}=useSession();
  const {busy,run,error}=useAction();
  const [body,edit]=useState("");
  const [internal,secure]=useState(false);
  return <div className="stack">
    <form className="stack gap-2" onSubmit={e=>{e.preventDefault();if(!body.trim())return;void run(()=>post(path+"/comments",{body:body.trim(),internal}),()=>{edit("");secure(false)})}}>
      <Textarea value={body} maxLength={4000} required placeholder={t("Добавить комментарий…","Add a comment…")} aria-label={t("Комментарий","Comment")} onChange={e=>edit(e.target.value)}/>
      <div className="between flex-wrap">
        {!customer&&<Check checked={internal} onChange={e=>secure(e.target.checked)}>{t("Внутренняя заметка","Internal note")}</Check>}
        <Button size="sm" type="submit" className="ml-auto" disabled={!body.trim()} busy={busy}><Send/>{t("Отправить","Send")}</Button>
      </div>
      {error&&<Callout tone="danger">{error}</Callout>}
    </form>
    {items.length?items.map(item=><div key={item.id} className="soft-box">
      <div className="between flex-wrap">
        <Person name={item.author} caption={date(item.created_at,"full")}/>
        {item.internal&&<Badge tone="amber"><LockKeyhole size={12}/>{t("Внутренняя","Internal")}</Badge>}
      </div>
      <p className="mt-3 whitespace-pre-wrap">{item.body}</p>
    </div>):<small>{t("Комментариев ещё нет.","No comments yet.")}</small>}
  </div>;
}

function Attachments({items,path}:{items:ActivityData["attachments"];path:string}){
  const {t,date,locale}=useSession();
  const input=useRef<HTMLInputElement>(null);
  const {run,busy,error}=useAction();
  function upload(file:File){
    void run(async()=>{
      if(file.size>5*1024*1024)throw new Error(t("Максимальный размер файла 5 МБ.","Maximum file size is 5 MB."));
      const form=new FormData();
      form.set("file",file);
      return post(path+"/attachments",form);
    });
  }
  return <div className="stack">
    <div className="row flex-wrap">
      <input ref={input} hidden type="file" accept=".jpeg,.jpg,.png,.pdf" aria-label={t("Вложение","Attachment")} onChange={e=>{const file=e.target.files?.[0];if(file)upload(file);e.target.value=""}}/>
      <Button variant="outline" busy={busy} onClick={()=>input.current?.click()}><Paperclip/>{t("Прикрепить файл","Attach file")}</Button>
      <small>JPEG, PNG, PDF · {t("до 5 МБ","up to 5 MB")}</small>
    </div>
    {error&&<Callout tone="danger">{error}</Callout>}
    {items.length?<div className="list">{items.map(file=><div key={file.id}>
      <FileText size={18}/><div className="min-w-0 flex-1"><strong className="block truncate">{file.filename}</strong><small>{fileLabel(file.size,locale)} · {date(file.created_at,"full")}</small></div>
      <Button variant="ghost" size="icon" aria-label={t("Скачать","Download")+" "+file.filename} disabled={busy} onClick={()=>run(()=>download("/attachments/"+file.id,file.filename),undefined,{message:false,refresh:false})}><Download/></Button>
    </div>)}</div>:<small>{t("Пока нет вложений.","No files yet.")}</small>}
  </div>;
}

export function Activity({entity,id}:{entity:"order"|"task"|"customer";id:string}){
  const {t,customer}=useSession();
  const [tab,change]=useState<"comments"|"files"|"history">("comments");
  const path="/activity/"+entity+"/"+id;
  const data=useData<ActivityData>(path);
  return <Card title={t("Обсуждение и файлы","Activity")} actions={
    <Switcher label={t("Раздел карточки","Activity section")} value={tab} onChange={change} items={customer?[["comments",t("Комментарии","Comments")],["files",t("Файлы","Files")]]:[["comments",t("Комментарии","Comments")],["files",t("Файлы","Files")],["history",t("История","History")]]}/>
  }>
    <Resource query={data}>{result=>tab==="comments"?<Comments items={result.comments} path={path}/>:tab==="files"?<Attachments items={result.attachments} path={path}/>:<Timeline history={result.history}/>}</Resource>
  </Card>;
}
