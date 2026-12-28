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
  unavailable:"Non disponible sur cette Freebox ou cette version de l’API.",
  timeout:"La Freebox ne répond pas. Réessaie manuellement.",
  forbidden:"Permission refusée par la Freebox.",
  unexpected_format:"Format API non reconnu.",
  entry_unavailable:"Intégration indisponible.", directory_not_listed:"Ce dossier n’est plus disponible. Recharge depuis la racine.", writes_locked:"Commandes verrouillées : vérifie l’option Ultimate et l’arrêt d’urgence ADRIA.",
  stale_plan:"La tâche a changé depuis la prévisualisation. Aucune commande envoyée.",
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
    this._fileStack=[]; this._busy=false;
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
    this.$("entry").addEventListener("change",()=>{this._entry=this.$("entry").value;this._fileStack=[];this.renderGroup();});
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
      const b=el("button");b.className=g.key===this._group?"active":"";b.append(el("span",groupsIcons[g.key]||"·"),el("div",g.title));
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
    if(seq===this._seq)this.notice("Consultation terminée. Actualise pour obtenir les données les plus récentes.");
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
      if(data.status!=="ok"){content.append(el("div",errors[data.status]||"Rubrique indisponible.","error"));return;}
      ctx.rows=data.rows||[];
      if(key==="files"){
        const crumb=el("div",undefined,"crumb"), up=el("button","← Dossier parent");
        up.disabled=this._fileStack.length===0;up.onclick=()=>{this._fileStack.pop();ctx.offset=0;this.loadSection(ctx,seq,entry);};
        crumb.append(up,el("span","/"+this._fileStack.map(x=>x.name).join("/"),"muted"));content.append(crumb);
      }
      if(data.count_only){content.append(el("div",String(data.total),"count"),el("div","Éléments • données personnelles non affichées","muted"));return;}
      if(!data.total){content.append(el("p","Aucun élément.","muted"));return;}
      content.append(el("div",data.total+" élément(s)"+(data.total>80?" • "+(ctx.offset+1)+"–"+Math.min(ctx.offset+80,data.total):""),"summary"));
      for(const row of ctx.rows) {
        const record=el("div",undefined,"record");
        const title=row.name||row.primary_name||row.hostname||row.title;
        if(title)record.append(el("h3",String(title)));
        for(const [k,v] of Object.entries(row)){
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
