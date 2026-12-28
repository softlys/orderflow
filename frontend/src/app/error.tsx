"use client";
import {useLang} from "@/lib/i18n";
import {Button} from "@/components/ui/button";

export default function ViewError({reset}:{reset:()=>void}){
  const {t}=useLang();
  return <div className="centered"><h1>{t("Не удалось открыть страницу","Could not open this page")}</h1>
    <Button onClick={reset}>{t("Повторить","Try again")}</Button>
  </div>
}
