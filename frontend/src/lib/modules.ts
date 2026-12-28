import type {Entity,OrderState} from "./types";

export type Mapping=Record<string,string>;
export const entities=["customers","equipment","orders"] as const;
export type ImportEntity=typeof entities[number];
export const importModes=["skip","create","update","upsert","validate"] as const;
export type ImportMode=typeof importModes[number];
export interface Preview {
  id:string;filename:string;entity:ImportEntity;sheets:string[];sheet:string;header_row:number;
  headers:string[];rows:string[][];total:number;mapping:Mapping;fields:string[];required:string[];
  encoding:string|null;delimiter:string|null;duplicate_id:string|null;
}
export interface Template {id:string;name:string;entity:ImportEntity;mapping:Mapping}
export interface ImportJob extends Entity {
  filename:string; entity:ImportEntity; sheet:string; mode:ImportMode; mapping:Mapping;
  status:"validating"|"ready"|"queued"|"processing"|"completed"|"failed";
  total:number;valid:number;invalid:number;duplicates:number;processed:number;
  created:number;updated:number;skipped:number;errors:Problem[];message:string|null;
}
export interface Problem {row:number;field:string;value:string;message:string;suggestion:string}

export type AIProvider="local"|"openai"|"anthropic"|"disabled";
export interface AIInfo {provider:AIProvider;configured:boolean;model:string|null}
export const intents=["rental_request","price_request","support","other"] as const;
export interface Extraction {
  intent:typeof intents[number];items:{product:string;quantity:number|null}[];
  rental_days:number|null;budget:string|null;currency:string;delivery_required:boolean|null;
  delivery_date:string|null;priority:"normal"|"high";missing_fields:string[];
}
export interface Suggestion {product:string;equipment_id:string;name:string;sku:string;daily_rate:string;quantity:number|null}
export interface Lead extends Entity {
  source:string;message:string;customer_id:string|null;customer_name:string|null;manager_id:string|null;
  status:"review"|"converted";provider:AIProvider;warning:string|null;extraction:Extraction;
  questions:string[];draft_reply:string;suggestions:Suggestion[];order_id:string|null;
  input_tokens:number;output_tokens:number;
}

export interface CRMConfig {
  provider:"local"|"bitrix24"|"disabled";configured:boolean;stages:Partial<Record<OrderState,string>>;
  fields:Mapping;responsible_id:number|null;auto_sync:boolean;
}
export interface Deal {
  id:string;order_id:string;number:string;customer_name:string;amount:string;currency:string;stage:string;
  provider:string;external_id:string;updated_at:string;
}
export interface SyncJob extends Entity {
  order_id:string|null;number:string|null;status:"queued"|"processing"|"completed"|"failed";
  provider:string;attempts:number;error:string|null;direction:"inbound"|"outbound";external_id:string|null
}
export interface TelegramInfo {enabled:boolean;mode:"simulator"|"polling"|"webhook"|"disabled";configured:boolean}
export interface BotMessage {text:string;keyboard:{text:string;callback_data?:string;url?:string}[][]}
export interface BotAnswer {messages:BotMessage[];role:string}
