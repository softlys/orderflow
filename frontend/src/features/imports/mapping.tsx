"use client";

import {useState} from "react";
import {ArrowRight,FileCheck,Save,Sparkles} from "lucide-react";
import {post} from "@/lib/api";
import {field} from "@/lib/forms";
import {useAction,useData,useSession} from "@/lib/hooks";
import {importModes,type ImportJob,type ImportMode,type Mapping,type Preview,type Template} from "@/lib/modules";
import {Actions,Badge,Callout,Card} from "@/components/common";
import {Button} from "@/components/ui/button";
import {Dialog} from "@/components/ui/dialog";
import {Field,Input,Select} from "@/components/ui/fields";
import {useModeNames} from "./job";

interface Props {data:Preview;onValidate:()=>void;onRescan:(sheet:string,row?:string)=>void;busy:boolean}
export function MappingEditor({data,onValidate,onRescan,busy:scanning}:Props){
  const {t,feature}=useSession();
  const {busy,run,error}=useAction();
  const [mapping,assign]=useState<Mapping>(data.mapping);
  const [mode,choose]=useState<ImportMode>("skip");
  const [template,save]=useState(false);
  const [suggested,mark]=useState<string>();
  const templates=useData<Template[]>("/imports/templates",{entity:data.entity});
  const fields:Record<string,string>={name:t("Имя / название","Name"),phone:t("Телефон","Phone"),email:"Email",company:t("Компания","Company"),address:t("Адрес","Address"),tags:t("Теги","Tags"),status:t("Статус","Status"),comment:t("Комментарий","Comment"),sku:"SKU",category:t("Категория","Category"),quantity:t("Количество","Quantity"),daily_rate:t("Тариф за сутки","Daily rate"),weekly_rate:t("За неделю","Weekly rate"),deposit:t("Залог","Deposit"),location:t("Расположение","Location"),description:t("Описание","Description"),external_id:t("Внешний ID","External ID"),start_date:t("Дата выдачи","Pickup date"),end_date:t("Дата возврата","Return date"),amount:t("Сумма","Amount")};
  const modes=useModeNames();
  const selected=Object.fromEntries(data.headers.filter(k=>Object.hasOwn(mapping,k)&&mapping[k]).map(k=>[k,mapping[k]]));
  const values=Object.values(selected);
  const missing=data.required.filter(k=>!values.includes(k));
  const duplicate=new Set(values).size!==values.length;
  const disabled=busy||scanning||missing.length>0||duplicate;
  return <>
    <Card title={data.filename} caption={[data.total+" "+t("строк","rows"),data.encoding,data.delimiter?t("Разделитель ","Delimiter ")+data.delimiter:""].filter(Boolean).join(" · ")} actions={<Badge tone="blue">{t("Предпросмотр","Preview")}</Badge>}>
      <form className="row flex-wrap items-end" onSubmit={e=>{e.preventDefault();const values=new FormData(e.currentTarget); onRescan(field(values,"sheet"),field(values,"row"))}}>
        {data.sheets.length>0&&<Field label={t("Лист","Sheet")}><Select name="sheet" defaultValue={data.sheet}>{data.sheets.map(name=><option key={name}>{name}</option>)}</Select></Field>}
        <Field label={t("Строка заголовков","Header row")}><Input name="row" type="number" defaultValue={data.header_row} min={1} max={30}/></Field>
        <Button type="submit" variant="outline" busy={scanning}>{t("Прочитать заново","Rescan")}</Button>
      </form>
    </Card>
    {data.duplicate_id&&<Callout tone="warning">{t("Этот лист уже принимался. Повторная запись отключена.","This sheet was already accepted. Duplicate writes are disabled.")}</Callout>}
    <Card title={t("Сопоставление колонок","Column mapping")} caption={t("Проверьте поля и первые строки таблицы.","Review the mapped fields and preview rows.")} actions={<div className="row flex-wrap">
      {feature("leads")&&<Button variant="outline" size="sm" busy={busy} onClick={()=>run(()=>post<{mapping:Mapping;provider:string}>("/imports/preview/"+data.id+"/suggest"),result=>{assign({...mapping,...result.mapping});mark(result.provider)},{refresh:false,message:false})}><Sparkles/>{t("Подсказать поля","Suggest fields")}</Button>}
      <Button variant="outline" size="sm" disabled={disabled} onClick={()=>save(true)}><Save/>{t("Сохранить шаблон","Save template")}</Button>
    </div>} flush>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={t("Предпросмотр","Preview")}>
        <table className="data-table preview"><thead><tr>{data.headers.map(k=><th key={k}>
          <div className="row mb-2"><span className="truncate max-w-56" title={k}>{k}</span><ArrowRight size={13}/></div>
          <Select aria-label={t("Сопоставить","Map")+" "+k} value={Object.hasOwn(mapping,k)?mapping[k]:""} onChange={e=>assign({...mapping,[k]:e.target.value})}>
            <option value="">{t("Пропустить","Skip")}</option>
            {data.fields.map(f=><option key={f} value={f}>{fields[f]||f}{data.required.includes(f)?" *":""}</option>)}
          </Select>
        </th>)}</tr></thead>
          <tbody>{data.rows.map((row,i)=><tr key={i}>{data.headers.map((k,j)=><td key={k}><span className="block truncate max-w-56" title={row[j]}>{row[j]||"—"}</span></td>)}</tr>)}</tbody>
        </table>
      </div>
      <div className="stack p-5">
        {suggested&&<Callout>{t("Проверьте предложения перед продолжением.","Review suggestions before continuing.")} · {suggested}</Callout>}
        {!!missing.length&&<Callout tone="warning">{t("Выберите поля","Map required fields")} · {missing.map(x=>fields[x]||x).join(", ")}</Callout>}
        {duplicate&&<Callout tone="warning">{t("Каждое поле можно выбрать только один раз.","Each field can be mapped once.")}</Callout>}
        {error&&!template&&<Callout tone="danger">{error}</Callout>}
        <div className="row flex-wrap items-end">
          <Field label={t("Режим","Mode")}><Select value={mode} onChange={e=>choose(e.target.value as ImportMode)}>{importModes.map(k=><option key={k} value={k}>{modes[k]}</option>)}</Select></Field>
          {!!templates.data?.length&&<Field label={t("Шаблон","Template")}><Select defaultValue="" onChange={e=>assign(templates.data?.find(x=>x.id===e.target.value)?.mapping??data.mapping)}>
            <option value="">{t("Автоматически","Automatic")}</option>{templates.data.map(t=><option value={t.id} key={t.id}>{t.name}</option>)}
          </Select></Field>}
          <Button className="ml-auto" disabled={disabled} busy={busy} onClick={()=>run(()=>post<ImportJob>("/imports/preview/"+data.id+"/validate",{mode,mapping:selected}),onValidate,{message:false})}><FileCheck/>{t("Проверить строки","Validate rows")}</Button>
        </div>
      </div>
    </Card>
    <Dialog open={template} onClose={()=>save(false)} busy={busy} title={t("Сохранить сопоставление","Save mapping")} description={t("Одноимённый шаблон будет обновлён.","A template with the same name will be replaced.")}>
      <form onSubmit={e=>{e.preventDefault();const name=field(new FormData(e.currentTarget),"name");
        void run(()=>post("/imports/templates",{name,entity:data.entity,mapping:selected}),()=>save(false))}}>
        <div className="dialog-body"><Field label={t("Название","Name")}><Input name="name" required maxLength={80}/></Field></div>
        <Actions onClose={()=>save(false)} busy={busy} error={error}/>
      </form>
    </Dialog>
  </>;
}
