"use client";

import {useEffect,useRef,useState} from "react";
import {MessageCircle,Paperclip,RotateCcw,Send} from "lucide-react";
import {post} from "@/lib/api";
import {useAction,useData,useSession} from "@/lib/hooks";
import type {BotAnswer,TelegramInfo} from "@/lib/modules";
import {Badge,Callout,Card,Empty,Heading,Resource} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Check,Input} from "@/components/ui/fields";

interface Exchange{sent:string;result:BotAnswer}
interface Submission{callback_data?:string;text?:string;photo?:string;update_id:string;as_customer:boolean}
function Chat({visitor}:{visitor:boolean}){
  const {t,me,text}=useSession();
  const [history,append]=useState<Exchange[]>([]);
  const [draft,compose]=useState("");
  const [pending,keep]=useState<{data:Submission;title:string}>();
  const {run,busy,error}=useAction();
  const scroll=useRef<HTMLDivElement>(null);
  const file=useRef<HTMLInputElement>(null);
  useEffect(()=>{const el=scroll.current;if(el)el.scrollTop=el.scrollHeight},[history]);
  function send(title:string,details:{text:string}|{callback_data:string}|{photo:string}|Submission){
    const data="update_id" in details?details:{...details,as_customer:visitor,update_id:crypto.randomUUID()};
    void run(async()=>{
      keep({title,data});
      return post<BotAnswer>("/telegram/simulate",data);
    },result=>{
      compose("");keep(undefined);
      append(history=>[...(data.text==="/start"?[]:history.slice(-39)),{sent:title,result}]);
    },{message:false,refresh:false});
  }
  function photo(image:File){
    if(image.size>2*1024*1024||!["image/jpeg","image/png"].includes(image.type)){
      void run(async()=>{throw new Error(t("Нужен JPEG или PNG до 2 МБ.","Use a JPEG or PNG up to 2 MB."))});
      return;
    }
    const reader=new FileReader();
    reader.addEventListener("load",()=>send(image.name,{photo:String(reader.result)}));
    reader.readAsDataURL(image);
  }
  const start=()=>send("/start",{text:"/start"});
  const role=history.at(-1)?.result.role??(visitor?"customer":me.role);
  return <Card className="chat" title={<span className="row">Telegram <Badge tone="blue">{text(role)}</Badge></span>} actions={history.length>0&&<Button size="sm" variant="outline" disabled={busy} onClick={start}><RotateCcw/>{t("Начать заново","Restart")}</Button>} flush>
    <div ref={scroll} className="chat-body" role="log" aria-live="polite">
      {!history.length&&<Empty icon={MessageCircle} title={t("Начните диалог","Start a conversation")} hint={t("Бот ответит в этом окне.","The bot will reply in this window.")} action={<Button onClick={start} busy={busy}>/start</Button>}/>}
      {history.map(({sent,result},i)=><div className="chat-exchange" key={i}>
        <p className="chat-user">{sent}</p>
        {result.messages.map((msg,k)=><div key={k} className="chat-message">
          <p>{msg.text}</p>
          {i===history.length-1&&msg.keyboard.map((line,y)=><div className="row flex-wrap gap-1 mt-1" key={y}>
            {line.map((button,x)=>button.callback_data?<Button className="grow" key={x} size="sm" variant="soft" disabled={busy} onClick={()=>send(button.text,{callback_data:button.callback_data!})}>{button.text}</Button>:
              button.url&&/^https?:\/\//i.test(button.url)?<a key={x} className="text-link" href={button.url} rel="noreferrer noopener" target="_blank">{button.text}</a>:null)}
          </div>)}
        </div>)}
      </div>)}
    </div>
    {error&&<Callout tone="danger">{error}{pending&&<Button variant="link" size="sm" className="ml-3" onClick={()=>send(pending.title,pending.data)}>{t("Повторить","Retry")}</Button>}</Callout>}
    {history.length>0&&<form className="row p-3" onSubmit={e=>{e.preventDefault();if(draft.trim())send(draft.trim(),{text:draft.trim()})}}>
      <input hidden ref={file} type="file" accept="image/png,image/jpeg" onChange={e=>{const f=e.target.files?.[0]; if(f)photo(f); e.target.value=""}}/>
      <Button variant="ghost" size="icon" aria-label={t("Прикрепить фото","Attach photo")} disabled={busy} onClick={()=>file.current?.click()}><Paperclip/></Button>
      <Input value={draft} maxLength={4096} disabled={busy} aria-label={t("Сообщение","Message")} placeholder={t("Сообщение боту…","Message the bot…")} onChange={e=>compose(e.target.value)}/>
      <Button type="submit" size="icon" busy={busy} disabled={!draft.trim()} aria-label={t("Отправить","Send")}><Send/></Button>
    </form>}
  </Card>;
}

export default function Telegram(){
  const {t,customer}=useSession();
  const [visitor,asCustomer]=useState(false);
  const status=useData<TelegramInfo>("/telegram/status");
  return <>
    <Heading title={t("Симулятор бота","Bot simulator")} extra={<Badge tone="violet">{t("Демо","Demo")}</Badge>}/>
    <div className="two-col">
      <Resource query={status}>{item=>item.mode==="simulator"?<Chat key={String(visitor)} visitor={visitor}/>:<Callout tone="warning">{t("Симулятор отключён","Simulator disabled")}</Callout>}</Resource>
      <Card title={t("Сценарий","Scenario")}>
        <div className="stack">
          {!customer&&<Check checked={visitor} onChange={e=>asCustomer(e.target.checked)}>{t("Пройти путь нового клиента","Simulate a new customer")}</Check>}
          <Callout>{t("Telegram не подключается. Изменения сохраняются в демонстрационной организации. Используйте только вымышленные контакты и тестовые файлы.","Telegram is not contacted. Changes are saved in the demo organization. Use fictional contacts and test files only.")}</Callout>
        </div>
      </Card>
    </div>
  </>;
}
