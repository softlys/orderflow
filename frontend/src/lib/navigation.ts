import {BarChart3,Bell,Boxes,CalendarDays,ClipboardCheck,FolderSync,History,Import,LayoutDashboard,MessageCircleMore,Package,Send,Settings2,Users,UsersRound,type LucideIcon} from "lucide-react";
import type {Translate} from "./i18n";
import type {Me} from "./types";

export type PageKey="overview"|"orders"|"customers"|"tasks"|"equipment"|"calendar"|"employees"|"imports"|"leads"|"crm"|"analytics"|"notifications"|"audit"|"settings"|"telegram";
export interface NavItem{key:PageKey;label:string;icon:LucideIcon;visible:boolean;href:string}

export function navigation(me:Me,t:Translate) {
  const manager=["owner","administrator","manager"].includes(me.role);
  const allow=(p:string)=>me.permissions.includes(p);
  const mod=(k:"imports"|"leads"|"crm")=>allow(k)&&me.organization.features[k];
  function item(key:PageKey,label:string,icon:LucideIcon,visible=true):NavItem{
    return {key,label,icon,visible,href:key==="overview"?"/":"/"+key};
  }
  return [
    {label:t("Работа","Workspace"),items:[
      item("overview",t("Обзор","Overview"),LayoutDashboard),
      item("orders",t("Заказы","Orders"),Package),
      item("customers",t("Клиенты","Customers"),Users,manager),
      item("tasks",t("Задачи","Tasks"),ClipboardCheck,me.role!=="customer"),
      item("equipment",t("Оборудование","Equipment"),Boxes),
      item("calendar",t("Календарь","Calendar"),CalendarDays),
      item("employees",t("Сотрудники","Team"),UsersRound,manager),
    ]},
    {label:t("Автоматизация","Automation"),items:[
      item("imports",t("Импорт данных","Data imports"),Import,mod("imports")),
      item("leads",t("AI-обращения","AI inquiries"),MessageCircleMore,mod("leads")),
      item("crm","CRM",FolderSync,mod("crm")),
      item("analytics",t("Аналитика","Analytics"),BarChart3,allow("analytics")),
      item("telegram",t("Симулятор бота","Bot simulator"),Send,me.demo&&me.organization.features.telegram),
    ]},
    {label:t("Управление","Management"),items:[
      item("notifications",t("Уведомления","Notifications"),Bell),
      item("audit",t("История действий","Activity log"),History,allow("audit")),
      item("settings",t("Настройки","Settings"),Settings2),
    ]},
  ];
}

const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
export function isRecordId(id:string){return uuid.test(id)}
export function routeAllowed(key:PageKey,id:string|undefined,me:Me){
  const manager=["owner","administrator","manager"].includes(me.role);
  if(!id)return true;
  if(id==="new"){
    if(key==="orders")return manager||me.role==="customer";
    if(key==="equipment")return me.permissions.includes("equipment.write");
    return manager&&["tasks","customers"].includes(key);
  }
  return isRecordId(id)&&["orders","customers","tasks","equipment","employees","leads","imports"].includes(key);
}
