const {chromium}=require("playwright");
const path=require("node:path");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN || "/usr/bin/google-chrome",headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:1280,height:850}});
 await page.setContent('<html><body style="margin:0;--primary-text-color:#e4edf7;--primary-background-color:#0c1723"><freebox-kerherve-ultimate></freebox-kerherve-ultimate></body></html>');
 await page.addScriptTag({path:path.join(__dirname,"../custom_components/freebox_kerherve/www/ultimate.js")});
 await page.evaluate(()=>{
  window.calls=[];window.advanced=true;
  const data = {
   hosts:[{id:"ether-00:11:22:33:44:55",primary_name:"Test host",host_type:"other"}],
   wifi_schedule:[{use_planning:true,resolution:48,mapping:Array(336).fill("on")}],
   system:[{board_name:"Freebox Pop",firmware_version:"4.x",uptime:"6 jours",temp_cpub:51,temp_sw:43}],
   connection:[{state:"up",media:"ftth",rate_down:42000000,rate_up:3800000,ipv4:"192.0.2.1"}],
   downloads:[{id:7,name:"<img src=x onerror=alert(1)>",status:"downloading",io_priority:"normal",rx_pct:4620,size:892000000}],
   download_files:[{name:"test.iso",size:880000000,priority:"normal",status:"queued"}],
  };
  document.querySelector("freebox-kerherve-ultimate").hass={callWS:async(msg)=>{
   window.calls.push(msg);
   if(msg.type.endsWith("/catalog"))return {entries:[{id:"entry",title:"Freebox Maison",writes_allowed:true,advanced_allowed:window.advanced,disruptive_allowed:false}],operations:[{key:"host_rename",title:"Renommer l’appareil",section:"hosts",args:["id","value"],disruptive:false,note:"Test"},{key:"reboot",title:"Redémarrer le serveur Freebox",section:"system",args:[],disruptive:true}],groups:[
    {key:"overview",title:"Vue générale",sections:[{key:"system",title:"Système"},{key:"connection",title:"Internet"},{key:"lcd",title:"Écran et éclairage"}]},
    {key:"network",title:"Réseau",sections:[{key:"hosts",title:"Appareils"}]},
    {key:"wifi",title:"Wi-Fi",sections:[{key:"wifi_schedule",title:"Planning"}]},
    {key:"downloads",title:"Téléchargements",sections:[{key:"downloads",title:"File de téléchargements"},{key:"download_files",title:"Fichiers de la tâche",resource:"downloads"}]}
   ]};
   if(msg.type.endsWith("/history"))return {fields:["rate_down"],points:[{time:0,rate_down:10},{time:3600,rate_down:20}],start:0,end:3600};
   if(msg.type.endsWith("/diagnostics")){
    if(msg.include_api_checks)return {api_checks:[
     {title:"Points d’accès",status:"no_result"},
     {title:"Redirections de ports",status:"empty",total:0},
     {title:"Contacts (nombre)",status:"forbidden"},
     {title:"Explorateur de fichiers",status:"filtered",total:0,filtered:2},
    ]};
    return {status:"ok",known_devices:2,active_devices:1,issues:[],audit:[]};
   }
   if(msg.type.endsWith("/advanced_prepare"))return {token:"test",before:"Test host",after:msg.arguments.value,note:"Test"};
   if(msg.type.endsWith("/advanced_execute")){data.hosts[0].primary_name="New host";return {status:"verified"};}
   if(msg.type.endsWith("/prepare"))return {token:"test",before:"downloading",after:"stopped"};
   if(msg.type.endsWith("/execute")){data.downloads[0].status="stopped";return {status:"verified"};}
   if(msg.type.endsWith("/inspect")){let rows=data[msg.section]||[];return {status:"ok",rows,total:rows.length,next_offset:null,count_only:false}}
  }};
 });
 await page.getByText("Freebox Pop").waitFor();
 if(await page.getByRole("button",{name:"Redémarrer le serveur Freebox"}).count())throw Error("disruptive button visible while locked");
 await page.getByRole("button",{name:"Afficher",exact:true}).click();
 await page.getByRole("img",{name:"rate_down : 2 mesures"}).waitFor();
 await page.getByRole("button",{name:"Analyser l’état"}).click();
 await page.getByText("Aucun problème détecté par ces contrôles.").waitFor();
 if(await page.evaluate(()=>window.calls.some(x=>x.include_api_checks)))throw Error("API checks ran without an explicit request");
 await page.getByRole("button",{name:"Vérifier les lectures API",exact:true}).click();
 await page.getByText("Points d’accès · La lecture API n’a renvoyé aucun résultat.").waitFor();
 await page.getByText("Redirections de ports · Liste vide (0)").waitFor();
 await page.getByText("Contacts (nombre) · Permission refusée par la Freebox.").waitFor();
 await page.getByText("Explorateur de fichiers · Éléments écartés (2)").waitFor();
 if(await page.evaluate(()=>window.calls.some(x=>/\/(?:advanced_)?(?:prepare|execute)$/.test(x.type))))throw Error("API checks requested a mutation");
 await page.getByRole("button",{name:"Wi-Fi",exact:true}).click();
 await page.getByText("Créneaux de 30 min").waitFor();
 await page.getByRole("button",{name:"Réseau",exact:true}).click();
 await page.getByText("Test host").waitFor();
 const rename=page.getByRole("button",{name:"Renommer l’appareil"});
 const cancelDialog=async d=>{if(d.type()==="prompt")await d.accept("New host");else{await d.dismiss();page.off("dialog",cancelDialog);}};
 page.on("dialog",cancelDialog);await rename.click();
 await page.getByText("Annulé. Aucune modification envoyée.").waitFor();
 if(await page.evaluate(()=>window.calls.some(x=>x.type.endsWith("/advanced_execute"))))throw Error("advanced cancellation wrote");
 const yesDialog=async d=>{if(d.type()==="prompt")await d.accept("New host");else{await d.accept();page.off("dialog",yesDialog);}};
 page.on("dialog",yesDialog);await rename.click();
 await page.getByText("New host").waitFor();
 if(await page.evaluate(()=>window.calls.filter(x=>x.type.endsWith("/advanced_execute")).length)!==1)throw Error("advanced write count");
 await page.evaluate(()=>{window.advanced=false;});
 await page.getByRole("button",{name:"Actualiser"}).click();
 await page.getByText("New host").waitFor();
 if(await rename.count())throw Error("advanced button visible when locked");

 await page.getByRole("button",{name:"Téléchargements"}).click();
 await page.getByRole("heading",{name:"<img src=x onerror=alert(1)>",exact:true}).waitFor();
 if(await page.locator("freebox-kerherve-ultimate img").count()!==0)throw Error("injected html");
 await page.getByLabel("Choisir une ressource").selectOption("7");
 await page.getByText("test.iso").waitFor();
 page.once("dialog",d=>d.dismiss());
 await page.getByRole("button",{name:"Pause",exact:true}).click();
 await page.getByText("Annulé. Aucune modification envoyée.").waitFor();
 if(await page.evaluate(()=>window.calls.some(x=>x.type.endsWith("/execute"))))throw Error("cancel sent write");
 page.once("dialog",d=>d.accept());
 await page.getByRole("button",{name:"Pause",exact:true}).click();
 await page.getByRole("button",{name:"Reprendre",exact:true}).waitFor();
 if(await page.evaluate(()=>window.calls.filter(x=>x.type.endsWith("/execute")).length)!==1)throw Error("bad write count");
 await page.setViewportSize({width:390,height:844});

 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
 if(overflow)throw Error("mobile overflow");
 console.log("Browser UI: render, resource selection, XSS text, cancel/confirm, mobile OK");
 await browser.close();
})().catch(err=>{console.error(err);process.exit(1)});
