import {z} from "zod";
import type {Translate} from "./i18n";
import type {CustomerInput,LineInput,OrderInput} from "./types";
import {priorities} from "./types";

export function field(data:FormData,name:string){return String(data.get(name)??"").trim()}
export function lines(input:string,delimiter=/\r?\n/){return [...new Set(input.split(delimiter).map(x=>x.trim()).filter(Boolean))]}
export function amountInput(value:string){
  return value.trim().replaceAll(/\s/g,"").replace(",",".");
}

const amount = z.string().regex(/^\d{1,12}(?:\.\d{1,2})?$/);
export function customerInput(data:FormData,manager:string,t:Translate):CustomerInput {
  const name=field(data,"name");
  const phone=field(data,"phone");
  const email=field(data,"email");
  if(!name)throw new Error(t("Укажите имя клиента.","Enter the customer’s name."));
  if(!phone&&!email)throw new Error(t("Укажите телефон или email.","Enter a phone number or email."));
  if(phone&&(!/^\+?[\d\s().-]+$/.test(phone)||!/^\d{7,15}$/.test(phone.replaceAll(/\D/g,"")))) throw new Error(t("Проверьте номер телефона.","Check the phone number."));
  if(email&&!z.email().safeParse(email).success)throw new Error(t("Проверьте адрес почты.","Check the email address."));
  return {
    name,last_name:field(data,"last_name"),company:field(data,"company"),
    phone:phone||null,email:email||null,telegram_username:field(data,"telegram_username").replace(/^@/,""),
    addresses:lines(field(data,"addresses")),tags:lines(field(data,"tags"),/[,;\n]/),manager_id:manager||null,
    status:z.enum(["active","vip","archived"]).parse(data.get("status")),source:field(data,"source"),notes:field(data,"notes")
  };
}

export function lineError(items:LineInput[],t:Translate){
  if(!items.length||items.some(x=>!z.uuid().safeParse(x.equipment_id).success))return t("Выберите оборудование для каждой позиции.","Choose equipment for each line.");
  if(new Set(items.map(x=>x.equipment_id)).size!==items.length)return t("Объедините одинаковые позиции в одну.","Combine duplicate items into a single line.");
  if(items.some(x=>!Number.isInteger(x.quantity)||x.quantity<1||x.quantity>1_000_000))return t("Проверьте количество.","Check quantity.");
}

export function orderError(input:OrderInput,t:Translate){
  if(!z.uuid().safeParse(input.customer_id).success)return t("Выберите клиента.","Select a customer.");
  const problem=lineError(input.items,t);
  if(problem)return problem;
  if(!input.start_date||!input.end_date||input.start_date>=input.end_date)return t("Дата возврата должна быть позже выдачи.","Return must be after pickup.");
  if(!amount.safeParse(input.delivery_fee).success||!amount.safeParse(input.discount).success)return t("Проверьте стоимость доставки и скидку.","Check the delivery fee and discount.");
  if(!priorities.includes(input.priority))return t("Проверьте приоритет.","Check priority.");
}

export function fileLabel(bytes:number,locale:string){
  if(bytes<1024)return bytes+" B";
  const large=bytes>=1024*1024;
  return (bytes/(large?1024*1024:1024)).toLocaleString(locale,{maximumFractionDigits:1})+(large?" MB":" KB");
}

export function safeLink(path:string){
  return /^\/(?:orders|customers|tasks|equipment|employees|notifications|leads|imports|crm|calendar|settings|analytics|audit|telegram)(?:[/?][a-zA-Z0-9_?&=.%/-]*)?$/.test(path)?path:"";
}
