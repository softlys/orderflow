export interface Page<T> {items:T[];page:number;page_size:number;total:number}
export interface Entity {id:string;created_at:string}
export const roles=["owner","administrator","manager","employee","warehouse","courier","customer"] as const;
export type Role=typeof roles[number];

export interface Organization {
  id:string; name:string;timezone:string; currency:string;logo_url?:string|null;accent:string;
  features:Record<"imports"|"leads"|"telegram"|"crm",boolean>;
  reminder_minutes:number; auto_assign:boolean; delivery_fee:string; max_rental_days:number;
}
export interface Me {
  id:string; member_id:string; org_id:string; customer_id?:string|null;
  name:string;email:string;avatar_url?:string|null;telegram_id?:number|null;role:Role;
  permissions:string[]; organization:Organization; organizations:{id:string;name:string;role:Role}[];
  demo:boolean;unread:number;
}

export interface Session extends Entity {expires_at:string;agent:string;current:boolean}
export interface Login {created_at:string;success:boolean;agent:string}
export interface Preferences {web:boolean;email:boolean;telegram:boolean;digest:boolean}
export interface Notice extends Entity {title:string;body:string;link:string;kind:string;read:boolean}
export interface Audit extends Entity {actor_name:string|null;action:string;entity:string;entity_id:string;details:Record<string,unknown>}
export interface Activity {
  comments:(Entity & {author:string;body:string;internal:boolean})[];
  attachments:(Entity & {filename:string;size:number})[];
  history:Audit[];
}

export interface Employee extends Entity {
  user_id:string; name:string; email:string; role:Role; active:boolean; available:boolean;
  specializations:string[]; schedule:{days:number[];start:string;end:string};
  stats:{total:number;completed:number;overdue:number;active:number;rework:number;avg_hours:number;on_time_pct:number}
}

export interface CustomerInput {
  name:string; last_name:string; company:string; phone:string|null;email:string|null;
  telegram_username:string; addresses:string[]; source:string;manager_id:string|null;
  tags:string[];status:"active"|"vip"|"archived";notes:string;
}
export interface Customer extends CustomerInput, Entity {
  last_activity:string;telegram_id?:number|null;orders_count:number;total:string;average:string;manager_name?:string|null
}
export interface Category {id:string;name:string}
export const equipmentStates=["available","maintenance","damaged","retired"] as const;
export interface EquipmentInput {
  name:string;sku:string;category:string;quantity:number;daily_rate:string; weekly_rate:string|null;
  deposit:string;description:string; location:string;serial_number:string|null;image_url:string|null;
  specs:Record<string,string>;last_service:string|null;status:typeof equipmentStates[number]
}
export interface Equipment extends EquipmentInput, Entity {category_id:string;available:number;damaged:number}
export interface Reservation {id:string;order_id:string;number:string;equipment_id:string;name:string;start_date:string;end_date:string;quantity:number;returned:number;status:string}
export interface Movement extends Entity {kind:string;quantity:number;note:string;order_id?:string|null}

export const orderStates=["new","clarification","confirmed","assigned","preparing","ready","delivering","issued","awaiting_return","returned","completed","cancelled"] as const;
export const priorities=["low","normal","high","urgent"] as const;
export const paymentStates=["unpaid","partial","paid","refunded"] as const;
export const sources=["web","telegram","api","import","lead","bitrix24"] as const;
export const paymentKinds=["payment","refund","deposit","deposit_return"] as const;
export type Priority=typeof priorities[number];
export type OrderState=typeof orderStates[number];
export interface LineInput {equipment_id:string;quantity:number}
export interface OrderInput {
  customer_id:string;items:LineInput[];start_date:string;end_date:string;manager_id:string|null;
  source:string;address:string;delivery_fee:string;discount:string;priority:Priority;deadline:string|null;
  notes:string;external_id:string|null;
}
export interface QuotedLine extends LineInput {name:string;sku:string;unit_price:string;total:string;available:number}
export interface Quote {items:QuotedLine[];subtotal:string;delivery_fee:string;discount:string;deposit:string;total:string;currency:string;days:number}
export interface Order extends Omit<OrderInput,"items">,Entity {
  number:string;status:OrderState;version:number;updated_at:string;customer_name:string;
  manager_name?:string|null; assignee_id?:string|null;assignee_name?:string|null;
  total:string;deposit:string;currency:string; payment_status:typeof paymentStates[number]; paid:string;
  deposit_held:string;overdue:boolean;possible_duplicate_id?:string|null;crm_id?:string|null;
  cancel_reason?:string|null; transitions:OrderState[];
}
export interface OrderDetail extends Order, Omit<Quote,"items"> {
  history:{status:string;created_at:string;actor_name:string|null;reason?:string|null}[];
  payments:Payment[];tasks:Task[];customer:Customer|null;items:(QuotedLine&{returned:number})[]
}
export interface Payment extends Entity {amount:string;kind:typeof paymentKinds[number];voided:boolean;note:string}

export const taskStates=["new","accepted","in_progress","review","done","rework","cancelled"] as const;
export type TaskState=typeof taskStates[number];
export interface TaskInput {
  title:string;description:string;order_id:string|null;assignee_id:string;
  priority:Priority;deadline:string|null;checklist:{text:string;done:boolean}[];
}
export interface Task extends Entity,TaskInput {
  version:number;status:TaskState;assignee_name:string;order_number?:string|null;overdue:boolean;
  transitions:TaskState[];rework:number;
}

export interface Metrics {
  orders:number;new:number;active:number;completed:number;overdue:number;cancelled:number;
  new_customers:number;repeat_customers:number;leads:number;converted:number;total:string;
  confirmed:string;revenue:string;average:string;deposits:string;conversion:number;overdue_pct:number;
  on_time_pct:number;avg_hours:number;utilization:number
}
export interface Count {name:string;count:number}
export interface Analytics {
  metrics:Metrics;previous:Metrics;series:{date:string;orders:number;revenue:string}[];
  statuses:Count[];sources:Count[];categories:Count[];
  equipment:(Count&{id:string;utilization:number})[];
  employees:Employee[];recent:Order[];
}
export interface Results {orders:Order[];customers:Customer[];equipment:Equipment[];tasks:Task[]}
