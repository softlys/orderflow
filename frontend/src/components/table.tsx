"use client";

import {useMemo,useState,type ReactNode} from "react";
import {tableFeatures,useTable} from "@tanstack/react-table";
import {ArrowDown,ArrowUp,ArrowUpDown,ChevronLeft,ChevronRight,Columns3,Download,FileSpreadsheet,FileText,Filter,Save,Trash2} from "lucide-react";
import {type Params,download,queryString} from "@/lib/api";
import {useAction,useFilters,useSession} from "@/lib/hooks";
import type {Page} from "@/lib/types";
import {cn} from "@/lib/utils";
import {useLang} from "@/lib/i18n";
import {Button} from "./ui/button";
import {Check,Field,Input,SearchBox,Select} from "./ui/fields";
import {Menu,MenuItem,PopoverBox} from "./ui/menu";
import {Dialog} from "./ui/dialog";
import {Empty} from "./common";

const features=tableFeatures({});

export interface Column<T> {id:string;title:string;render:(row:T)=>ReactNode;sort?:string;right?:boolean;className?:string}
interface Props<T>{rows:T[];columns:Column<T>[];selected?:string[];onSelect?:(ids:string[])=>void;empty?:ReactNode;compact?:boolean;caption:string}

// The API owns filtering, pagination and sorting. TanStack keeps row and column identity.
export function DataTable<T extends {id:string}>({rows,columns,selected=[],onSelect,empty,compact,caption}:Props<T>){
  const {t}=useLang();
  const {get,set}=useFilters();
  const options=useMemo(()=>columns.map(col=>({id:col.id,header:col.title})),[columns]);
  const table=useTable({features,columns:options,data:rows,getRowId:item=>item.id});
  const direction=get("direction","desc");
  const sort=get("sort","created_at");
  if(!rows.length)return empty??<Empty title={t("Нет записей","No results")} hint={t("Измените фильтры или добавьте запись.","Adjust the filters or add a new record.")}/>;
  return <div className={cn("table-scroll",compact&&"compact")} tabIndex={0} role="region" aria-label={caption}>
    <table className="data-table">
      <caption className="sr-only">{caption}</caption>
      <thead><tr>
        {onSelect&&<th className="selection"><input type="checkbox" aria-label={t("Выбрать страницу","Select page")} checked={rows.every(row=>selected.includes(row.id))} onChange={e=>onSelect(e.target.checked?rows.map(row=>row.id):[])}/></th>}
        {columns.map(col=><th key={col.id} scope="col" className={cn(col.className,col.right&&"align-right")} aria-sort={col.sort===sort?(direction==="asc"?"ascending":"descending"):undefined}>
          {col.sort?<button type="button" className="table-sort" onClick={()=>set({sort:col.sort,direction:col.sort===sort&&direction==="asc"?"desc":"asc"})}>
            {col.title}{sort!==col.sort?<ArrowUpDown/>:direction==="asc"?<ArrowUp/>:<ArrowDown/>}
          </button>:col.title}
        </th>)}
      </tr></thead>
      <tbody>{table.getRowModel().rows.map(row=><tr key={row.id} data-selected={selected.includes(row.id)}>
        {onSelect&&<td className="selection"><input type="checkbox" aria-label={t("Выбрать строку","Select row")+" "+(row.index+1)} checked={selected.includes(row.id)}
          onChange={e=>onSelect(e.target.checked?[...selected,row.id]:selected.filter(id=>id!==row.id))}/></td>}
        {row.getAllCells().map((cell,index)=>{
          const column=columns[index];
          return <td key={cell.id} className={cn(column.className,column.right&&"align-right")}>{column.render(row.original)}</td>;
        })}
      </tr>)}</tbody>
    </table>
  </div>;
}

export function Pagination({data,onPage,resize=false}:{data:Pick<Page<unknown>,"page"|"page_size"|"total">;onPage?:(page:number)=>void;resize?:boolean}){
  const {t}=useLang();
  const {set}=useFilters();
  const {page,page_size:size,total}=data;
  const pages=Math.max(1,Math.ceil(total/size));
  const move=(value:number)=>onPage?onPage(value):set({page:value});
  if(!total&&page===1)return null;
  return <div className="pagination">
    <span>{Math.min(total,(page-1)*size+1)}–{Math.min(page*size,total)} {t("из","of")} {total}</span>
    <div className="row gap-3">
      {resize&&<Select aria-label={t("Строк на странице","Rows per page")} value={size} onChange={e=>set({size:e.target.value})}>
        {[10,20,50,100].map(n=><option key={n} value={n}>{n}</option>)}
      </Select>}
      <div className="row gap-2">
        <Button size="tiny" variant="outline" aria-label={t("Предыдущая страница","Previous page")} disabled={page<=1} onClick={()=>move(Math.min(pages,page-1))}><ChevronLeft/></Button>
        <span>{page} / {pages}</span>
        <Button size="tiny" variant="outline" aria-label={t("Следующая страница","Next page")} disabled={page>=pages} onClick={()=>move(page+1)}><ChevronRight/></Button>
      </div>
    </div>
  </div>;
}

export function SearchFilter({placeholder}:{placeholder:string}){
  const {get,set}=useFilters();
  const q=get("q");
  return <SearchBox value={q} placeholder={placeholder} onChange={value=>set({q:value})}/>;
}

