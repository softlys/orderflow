import {type ReactNode} from "react";
import {Dialog as Root} from "radix-ui";
import {X} from "lucide-react";
import {useLang} from "@/lib/i18n";
import {Button} from "./button";
import {cn} from "@/lib/utils";

type Props={open:boolean;onClose:()=>void;title:ReactNode;description?:ReactNode;children:ReactNode;size?:"sm"|"md"|"lg"|"xl"|"drawer"; busy?:boolean;className?:string};
export function Dialog({open,onClose,title,description,children,size="md",busy,className}:Props) {
  const {t}=useLang();
  return <Root.Root open={open} onOpenChange={v=>{if(!v&&!busy)onClose()}}>
    <Root.Portal>
      <Root.Overlay className="overlay"/>
      <Root.Content {...(!description?{"aria-describedby":undefined}:{})} className={cn("dialog","dialog-"+size,className)} onPointerDownOutside={event=>{if(busy)event.preventDefault()}}>
        <div className="dialog-top">
          <div className="min-w-0">
            <Root.Title>{title}</Root.Title>
            {description&&<Root.Description>{description}</Root.Description>}
          </div>
          <Root.Close asChild><Button disabled={busy} size="tiny" variant="ghost" aria-label={t("Закрыть","Close")}><X/></Button></Root.Close>
        </div>
        {children}
      </Root.Content>
    </Root.Portal>
  </Root.Root>
}

export function Confirm({open,onClose,onConfirm,title,body,busy,danger=false,action}:{open:boolean;onClose:()=>void;onConfirm:()=>void;title:string;body:ReactNode;busy:boolean;danger?:boolean;action:string}){
  const {t}=useLang();
  return <Dialog open={open} onClose={onClose} title={title} busy={busy} size="sm">
    <div className="dialog-body">{body}</div>
    <div className="form-actions"><Button variant="outline" onClick={onClose} disabled={busy}>{t("Отмена","Cancel")}</Button><Button variant={danger?"danger":"default"} busy={busy} onClick={onConfirm}>{action}</Button></div>
  </Dialog>
}
