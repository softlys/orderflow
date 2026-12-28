import type { Metadata } from "next";
import { cookies, headers } from "next/headers";
import "@fontsource-variable/inter";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata:Metadata={
  title:"OrderFlow",
  description:"OrderFlow — Business Automation Platform",
  icons:{icon:"/orderflow.svg"},
  robots:{index:false,follow:false}
};

export default async function Layout({children}:{children:React.ReactNode}){
  const lang = (await cookies()).get("of_lang")?.value==="en"?"en":"ru";
  const nonce = (await headers()).get("x-nonce")??undefined;
  return <html lang={lang} suppressHydrationWarning><body>
    <Providers lang={lang} nonce={nonce}>{children}</Providers>
  </body></html>;
}
