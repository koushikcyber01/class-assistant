// All data access is here. With API_URL empty it uses demo data.
const demo=[
 {t:"DBMS: Unit 3",summary:"Unit 3 covered normalization: why redundancy causes problems, and the rules for 1NF, 2NF and 3NF.",
  tasks:[["Submit normalization assignment","2026-12-04"],["Unit 3 class test","2026-12-10"]],
  lines:[["00:02","Teacher","Today we start unit 3, normalization."],["08:15","Student","Is 2NF needed if the key has one column?"],["08:30","Teacher","A table in 1NF with a single column key is already in 2NF."],["41:10","Teacher","Submit the normalization assignment by 4 December. Unit 3 test is on 10 December."]]},
 {t:"Project team meeting",summary:"The team agreed to build the interface first and connect speech-to-text after it.",
  tasks:[["Finish UI draft","2026-12-02"]],
  lines:[["00:20","Speaker 1","Let us finish the interface first."],["03:05","Speaker 2","I will have the UI draft ready by 2 December."]]}
];
demo.forEach((c,i)=>{c.id=String(i+1);c.notes=[];try{c.notes=JSON.parse(localStorage.getItem("notes:"+c.t))||[]}catch{}});
const toClass=c=>({id:c.id,title:c.t,summary:c.summary,tasks:[...c.tasks.map(([title,due])=>({title,due})),...stored("tasks:"+c.id).map(t=>({...t,manual:true}))],transcript:c.lines.map(([time,speaker,text])=>({time,speaker,text})),notes:c.notes});
const find=id=>demo.find(c=>c.id===id);
// Demo mode keeps hand-added tasks in this browser.
function stored(key){try{return JSON.parse(localStorage.getItem(key))||[]}catch{return[]}}
const put=(key,value)=>localStorage.setItem(key,JSON.stringify(value));
const addStored=(key,task)=>put(key,[...stored(key),{id:String(Date.now()),...task}]);
const dropStored=(key,id)=>put(key,stored(key).filter(t=>t.id!==id));
const keep=c=>{try{localStorage.setItem("notes:"+c.t,JSON.stringify(c.notes))}catch{}};
// Simple keyword search of the transcript. Replace with your AI backend.
function search(question,c){
  const skip=["what","did","the","teacher","say","about","was","for","and","when","is"];
  const words=(question.toLowerCase().match(/[a-z0-9]+/g)||[]).filter(w=>!skip.includes(w));
  const match=text=>{const found=text.toLowerCase().match(/[a-z0-9]+/g)||[];return words.length&&words.every(w=>found.includes(w))};
  const hits=c.lines.filter(l=>match(l[2])).map(([t,w,x])=>"["+t+"] "+w+": "+x);
  c.notes.forEach(n=>n.text.split("\n").filter(match).forEach(x=>hits.push("["+n.name+"] "+x.trim())));
  return hits.length?hits.join("\n"):"I could not find that in the transcript or your notes.";
}

const demoApi={
  listClasses:async()=>demo.map(c=>({id:c.id,title:c.t})),
  getClass:async id=>toClass(find(id)),
  addNote:async(id,file)=>{
    if(!/\.(txt|md)$/i.test(file.name))throw new Error("Demo mode reads only .txt and .md files.");
    const c=find(id);c.notes.push({id:String(Date.now()+Math.random()),name:file.name,text:await file.text()});keep(c);
  },
  deleteNote:async(id,noteId)=>{const c=find(id);c.notes=c.notes.filter(n=>n.id!==noteId);keep(c)},
  ask:async(id,question)=>({answer:search(question,find(id))+"\n\n(Demo mode only searches words. Start the backend for AI answers.)",sources:[]}),
  addTask:async(id,task)=>addStored("tasks:"+id,task),
  deleteTask:async(id,taskId)=>dropStored("tasks:"+id,taskId),
  listMyTasks:async email=>stored("mytasks:"+email),
  addMyTask:async(email,task)=>addStored("mytasks:"+email,task),
  deleteMyTask:async(email,taskId)=>dropStored("mytasks:"+email,taskId),
  compare:async()=>{throw new Error("Comparison needs the backend. Open the app from the server (http://localhost:8000).")}
};

async function request(path,options){
  const res=await fetch(API_URL+path,options);
  if(!res.ok){
    let detail="";
    try{const j=await res.json();if(typeof j.detail==="string")detail=j.detail}catch{}
    throw new Error(detail||"Server error "+res.status);
  }
  return res.status===204?null:res.json();
}
const form=(key,file,name)=>{const f=new FormData();f.append(key,file,name);return f};
const json=body=>({method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
const who=email=>"?email="+encodeURIComponent(email);
const realApi={
  addTask:(id,task)=>request("/classes/"+encodeURIComponent(id)+"/tasks",json(task)),
  deleteTask:(id,taskId)=>request("/classes/"+encodeURIComponent(id)+"/tasks/"+encodeURIComponent(taskId),{method:"DELETE"}),
  listMyTasks:email=>request("/tasks"+who(email)),
  addMyTask:(email,task)=>request("/tasks"+who(email),json(task)),
  deleteMyTask:(email,taskId)=>request("/tasks/"+encodeURIComponent(taskId)+who(email),{method:"DELETE"}),
  listClasses:()=>request("/classes"),
  getClass:id=>request("/classes/"+encodeURIComponent(id)),
  addNote:(id,file)=>request("/classes/"+encodeURIComponent(id)+"/notes",{method:"POST",body:form("file",file,file.name)}),
  deleteNote:(id,noteId)=>request("/classes/"+encodeURIComponent(id)+"/notes/"+encodeURIComponent(noteId),{method:"DELETE"}),
  ask:(id,question,history)=>request("/classes/"+encodeURIComponent(id)+"/ask",json({question,history})),
  compare:(id,force)=>request("/classes/"+encodeURIComponent(id)+"/compare",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({force:!!force})}),
  // The server transcribes and analyses in the background, so wait here until the class is ready.
  uploadRecording:async blob=>{
    const {id}=await request("/recordings",{method:"POST",body:form("audio",blob,"recording")});
    const stop=Date.now()+15*60*1000;
    while(Date.now()<stop){
      const c=await request("/classes/"+encodeURIComponent(id));
      if(c.status==="done")return{id};
      if(c.status==="failed")throw new Error(c.error||"Processing failed");
      document.getElementById("status").textContent="Processing recording... ("+(c.stage||"queued")+")";
      await new Promise(r=>setTimeout(r,2000));
    }
    throw new Error("Processing is taking too long. Open the class again in a minute.");
  }
};
const api=API_URL?realApi:demoApi;
