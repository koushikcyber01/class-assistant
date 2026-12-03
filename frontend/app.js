const views=["Summary","Transcript","Notes","Compare","Ask"];
let list=[],current=null,view="Summary",recorder=null;
const chats={},drafts={};
let user=null,myTasks=null; // myTasks is a list while the "My tasks" page is open
const $=id=>document.getElementById(id);
function el(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e}
function box(...kids){const e=el("section");e.append(...kids);return e}
function row(...kids){const e=el("div","","row");e.append(...kids);return e}
const idle=()=>$("status").textContent=API_URL?"":"Demo mode with sample data. No backend connected.";
// Runs a backend action and shows any error under the question box.
async function run(task){
  try{idle();await task()}catch(e){$("status").textContent="Something went wrong: "+e.message}
}
// Opens a pre-filled Google Calendar event for the user to review and save.
function calendarLink(name,date){
  const next=new Date(date+"T00:00:00Z");next.setUTCDate(next.getUTCDate()+1);
  const a=el("a","Add to calendar");
  a.href="https://calendar.google.com/calendar/render?action=TEMPLATE&text="+encodeURIComponent(name)+"&dates="+date.replaceAll("-","")+"/"+next.toISOString().slice(0,10).replaceAll("-","");
  a.target="_blank";a.rel="noopener";return a;
}
// Downloads every deadline of this class as one calendar file (.ics) that any calendar app can import.
function icsLink(c){
  const a=el("a","Download all deadlines (.ics)");
  a.href=API_URL+"/classes/"+encodeURIComponent(c.id)+"/calendar.ics";return a;
}
const verdictText={match:"matches online sources",partial:"partly matches online sources",differs:"differs from online sources",not_found:"no online source found",error:"could not be compared"};
function points(label,items){
  return items&&items.length?[el("small",label),...items.map(x=>el("div","\u2022 "+x))]:[];
}
// Compares the main topics of the class with Wikipedia (backend does the work).
function compareView(c){
  const go=force=>run(async()=>{
    $("status").textContent="Comparing with online sources... this can take up to a minute.";
    c.comparison=await api.compare(c.id,force);
    idle();draw();
  });
  const button=el("button",c.comparison?"Run comparison again":"Compare with online sources","outline");
  button.onclick=()=>go(!!c.comparison);
  const out=[box(el("h3","Compare with online sources"),
    el("div","Checks the main topics of this class against Wikipedia: what matches, what differs and what the class did not cover."),button)];
  if(!c.comparison)return out;
  out.push(box(el("h3","Overall"),el("div",c.comparison.overall,"msg")));
  c.comparison.items.forEach(i=>{
    const kids=[el("h3",i.topic+": "+(verdictText[i.verdict]||i.verdict)),el("div",i.explanation),
      ...points("Matches",i.matches),...points("Differences",i.differences),...points("Not covered in class",i.missing_points)];
    (i.sources||[]).filter(x=>/^https?:\/\//.test(x.url)).forEach(x=>{
      const a=el("a","Source: "+x.title);a.href=x.url;a.target="_blank";a.rel="noopener";kids.push(row(a));
    });
    out.push(box(...kids));
  });
  return out;
}
const chat=id=>chats[id]||(chats[id]=[]);
const messages=id=>chat(id).map(([w,x])=>el("div",x,"msg "+w));
const toBottom=()=>$("msgs").scrollTop=$("msgs").scrollHeight;
// One task line. onRemove is only given for tasks typed in by hand.
function taskRow(t,onRemove){
  const actions=el("span","","actions");
  if(t.due)actions.append(calendarLink(t.title,t.due));
  if(onRemove){const b=el("button","Remove","outline");b.onclick=()=>run(onRemove);actions.append(b)}
  return row(el("span",t.title+(t.due?" (due "+t.due+")":"")),actions);
}
// "Add a task" fields. What is typed survives redraws.
function taskForm(key,save){
  const d=drafts[key]||(drafts[key]={title:"",due:""});
  const f=el("form","","taskform");
  const title=el("input");title.id="task-title";title.placeholder="Add your own task";title.required=true;title.maxLength=200;title.value=d.title;title.setAttribute("aria-label","Task name");title.oninput=()=>d.title=title.value;
  const due=el("input");due.id="task-due";due.type="date";due.value=d.due;due.setAttribute("aria-label","Due date (optional)");due.oninput=()=>d.due=due.value;
  const button=el("button","Add task","outline");
  f.append(title,due,button);
  f.onsubmit=e=>{
    e.preventDefault();
    if(!title.value.trim())return;
    button.disabled=true;
    run(async()=>{
      try{await save({title:title.value.trim(),due:due.value||null});delete drafts[key]}
      finally{button.disabled=false}
      draw();
    });
  };
  return f;
}
// Reload a class after a change, without jumping away if another page is open.
async function refresh(id){
  const fresh=await api.getClass(id);
  if(!myTasks&&current&&current.id===id){current=fresh;draw()}
}
async function openMyTasks(){myTasks=await api.listMyTasks(user.email);draw()}
function myTasksView(){
  const reload=async()=>{const t=await api.listMyTasks(user.email);if(myTasks){myTasks=t;draw()}};
  return[box(el("h3","My tasks"),
    ...(myTasks.length?myTasks.map(t=>taskRow(t,async()=>{await api.deleteMyTask(user.email,t.id);await reload()})):[el("div","No tasks yet. Add one below.")]),
    taskForm("mine",async task=>{await api.addMyTask(user.email,task);myTasks=await api.listMyTasks(user.email)}))];
}
function content(c){
  if(view==="Summary"){
    const text=c.status==="processing"?"Still processing ("+(c.stage||"queued")+"). Open this class again in a moment.":c.status==="failed"?"Processing failed: "+(c.error||"unknown error"):c.summary;
    const points=(c.key_points||[]).length?[box(el("h3","Key points"),...c.key_points.map(k=>el("div","\u2022 "+k)))]:[];
    return[
      box(el("h3","Summary"),el("div",text)),...points,
      box(el("h3","Tasks and deadlines"),
        ...c.tasks.map(t=>taskRow(t,t.manual?async()=>{await api.deleteTask(c.id,t.id);await refresh(c.id)}:null)),
        ...(API_URL&&c.tasks.some(t=>t.due)?[row(icsLink(c))]:[]),
        taskForm("class:"+c.id,async task=>{await api.addTask(c.id,task);await refresh(c.id)})),
      box(el("h3","Ask about this summary"),...(chat(c.id).length?messages(c.id):[el("div","Type a question in the box below. For example: explain the key points in simple words.")]))];
  }
  if(view==="Transcript")return c.transcript.map(l=>row(el("span",l.speaker+": "+l.text),el("small",l.time)));
  if(view==="Notes"){
    const add=files=>run(async()=>{try{for(const f of files)await api.addNote(c.id,f)}finally{await open(c.id)}});
    const input=el("input");input.type="file";input.multiple=true;input.id="files";input.setAttribute("aria-label","Upload notes");
    input.accept=API_URL?".txt,.md,.pdf,.docx":".txt,.md";
    input.onchange=()=>add([...input.files]);
    const paste=el("textarea");paste.id="paste";paste.rows=4;paste.placeholder="Or paste your notes here";paste.setAttribute("aria-label","Paste notes");
    const button=el("button","Add pasted notes","outline");
    button.onclick=()=>{if(paste.value.trim())add([new File([paste.value.trim()],"Pasted note "+(c.notes.length+1)+".txt",{type:"text/plain"})])};
    const saved=c.notes.map(n=>{
      const d=el("details");d.append(el("summary",n.name),el("div",n.text,"msg"));
      const del=el("button","Remove","outline");del.onclick=()=>run(async()=>{await api.deleteNote(c.id,n.id);await open(c.id)});
      return row(d,del);
    });
    return[box(el("h3","Add notes"),input,paste,button),box(el("h3","Your notes"),...(saved.length?saved:[el("div","No notes yet.")]))];
  }
  if(view==="Compare")return compareView(c);
  return chat(c.id).length?messages(c.id):[el("div","Ask a question about this class.")];
}
let shown="";
function draw(){
  const top=$("msgs").scrollTop;
  $("mytasks").toggleAttribute("aria-current",!!myTasks);
  $("list").replaceChildren(...list.map(k=>{const b=el("button",k.title);if(!myTasks&&current&&k.id===current.id)b.setAttribute("aria-current","true");b.onclick=()=>{$("app").classList.remove("open");run(()=>open(k.id))};return b}));
  $("tabs").replaceChildren(...views.map(v=>{const b=el("button",v);b.setAttribute("aria-selected",v===view);b.onclick=()=>{view=v;draw()};return b}));
  $("tabs").hidden=$("form").hidden=$("share").hidden=!!myTasks;
  $("title").textContent=myTasks?"My tasks":current?current.title:"No class selected";
  $("col").replaceChildren(...(myTasks?myTasksView():current?content(current):[el("div","No classes yet. Record one to start.")]));
  // keep the scroll position unless a different page was opened
  const page=myTasks?"mine":(current&&current.id)+view;
  if(page!==shown){shown=page;if(view==="Ask"&&!myTasks)toBottom();else $("msgs").scrollTop=0}
  else $("msgs").scrollTop=top;
}
async function open(id){current=await api.getClass(id);myTasks=null;draw()}
async function load(id){
  list=await api.listClasses();
  if(list.length)await open(id||list[0].id);else draw();
}
$("form").onsubmit=e=>{
  e.preventDefault();
  const text=$("input").value.trim();if(!text||!current||myTasks)return;
  const id=current.id;
  const history=chat(id).filter(m=>!m[2]).map(([role,t])=>({role,text:t}));
  const reply=["bot","Thinking...",true];
  chat(id).push(["me",text],reply);$("input").value="";
  if(view!=="Summary")view="Ask"; // on Summary the answer appears on the same page
  draw();toBottom();
  run(async()=>{
    try{
      const r=await api.ask(id,text,history);
      reply[1]=r.answer+(r.sources.length?"\n\nSources:\n"+r.sources.join("\n"):"");reply[2]=false;
    }catch(err){reply[1]="Could not get an answer.";throw err}
    finally{draw();if(!myTasks&&current.id===id)toBottom()}
  });
};
$("input").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("form").requestSubmit()}};
function recordLabel(on){
  $("record").setAttribute("aria-pressed",on);
  $("record").textContent=on?(API_URL?"■ Stop recording":"■ Stop (demo, no audio)"):"● Record class";
}
$("record").onclick=()=>run(async()=>{
  const on=$("record").getAttribute("aria-pressed")==="true";
  if(!API_URL){recordLabel(!on);return}
  if(on){recorder.stop();return}
  const stream=await navigator.mediaDevices.getUserMedia({audio:true});
  const parts=[];recorder=new MediaRecorder(stream,{audioBitsPerSecond:32000});
  recorder.ondataavailable=e=>parts.push(e.data);
  recorder.onstop=()=>{
    stream.getTracks().forEach(t=>t.stop());recordLabel(false);
    $("record").disabled=true;$("status").textContent="Processing recording...";
    run(async()=>{const c=await api.uploadRecording(new Blob(parts,{type:recorder.mimeType}));await load(c.id);idle()}).finally(()=>$("record").disabled=false);
  };
  recorder.start();recordLabel(true);
});
$("menu").onclick=()=>$("app").classList.toggle("open");
$("share").onclick=()=>{
  if(!current||myTasks)return;
  const done=t=>{$("share").textContent=t;setTimeout(()=>$("share").textContent="Copy summary",1500)};
  navigator.clipboard.writeText(current.title+"\n"+current.summary+"\n"+current.tasks.map(t=>"- "+t.title+(t.due?" (due "+t.due+")":"")).join("\n")).then(()=>done("Copied"),()=>done("Copy blocked"));
};
if(!API_URL)$("heading").textContent="My classes (examples)";
$("mytasks").onclick=()=>{$("app").classList.remove("open");run(openMyTasks)};
// Login: only a name and email, remembered in this browser. It is not password protection.
function start(u){
  user=u;
  $("login").hidden=true;$("app").hidden=false;
  $("username").textContent=u.name;$("useremail").textContent=u.email;
  run(()=>load());
}
$("loginform").onsubmit=e=>{
  e.preventDefault();
  const u={name:$("name").value.trim(),email:$("email").value.trim().toLowerCase()};
  if(!u.name){$("name").value="";$("loginform").reportValidity();return}
  try{localStorage.setItem("user",JSON.stringify(u))}catch{}
  start(u);
};
$("logout").onclick=()=>{try{localStorage.removeItem("user")}catch{}location.reload()};
let savedUser=null;
try{savedUser=JSON.parse(localStorage.getItem("user"))}catch{}
if(savedUser&&savedUser.name&&savedUser.email)start(savedUser);else $("login").hidden=false;
