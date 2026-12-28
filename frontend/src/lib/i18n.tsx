"use client";

import {createContext, useContext, useMemo, useState, type ReactNode} from "react";

export type Lang = "ru" | "en";
export type Translate = (ru:string, en:string)=>string;
const language = createContext<{
  lang:Lang; locale:string; t:Translate; setLang:(lang:Lang)=>void;
}>({lang:"ru",locale:"ru-RU", t:(ru)=>ru,setLang:()=>{throw new Error("Missing language provider")}});

export function LocaleProvider({initial,children}:{initial:Lang; children:ReactNode}) {
  const [lang,change] = useState(initial);
  const api = useMemo(()=>({
    lang, locale:lang==="ru"?"ru-RU":"en-US",
    t:(ru:string,en:string)=>lang==="ru"?ru:en,
    setLang:(next:Lang)=>{
      document.cookie="of_lang="+next+"; Path=/; Max-Age=31536000; SameSite=Lax";
      document.documentElement.lang=next;
      change(next);
    }
  }),[lang]);
  return <language.Provider value={api}>{children}</language.Provider>;
}
export const useLang=()=>useContext(language);
