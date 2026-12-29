/* Local HA administrator panel. Server responses are rendered as text, never HTML. */
const prefix = "freebox_kerherve/ultimate";
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const groupsIcons = {overview:"◉",network:"⌘",wifi:"⌁",family:"♧",security:"◇",storage:"▤",downloads:"↓",media:"▷",phone:"☎"};
const errors = {
  unsupported:"API non prise en charge par ce modèle/firmware.", api_error:"La Freebox a refusé la lecture ou renvoyé une erreur.", resource_unavailable:"Ressource indisponible.",
  invalid_argument:"Paramètre invalide.", invalid_path:"Chemin invalide.", identity_changed:"Identité de la ressource non vérifiée.", destination_conflict:"Un élément de même nom existe déjà.", address_conflict:"Adresse déjà utilisée ou réservée.", invalid_lease_ip:"Adresse en dehors de la plage DHCP autorisée.",
  unavailable:"Non disponible sur cette Freebox ou cette version de l’API.",
  no_result:"La lecture API n’a renvoyé aucun résultat.",
  timeout:"La Freebox ne répond pas. Réessaie manuellement.",
  forbidden:"Permission refusée par la Freebox.",
  unexpected_format:"Format API non reconnu.",
  entry_unavailable:"Intégration indisponible.", directory_not_listed:"Ce dossier n’est plus disponible. Recharge depuis la racine.", writes_locked:"Commandes verrouillées : vérifie l’option Ultimate et l’arrêt d’urgence ADRIA.",
  stale_plan:"La ressource a changé depuis la prévisualisation. Aucune commande envoyée.",
  invalid_or_expired_plan:"Confirmation expirée ou déjà utilisée.",
  task_identity_unknown:"Identité de tâche non vérifiable.", invalid_transition:"Action non disponible dans cet état.",
  no_change:"Cette valeur est déjà appliquée.", task_unavailable:"Tâche introuvable.",
  too_many_plans:"Trop de confirmations en attente. Réessaie après une minute.",
};
const labels = {
  id:"Identifiant",name:"Nom",status:"Statut",state:"État",enabled:"Activé",use_planning:"Planning actif",type:"Type",speed:"Vitesse",
  link:"Lien",primary_name:"Appareil",active:"Actif",reachable:"Accessible",size:"Taille",modification:"Modifié",
  rx_pct:"Progression",rx_rate:"Réception",tx_rate:"Envoi",io_priority:"Priorité",eta:"Temps restant",
  firmware_version:"Firmware",board_name:"Modèle",box_flavor:"Type",uptime:"Disponibilité",
  ipv4:"IPv4",ipv6:"IPv6",mac:"MAC",ip:"IP",hostname:"Nom d’hôte",label:"Libellé",
  total_bytes:"Capacité",free_bytes:"Libre",used_bytes:"Utilisé",created_ts:"Créé",
};
const sizeFmt = n => new Intl.NumberFormat("fr-FR",{maximumFractionDigits:1}).format(n);
function display(key, val) {
  if (val === null || val === undefined) return "—";
  if (typeof val === "boolean") return val ? "Oui" : "Non";
  if (typeof val === "number") {
    if (key === "rx_pct") return sizeFmt(val / 100) + " %";
    if (key === "eta") return val < 0 ? "—" : sizeFmt(val / 60) + " min";
    if (["modification","created_ts","start_ts","end_ts","start","end","fetch_ts","pub_ts"].includes(key) && val > 0) return new Date(val*1000).toLocaleString("fr-FR");
    if (key.endsWith("_bytes") || key === "size") {
      let i=0, n=val; while(n>=1024 && i<4){n/=1024;i++;}
      return sizeFmt(n)+" "+["o","Kio","Mio","Gio","Tio"][i];
    }
    if (key.endsWith("_rate")) return sizeFmt(val)+" (API)";
    return sizeFmt(val);
  }
  if (typeof val === "object") return JSON.stringify(val);
  return String(val);
}
class FreeboxKerherveUltimate extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this._group="overview"; this._seq=0; this._entry=null; this._catalog=null;
    this._fileStack=[]; this._folders=new Map(); this._busy=false;
    this.shadowRoot.innerHTML = `
      <style>
      :host{display:block;color:var(--primary-text-color,#e4edf7);font:14px/1.5 system-ui,sans-serif;--accent:#12b8ac;--muted:var(--secondary-text-color,#8999ab);--surface:var(--card-background-color,#172433);--border:var(--divider-color,#304052)}
      *{box-sizing:border-box} .shell{min-height:100vh;background:var(--primary-background-color,#0c1723)}
      header{position:sticky;top:0;z-index:2;background:var(--app-header-background-color,var(--surface));border-bottom:1px solid var(--border);display:flex;align-items:center;gap:12px;padding:13px 22px;flex-wrap:wrap}
      .brand{font-weight:750;font-size:18px;white-space:nowrap;letter-spacing:-.4px}.brand b{color:var(--accent)}
      .tools{margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap}.tools select{max-width:250px}
      button,select{font:inherit;color:inherit;background:var(--surface);border:1px solid var(--border);border-radius:8px;min-height:38px;padding:7px 12px}
      button{cursor:pointer} button:hover,button:focus-visible{border-color:var(--accent);outline:1px solid var(--accent)}button:disabled{opacity:.5;cursor:default}
      .primary{background:#087d76;color:white;border-color:#087d76}.menu{display:none}
      .body{display:grid;grid-template-columns:235px minmax(0,1fr);max-width:1560px;margin:auto}
      nav{padding:22px 14px;display:flex;gap:4px;flex-direction:column;position:sticky;top:65px;align-self:start}
      nav button{border:0;background:transparent;text-align:left;display:flex;align-items:center;gap:12px;padding:12px;font-weight:600}
      nav button.active{background:rgba(18,184,172,.15);color:var(--primary-text-color);box-shadow:inset 3px 0 var(--accent)}
      nav button span{font-size:20px;color:var(--accent);width:24px;text-align:center}
      main{padding:24px 24px 48px;min-width:0}h1{font-size:27px;line-height:1.15;letter-spacing:-.7px;margin:0 0 8px}h2{font-size:15px;margin:0;font-weight:700}
      .muted{color:var(--muted);font-size:13px}.hero{padding:23px;border:1px solid var(--border);border-radius:16px;background:linear-gradient(115deg,rgba(18,184,172,.13),transparent 75%),var(--surface);margin-bottom:20px}
      .hero p{margin:4px 0}.badge{display:inline-flex;align-items:center;border:1px solid var(--border);border-radius:999px;padding:4px 10px;color:var(--muted);font-size:12px}
      .badge.good{color:#159b80}.notice{margin:10px 0;color:var(--muted);overflow-wrap:anywhere}
      .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:15px;align-items:start}
      article{background:var(--surface);border:1px solid var(--border);border-radius:13px;min-width:0;overflow:hidden}
      .cardhead{padding:14px 16px;display:flex;gap:8px;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border)}
      .content{padding:14px 16px;overflow-x:auto}.line{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:8px;padding:7px 0;border-bottom:1px solid var(--border)}.line:last-child{border:0}.value{max-width:100%;text-align:right;overflow-wrap:anywhere;font-weight:600}
      .record{border:1px solid var(--border);border-radius:8px;padding:8px 11px;margin:0 0 9px}.record:last-child{margin-bottom:0}
      .record h3{margin:2px 0 5px;font-size:14px;font-weight:700;overflow-wrap:anywhere}.actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.actions button{font-size:12px;min-height:34px}
      .summary{display:flex;justify-content:space-between;gap:6px;margin-bottom:8px;color:var(--muted);font-size:12px}
      .crumb{display:flex;align-items:center;gap:8px;margin-bottom:10px;overflow-wrap:anywhere}
      .count{font-size:32px;font-weight:750;line-height:1.4;color:var(--accent)}
      a{color:var(--primary-color,#169eaa)}.error{padding:12px;border:1px solid var(--border);border-radius:8px;color:var(--muted)}
      .selector{width:100%;margin-bottom:9px}
      .schedule{margin:8px 0}.day{display:flex;align-items:center;gap:6px;margin:3px 0}.day>span{width:29px;flex-shrink:0}.slots{display:grid;flex:1;min-width:0;gap:1px;height:13px}.slots span{background:var(--border);min-width:0}.slots .on{background:#10a889}canvas{width:100%;height:auto;max-height:160px}
      @media(max-width:760px){.menu{display:inline-block}header{padding:10px 12px;gap:8px}.brand{font-size:15px}.tools{margin-left:0;width:100%}.tools select{flex:1;min-width:0}.body{display:block}nav{position:static;flex-direction:row;overflow-x:auto;padding:8px;max-width:100%;border-bottom:1px solid var(--border)}nav button{white-space:nowrap;padding:8px;font-size:12px}nav button span{display:none}main{padding:15px 12px 30px}.hero{padding:17px}h1{font-size:22px}}
      </style>
      <div class="shell">
      <header><button class="menu" id="menu" aria-label="Ouvrir le menu Home Assistant">☰</button><div class="brand">Freebox <b>Ultimate</b></div><div class="tools"><select id="entry" aria-label="Choisir la Freebox"></select><button id="refresh" class="primary">Actualiser</button></div></header>
      <div class="body"><nav aria-label="Rubriques Freebox" id="nav"></nav><main>
      <div class="hero"><h1 id="title">Vue générale</h1><p id="subtitle" class="muted">Consultation locale de la Freebox.</p><span id="lock" class="badge">Lecture seule</span><p class="muted"><a href="/config/integrations">Commandes et entités Home Assistant existantes</a></p></div>
      <div role="status" id="notice" class="notice"></div><div id="cards" class="cards"></div>
      </main></div></div>`;
    this.$ = id => this.shadowRoot.getElementById(id);
    this.$("refresh").addEventListener("click",()=>this.loadCatalog());
    this.$("entry").addEventListener("change",()=>{this._entry=this.$("entry").value;this._fileStack=[];this._folders.clear();this.renderGroup();});
    this.$("menu").addEventListener("click",()=>this.dispatchEvent(new Event("hass-toggle-menu",{bubbles:true,composed:true})));
  }
  set hass(value) {
    this._hass=value;
    if (!this._started && value) {this._started=true; this.loadCatalog();}
  }
  connectedCallback(){if(this._hass && !this._started){this._started=true;this.loadCatalog();}}
  disconnectedCallback(){this._seq++;this._started=false;}
  set narrow(value){this.$("menu").style.display=value?"inline-block":"";}
  call(type, fields={}) {return this._hass.callWS({type:prefix+"/"+type,...fields});}
  notice(text){this.$("notice").textContent=text;}
  async loadCatalog() {
    const seq=++this._seq;
    this.notice("Connexion à l’intégration…");
    this.$("cards").replaceChildren();
    try {
      const result=await this.call("catalog");
      if(seq!==this._seq)return;
      this._catalog=result;
      const previous=this._entry;
      this.$("entry").replaceChildren();
      for(const entry of result.entries){const option=el("option",entry.title);option.value=entry.id;this.$("entry").append(option);}
      this._entry=result.entries.some(x=>x.id===previous)?previous:result.entries[0]?.id;
      if(!this._entry){this.notice("Aucune Freebox Kerherve chargée. Configure d’abord l’intégration.");return;}
      if(previous!==this._entry){this._folders.clear();this._fileStack=[];}
      this.$("entry").value=this._entry;
      if(!result.groups.some(x=>x.key===this._group))this._group=result.groups[0].key;
      this.renderGroup();
    } catch (e){if(seq===this._seq)this.notice(errors[e.code]||"Panneau non accessible. Un compte administrateur Home Assistant est requis.");}
  }
  locked(){return !this._catalog?.entries.find(x=>x.id===this._entry)?.writes_allowed;}
  async renderGroup() {
    const seq=++this._seq, entry=this._entry, group=this._catalog?.groups.find(x=>x.key===this._group);
    if(!group||!entry)return;
    const nav=this.$("nav");nav.replaceChildren();
    for(const g of this._catalog.groups){
      const b=el("button");b.className=g.key===this._group?"active":"";const glyph=el("span",groupsIcons[g.key]||"·");glyph.setAttribute("aria-hidden","true");b.setAttribute("aria-label",g.title);b.append(glyph,el("div",g.title));
      b.setAttribute("aria-current",g.key===this._group?"page":"false");
      b.onclick=()=>{this._group=g.key;this._fileStack=[];this.renderGroup();};nav.append(b);
    }
    this.$("title").textContent=group.title;
    this.$("subtitle").textContent=group.sections.length+" rubriques consultées à la demande";
    this.$("lock").textContent=this.locked()?"Lecture seule • commandes Ultimate verrouillées":"Commandes manuelles • confirmation obligatoire";
    this.$("lock").className="badge"+(this.locked()?"":" good");
    this.notice("Chargement des rubriques…");
    const cards=this.$("cards");cards.replaceChildren();
    const contexts=new Map();
    for(const section of group.sections){
      const card=el("article"), head=el("div",undefined,"cardhead"), content=el("div","En attente…","content");
      head.append(el("h2",section.title));if(section.experimental)head.append(el("span","Selon modèle","badge"));
      card.append(head,content);cards.append(card);contexts.set(section.key,{section,content,offset:0,resourceId:null,rows:[]});
    }
    if(group.key==="overview")this.overviewExtras(cards,seq,entry);
    for(const ctx of contexts.values()){
      if(seq!==this._seq)return;
      if(ctx.section.resource) {
        const parent=contexts.get(ctx.section.resource);
        const available=(parent?.rows||[]).filter(r=>Number.isSafeInteger(r.id)&&r.id>=0);
        ctx.content.replaceChildren();
        if(!available.length){ctx.content.append(el("p","Aucune ressource disponible.","muted"));continue;}
        const select=el("select",undefined,"selector");select.setAttribute("aria-label","Choisir une ressource");
        const blank=el("option","Sélectionner…");blank.value="";select.append(blank);
        for(const row of available){const option=el("option",row.name||"ID "+row.id);option.value=String(row.id);select.append(option);}
        const result=el("div");ctx.content.append(select,result);ctx.content=result;
        select.onchange=()=>{ctx.resourceId=select.value===""?null:Number(select.value);ctx.offset=0;if(ctx.resourceId!==null)this.loadSection(ctx,seq,entry);else {ctx.request=(ctx.request||0)+1;result.replaceChildren();}};
        continue;
      }
      await this.loadSection(ctx,seq,entry);
    }
    if(seq===this._seq){const states=[...contexts.values()].map(x=>x.status);const ok=states.filter(x=>x==="ok").length;const unavailable=states.filter(x=>x&&x!=="ok").length;this.notice(ok+" rubriques consultées · "+unavailable+" indisponibles · "+(states.length-ok-unavailable)+" à sélectionner.");}
  }
  async loadSection(ctx,seq,entry) {
    if(seq!==this._seq)return;
    const ticket=ctx.request=(ctx.request||0)+1;
    const key=ctx.section.key, content=ctx.content;
    content.replaceChildren(el("p","Chargement…","muted"));
    const fields={entry_id:entry,section:key,offset:ctx.offset};
    if(key==="files"&&this._fileStack.length)fields.path=this._fileStack.at(-1).path;
    if(ctx.resourceId!==null)fields.resource_id=ctx.resourceId;
    try{
      const data=await this.call("inspect",fields);
      if(seq!==this._seq||ticket!==ctx.request)return;
      content.replaceChildren();
      ctx.status=data.status;
      if(data.status!=="ok"){content.append(el("div",errors[data.status]||"Rubrique indisponible.","error"));return;}
      ctx.rows=data.rows||[];
      if(key==="files"){
        const crumb=el("div",undefined,"crumb"), up=el("button","← Dossier parent");
        up.disabled=this._fileStack.length===0;up.onclick=()=>{this._fileStack.pop();ctx.offset=0;this.loadSection(ctx,seq,entry);};
        const label="/"+this._fileStack.map(x=>x.name).join("/");
        crumb.append(up,el("span",label,"muted"));content.append(crumb);
        if(fields.path&&this._folders.size<100)this._folders.set(fields.path,label);
      }
      if(data.count_only){content.append(el("div",String(data.total),"count"),el("div","Éléments • données personnelles non affichées","muted"));return;}
      const top=this.advancedActions(ctx,seq,entry);if(top.childElementCount)content.append(top);
      if(!data.total){
        const empty=key==="files"&&data.filtered?"Aucun élément affichable dans ce dossier.":"Aucun élément.";
        content.append(el("p",empty,"muted"));return;
      }
      content.append(el("div",data.total+" élément(s)"+(data.total>80?" • "+(ctx.offset+1)+"–"+Math.min(ctx.offset+80,data.total):""),"summary"));
      for(const row of ctx.rows) {
        const record=el("div",undefined,"record");
        const title=row.name||row.primary_name||row.hostname||row.title;
        if(title)record.append(el("h3",String(title)));
        for(const [k,v] of Object.entries(row)){
          if(key==="wifi_schedule"&&k==="mapping"){record.append(this.scheduleGrid(row));continue;}
          if(key==="files"&&k==="path" || title&&["name","primary_name","hostname","title"].includes(k))continue;
          const line=el("div",undefined,"line");line.append(el("span",labels[k]||k.replaceAll("_"," "),"muted"),el("span",display(k,v),"value"));record.append(line);
        }
        if(key==="files"&&row.type==="dir"&&row.path){
          const open=el("button","Ouvrir le dossier");open.onclick=()=>{this._fileStack.push({name:row.name,path:row.path});ctx.offset=0;this.loadSection(ctx,seq,entry);};record.append(open);
        }
        if(key==="downloads"&&!this.locked()&&Number.isSafeInteger(row.id)){
          const actions=el("div",undefined,"actions"), choices=[];
          if(["queued","starting","downloading"].includes(row.status))choices.push(["pause","Pause"]);
          if(row.status==="stopped")choices.push(["resume","Reprendre"]);
          for(const [p,l] of [["low","Basse"],["normal","Normale"],["high","Haute"]])if(row.io_priority!==p)choices.push(["priority_"+p,"Priorité "+l]);
          for(const [op,label] of choices){const b=el("button",label);b.onclick=()=>this.act(ctx,seq,entry,row.id,op,label);actions.append(b);}
          record.append(actions);
        }
        const extra=this.advancedActions(ctx,seq,entry,row);if(extra.childElementCount)record.append(extra);
        content.append(record);
      }
      if(ctx.offset||data.next_offset!==null){
        const actions=el("div",undefined,"actions"), back=el("button","Précédent"), next=el("button","Suivant");
        back.disabled=!ctx.offset;next.disabled=data.next_offset===null;
        back.onclick=()=>{ctx.offset=Math.max(0,ctx.offset-80);this.loadSection(ctx,seq,entry);};
        next.onclick=()=>{ctx.offset=data.next_offset;this.loadSection(ctx,seq,entry);};actions.append(back,next);content.append(actions);
      }
    }catch(e){if(seq===this._seq&&ticket===ctx.request)content.replaceChildren(el("div",errors[e.code]||"Impossible de charger cette rubrique.","error"));}
  }
  actionAllowed(op){
    const meta=this._catalog?.operations?.find(o=>o.key===op);
    const selected=this._catalog?.entries.find(x=>x.id===this._entry);
    return meta&&selected?.advanced_allowed&&(!meta.disruptive||selected.disruptive_allowed);
  }
  advancedButton(op, args, ctx, seq, entry, container){
    if(!this.actionAllowed(op))return;
    const meta=this._catalog.operations.find(x=>x.key===op);
    const button=el("button",meta.title);button.title=meta.note;
    button.onclick=()=>this.advancedAct(op,args,ctx,seq,entry);
    container.append(button);
  }
  ask(label,initial=""){
    const value=window.prompt(label,String(initial??""));
    if(value===null)throw new Error("cancelled");
    return value;
  }
  numeric(label,initial=""){
    const text=this.ask(label,initial);
    if(!/^\d+$/.test(text)||!Number.isSafeInteger(Number(text)))throw new Error("invalid_argument");
    return Number(text);
  }
  choose(label, choices, initial=0){
    const n=this.numeric(label+"\n"+choices.map((v,i)=>(i+1)+" — "+v).join("\n"),initial+1);
    if(n<1||n>choices.length)throw new Error("invalid_argument");
    return n-1;
  }
  destination(source){
    const paths=[...this._folders.entries()].filter(([token])=>token!==source&&token!==this._fileStack.at(-1)?.path).slice(0,40);
    if(!paths.length)throw new Error("directory_not_listed");
    return paths[this.choose("Dossier de destination (parmi les dossiers déjà ouverts)",paths.map(x=>x[1]))][0];
  }
  advancedActions(ctx,seq,entry,row=null){
    const actions=el("div",undefined,"actions"),key=ctx.section.key;
    const btn=(op,args)=>this.advancedButton(op,args,ctx,seq,entry,actions);
    const ask=(label,initial)=>this.ask(label,initial);
    const num=(label,initial)=>this.numeric(label,initial);
    if(row===null){
      if(key==="dhcp_static")btn("dhcp_reserve",()=>({mac:ask("Adresse MAC de l’appareil"),ip:ask("Adresse IPv4 libre dans la plage DHCP")}));
      if(key==="profiles")btn("profile_create",()=>({value:ask("Nom du profil")}));
      if(key==="contact_details")btn("contact_create",()=>({value:ask("Nom du contact")}));
      if(key==="files"&&this._fileStack.length)btn("mkdir",()=>({parent:this._fileStack.at(-1).path,name:ask("Nom du nouveau dossier")}));
      return actions;
    }
    const id=row.id;
    if(key==="hosts"&&typeof id==="string"){
      btn("host_rename",()=>({id,value:ask("Nouveau nom",row.primary_name)}));
      const types=["workstation","laptop","smartphone","tablet","printer","vg_console","television","nas","ip_camera","ip_phone","freebox_player","freebox_hd","networking_device","multimedia_device","other"];
      btn("host_type",()=>({id,value:types[this.choose("Type de périphérique",types,Math.max(0,types.indexOf(row.host_type)))]}));
    }
    if(key==="dhcp_static"&&typeof row.mac==="string"){
      btn("dhcp_comment",()=>({id:row.mac,value:ask("Commentaire",row.comment)}));
      btn("dhcp_ip",()=>({id:row.mac,value:ask("Nouvelle IPv4 réservée",row.ip)}));
    }
    if(key==="wifi_ap"&&Number.isSafeInteger(id))btn("wifi_auto",()=>({id}));
    if(key==="wifi_schedule"){
      if(typeof row.use_planning==="boolean")btn("wifi_planning",()=>({value:!row.use_planning}));
      if(Array.isArray(row.mapping)&&Number.isSafeInteger(row.resolution)){
        const days=["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"];
        const slot=i=>{const m=i*1440/row.resolution;return String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0");};
        btn("wifi_slot",()=>{
          const day=this.choose("Jour",days);
          const start=num("Créneau de début, 0 à "+(row.resolution-1)+" (pas de "+1440/row.resolution+" minutes)",0);
          const end=num("Créneau de fin exclu, "+(start+1)+" à "+row.resolution,Math.min(row.resolution,start+1));
          const value=["on","off"][this.choose("État "+slot(start)+"–"+slot(end),["Wi-Fi actif","Wi-Fi inactif"])];
          return {day,start,end,value};
        });
      }
    }
    if(key==="network_control"&&Number.isSafeInteger(row.profile_id)){
      const mode=()=>["allowed","denied","schedule"][this.choose("Accès Internet",["Autoriser","Bloquer","Revenir au planning"])];
      btn("profile_override",()=>({id:row.profile_id,value:mode()}));
      btn("profile_temporary",()=>({id:row.profile_id,value:["allowed","denied"][this.choose("Accès temporaire",["Autoriser","Bloquer"])],minutes:num("Durée, 5 à 1440 minutes",30)}));
      btn("profile_assign",()=>({id:row.profile_id,mac:ask("MAC d’un appareil connu, sans autre profil")}));
    }
    if(key==="files"&&this._fileStack.length&&row.path){
      btn("file_rename",()=>({path:row.path,name:ask("Nouveau nom",row.name)}));
      if(row.type==="file"){
        btn("file_copy",()=>({path:row.path,destination:this.destination(row.path)}));
        btn("file_move",()=>({path:row.path,destination:this.destination(row.path)}));
      }
    }
    if(key==="call_details"&&Number.isSafeInteger(id)&&row.new===true)btn("call_read",()=>({id}));
    if(key==="contact_details"&&Number.isSafeInteger(id))btn("contact_name",()=>({id,value:ask("Nom affiché",row.display_name)}));
    if(key==="dmz"&&row.enabled===true)btn("dmz_disable",()=>({}));
    if(key==="redirections"&&row.enabled===true&&Number.isSafeInteger(id))btn("redir_disable",()=>({id}));
    if(key==="upnp"&&row.enabled===true)btn("upnp_disable",()=>({}));
    if(key==="ftp"&&row.allow_anonymous===true)btn("ftp_anonymous_disable",()=>({}));
    if(key==="system")btn("reboot",()=>({}));
    return actions;
  }
  async advancedAct(op,makeArgs,ctx,seq,entry){
    if(this._busy||!this.actionAllowed(op)||seq!==this._seq)return;
    this._busy=true;
    try{
      const meta=this._catalog.operations.find(x=>x.key===op),args=makeArgs();
      const plan=await this.call("advanced_prepare",{entry_id:entry,operation:op,arguments:args});
      if(seq!==this._seq)return;
      const preview=meta.title+"\nAvant : "+display("",plan.before)+"\nAprès : "+display("",plan.after)+"\n"+plan.note+"\nConfirmer cette action unique ?";
      if(!window.confirm(preview)){this.notice("Annulé. Aucune modification envoyée.");return;}
      if(seq!==this._seq)return;
      const result=await this.call("advanced_execute",{entry_id:entry,token:plan.token,confirm:true});
      if(seq!==this._seq)return;
      const messages={verified:"Modification confirmée par la Freebox.",queued:"Opération en file d’attente. Consulte les opérations fichiers.",issued_unverified:"Redémarrage demandé ; le résultat n’est pas encore vérifié.",pending_verification:"Commande envoyée, état final non confirmé. Ne pas répéter sans vérification.",unknown:"Résultat inconnu. Ne pas répéter sans vérifier l’état."};
      if(op!=="reboot"&&result.status!=="unknown")await this.loadSection(ctx,seq,entry);
      if(seq===this._seq)this.notice(messages[result.status]||"Résultat non confirmé.");
    }catch(e){if(seq===this._seq)this.notice(e.message==="cancelled"?"Annulé. Aucune modification envoyée.":errors[e.code||e.message]||"Action refusée ou résultat indisponible.");}
    finally{this._busy=false;}
  }
  scheduleGrid(row){
    const grid=el("div",undefined,"schedule");
    const resolution=row.resolution;
    if(!Number.isSafeInteger(resolution)||resolution<1||row.mapping.length!==resolution*7)return grid;
    grid.append(el("p","Créneaux de "+1440/resolution+" min • vert : Wi-Fi actif","muted"));
    ["Lun","Mar","Mer","Jeu","Ven","Sam","Dim"].forEach((day,i)=>{
      const line=el("div",undefined,"day"),slots=el("div",undefined,"slots");line.append(el("span",day,"muted"),slots);
      slots.style.gridTemplateColumns="repeat("+resolution+",minmax(0,1fr))";
      for(let j=0;j<resolution;j++){
        const active=row.mapping[i*resolution+j]==="on",cell=el("span",undefined,active?"on":"off");
        const mins=j*1440/resolution;
        cell.title=day+" "+String(Math.floor(mins/60)).padStart(2,"0")+":"+String(mins%60).padStart(2,"0")+" : "+(active?"actif":"inactif");
        slots.append(cell);
      }
      grid.append(line);
    });
    return grid;
  }
  overviewExtras(cards,seq,entry){
    const article=(title)=>{
      const card=el("article"),head=el("div",undefined,"cardhead"),content=el("div",undefined,"content");
      head.append(el("h2",title));card.append(head,content);cards.append(card);return content;
    };
    const stats=article("Historique Freebox"),db=el("select"),hours=el("select"),load=el("button","Afficher");
    for(const [id,title] of [["net","Internet"],["temp","Températures"],["dsl","xDSL"],["switch","Ethernet"]]){const opt=el("option",title);opt.value=id;db.append(opt);}
    for(const h of [1,6,24]){const opt=el("option",h+" h");opt.value=h;hours.append(opt);}
    db.setAttribute("aria-label","Indicateur historique");hours.setAttribute("aria-label","Période historique");
    const graph=el("div"),buttons=el("div",undefined,"actions");buttons.append(db,hours,load);stats.append(buttons,graph);
    load.onclick=async()=>{
      if(seq!==this._seq)return;
      load.disabled=true;graph.replaceChildren(el("p","Chargement…","muted"));
      try{
        const r=await this.call("history",{entry_id:entry,database:db.value,hours:Number(hours.value)});
        if(seq!==this._seq)return;
        graph.replaceChildren();
        if(!r.points?.length){graph.append(el("p","Aucune mesure disponible.","muted"));return;}
        for(const field of r.fields){
          const pts=r.points.filter(p=>Number.isFinite(p[field]));if(!pts.length)continue;
          const values=pts.map(p=>p[field]),lo=Math.min(...values),hi=Math.max(...values);
          graph.append(el("p",field+" • min "+sizeFmt(lo)+" / max "+sizeFmt(hi)+" (unités API)","muted"));
          const canvas=el("canvas");canvas.width=500;canvas.height=100;canvas.setAttribute("role","img");canvas.setAttribute("aria-label",field+" : "+pts.length+" mesures");graph.append(canvas);
          const c=canvas.getContext("2d");if(!c)continue;
          c.strokeStyle="#12b8ac";c.lineWidth=2;c.beginPath();
          pts.forEach((p,i)=>{const x=8+(p.time-r.start)*484/Math.max(1,r.end-r.start),y=92-(p[field]-lo)*84/Math.max(1,hi-lo);i===0?c.moveTo(x,y):c.lineTo(x,y);});c.stroke();
        }
      }catch(e){if(seq===this._seq)graph.replaceChildren(el("p",errors[e.code]||"Historique indisponible sur ce modèle.","muted"));}
      finally{load.disabled=false;}
    };
    const diag=article("Diagnostic local"),check=el("button","Analyser l’état"),result=el("div");
    diag.append(check,result);
    check.onclick=async()=>{
      if(seq!==this._seq)return;
      check.disabled=true;result.replaceChildren(el("p","Analyse…","muted"));
      try{
        const d=await this.call("diagnostics",{entry_id:entry});if(seq!==this._seq)return;
        result.replaceChildren(el("p",d.status==="ok"?"Aucun problème détecté par ces contrôles.":"Points à examiner."));
        const issues={connexion_non_active:"Connexion Internet non active",connexion_non_lisible:"Connexion non lisible",dmz_active:"DMZ active",ftp_anonyme:"FTP anonyme actif",telechargements_en_erreur:"Téléchargements en erreur",donnees_partielles:"Données de diagnostic partielles",donnees_non_actualisees:"Coordinateurs non actualisés"};
        for(const issue of d.issues||[])result.append(el("p",issues[issue]||issue,"muted"));
        for(const [key,title] of [["connection","Connexion"],["known_devices","Appareils connus"],["active_devices","Appareils actifs"],["wifi_stations","Stations Wi-Fi"],["manual_actions","Commandes avancées"]]){
          const line=el("div",undefined,"line");line.append(el("span",title,"muted"),el("span",display(key,d[key]),"value"));result.append(line);
        }
        if(d.audit?.length){result.append(el("h3","Dernières commandes locales"));for(const audit of d.audit.slice(-10).reverse())result.append(el("p",new Date(audit.time*1000).toLocaleString("fr-FR")+" • "+audit.operation+" • "+audit.status,"muted"));}
      }catch(e){if(seq===this._seq)result.replaceChildren(el("p",errors[e.code]||"Diagnostic indisponible.","muted"));}
      finally{check.disabled=false;}
    };
    const apiCheck=el("button","Vérifier les lectures API"),apiResult=el("div");
    apiResult.setAttribute("role","status");
    diag.append(apiCheck,apiResult);
    apiCheck.onclick=async()=>{
      if(seq!==this._seq)return;
      apiCheck.disabled=true;
      apiResult.replaceChildren(el("p","Vérification des lectures…","muted"));
      try{
        const d=await this.call("diagnostics",{entry_id:entry,include_api_checks:true});
        if(seq!==this._seq)return;
        const list=el("ul");
        for(const row of d.api_checks||[]){
          const status={ok:"Éléments lus",empty:"Liste vide",filtered:"Éléments écartés"}[row.status];
          let value=status?status+" ("+(row.status==="filtered"?row.filtered:row.total)+")":
            (errors[row.status]||"Lecture indisponible.");
          if(row.status==="ok"&&row.filtered)value+=" · Écartés ("+row.filtered+")";
          list.append(el("li",row.title+" · "+value));
        }
        apiResult.replaceChildren(list);
      }catch(e){if(seq===this._seq)apiResult.replaceChildren(el("p",errors[e.code]||"Vérification indisponible.","muted"));}
      finally{apiCheck.disabled=false;}
    };
  }
  async act(ctx,seq,entry,id,operation,label){
    if(this._busy||this.locked()||seq!==this._seq)return;
    this._busy=true;
    try{
      const plan=await this.call("prepare",{entry_id:entry,task_id:id,operation});
      if(seq!==this._seq)return;
      if(!window.confirm(label+" — tâche "+id+"\n"+plan.before+" → "+plan.after+"\nConfirmer cette modification manuelle ?")){this.notice("Annulé. Aucune modification envoyée.");return;}
      if(seq!==this._seq)return;
      const result=await this.call("execute",{entry_id:entry,token:plan.token,confirm:true});
      if(seq!==this._seq)return;
      this.notice(result.status==="verified"?"Modification confirmée par la Freebox.":"Résultat non confirmé : vérifier l’état avant toute nouvelle action.");
      await this.loadSection(ctx,seq,entry);
    }catch(e){if(seq===this._seq)this.notice(errors[e.code]||"Action refusée ou résultat indisponible.");}
    finally{this._busy=false;}
  }
}
if(!customElements.get("freebox-kerherve-ultimate"))customElements.define("freebox-kerherve-ultimate",FreeboxKerherveUltimate);
