let lastResponse="", recognition=null, isSpeaking=false, isListening=false;
let medassistSessionId=sessionStorage.getItem("medassist_session_id")||newSession();
function newSession(){const id="session-"+Math.random().toString(36).slice(2)+Date.now().toString(36);sessionStorage.setItem("medassist_session_id",id);return id;}
function richText(el,text){String(text).split(/(\*\*[^*]+\*\*)/).forEach(part=>{if(/^\*\*[^*]+\*\*$/.test(part)){const b=document.createElement("strong");b.textContent=part.slice(2,-2);el.appendChild(b);}else if(part)el.appendChild(document.createTextNode(part));});}
function addMessage(text,who){const chat=document.getElementById("chat"),d=document.createElement("div");d.className="msg "+who;d.lang=/[\u0C80-\u0CFF]/.test(text)?"kn":(/[\u0900-\u097F]/.test(text)?"hi":"en");richText(d,text);chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
async function sendMessage(){const box=document.getElementById("message"),text=box.value.trim();if(!text)return;addMessage(text,"user");box.value="";try{const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text,language:document.getElementById("language").value,session_id:medassistSessionId})});const d=await r.json();if(!r.ok)throw Error(d.error||"Request failed");lastResponse=d.response;addMessage(d.response,"bot");addEmergencyCard(d.emergency_card);renderAnalysis(d);renderSummary(d.summary);loadHistory();}catch(e){addMessage("Error: "+e.message,"bot");}}
function ui(key){const lang=document.getElementById("language").value;return (uiTranslations[lang]||uiTranslations.en)[key]||uiTranslations.en[key]||"";}
let lastAnalysis=null,lastSummary=null;
const STATUSES=[["NOT_ASSESSED","statusInfo"],["ASSESSMENT_NEEDED","statusAssess"],["EMERGENCY","statusEmergency"]];
function pct(v){return typeof v==="number"?v+"%":null;}
function metric(label,value){return `<div class="metric"><span>${esc(label)}</span><b>${esc(value)}</b></div>`;}
function intentName(v){return (ui("intents")||{})[v]||String(v||"").replace(/_/g," ");}
function renderAnalysis(d){
 lastAnalysis=d;const box=document.getElementById("analysis");
 if(!d){box.textContent=ui("analysisEmpty");return;}
 const risk=d.risk||{},level=risk.level||"NOT_ASSESSED";
 let html=`<p class="status-title">${esc(ui("urgency"))}</p><div class="status-steps">`+STATUSES.map(([k,label])=>`<div class="status-step ${k.toLowerCase()}${k===level?" on":""}"${k===level?' aria-current="true"':""}>${esc(ui(label))}</div>`).join("")+"</div>";
 if(risk.urgent)html+=`<p class="status-if">${esc(risk.label)}</p>`;
 if(level==="EMERGENCY"&&risk.reasons?.length)html+=metric(ui("reason"),risk.reasons.join(", "));
 if(risk.emergency_if?.length)html+=`<div class="status-if"><b>${esc(ui("emergencyIf"))}</b><ul>${risk.emergency_if.map(x=>`<li>${esc(x)}</li>`).join("")}</ul></div>`;
 html+=metric(ui("intent"),intentName(d.intent));
 const ic=pct(d.intent_confidence),ec=pct(d.entity_confidence);
 if(ic)html+=metric(ui("intentConfidence"),ic);if(ec)html+=metric("Entity confidence",ec);
 if(d.predictions?.length)html+=metric(ui("pattern"),`${d.predictions[0].label} · ${d.predictions[0].confidence}%`);
 if(risk.missing_info?.length)html+=metric(ui("details"),risk.missing_info.join(", "));
 if(d.entities?.length)html+=`<p><b>${esc(ui("entities"))}</b></p>`+d.entities.map(e=>`<span class="entity">${esc(e.text)} · ${esc(e.type)}</span>`).join("");
 if(risk.note)html+=`<p class="muted" style="font-size:12px">${esc(ui("ruleNote"))}</p>`;
 box.innerHTML=html;
}
function renderSummary(s){
 lastSummary=s;const box=document.getElementById("summary");
 if(!s){box.textContent=ui("summaryEmpty");return;}
 if(s.messages!==undefined){box.innerHTML=metric(ui("messages"),s.messages);return;}
 const status=STATUSES.find(x=>x[0]===s.risk);
 box.innerHTML=metric(ui("intent"),intentName(s.intent))+metric(ui("symptoms"),s.symptoms?.length?s.symptoms.join(", "):"–")+metric(ui("duration"),s.duration||"–")+metric(ui("urgency"),status?ui(status[1]):"–")+metric(ui("questions"),s.turns);
}
async function uploadFile(){const i=document.getElementById("file");if(!i.files.length)return alert("Choose a file first.");await sendUpload(i.files[0]);i.value="";}
async function uploadCameraPhoto(){const i=document.getElementById("cameraFile");if(i.files.length)await sendUpload(i.files[0]);i.value="";}
async function postFile(file){
 const fd=new FormData();fd.append("file",file,file.name||"camera-photo.jpg");
 const r=await fetch("/api/upload",{method:"POST",body:fd});
 if(r.status===413)throw Error("The file is larger than 10 MB.");
 const d=await r.json();if(!r.ok)throw Error(d.error||"Upload failed");
 return d;
}
async function analyseFile(original){
 const file=await smallerPhoto(original);
 let d=await postFile(file);
 if(d.ocr_missing&&isPhoto(file)){          // no OCR program on the server: read the photo in this browser
  try{const text=await readPhotoHere(file);if(text)d=await postFile(new File([text],"photo.txt",{type:"text/plain"}));else d.warning="No readable text was found in the photo. Try a sharp, straight, well-lit photo.";}
  catch(e){console.warn("OCR in the browser failed",e);}
 }
 return {...d,filename:original.name||d.filename};
}
async function sendUpload(file){if(isPhoto(file))addMessage(ui("readingPhoto"),"bot");try{const d=await analyseFile(file);const text=`File: ${d.filename||file.name}\n\nExtracted text:\n${d.extracted_text||"No readable text was extracted."}\n\nPrecautions:\n• ${(d.precautions||[]).join("\n• ")}`;addMessage(text,"bot");lastResponse=text;await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:"Uploaded file analysis: "+(d.extracted_text||"No readable text extracted")+". Precautions: "+(d.precautions||[]).join("; "),language:document.getElementById("language").value,session_id:medassistSessionId})});if(d.warning)addMessage("Note: "+d.warning,"bot");loadHistory();}catch(e){addMessage("Upload error: "+e.message,"bot");}}
function startVoice(){
 const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!SR){alert("Voice input is not supported by this browser. Try the latest Chrome or Edge.");return;}
 if(isListening&&recognition){recognition.stop();return;}
 const selected=document.getElementById("language").value;
 const lang=selected==="kn"?"kn-IN":selected==="hi"?"hi-IN":selected==="en"?"en-IN":"en-IN";
 recognition=new SR(); recognition.lang=lang; recognition.continuous=false; recognition.interimResults=true;
 recognition.onstart=()=>{isListening=true;const b=document.querySelector('button[onclick="startVoice()"]');if(b)b.textContent="■ Stop voice";};
 recognition.onresult=e=>{let transcript="";for(let i=e.resultIndex;i<e.results.length;i++)transcript+=e.results[i][0].transcript;document.getElementById("message").value=transcript;};
 recognition.onerror=e=>{isListening=false;resetVoiceButton();if(e.error==="language-not-supported"||e.error==="network")alert("Speech recognition for "+lang+" is not available in this browser right now. Browser voice recognition may require internet and an installed language pack. You can still type in Kannada or Hindi.");else if(e.error!=="aborted"&&e.error!=="no-speech")alert("Voice input error: "+e.error);};
 recognition.onend=()=>{isListening=false;resetVoiceButton();};
 try{recognition.start();}catch(e){isListening=false;resetVoiceButton();alert("Could not start voice input. Please try again.");}
}
function resetVoiceButton(){const b=document.querySelector('button[onclick="startVoice()"]');if(b)b.textContent=ui("voice");}
function speakLast(){
 if(!lastResponse)return;
 if(isSpeaking||speechSynthesis.speaking){speechSynthesis.cancel();isSpeaking=false;resetSpeakButton();return;}
 const text=lastResponse.replace(/\*\*/g,"").replace(/[•#]/g,"");
 const u=new SpeechSynthesisUtterance(text);const selected=document.getElementById("language").value;
 u.lang=selected==="kn"?"kn-IN":selected==="hi"?"hi-IN":selected==="en"?"en-IN":(/[^\u0000-\u007f]/.test(text)?"kn-IN":"en-IN");
 const voices=speechSynthesis.getVoices();const prefix=u.lang.toLowerCase().split("-")[0];const voice=voices.find(v=>v.lang.toLowerCase()===u.lang.toLowerCase())||voices.find(v=>v.lang.toLowerCase().startsWith(prefix));if(voice)u.voice=voice;
 u.onstart=()=>{isSpeaking=true;const b=document.querySelector('button[onclick="speakLast()"]');if(b)b.textContent="■ Stop reading";};u.onend=()=>{isSpeaking=false;resetSpeakButton();};u.onerror=()=>{isSpeaking=false;resetSpeakButton();};speechSynthesis.cancel();speechSynthesis.speak(u);
}
function resetSpeakButton(){const b=document.querySelector('button[onclick="speakLast()"]');if(b)b.textContent=ui("speak");}
function clearChat(){document.getElementById("chat").innerHTML="";renderAnalysis(null);renderSummary(null);lastResponse="";newChat();}
function newChat(){medassistSessionId=newSession();document.getElementById("chat").innerHTML="";renderSummary(null);renderAnalysis(null);loadHistory();}
async function loadHistory(){try{const r=await fetch("/api/history"),items=await r.json(),el=document.getElementById("historyList");el.innerHTML="";items.forEach(x=>{const b=document.createElement("button");b.className="history-item";b.textContent=x.title||"Conversation";b.title=x.updated_at;b.onclick=()=>openHistory(x.session_id);const row=document.createElement("div"),del=document.createElement("button");row.className="history-row";del.className="history-delete";del.textContent="🗑";del.title=ui("deleteChat");del.setAttribute("aria-label",ui("deleteChat"));del.onclick=()=>deleteChat(x.session_id);row.append(b,del);el.appendChild(row);});}catch(e){}}
async function openHistory(id){medassistSessionId=id;sessionStorage.setItem("medassist_session_id",id);document.getElementById("chat").innerHTML="";try{const r=await fetch("/api/history/"+encodeURIComponent(id)),rows=await r.json();if(!r.ok)throw Error(rows.error);rows.forEach(x=>{addMessage(x.content,x.role==="user"?"user":"bot");addEmergencyCard(x.emergency_card);});renderAnalysis(null);renderSummary({messages:rows.length});lastResponse=[...rows].reverse().find(x=>x.role!=="user")?.content||"";}catch(e){addMessage("Could not load conversation history.","bot");}}
async function deleteChat(id){if(!confirm(ui("deleteAsk")))return;const r=await fetch("/api/history/"+encodeURIComponent(id),{method:"DELETE"});if(!r.ok)return;if(id===medassistSessionId)newChat();else loadHistory();}
function downloadSummary(){window.location.href="/api/summary.pdf?session_id="+encodeURIComponent(medassistSessionId);}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
document.getElementById("message").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();sendMessage();}});
fetch("/api/status").then(r=>r.json()).then(s=>document.getElementById("status").textContent=`KB ${s.knowledge_rows} • Symptom terms ${s.lexicon_entries} • EN/KN/HI`).catch(()=>document.getElementById("status").textContent="Local mode");




