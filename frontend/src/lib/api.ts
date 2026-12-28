import type {Translate} from "./i18n";

export type Params = Record<string,string|number|boolean|null|undefined>;
export function queryString(params:Params) {
  const values = new URLSearchParams();
  for(const [key,value] of Object.entries(params)) {
    if(value!=null&&value!=="")values.set(key,String(value));
  }
  return values.size?"?"+values:"";
}

type ApiFailure={error?:{message?:string;code?:string;details?:unknown};request_id?:string};
export class ApiError extends Error {
  code:string;
  requestId?:string;
  details?:unknown;
  constructor(public status:number,payload:ApiFailure) {
    super(payload.error?.message??"");
    this.code=payload.error?.code??"http_error";
    this.requestId=payload.request_id;
    this.details=payload.error?.details;
  }
}

export function errorText(error:unknown,t:Translate) {
  if(error instanceof ApiError) {
    if(error.code==="org_changed") return t("Организация изменилась в другой вкладке. Обновите страницу.","Organization changed in another tab. Reload this page.");
    const fallback:Record<number,string>={
      400:t("Проверьте значения полей.","Check the field values."),
      401:t("Проверьте данные для входа или войдите заново.","Check your credentials or sign in again."),
      403:t("Недостаточно прав для этого действия.","You do not have permission to perform this action."),
      404:t("Запись не найдена.","Record not found."),
      409:t("Конфликт данных. Обновите страницу и проверьте запись.","Conflict. Refresh the page and check the record."),
      413:t("Файл слишком большой.","The file is too large."),
      422:t("Проверьте формат и обязательные поля.","Check the format and required fields."),
      429:t("Слишком много запросов. Повторите через минуту.","Too many requests. Please retry in a minute."),
    };
    if(error.message && error.status<500 && (t("ru","en")==="ru" || !/[а-яё]/i.test(error.message)))return error.message;
    return fallback[error.status]??t("Сервис временно недоступен. Попробуйте ещё раз.","Service unavailable. Please try again.");
  }
  if(error instanceof Error && !(error instanceof TypeError))return error.message;
  return t("Не удалось связаться с сервером. Проверьте подключение.","Could not reach the server. Check your connection.");
}

let orgId:string|undefined;
export function setOrganization(id?:string){orgId=id}

function csrf(){
  const item=document.cookie.split(/;\s*/).find(x=>x.startsWith("of_csrf="));
  return item?decodeURIComponent(item.substring(8)):"";
}
interface Options {method?:"GET"|"POST"|"PUT"|"PATCH"|"DELETE";data?:unknown;key?:string;signal?:AbortSignal}
async function request(path:string,{method="GET",data,key,signal}:Options={}) {
  if(!path.startsWith("/") || path.startsWith("//")) throw new TypeError("Invalid API path");
  const headers=new Headers();
  if(orgId)headers.set("X-Org-ID",orgId);
  if(method!=="GET"&&csrf())headers.set("X-CSRF-Token",csrf());
  if(key)headers.set("Idempotency-Key",key);
  const isForm=data instanceof FormData;
  if(!isForm && data!==undefined)headers.set("Content-Type","application/json");
  const response=await fetch("/api/v1"+path,{
    method,credentials:"same-origin",headers,cache:"no-store",signal,
    body:isForm?data:JSON.stringify(data),
  });
  if(!response.ok){
    const failure=new ApiError(response.status,await response.json().catch(()=>({})));
    if(failure.code==="org_changed" || (response.status===401 && !/^\/auth\/(login|register|demo|accept|reset|forgot)/.test(path))){
      window.dispatchEvent(new Event("orderflow:expire"));
    }
    throw failure;
  }
  return response;
}
export async function api<T>(path:string,options:Options={}):Promise<T>{
  const response=await request(path,options);
  return response.status===204?undefined as T:response.json();
}
export const post=<T=unknown>(path:string,data:unknown={},key?:string)=>api<T>(path,{method:"POST",data,key});
export const put=<T=unknown>(path:string,data:unknown)=>api<T>(path,{method:"PUT",data});
export const patch=<T=unknown>(path:string,data:unknown)=>api<T>(path,{method:"PATCH",data});
export async function download(path:string,filename:string) {
  const response=await request(path);
  const url=URL.createObjectURL(await response.blob());
  const anchor=document.createElement("a");
  anchor.href=url;
  anchor.download=filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(()=>URL.revokeObjectURL(url),30_000);
}
