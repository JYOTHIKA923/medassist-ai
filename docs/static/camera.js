// Take photo: a phone opens its own camera app, a computer opens the webcam in a window.
// Photos are read only for their text. When the server has no OCR program, the text is read inside the browser instead.
function openCamera(){
  if(IS_PHONE||!navigator.mediaDevices?.getUserMedia)return document.getElementById("cameraFile").click();
  openWebcam();
}
async function openWebcam(){
  const w=emgEl("dialog","call-window camera-window"),note=emgEl("p","",ui("cameraStarting")),video=emgEl("video"),photo=emgEl("canvas");
  const buttons=emgEl("div","call-buttons"),take=emgEl("button","",ui("cameraTake")),again=emgEl("button","",ui("cameraAgain")),
        use=emgEl("button","send",ui("cameraUse")),pick=emgEl("button","",ui("cameraPick")),close=emgEl("button","",ui("cameraClose"));
  let stream=null,closed=false;
  video.autoplay=video.muted=video.playsInline=true;
  [video,photo,take,again,use,pick].forEach(e=>e.hidden=true);
  const taken=yes=>{photo.hidden=again.hidden=use.hidden=!yes;video.hidden=take.hidden=yes;note.textContent=ui(yes?"cameraCheck":"cameraHold");};
  take.onclick=()=>{photo.width=video.videoWidth;photo.height=video.videoHeight;photo.getContext("2d").drawImage(video,0,0);taken(true);};
  again.onclick=()=>taken(false);
  use.onclick=()=>photo.toBlob(b=>{w.close();sendUpload(new File([b],"camera-photo.jpg",{type:"image/jpeg"}));},"image/jpeg",.95);
  pick.onclick=()=>{w.close();document.getElementById("file").click();};
  close.onclick=()=>w.close();
  w.onclose=()=>{closed=true;stream?.getTracks().forEach(x=>x.stop());w.remove();};      // the camera light goes off
  buttons.append(take,again,use,pick,close);
  w.append(emgEl("h3","",ui("takePhoto")),note,video,photo,buttons);
  document.body.append(w);w.showModal();
  try{
    stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1920},height:{ideal:1080}},audio:false});
    if(closed)return stream.getTracks().forEach(x=>x.stop());
    video.srcObject=stream;
    await new Promise(ok=>{if(video.videoWidth)ok();else video.onloadedmetadata=ok;});
    taken(false);
  }catch(e){
    note.textContent=ui(e.name==="NotAllowedError"?"cameraDenied":e.name==="NotReadableError"?"cameraBusy":"cameraNone");
    pick.hidden=false;
  }
}
const isPhoto=file=>/^image\//.test(file.type)||/\.(png|jpe?g|webp)$/i.test(file.name||"");
async function drawPhoto(file,width){
  const img=await createImageBitmap(file,{imageOrientation:"from-image"}),c=document.createElement("canvas"),k=width(img.width);
  c.width=Math.round(img.width*k);c.height=Math.round(img.height*k);
  const g=c.getContext("2d");g.fillStyle="#fff";g.fillRect(0,0,c.width,c.height);g.drawImage(img,0,0,c.width,c.height);
  return c;
}
// Phone photos can be larger than the 10 MB upload limit.
async function smallerPhoto(file){
  if(!isPhoto(file)||file.size<3e6)return file;
  try{
    const c=await drawPhoto(file,w=>Math.min(1,2600/w)),b=await new Promise(ok=>c.toBlob(ok,"image/jpeg",.92));
    return new File([b],file.name.replace(/\.\w+$/,"")+".jpg",{type:"image/jpeg"});
  }catch(e){return file;}
}
let ocrReader=null;
function loadReader(){
  return ocrReader??=(async()=>{
    await new Promise((ok,no)=>{const s=document.createElement("script");s.src="static/ocr/tesseract.min.js";s.onload=ok;s.onerror=no;document.head.append(s);});
    const at=new URL("static/ocr/",location.href).href;
    const reader=await Tesseract.createWorker("eng",1,{workerPath:at+"worker.min.js",corePath:at+"tesseract-core-simd-lstm.wasm.js",langPath:at.slice(0,-1)});
    await reader.setParameters({tessedit_pageseg_mode:"6"});
    return reader;
  })().catch(e=>{ocrReader=null;throw e;});
}
async function readPhotoHere(file){
  const reader=await loadReader();
  const c=await drawPhoto(file,w=>w<1800?Math.min(3,1800/w):1);
  return (await reader.recognize(c)).data.text.trim();
}