const uiTranslations = {
  en: {
    analysisEmpty: "Send a message to see analysis.", summaryEmpty: "Nothing to show yet.",
    urgency: "Urgency status", statusInfo: "Not assessed (information only)", statusAssess: "Assessment needed", statusEmergency: "Emergency",
    reason: "Reason", emergencyIf: "Becomes an emergency if:", intent: "Topic", intentConfidence: "Topic confidence",
    pattern: "Closest dataset pattern (not a diagnosis)", details: "Details needed", entities: "Detected entities",
    ruleNote: "Rule-based status, not a validated medical triage tool.", symptoms: "Symptoms", duration: "Duration", messages: "Messages", questions: "Questions asked",
    deleteChat: "Delete this chat", deleteAsk: "Delete this chat permanently?",
    intents: {symptom_check:"Symptom check",health_information:"Health information",medicine_information:"Medicine information",preventive_care:"Prevention",report_analysis:"Report",administrative_request:"Appointment or billing",greeting:"Greeting",conversation:"Conversation",unknown:"Not recognised"},
    appTitle: "MedAssist AI",
    tagline: "Multilingual • Explainable • Offline-first healthcare assistance",
    languageLabel: "Language",
    healthLibrary: "📚 Health Library",
    newChat: "＋ New chat",
    historyTitle: "Chat history",
    historyHint: "Your previous conversations are saved locally by this application.",
    voice: "🎤 Voice",
    speak: "🔊 Speak",
    downloadPDF: "⬇ Download chat PDF",
    clear: "Clear",
    messagePlaceholder: "Describe your health concern...",
    send: "Send",
    uploadLabel: "📎 Upload report/photo",
    analyzeFile: "Analyze file",
    takePhoto: "📷 Take photo",
    openCamera: "Open camera",
    cameraHint: "Allow the camera when the browser asks. Hold the report flat in good light. English printed text works best.",
    cameraStarting: "Starting the camera. Choose Allow if the browser asks.",
    cameraHold: "Hold the report flat and close to the camera, in good light.",
    cameraCheck: "Can you read the text clearly? If not, take it again.",
    cameraTake: "📸 Take photo",
    cameraAgain: "Take again",
    cameraUse: "Use this photo",
    cameraPick: "Choose a photo",
    cameraClose: "Close",
    cameraDenied: "The camera is blocked. Click the icon beside the web address, allow the camera, and try again.",
    cameraBusy: "Another app is using the camera. Close it and try again.",
    cameraNone: "No camera was found. You can choose a saved photo.",
    readingPhoto: "Reading the photo. This can take a minute the first time.",
    analysisTitle: "AI Analysis",
    summaryTitle: "Conversation Summary",
    safetyTitle: "⚠ Safety",
    safetyNote1: "AI confidence is not the probability that you have a disease.",
    safetyNote2: "This prototype does not diagnose or prescribe. Emergency symptoms require professional/emergency care."
  },

  kn: {
    analysisEmpty: "ವಿಶ್ಲೇಷಣೆ ನೋಡಲು ಸಂದೇಶ ಕಳುಹಿಸಿ.", summaryEmpty: "ತೋರಿಸಲು ಇನ್ನೂ ಏನೂ ಇಲ್ಲ.",
    urgency: "ತುರ್ತು ಸ್ಥಿತಿ", statusInfo: "ಮೌಲ್ಯಮಾಪನ ಮಾಡಿಲ್ಲ (ಮಾಹಿತಿ ಮಾತ್ರ)", statusAssess: "ಮೌಲ್ಯಮಾಪನ ಅಗತ್ಯ", statusEmergency: "ತುರ್ತು ಪರಿಸ್ಥಿತಿ",
    reason: "ಕಾರಣ", emergencyIf: "ಈ ಲಕ್ಷಣಗಳಿದ್ದರೆ ತುರ್ತು:", intent: "ವಿಷಯ", intentConfidence: "ವಿಷಯದ ವಿಶ್ವಾಸ",
    pattern: "ಹತ್ತಿರದ ಡೇಟಾ ಮಾದರಿ (ರೋಗನಿರ್ಣಯವಲ್ಲ)", details: "ಬೇಕಾದ ವಿವರಗಳು", entities: "ಗುರುತಿಸಿದ ಪದಗಳು",
    ruleNote: "ನಿಯಮ ಆಧಾರಿತ ಸ್ಥಿತಿ; ಮಾನ್ಯತೆ ಪಡೆದ ವೈದ್ಯಕೀಯ ಟ್ರಯಾಜ್ ಸಾಧನವಲ್ಲ.", symptoms: "ಲಕ್ಷಣಗಳು", duration: "ಅವಧಿ", messages: "ಸಂದೇಶಗಳು", questions: "ಕೇಳಿದ ಪ್ರಶ್ನೆಗಳು",
    deleteChat: "ಈ ಚಾಟ್ ಅಳಿಸಿ", deleteAsk: "ಈ ಚಾಟ್ ಅನ್ನು ಶಾಶ್ವತವಾಗಿ ಅಳಿಸಬೇಕೇ?",
    intents: {symptom_check:"ಲಕ್ಷಣ ಪರಿಶೀಲನೆ",health_information:"ಆರೋಗ್ಯ ಮಾಹಿತಿ",medicine_information:"ಔಷಧಿ ಮಾಹಿತಿ",preventive_care:"ತಡೆಗಟ್ಟುವಿಕೆ",report_analysis:"ವರದಿ",administrative_request:"ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅಥವಾ ಬಿಲ್ಲಿಂಗ್",greeting:"ಶುಭಾಶಯ",conversation:"ಸಂಭಾಷಣೆ",unknown:"ಗುರುತಿಸಲಾಗಿಲ್ಲ"},
    appTitle: "ಮೆಡ್‌ಅಸಿಸ್ಟ್ AI",
    tagline: "ಬಹುಭಾಷಾ • ವಿವರಣಾತ್ಮಕ • ಆರೋಗ್ಯ ಸಹಾಯ",
    languageLabel: "ಭಾಷೆ",
    healthLibrary: "📚 ಆರೋಗ್ಯ ಗ್ರಂಥಾಲಯ",
    newChat: "＋ ಹೊಸ ಚಾಟ್",
    historyTitle: "ಚಾಟ್ ಇತಿಹಾಸ",
    historyHint: "ನಿಮ್ಮ ಹಿಂದಿನ ಸಂಭಾಷಣೆಗಳನ್ನು ಈ ಅಪ್ಲಿಕೇಶನ್‌ನಲ್ಲಿ ಉಳಿಸಲಾಗುತ್ತದೆ.",
    voice: "🎤 ಧ್ವನಿ",
    speak: "🔊 ಓದಿ ಹೇಳಿ",
    downloadPDF: "⬇ ಚಾಟ್ PDF ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ",
    clear: "ತೆರವುಗೊಳಿಸಿ",
    messagePlaceholder: "ನಿಮ್ಮ ಆರೋಗ್ಯ ಸಮಸ್ಯೆಯನ್ನು ವಿವರಿಸಿ...",
    send: "ಕಳುಹಿಸಿ",
    uploadLabel: "📎 ವರದಿ/ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ",
    analyzeFile: "ಫೈಲ್ ವಿಶ್ಲೇಷಿಸಿ",
    takePhoto: "📷 ಫೋಟೋ ತೆಗೆದುಕೊಳ್ಳಿ",
    openCamera: "ಕ್ಯಾಮೆರಾ ತೆರೆಯಿರಿ",
    cameraHint: "ಬ್ರೌಸರ್ ಕೇಳಿದಾಗ ಕ್ಯಾಮೆರಾಗೆ ಅನುಮತಿ ನೀಡಿ. ವರದಿಯನ್ನು ಉತ್ತಮ ಬೆಳಕಿನಲ್ಲಿ ನೇರವಾಗಿ ಹಿಡಿಯಿರಿ. ಮುದ್ರಿತ ಇಂಗ್ಲಿಷ್ ಪಠ್ಯ ಉತ್ತಮವಾಗಿ ಓದಲ್ಪಡುತ್ತದೆ.",
    cameraStarting: "ಕ್ಯಾಮೆರಾ ತೆರೆಯುತ್ತಿದೆ. ಬ್ರೌಸರ್ ಕೇಳಿದರೆ ಅನುಮತಿ ನೀಡಿ.",
    cameraHold: "ವರದಿಯನ್ನು ಉತ್ತಮ ಬೆಳಕಿನಲ್ಲಿ ಕ್ಯಾಮೆರಾ ಹತ್ತಿರ ನೇರವಾಗಿ ಹಿಡಿಯಿರಿ.",
    cameraCheck: "ಪಠ್ಯ ಸ್ಪಷ್ಟವಾಗಿ ಕಾಣುತ್ತಿದೆಯೇ? ಇಲ್ಲದಿದ್ದರೆ ಮತ್ತೆ ತೆಗೆಯಿರಿ.",
    cameraTake: "📸 ಫೋಟೋ ತೆಗೆಯಿರಿ",
    cameraAgain: "ಮತ್ತೆ ತೆಗೆಯಿರಿ",
    cameraUse: "ಈ ಫೋಟೋ ಬಳಸಿ",
    cameraPick: "ಫೋಟೋ ಆಯ್ಕೆಮಾಡಿ",
    cameraClose: "ಮುಚ್ಚಿ",
    cameraDenied: "ಕ್ಯಾಮೆರಾಗೆ ಅನುಮತಿ ಇಲ್ಲ. ವೆಬ್ ವಿಳಾಸದ ಪಕ್ಕದ ಚಿಹ್ನೆ ಒತ್ತಿ, ಅನುಮತಿ ನೀಡಿ, ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    cameraBusy: "ಬೇರೆ ಆ್ಯಪ್ ಕ್ಯಾಮೆರಾ ಬಳಸುತ್ತಿದೆ. ಅದನ್ನು ಮುಚ್ಚಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    cameraNone: "ಕ್ಯಾಮೆರಾ ಸಿಗಲಿಲ್ಲ. ಉಳಿಸಿದ ಫೋಟೋ ಆಯ್ಕೆಮಾಡಬಹುದು.",
    readingPhoto: "ಫೋಟೋ ಓದಲಾಗುತ್ತಿದೆ. ಮೊದಲ ಬಾರಿ ಒಂದು ನಿಮಿಷ ಬೇಕಾಗಬಹುದು.",
    analysisTitle: "AI ವಿಶ್ಲೇಷಣೆ",
    summaryTitle: "ಸಂಭಾಷಣೆಯ ಸಾರಾಂಶ",
    safetyTitle: "⚠ ಸುರಕ್ಷತೆ",
    safetyNote1: "AI ವಿಶ್ವಾಸದ ಅಂಕವು ನಿಮಗೆ ರೋಗವಿರುವ ಸಂಭವನೀಯತೆಯಲ್ಲ.",
    safetyNote2: "ಈ ಮಾದರಿ ರೋಗನಿರ್ಣಯ ಅಥವಾ ಔಷಧಿ ಸೂಚನೆ ನೀಡುವುದಿಲ್ಲ. ತುರ್ತು ಲಕ್ಷಣಗಳಿಗೆ ತಕ್ಷಣ ವೈದ್ಯಕೀಯ ನೆರವು ಪಡೆಯಿರಿ."
  },

  hi: {
    analysisEmpty: "विश्लेषण देखने के लिए संदेश भेजें।", summaryEmpty: "अभी दिखाने के लिए कुछ नहीं है।",
    urgency: "आपात स्थिति का स्तर", statusInfo: "आकलन नहीं किया गया (केवल जानकारी)", statusAssess: "आकलन आवश्यक", statusEmergency: "आपातकाल",
    reason: "कारण", emergencyIf: "ये लक्षण हों तो आपातकाल:", intent: "विषय", intentConfidence: "विषय का विश्वास स्कोर",
    pattern: "निकटतम डेटा पैटर्न (निदान नहीं)", details: "ज़रूरी जानकारी", entities: "पहचाने गए शब्द",
    ruleNote: "नियम-आधारित स्थिति; यह प्रमाणित चिकित्सा ट्राइएज टूल नहीं है।", symptoms: "लक्षण", duration: "अवधि", messages: "संदेश", questions: "पूछे गए सवाल",
    deleteChat: "यह चैट हटाएँ", deleteAsk: "क्या यह चैट हमेशा के लिए हटानी है?",
    intents: {symptom_check:"लक्षण जाँच",health_information:"स्वास्थ्य जानकारी",medicine_information:"दवा की जानकारी",preventive_care:"बचाव",report_analysis:"रिपोर्ट",administrative_request:"अपॉइंटमेंट या बिलिंग",greeting:"अभिवादन",conversation:"बातचीत",unknown:"पहचाना नहीं गया"},
    appTitle: "मेडअसिस्ट AI",
    tagline: "बहुभाषी • व्याख्यात्मक • स्वास्थ्य सहायता",
    languageLabel: "भाषा",
    healthLibrary: "📚 स्वास्थ्य लाइब्रेरी",
    newChat: "＋ नई चैट",
    historyTitle: "चैट इतिहास",
    historyHint: "आपकी पिछली बातचीत इस एप्लिकेशन में सहेजी जाती है।",
    voice: "🎤 आवाज़",
    speak: "🔊 सुनें",
    downloadPDF: "⬇ चैट PDF डाउनलोड करें",
    clear: "साफ़ करें",
    messagePlaceholder: "अपनी स्वास्थ्य समस्या बताएं...",
    send: "भेजें",
    uploadLabel: "📎 रिपोर्ट/फोटो अपलोड करें",
    analyzeFile: "फ़ाइल का विश्लेषण करें",
    takePhoto: "📷 फोटो लें",
    openCamera: "कैमरा खोलें",
    cameraHint: "ब्राउज़र पूछे तो कैमरे की अनुमति दें। रिपोर्ट को अच्छी रोशनी में सीधा पकड़ें। छपा हुआ अंग्रेज़ी पाठ सबसे अच्छा पढ़ा जाता है।",
    cameraStarting: "कैमरा खुल रहा है। ब्राउज़र पूछे तो अनुमति दें।",
    cameraHold: "रिपोर्ट को अच्छी रोशनी में कैमरे के पास सीधा पकड़ें।",
    cameraCheck: "क्या पाठ साफ़ दिख रहा है? नहीं तो फिर से फ़ोटो लें।",
    cameraTake: "📸 फ़ोटो लें",
    cameraAgain: "फिर से लें",
    cameraUse: "यह फ़ोटो इस्तेमाल करें",
    cameraPick: "फ़ोटो चुनें",
    cameraClose: "बंद करें",
    cameraDenied: "कैमरे की अनुमति नहीं है। वेब पते के पास वाले चिह्न पर क्लिक करके अनुमति दें और फिर कोशिश करें।",
    cameraBusy: "कोई और ऐप कैमरा इस्तेमाल कर रहा है। उसे बंद करके फिर कोशिश करें।",
    cameraNone: "कैमरा नहीं मिला। आप सहेजी हुई फ़ोटो चुन सकते हैं।",
    readingPhoto: "फ़ोटो पढ़ी जा रही है। पहली बार एक मिनट लग सकता है।",
    analysisTitle: "AI विश्लेषण",
    summaryTitle: "बातचीत का सारांश",
    safetyTitle: "⚠ सुरक्षा",
    safetyNote1: "AI का विश्वास स्कोर इस बात की संभावना नहीं है कि आपको कोई बीमारी है।",
    safetyNote2: "यह प्रोटोटाइप बीमारी का निदान या दवा निर्धारित नहीं करता। आपातकालीन लक्षणों में तुरंत चिकित्सा सहायता लें।"
  }
};



function changeUILanguage(language) {
  const translations = uiTranslations[language] || uiTranslations.en;

  document.documentElement.lang = language;

  document.querySelectorAll("[data-i18n]").forEach(element => {
    const key = element.dataset.i18n;
    if (translations[key] !== undefined) {
      element.textContent = translations[key];
    }
  });

  document.querySelectorAll("[data-i18n-placeholder]").forEach(element => {
    const key = element.dataset.i18nPlaceholder;
    if (translations[key] !== undefined) {
      element.placeholder = translations[key];
    }
  });

  document.getElementById("language").value = language;
  localStorage.setItem("medassistLanguage", language);
  renderAnalysis(lastAnalysis);
  renderSummary(lastSummary);
}

const languageMenu = document.getElementById("language");
const savedLanguage = localStorage.getItem("medassistLanguage");
changeUILanguage(["en", "kn", "hi"].includes(savedLanguage) ? savedLanguage : "en");
languageMenu.addEventListener("change", () => changeUILanguage(languageMenu.value));
loadHistory();
