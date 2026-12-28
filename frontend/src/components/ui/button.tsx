import {type ComponentProps} from "react";
import {Slot} from "radix-ui";
import {cva, type VariantProps} from "class-variance-authority";
import { LoaderCircle } from "lucide-react";
import {cn} from "@/lib/utils";

const buttonVariants = cva("button",{
  variants:{
    variant:{default:"primary",outline:"outline-button",ghost:"ghost",danger:"danger",soft:"soft",link:"link-button"},
    size:{default:"regular",sm:"small",icon:"icon",lg:"large",tiny:"tiny"}
  },
  defaultVariants:{variant:"default",size:"default"}
});
export type ButtonProps = ComponentProps<"button"> & VariantProps<typeof buttonVariants> & {asChild?:boolean; busy?:boolean};
export function Button({className,variant,size,asChild=false,busy=false,disabled,children,type,...props}:ButtonProps){
  const classes=cn(buttonVariants({variant,size}),className);
  if(asChild) return <Slot.Root data-slot="button" className={classes} {...props}>{children}</Slot.Root>;
  return <button data-slot="button" type={type??"button"} className={classes} disabled={disabled||busy} aria-busy={busy||undefined} {...props}>
    {busy&&<LoaderCircle className="animate-spin" aria-hidden/>}{children}
  </button>
}
export {buttonVariants};
