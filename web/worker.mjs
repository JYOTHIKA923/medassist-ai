// Runs the Flask app in the background of the page with Pyodide (Python for the browser). No server is used.
import {loadPyodide} from "./pyodide/pyodide.mjs";
const version=new URL(import.meta.url).search;
const HISTORY="/var/app-instance";      // where Flask keeps the chat history in Pyodide; boot.py checks it
let py,handle;
const sync=load=>new Promise(done=>py.FS.syncfs(load,e=>{if(e)console.warn("History is not saved in this browser",e);done();}));
async function start(){
  const files=fetch("app.zip"+version).then(r=>{if(!r.ok)throw Error("app.zip "+r.status);return r.arrayBuffer();});
  files.catch(()=>{});
  py=await loadPyodide({indexURL:new URL("./pyodide/",import.meta.url).href});
  py.unpackArchive(await files,"zip",{extractDir:"/medassist"});
  py.FS.mkdirTree(HISTORY);
  try{py.FS.mount(py.FS.filesystems.IDBFS,{},HISTORY);await sync(true);}catch(e){console.warn("History is not saved in this browser",e);}
  py.runPython(py.FS.readFile("/medassist/boot.py",{encoding:"utf8"}));
  handle=py.globals.get("handle");
  postMessage({ready:true});
}
let queue=start();
queue.catch(e=>postMessage({failed:String(e)}));
onmessage=({data:m})=>{
  queue=queue.then(async()=>{
    try{
      const headers=py.toPy(m.headers),body=py.toPy(new Uint8Array(m.body)),bytes=body.tobytes?.()??body;
      const answer=handle(m.method,m.url,headers,bytes),[status,type,data]=answer.toJs();
      answer.destroy();
      postMessage({id:m.id,status,type,body:data.slice()});
      if(m.method!=="GET")await sync(false);
    }catch(e){postMessage({id:m.id,status:500,type:"application/json",body:new TextEncoder().encode(JSON.stringify({error:"The app could not answer. Please reload the page."}))});console.error(e);}
  });
  queue.catch(()=>{});
};
