"use client";

import {useEffect,useState,type ReactNode} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {Bell,Building2,Check,ChevronRight,ChevronsUpDown,Command,FlaskConical,LogOut,Menu as MenuIcon,PanelLeft,Plus,Search,Settings,User,Users,Package,ClipboardCheck,Boxes} from "lucide-react";
import {post} from "@/lib/api";
import {useSession,useData,useAction,useDebounce,broadcastSession} from "@/lib/hooks";
import {navigation,type NavItem} from "@/lib/navigation";
import type {Results,Notice,Page} from "@/lib/types";
import {Button} from "./ui/button";
import {Dialog} from "./ui/dialog";
import {Menu,MenuItem,Divider} from "./ui/menu";
import {SearchBox} from "./ui/fields";
import {Avatar,Brand,Preferences,Resource,Empty} from "./common";

function OrganizationMenu(){
  const {me,org,t,text}=useSession();
  const {run,busy}=useAction();
  function switchTo(org_id:string){
    void run(()=>post("/auth/switch",{org_id}),()=>{broadcastSession();window.location.replace("/")},{message:false,refresh:false});
  }
  const title=<>
    <div className="org-icon">{org.logo_url?<Avatar name={org.name} url={org.logo_url} size={29}/>:<Building2 size={17}/>}</div>
    <div className="min-w-0 flex-1"><strong className="block truncate">{org.name}</strong>{me.demo?<small className="row gap-1"><FlaskConical size={11}/>{t("Демо-режим","Demo mode")}</small>:<small>{text(me.role)}</small>}</div>
  </>;
  if(me.organizations.length<=1)return <div className="org-switch">{title}</div>;
  return <Menu align="start" className="w-56" trigger={<button type="button" className="org-switch" disabled={busy} aria-label={t("Сменить организацию","Switch organization")}>{title}<ChevronsUpDown size={15}/></button>}>
    {me.organizations.map(item=><MenuItem key={item.id} disabled={item.id===org.id} onSelect={()=>switchTo(item.id)}>
      <div className="flex-1 min-w-0"><strong className="block truncate">{item.name}</strong><small>{text(item.role)}</small></div>
      {item.id===org.id&&<Check/>}
    </MenuItem>)}
  </Menu>
}

function Profile({compact=false}:{compact?:boolean}){
  const {me,text,t}=useSession();
  const {busy,run}=useAction();
  function logout(){
    void run(()=>post("/auth/logout"),()=>{broadcastSession();window.location.replace("/login")},{message:false,refresh:false});
  }
  return <Menu align={compact?"end":"start"} className="w-60" trigger={
    <button className={compact?"compact-profile":"profile"} disabled={busy} aria-label={t("Меню профиля","Profile menu")}>
      <Avatar name={me.name} url={me.avatar_url} size={compact?31:34}/>
      {!compact&&<><span className="min-w-0 flex-1"><strong className="block truncate">{me.name}</strong><small>{text(me.role)}</small></span><ChevronsUpDown size={15}/></>}
    </button>}>
    <div className="px-2.5 py-2"><strong className="block truncate">{me.name}</strong><small className="block truncate">{me.email}</small></div>
    <Divider/>
    <MenuItem asChild><Link href="/settings?tab=profile"><User/>{t("Мой профиль","My profile")}</Link></MenuItem>
    <MenuItem asChild><Link href="/settings?tab=security"><Settings/>{t("Безопасность","Security")}</Link></MenuItem>
    <Divider/>
    <MenuItem danger onSelect={logout}><LogOut/>{t("Выйти","Sign out")}</MenuItem>
  </Menu>
}

function Sidebar({current,unread,mobile=false,close}:{current:NavItem;unread:number;mobile?:boolean;close?:()=>void}){
  const {me,t}=useSession();
  const groups=navigation(me,t);
  return <aside className={mobile?"sidebar mobile":"sidebar desktop"}>
    {!mobile&&<Link href="/" className="sidebar-logo"><Brand/></Link>}
    <OrganizationMenu/>
    <nav aria-label={t("Основная навигация","Primary navigation")}>
      {groups.filter(g=>g.items.some(i=>i.visible)).map(group=><div className="nav-group" key={group.label}>
        <div className="nav-heading">{group.label}</div>
        {group.items.filter(i=>i.visible).map(({key,label,icon:Icon,href})=><Link className="nav-link" key={key} href={href} onClick={close} aria-current={current.key===key?"page":undefined} title={label}>
          <Icon size={17}/><span>{label}</span>
          {key==="notifications"&&unread>0&&<b className="nav-ping">{unread>99?"99+":unread}</b>}
        </Link>)}
      </div>)}
    </nav>
    <div className="sidebar-bottom"><Profile/></div>
  </aside>
}

