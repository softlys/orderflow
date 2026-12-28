"use client";

import {useState} from "react";
import {KeyRound,LogOut,Monitor,RefreshCcw} from "lucide-react";
import {api,post} from "@/lib/api";
import {broadcastSession,useAction,useData,useSession} from "@/lib/hooks";
import type {Login,Session} from "@/lib/types";
import {Badge,Callout,Card,Empty,Resource} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Confirm} from "@/components/ui/dialog";
import {Field,Input} from "@/components/ui/fields";

function Password(){
  const {me,t}=useSession();
  const {busy,error,run}=useAction();
  return <Card title={t("Пароль","Password")} caption={t("При изменении пароля все активные сессии завершатся.","Changing your password will end all active sessions.")}>
    {me.demo?<Callout>{t("Для демонстрационных аккаунтов смена пароля отключена.","Password changes are disabled for demo accounts.")}</Callout>:<form className="stack" onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);
      void run(()=>post("/auth/change-password",Object.fromEntries(data)),()=>{broadcastSession();window.location.replace("/login")},{refresh:false})}}>
      <Field label={t("Текущий пароль","Current password")}><Input name="password" autoComplete="current-password" type="password" required maxLength={128}/></Field>
      <Field label={t("Новый пароль","New password")} hint={t("От 12 до 128 символов","Between 12 and 128 characters")}><Input name="new_password" autoComplete="new-password" type="password" minLength={12} maxLength={128} required/></Field>
      {error&&<Callout tone="danger">{error}</Callout>}
      <Button type="submit" className="self-start" busy={busy}><KeyRound/>{t("Изменить пароль","Change password")}</Button>
    </form>}
  </Card>;
}

export function Security(){
  const {t,date}=useSession();
  const {run,busy}=useAction();
  const sessions=useData<Session[]>("/auth/sessions");
  const history=useData<Login[]>("/auth/logins");
  const [target,select]=useState<Session>();
  return <div className="equal-col">
    <div className="stack">
      <Password/>
      <Card title={t("Журнал входов","Sign-in history")}>
        <Resource query={history}>{items=>items.length?<div className="list max-h-96 overflow-auto">{items.map((item,i)=><div key={i}>
          <div className="flex-1 min-w-0">{date(item.created_at,"full")}<small className="truncate" title={item.agent}>{item.agent}</small></div>
          <Badge tone={item.success?"green":"red"}>{item.success?t("Вход","Signed in"):t("Отказ","Rejected")}</Badge>
        </div>)}</div>:<Empty/>}</Resource>
      </Card>
    </div>
    <Card title={t("Активные сессии","Active sessions")} actions={<Button variant="outline" size="sm" busy={busy} onClick={()=>run(()=>post("/auth/refresh"),()=>broadcastSession())}><RefreshCcw/>{t("Обновить сессию","Refresh session")}</Button>}>
      <Resource query={sessions}>{items=><div className="list">
        {items.map(item=><div key={item.id}>
          <Monitor size={18}/><div className="flex-1 min-w-0"><span className="block truncate" title={item.agent}>{item.agent}</span><small>{t("До","Until")} {date(item.expires_at,"full")}</small></div>
          {item.current?<Badge tone="green">{t("Текущая","Current")}</Badge>:<Button variant="ghost" size="icon" aria-label={t("Завершить сессию","Revoke session")} onClick={()=>select(item)}><LogOut/></Button>}
        </div>)}
      </div>}</Resource>
    </Card>
    {target&&<Confirm open onClose={()=>select(undefined)} title={t("Завершить сессию?","Revoke this session?")} body={<p>{target.agent}</p>} danger action={t("Завершить","Revoke")} busy={busy} onConfirm={()=>run(()=>api("/auth/sessions/"+target.id,{method:"DELETE"}),()=>select(undefined))}/>}
  </div>;
}
