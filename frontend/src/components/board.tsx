"use client";

import {useState,type ReactNode} from "react";
import {useData,useSession} from "@/lib/hooks";
import type {Params} from "@/lib/api";
import type {Page} from "@/lib/types";
import {Status,Resource} from "./common";
import {Pagination} from "./table";

interface BoardProps<T extends {id:string}>{
  statuses:readonly string[];path:string;filters:Params;render:(row:T)=>ReactNode;
}
function Lane<T extends {id:string}>({status,path,filters,render}:Omit<BoardProps<T>,"statuses">&{status:string}){
  const [page,change]=useState(1);
  const {t}=useSession();
  const query=useData<Page<T>>(path,{...filters,status,page,size:10});
  return <div className="lane">
    <div className="lane-title"><Status value={status}/><span>{query.data?.total??"…"}</span></div>
    <Resource query={query} rows={2}>{data=><>
      {data.items.length?data.items.map(render):<small className="p-5 text-center">{t("Пока пусто","Nothing here yet")}</small>}
      {data.total>data.page_size&&<Pagination data={data} onPage={change}/>}
    </>}</Resource>
  </div>;
}

export function Board<T extends {id:string}>({statuses,path,filters,render}:BoardProps<T>){
  const {t}=useSession();
  const shown=filters.status?statuses.filter(s=>s===filters.status):statuses;
  return <section className="board" aria-label={t("Канбан","Kanban")} tabIndex={0}>
    {shown.map(status=><Lane<T> key={status+JSON.stringify(filters)} status={status} path={path} filters={filters} render={render}/>)}
  </section>;
}
