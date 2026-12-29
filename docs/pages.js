// GitHub Pages has no server. Requests to /api/ go to the Python app in worker.mjs, inside this browser.
(()=>{
  const v=document.currentScript.src.split("?")[1],webFetch=window.fetch.bind(window),waiting=new Map(),lang=()=>document.getElementById("language")?.value||"en";
  const TEXT={
    en:["Starting MedAssist AI. The first time can take up to a minute.","MedAssist AI could not start. Check your internet, use the latest Chrome, Edge or Safari, and reload the page.","In an emergency, call now:"],
    kn:["MedAssist AI ಪ್ರಾರಂಭವಾಗುತ್ತಿದೆ. ಮೊದಲ ಬಾರಿ ಒಂದು ನಿಮಿಷ ಬೇಕಾಗಬಹುದು.","MedAssist AI ಪ್ರಾರಂಭವಾಗಲಿಲ್ಲ. ಇಂಟರ್ನೆಟ್ ಪರಿಶೀಲಿಸಿ ಮತ್ತು ಪುಟವನ್ನು ಮತ್ತೆ ತೆರೆಯಿರಿ.","ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಲ್ಲಿ ಈಗಲೇ ಕರೆ ಮಾಡಿ:"],
    hi:["MedAssist AI शुरू हो रहा है। पहली बार एक मिनट तक लग सकता है।","MedAssist AI शुरू नहीं हो सका। इंटरनेट जाँचें और पेज फिर से खोलें।","आपात स्थिति में अभी कॉल करें:"]};
  let worker=null,failed=false,count=0,bar=null;
  function show(){
    if(!bar)return;
    const t=TEXT[lang()]||TEXT.en;
    bar.className="start-bar"+(failed?" failed":"");
    bar.innerHTML=`<span></span> <b></b> <a href="tel:112">112</a> <a href="tel:108">108</a>`;
    bar.children[0].textContent=t[failed?1:0];bar.children[1].textContent=t[2];
  }
  function fail(e){console.error(e);failed=true;show();waiting.forEach(w=>w.no(Error((TEXT[lang()]||TEXT.en)[1])));waiting.clear();}
  function start(){
    if(worker)return;
    bar=document.createElement("div");bar.setAttribute("role","status");document.body.prepend(bar);show();
    document.getElementById("language")?.addEventListener("change",show);
    worker=new Worker("worker.mjs?"+v,{type:"module"});
    worker.onerror=e=>fail(e.message||"worker");
    worker.onmessage=({data:m})=>{
      if(m.ready){bar.remove();bar=null;return;}
      if(m.failed)return fail(m.failed);
      waiting.get(m.id)?.ok(new Response(m.body,{status:m.status,headers:{"Content-Type":m.type}}));waiting.delete(m.id);
    };
  }
  async function library(url){
    const q=(url.searchParams.get("q")||"").trim().toLowerCase(),items=await (await webFetch("library.json?"+v)).json();
    return Response.json(items.filter(x=>!q||Object.values(x).join(" ").toLowerCase().includes(q)));
  }
  window.fetch=async(input,init)=>{
    if(typeof input!=="string"||!input.startsWith("/api/"))return webFetch(input,init);
    if(input.startsWith("/api/library"))return library(new URL(input,location.href));
    start();
    const r=new Request(new URL(input,location.href),init),body=await r.arrayBuffer();
    if(failed)throw Error((TEXT[lang()]||TEXT.en)[1]);
    return new Promise((ok,no)=>{const id=++count;waiting.set(id,{ok,no});worker.postMessage({id,method:r.method,url:input,headers:[...r.headers],body},[body]);});
  };
  window.apiImage=async(img,url)=>{img.src=URL.createObjectURL(await (await fetch(url)).blob());};
  // Save chat as PDF: opens the browser's print window, where the user chooses "Save as PDF".
  window.printChat=async url=>{
    const w=window.open("","_blank");
    const r=await fetch(url);
    if(!r.ok){w?.close();return alert((await r.json()).error);}
    if(!w)return alert("Allow pop-ups for this page, then try again.");
    const page=(await r.text()).replaceAll("url(static/",`url(${new URL("static/",location.href).href}`);
    w.document.write("<!doctype html>"+page);w.document.close();
    await Promise.race([Promise.all([...w.document.fonts].map(f=>f.load())).catch(()=>{}),new Promise(ok=>setTimeout(ok,5000))]);
    setTimeout(()=>w.print(),200);
  };
})();
