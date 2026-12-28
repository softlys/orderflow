import {type ReactNode} from "react";
import {DropdownMenu,Popover} from "radix-ui";
import {cn} from "@/lib/utils";

export function Menu({children,trigger,align="end",className}:{children:ReactNode;trigger:ReactNode;align?:"start"|"end";className?:string}){
  return <DropdownMenu.Root modal={false}>
    <DropdownMenu.Trigger asChild>{trigger}</DropdownMenu.Trigger>
    <DropdownMenu.Portal>
      <DropdownMenu.Content className={cn("menu",className)} align={align} sideOffset={6} collisionPadding={10}>{children}</DropdownMenu.Content>
    </DropdownMenu.Portal>
  </DropdownMenu.Root>
}

export function MenuItem({children,onSelect,danger,disabled,asChild}:{children:ReactNode; onSelect?:()=>void; danger?:boolean;disabled?:boolean;asChild?:boolean}){
  return <DropdownMenu.Item className={cn("menu-item",danger&&"error-text")} onSelect={onSelect} disabled={disabled} asChild={asChild}>{children}</DropdownMenu.Item>
}
export function Divider() {return <DropdownMenu.Separator className="menu-divider"/>}

export function PopoverBox({children,trigger,wide=false,align="end"}:{children:ReactNode;trigger:ReactNode;wide?:boolean;align?:"start"|"end"}){
  return <Popover.Root><Popover.Trigger asChild>{trigger}</Popover.Trigger>
    <Popover.Portal><Popover.Content className={cn("menu popover",wide&&"wide")} align={align} sideOffset={6} collisionPadding={10}>{children}</Popover.Content></Popover.Portal>
  </Popover.Root>;
}
