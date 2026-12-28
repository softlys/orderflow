"use client";

import {useRef,useState} from "react";
import {CircleDollarSign,Undo2} from "lucide-react";
import {useAction,useSession} from "@/lib/hooks";
import {post} from "@/lib/api";
import {amountInput,field} from "@/lib/forms";
import {paymentKinds,type OrderDetail,type Payment} from "@/lib/types";
import {Actions,Badge,Card,Definition,Status} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Field,Input,Select,Textarea} from "@/components/ui/fields";
import {Dialog} from "@/components/ui/dialog";

function PaymentForm({order,entry,close}:{order:OrderDetail;entry?:Payment;close:()=>void}){
  const {t,text,price}=useSession();
  const {busy,run,error}=useAction();
  const attempt=useRef<{value:string;key:string}|null>(null);
  const kinds=order.status==="cancelled"?paymentKinds.filter(k=>k==="refund"||k==="deposit_return"):paymentKinds;
  return <Dialog open title={entry?t("Аннулировать запись","Void entry"):t("Добавить операцию","Record transaction")} busy={busy} onClose={close} description={order.number}>
    <form onSubmit={e=>{e.preventDefault();const values=new FormData(e.currentTarget);
      void run(async()=>{
        if(entry)return post("/payments/"+entry.id+"/void",{reason:field(values,"reason")});
        const data={kind:field(values,"kind"),amount:amountInput(field(values,"amount")),note:field(values,"note")};
        if(!/^\d{1,12}(?:\.\d{1,2})?$/.test(data.amount)||Number(data.amount)<=0)throw new Error(t("Укажите положительную сумму с точностью до копеек.","Enter a positive amount with up to two decimals."));
        const value=JSON.stringify(data);
        if(attempt.current?.value!==value)attempt.current={value,key:crypto.randomUUID()};
        return post("/orders/"+order.id+"/payments",data,attempt.current.key);
      },close)
    }}>
      <div className="dialog-body stack">
        {entry?<><p>{text(entry.kind)} · {price(entry.amount,order.currency)}</p><Field label={t("Причина аннулирования","Reason for voiding")} required><Textarea name="reason" maxLength={1000} required/></Field></>:<>
          <Field label={t("Операция","Transaction")}><Select name="kind">{kinds.map(k=><option key={k} value={k}>{text(k)}</option>)}</Select></Field>
          <Field label={t("Сумма","Amount")+" · "+order.currency} required><Input name="amount" required inputMode="decimal" placeholder="0.00"/></Field>
          <Field label={t("Комментарий","Comment")}><Textarea name="note" maxLength={1000}/></Field>
        </>}
      </div>
      <Actions busy={busy} error={error} onClose={close} submit={entry?t("Аннулировать","Void entry"):t("Записать операцию","Record transaction")}/>
    </form>
  </Dialog>
}

export function Payments({order}:{order:OrderDetail}){
  const {t,date,price,can,text}=useSession();
  const [dialog,open]=useState<Payment|"new">();
  return <Card title={t("Оплата и залог","Payments and deposit")} actions={<Status value={order.payment_status}/>}>
    <div className="stack">
      <Definition rows={[[t("Оплачено","Paid"),price(order.paid,order.currency)],[t("Залог принят","Deposit held"),price(order.deposit_held,order.currency)]]}/>
      {order.payments.length>0&&<div className="list">
        {order.payments.map(p=><div key={p.id} className="flex-wrap">
          <div className="min-w-0 flex-1"><strong>{text(p.kind)}</strong><small>{date(p.created_at,"time")}</small>{p.note&&<p className="mt-1">{p.note}</p>}</div>
          <span className={p.voided?"line-through muted":"font-medium"}>{price(p.amount,order.currency)}</span>
          {p.voided?<Badge>{t("Отмена","Voided")}</Badge>:can("payments")&&<Button size="tiny" variant="ghost" aria-label={t("Аннулировать запись","Void entry")} onClick={()=>open(p)}><Undo2/></Button>}
        </div>)}
      </div>}
      {can("payments")&&<Button variant="outline" onClick={()=>open("new")}><CircleDollarSign/>{t("Добавить операцию","Record transaction")}</Button>}
    </div>
    {dialog&&<PaymentForm entry={dialog==="new"?undefined:dialog} order={order} close={()=>open(undefined)}/>}
  </Card>;
}