function GlobalSearch({close}:{close:()=>void}){
  const [query,setQuery]=useState("");
  const q=useDebounce(query.trim(),230);
  const {t,price}=useSession();
  const result=useData<Results>(q.length>=2?"/search":null,{q});
  return <Dialog size="md" open title={t("Поиск по рабочему пространству","Search workspace")} onClose={close}>
    <div className="dialog-body stack">
      <SearchBox value={query} onChange={setQuery} placeholder={t("Имя, номер заказа, SKU или задача","Name, order number, SKU or task")} autoFocus/>
      {query.trim().length<2?<small>{t("Введите хотя бы два символа","Type at least two characters")}</small>:q.length>=2&&<Resource query={result}>{data=>{
        const items=[
          ...data.orders.map(order=>({href:"/orders/"+order.id,icon:Package,name:order.number,info:order.customer_name+" · "+price(order.total,order.currency)})),
          ...data.customers.map(c=>({href:"/customers/"+c.id,icon:Users,name:c.name+" "+c.last_name,info:c.company||c.phone||c.email})),
          ...data.equipment.map(e=>({href:"/equipment/"+e.id,icon:Boxes,name:e.name,info:e.sku})),
          ...data.tasks.map(task=>({href:"/tasks/"+task.id,icon:ClipboardCheck,name:task.title,info:task.assignee_name})),
        ];
        return items.length?<div className="stack gap-1">{items.map(({href,icon:Icon,name,info})=><Link key={href} href={href} onClick={close} className="search-result">
          <Icon size={18}/><span className="min-w-0"><strong className="block truncate">{name}</strong><small className="block truncate">{info}</small></span>
        </Link>)}</div>:<Empty icon={Search} title={t("Ничего не найдено","Nothing found")}/>;
      }}</Resource>}
    </div>
  </Dialog>;
}

export function Shell({current,id,children}:{current:NavItem;id?:string;children:ReactNode}){
  const {me,org,t,manager,customer}=useSession();
  const router=useRouter();
  const [drawer,setDrawer]=useState(false);
  const [search,openSearch]=useState(false);
  const [collapsed,collapse]=useState(false);
  const notices=useData<Page<Notice>>("/notifications",{status:"unread",size:1},{interval:60_000});
  const unread=notices.data?.total??me.unread;
  useEffect(()=>{
    function keyPress(event:KeyboardEvent){
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="k"){
        event.preventDefault();
        openSearch(true);
      }
    }
    window.addEventListener("keydown",keyPress);
    return ()=>window.removeEventListener("keydown",keyPress);
  },[]);
  useEffect(()=>{document.title=current.label+" · "+org.name+" — OrderFlow"},[current.label,org.name]);
  return <div className={"workspace"+(collapsed?" collapsed":"")}>
    <a className="skip" href="#content">{t("К содержимому","Skip to content")}</a>
    <Sidebar current={current} unread={unread}/>
    <Dialog size="drawer" open={drawer} onClose={()=>setDrawer(false)} title={<Brand/>}>
      <Sidebar current={current} unread={unread} mobile close={()=>setDrawer(false)}/>
    </Dialog>
    <div className="workspace-main">
      <header className="topbar">
        <div className="row gap-2 min-w-0">
          <Button className="mobile-toggle" variant="ghost" size="icon" aria-label={t("Открыть меню","Open menu")} onClick={()=>setDrawer(true)}><MenuIcon/></Button>
          <Button className="desktop-toggle" variant="ghost" size="icon" aria-label={t("Свернуть меню","Toggle sidebar")} aria-pressed={collapsed} onClick={()=>collapse(!collapsed)}><PanelLeft/></Button>
          <nav className="breadcrumbs" aria-label={t("Путь к странице","Breadcrumb")}>
            <Link href="/" className="org-name truncate">{org.name}</Link>
            <ChevronRight className="org-name" size={14}/>
            <Link href={current.href} className="truncate">{current.label}</Link>
            {id&&<><ChevronRight size={14}/><span>{id==="new"?t("Создание","Create"):t("Карточка","Details")}</span></>}
          </nav>
          {me.demo&&<span className="demo-mini">{t("Демо","Demo")}</span>}
        </div>
        <div className="top-actions">
          <button type="button" className="top-search" aria-label={t("Поиск","Search")} onClick={()=>openSearch(true)}>
            <Search size={16}/><span>{t("Поиск","Search")}</span><kbd><Command size={11}/> K</kbd>
          </button>
          {(manager||customer)&&!(current.key==="orders"&&id==="new")&&<Button className="quick-order" aria-label={t("Новый заказ","New order")} onClick={()=>router.push("/orders/new")}><Plus/><span>{t("Новый заказ","New order")}</span></Button>}
          <span className="separator"/>
          <Preferences/>
          <Button asChild size="icon" variant="ghost" className="relative">
            <Link href="/notifications" aria-label={t("Уведомления","Notifications")}><Bell/>{unread>0&&<span className="notification-ping"/>}</Link>
          </Button>
          <Profile compact/>
        </div>
      </header>
      <main id="content" className="content" tabIndex={-1}>{children}</main>
    </div>
    {search&&<GlobalSearch close={()=>openSearch(false)}/>}
  </div>;
}
