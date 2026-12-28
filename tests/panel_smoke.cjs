const {chromium}=require("playwright");
const path=require("node:path");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN || "/usr/bin/google-chrome",headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:1280,height:850}});
 await page.setContent('<html><body style="margin:0;--primary-text-color:#e4edf7;--primary-background-color:#0c1723"><freebox-kerherve-ultimate></freebox-kerherve-ultimate></body></html>');
 await page.addScriptTag({path:path.join(__dirname,"../custom_components/freebox_kerherve/www/ultimate.js")});
 await page.evaluate(()=>{
  window.calls=[];
  const data = {
   system:[{board_name:"Freebox Pop",firmware_version:"4.x",uptime:"6 jours",temp_cpub:51,temp_sw:43}],
   connection:[{state:"up",media:"ftth",rate_down:42000000,rate_up:3800000,ipv4:"192.0.2.1"}],
   downloads:[{id:7,name:"<img src=x onerror=alert(1)>",status:"downloading",io_priority:"normal",rx_pct:4620,size:892000000}],
   download_files:[{name:"test.iso",size:880000000,priority:"normal",status:"queued"}],
  };
  document.querySelector("freebox-kerherve-ultimate").hass={callWS:async(msg)=>{
   window.calls.push(msg);
   if(msg.type.endsWith("/catalog"))return {entries:[{id:"entry",title:"Freebox Maison",writes_allowed:true}],groups:[
    {key:"overview",title:"Vue générale",sections:[{key:"system",title:"Système"},{key:"connection",title:"Internet"},{key:"lcd",title:"Écran et éclairage"}]},
    {key:"downloads",title:"Téléchargements",sections:[{key:"downloads",title:"File de téléchargements"},{key:"download_files",title:"Fichiers de la tâche",resource:"downloads"}]}
   ]};
   if(msg.type.endsWith("/prepare"))return {token:"test",before:"downloading",after:"stopped"};
   if(msg.type.endsWith("/execute")){data.downloads[0].status="stopped";return {status:"verified"};}
   if(msg.type.endsWith("/inspect")){let rows=data[msg.section]||[];return {status:"ok",rows,total:rows.length,next_offset:null,count_only:false}}
  }};
 });
 await page.getByText("Freebox Pop").waitFor();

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