export function FilterSelect({name,title,options}:{name:string;title:string;options:readonly string[]|{id:string;name:string}[]}){
  const {get,set}=useFilters();
  const {text}=useSession();
  return <Select aria-label={title} value={get(name)} onChange={e=>set({[name]:e.target.value})}>
    <option value="">{title}</option>
    {options.map(opt=>typeof opt==="string"?<option key={opt} value={opt}>{text(opt)}</option>:<option key={opt.id} value={opt.id}>{opt.name}</option>)}
  </Select>
}

export function Filters({children,fields}:{children:ReactNode;fields:string[]}){
  const {get,set}=useFilters();
  const {t}=useLang();
  const count=fields.filter(k=>get(k)).length;
  return <PopoverBox trigger={<Button variant={count?"soft":"outline"}><Filter/>{t("Фильтры","Filters")}{count?" · "+count:""}</Button>}>
    <div className="stack gap-3">
      {children}
      <Button variant="ghost" size="sm" disabled={!count} onClick={()=>set(Object.fromEntries(fields.map(k=>[k,""])))}>{t("Сбросить фильтры","Clear filters")}</Button>
    </div>
  </PopoverBox>
}

export function Columns<T>({columns}:{columns:Column<T>[]}){
  const {get,set}=useFilters();
  const {t}=useLang();
  const hidden=get("hidden","created").split(",").filter(Boolean);
  return <PopoverBox trigger={<Button variant="outline" size="icon" title={t("Колонки","Columns")} aria-label={t("Колонки","Columns")}><Columns3/></Button>}>
    <div className="stack gap-3"><strong>{t("Видимые колонки","Visible columns")}</strong>
      {columns.map((col,i)=><Check key={col.id} disabled={i===0} checked={i===0||!hidden.includes(col.id)} onChange={e=>set({hidden:(e.target.checked?hidden.filter(x=>x!==col.id):[...hidden,col.id]).join(",")||"-"})}>{col.title}</Check>)}
    </div>
  </PopoverBox>;
}

export function ExportMenu({entity,params={}}:{entity:string;params?:Params}){
  const {run,busy}=useAction();
  const {t}=useLang();
  const exportFile=(format:string)=>run(()=>download("/exports/"+entity+queryString({...params,format}),entity+"."+format),undefined,{message:false,refresh:false});
  return <Menu trigger={<Button variant="outline" busy={busy}><Download/>{t("Экспорт","Export")}</Button>}>
    <MenuItem onSelect={()=>exportFile("xlsx")}><FileSpreadsheet/> Excel (.xlsx)</MenuItem>
    <MenuItem onSelect={()=>exportFile("csv")}><FileText/> CSV (.csv)</MenuItem>
  </Menu>
}

type SavedView={name:string;value:string};
export function SavedViews(){
  const {me,t}=useSession();
  const key="orderflow:orders:views:"+me.member_id;
  const {search,set}=useFilters();
  const [views,update]=useState<SavedView[]>(()=>{
    try {
      const data:unknown=JSON.parse(localStorage.getItem(key)??"[]");
      if(Array.isArray(data))return data.filter(item=>item&&typeof item.name==="string"&&typeof item.value==="string");
    }catch{return []}
    return [];
  });
  const [open,show]=useState(false);
  const [name,change]=useState("");
  const [remove,askRemove]=useState<string>();
  const {run,busy,error}=useAction();
  function save(next:SavedView[]){
    void run(async()=>localStorage.setItem(key,JSON.stringify(next)),()=>{
      update(next);change("");askRemove(undefined);show(false);
    },{refresh:false});
  }
  return <>
    <Button size="icon" variant="outline" aria-label={t("Сохранённые виды","Saved views")} title={t("Сохранённые виды","Saved views")} onClick={()=>show(true)}><Save/></Button>
    <Dialog open={open} onClose={()=>show(false)} title={t("Виды заказов","Order views")} description={t("Настройки сохраняются в этом браузере.","Views are saved in this browser.")}>
      <div className="dialog-body stack">
        {views.map(item=><div key={item.name} className="between">
          <button type="button" className="text-link truncate" onClick={()=>{set(Object.fromEntries(new URLSearchParams(item.value)),true);show(false)}}>{item.name}</button>
          {remove===item.name?<Button size="sm" variant="danger" onClick={()=>save(views.filter(x=>x.name!==item.name))}>{t("Подтвердить удаление","Confirm deletion")}</Button>:<Button variant="ghost" size="tiny" aria-label={t("Удалить вид","Delete view")} onClick={()=>askRemove(item.name)}><Trash2/></Button>}
        </div>)}
        <form className="stack gap-3" onSubmit={e=>{e.preventDefault();if(!name.trim())return;const params=new URLSearchParams(search);params.delete("page");save([...views,{name:name.trim(),value:params.toString()}])}}>
          <Field label={t("Сохранить текущий вид","Save the current view")} error={error}><Input placeholder={t("Название вида","View name")} required maxLength={70} value={name} onChange={e=>change(e.target.value)}/></Field>
          <Button type="submit" busy={busy} disabled={!name.trim()||views.some(x=>x.name===name.trim())}>{t("Сохранить вид","Save view")}</Button>
        </form>
      </div>
    </Dialog>
  </>;
}
