import type {Translate} from "./i18n";

export type Amount = string | number;

export function money(value:Amount | null | undefined,currency:string,locale:string) {
  if (value==null || value==="" || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat(locale,{style:"currency",currency,currencyDisplay:"narrowSymbol",minimumFractionDigits:0,maximumFractionDigits:2}).format(Number(value));
}

export function formattedDate(iso:string|undefined|null,zone:string,locale:string,format:"short"|"long"|"time"|"full"|"month"="short") {
  if(!iso) return "—";
  const date=new Date(iso);
  if(!Number.isFinite(date.getTime())) return "—";
  const options: Intl.DateTimeFormatOptions = {
    timeZone:iso.length===10?"UTC":zone,
    day:format!=="month"?"numeric":undefined,
    month:format==="month"?"long":"short",
    year:["long","full","month"].includes(format)?"numeric":undefined,
    hour:["time","full"].includes(format)?"2-digit":undefined,
    minute:["time","full"].includes(format)?"2-digit":undefined,
    hourCycle:"h23",
  };
  return new Intl.DateTimeFormat(locale,options).format(date);
}

export function isoDay(zone:string,date=new Date()) {
  return new Intl.DateTimeFormat("sv-SE",{timeZone:zone, year:"numeric",month:"2-digit",day:"2-digit"}).format(date);
}

export function shiftDay(iso:string, days:number) {
  const date = new Date(iso);
  date.setUTCDate(date.getUTCDate()+days);
  return date.toISOString().slice(0,10);
}

export function dateTimeInput(iso:string|null|undefined,zone:string) {
  if(!iso)return "";
  const day = isoDay(zone,new Date(iso));
  const hm = new Intl.DateTimeFormat("en-GB",{timeZone:zone,hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(iso));
  return day+"T"+hm;
}

// Interpret form input in the organization's zone, including DST changes.
export function toUtc(local:string,zone:string,t:Translate) {
  if(!local)return null;
  const target=Date.parse(local+"Z");
  if(!Number.isFinite(target))throw new Error(t("Проверьте дату и время","Check the date and time"));
  let instant = target;
  for(let i=0;i<3;i++){
    const displayed = dateTimeInput(new Date(instant).toISOString(),zone);
    if(displayed===local) return new Date(instant).toISOString();
    instant+=target-Date.parse(displayed+"Z");
  }
  throw new Error(t("Такого времени нет в часовом поясе компании","This time does not exist in the organization’s time zone"));
}

export function initials(name:string){
  return name.trim().split(/\s+/).slice(0,2).map(p=>p[0]).join("").toUpperCase();
}

export function label(value:string | null | undefined, t:Translate){
  if(!value) return "—";
  const item = terms[value];
  return item?t(...item):value;
}

const terms: Record<string,[string,string]> = {
 owner:["Владелец","Owner"], administrator:["Администратор","Administrator"], manager:["Менеджер","Manager"], employee:["Сотрудник","Employee"], customer:["Клиент","Customer"], warehouse:["Склад","Warehouse"], courier:["Курьер","Courier"],
 telegram:["Telegram","Telegram"], bitrix24:["Битрикс24","Bitrix24"], web:["Веб-панель","Web"], api:["API","API"], import:["Импорт","Import"], lead:["Обращение","Inquiry"], crm:["CRM","CRM"], manual:["Вручную","Manual"], local:["Локальный","Local"], ai:["LeadPilot","LeadPilot"], phone:["Телефон","Phone"], email:["Почта","Email"], file:["Файл","File"],
 customers:["Клиенты","Customers"], equipment:["Оборудование","Equipment"], orders:["Заказы","Orders"], tasks:["Задачи","Tasks"], order:["Заказ","Order"], task:["Задача","Task"], user:["Пользователь","User"], organization:["Организация","Organization"], payment:["Оплата","Payment"],
 low:["Низкий","Low"], normal:["Обычный","Normal"], high:["Высокий","High"], urgent:["Срочный","Urgent"],
 new:["Новый","New"], clarification:["Уточнение","Needs clarification"], confirmed:["Подтверждён","Confirmed"], assigned:["Назначен","Assigned"], preparing:["В подготовке","Preparing"], ready:["Готов к выдаче","Ready"], delivering:["В доставке","In transit"], issued:["Выдан","Issued"], awaiting_return:["Ждёт возврата","Return pending"], returned:["Возвращён","Returned"], completed:["Завершён","Completed"], cancelled:["Отменён","Cancelled"],
 vip:["VIP","VIP"],active:["Активен","Active"], archived:["В архиве","Archived"], inactive:["Неактивен","Inactive"], blocked:["Заблокирован","Blocked"], paid:["Оплачен","Paid"], unpaid:["Не оплачен","Unpaid"], partial:["Частично","Partial"], refunded:["Возврат","Refunded"],
 available:["Доступно","Available"], reserved:["В резерве","Reserved"], rented:["В аренде","Rented"], maintenance:["Обслуживание","Maintenance"], damaged:["Повреждено","Damaged"], retired:["Списано","Retired"],
 accepted:["Принята","Accepted"], in_progress:["В работе","In progress"], review:["На проверке","In review"], rework:["Доработка","Rework"], done:["Выполнена","Done"], overdue:["Просрочено","Overdue"], pending:["Ожидает","Pending"],
 processing:["Обработка","Processing"], validating:["Проверка","Validating"], queued:["В очереди","Queued"], failed:["Ошибка","Failed"], converted:["Создан заказ","Converted"],
 disabled:["Отключено","Disabled"], enabled:["Включено","Enabled"], simulator:["Симулятор","Simulator"], polling:["Опрос","Polling"], webhook:["Вебхук","Webhook"], inbound:["Входящее","Inbound"], outbound:["Исходящее","Outbound"], 
 deposit:["Залог","Deposit"], refund:["Возврат оплаты","Refund"], deposit_return:["Возврат залога","Deposit refund"],
};
