// Emergency card: tap-to-call numbers and a live nearby-hospital search.
// The location is asked for only when the user presses the button, and is not saved.
function emgEl(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e;}
function emgLink(href,cls,text){const a=emgEl("a",cls,text);a.href=href;if(!href.startsWith("tel:")){a.target="_blank";a.rel="noopener";}return a;}
function emgShow(el){const chat=document.getElementById("chat");chat.scrollTop+=el.getBoundingClientRect().top-chat.getBoundingClientRect().top-6;}
const IS_PHONE=navigator.userAgentData?.mobile||/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent)||(/Mac/.test(navigator.platform)&&navigator.maxTouchPoints>1);
// Phone: opens the dial pad with the number filled in. Computer: opens a window with a QR code for the phone.
function callLink(number,cls,text,name,t){
  const a=emgLink("tel:"+number,cls,text);
  if(!IS_PHONE)a.onclick=e=>{e.preventDefault();openCallWindow(number,name,t);};
  return a;
}
function openCallWindow(number,name,t){
  const w=emgEl("dialog","call-window"),qr=emgEl("img","call-qr");
  w.lang=document.documentElement.lang;
  qr.src="/api/qr/"+encodeURIComponent(number);qr.alt="QR: "+number;
  const buttons=emgEl("div","call-buttons"),copy=emgEl("button","",t.copy),close=emgEl("button","",t.close);
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(number);copy.textContent="✓ "+t.copied;}catch(e){getSelection().selectAllChildren(w.querySelector(".call-number"));}};
  close.onclick=()=>w.close();
  buttons.append(copy,emgLink("tel:"+number,"emg-small",t.pc_app),close);
  w.append(emgEl("h3","",name),qr,emgEl("p","",t.pc_scan),emgEl("p","",t.pc_dial),emgEl("div","call-number",number),buttons,emgEl("p","hint",t.pc_note));
  w.onclick=e=>{if(e.target===w)w.close();};
  w.onclose=()=>w.remove();
  document.body.append(w);w.showModal();
}
function addEmergencyCard(card){
  if(!card)return;
  const chat=document.getElementById("chat"),t=card.text;
  const box=emgEl("div","emergency-card"+(card.level==="info"?" info":""));
  box.lang=card.language;
  box.append(emgEl("h3","",card.level==="info"?t.title_info:t.title));
  if(card.level==="info")box.append(emgEl("p","emg-note",t.note_info));
  if(card.signs?.length){
    const signs=emgEl("div","emg-signs");
    card.signs.forEach(s=>{const b=emgEl("button","",s);b.type="button";b.onclick=()=>{
      document.getElementById("message").value=`I have ${card.disease}: ${s}`;sendMessage();};signs.append(b);});
    box.append(emgEl("p","emg-note",t.ask_signs),signs);
  }
  const calls=emgEl("div","emg-calls");
  card.contacts.forEach(c=>{
    const a=callLink(c.number,"emg-call","",t.call+" "+c.number+" · "+c.label,t);
    a.append(emgEl("b","",t.call+" "+c.number),emgEl("span","",c.label));
    calls.append(a);
  });
  box.append(calls);
  card.hints.forEach(h=>box.append(emgEl("p","emg-note",h)));
  const btn=emgEl("button","emg-find","📍 "+t.find),out=emgEl("div","emg-result");
  btn.type="button";out.setAttribute("aria-live","polite");
  btn.onclick=()=>findHospitals(card,btn,out);
  box.append(btn,out);
  chat.append(box);
  if(card.level==="info")chat.scrollTop=chat.scrollHeight;else emgShow(box);      // in an emergency the numbers come into view first
}
function getPosition(){
  return new Promise((ok,fail)=>navigator.geolocation.getCurrentPosition(ok,fail,{enableHighAccuracy:true,timeout:15000,maximumAge:0}));
}
async function findHospitals(card,btn,out){
  const t=card.text,chat=document.getElementById("chat");
  const say=(text,manual)=>{
    out.replaceChildren(emgEl("p","emg-note",text));
    if(manual)out.append(emgLink("https://www.google.com/maps/search/?api=1&query=hospital+near+me","emg-small",t.manual));
    out.scrollIntoView({block:"nearest"});
  };
  if(!window.isSecureContext||!navigator.geolocation)return say(t.insecure,true);
  btn.disabled=true;
  try{
    say(t.locating);
    let pos;
    try{pos=await getPosition();}
    catch(e){return say(e.code===1?t.denied:t.no_location,true);}
    say(t.searching);
    let d;
    try{
      const r=await fetch("/api/hospitals",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({lat:pos.coords.latitude,lon:pos.coords.longitude,language:card.language})});
      if(!r.ok)throw Error();
      d=await r.json();
    }catch(e){return say(t.failed,true);}
    if(!d.hospitals.length)return say(t.none.replace("{km}",d.radius_km),true);
    out.replaceChildren(emgEl("h4","",t.found));
    if(pos.coords.accuracy>2000)out.append(emgEl("p","emg-note emg-warn",t.rough.replace("{km}",Math.round(pos.coords.accuracy/1000))));
    d.hospitals.forEach(h=>{
      const row=emgEl("div","emg-hospital"),info=emgEl("div","emg-info");
      info.append(emgEl("b","",h.name||t.unnamed),emgEl("span","",[h.distance_km+" "+t.away,h.address].filter(Boolean).join(" · ")));
      if(h.emergency)info.append(emgEl("span","emg-tag",t.emergency));
      const links=emgEl("div","emg-links");
      if(h.phone)links.append(callLink(h.phone,"emg-small emg-red","📞 "+t.call,h.name||t.unnamed,t));
      links.append(emgLink(`https://www.google.com/maps/dir/?api=1&destination=${h.lat},${h.lon}`,"emg-small","🧭 "+t.directions));
      row.append(info,links);out.append(row);
    });
    out.append(emgEl("p","hint",t.caution));
    btn.textContent="📍 "+t.again;
    emgShow(btn);
  }finally{btn.disabled=false;}
}
