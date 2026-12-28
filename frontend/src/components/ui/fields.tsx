import {type ReactNode,type ComponentProps} from "react";
import {ChevronDown, Search, X} from "lucide-react";
import {cn} from "@/lib/utils";
import {useLang} from "@/lib/i18n";
import {Button} from "./button";

export const Input=({className,...props}: ComponentProps<"input">)=><input data-slot="input" className={cn("input",className)} {...props}/>;
export const Textarea=({className,...props}:ComponentProps<"textarea">)=><textarea className={cn("input",className)} rows={3} {...props}/>;

export function Select({className,children,...props}:ComponentProps<"select">){
  return <span className={cn("select-wrap",className)}><select className="input" {...props}>{children}</select><ChevronDown size={15} aria-hidden/></span>
}

export function Field({label,hint,error,children,className,required}:{label:ReactNode; hint?:ReactNode; error?:ReactNode; children:ReactNode; className?:string; required?:boolean}) {
  return <label className={cn("field",className)}>
    <span>{label}{required&&<span className="error-text" aria-hidden> *</span>}</span>
    {children}
    {error?<small className="error-text" role="alert">{error}</small>:hint?<small>{hint}</small>:null}
  </label>
}
export function Check({children,className,...props}:ComponentProps<"input">){
  return <label className={cn("check",className)}><input type="checkbox" {...props}/><span>{children}</span></label>
}

export function SearchBox({value,onChange,placeholder,autoFocus}:{value:string;onChange:(s:string)=>void;placeholder:string;autoFocus?:boolean}){
  const {t}=useLang();
  return <div className="search-input"><Search size={16} aria-hidden/>
    <Input aria-label={placeholder} placeholder={placeholder} autoFocus={autoFocus} value={value} onChange={e=>onChange(e.target.value)}/>
    {value&&<Button variant="ghost" size="tiny" aria-label={t("Очистить поиск","Clear search")} onClick={()=>onChange("")}><X/></Button>}
  </div>
}
