"use client";

import {useState,type ReactNode} from "react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {ThemeProvider,useTheme} from "next-themes";
import {Toaster} from "sonner";
import {LocaleProvider,type Lang} from "@/lib/i18n";
import {ApiError} from "@/lib/api";

function Notices(){
  const {resolvedTheme}=useTheme();
  return <Toaster theme={resolvedTheme==="dark"?"dark":"light"} position="bottom-right" closeButton richColors/>;
}

export function Providers({lang,nonce,children}:{lang:Lang; nonce?:string; children:ReactNode}){
  const [client]=useState(()=>new QueryClient({defaultOptions:{queries:{
    retry:(count,error)=>count<1&&(!(error instanceof ApiError)||error.status>=500),
    refetchOnWindowFocus:true,
  }}}));
  return <QueryClientProvider client={client}>
    <ThemeProvider nonce={nonce} attribute="class" defaultTheme="light" enableSystem={false}>
      <LocaleProvider initial={lang}>
        {children}
        <Notices/>
      </LocaleProvider>
    </ThemeProvider>
  </QueryClientProvider>
}
