const $=id=>document.getElementById(id);
let active=null, timer=null;
const api=async(url,opts)=>{const r=await fetch(url,opts);const j=await r.json();if(!r.ok)throw Error(j.error||"Request failed");return j};
function fields(){const op=$("operation").value;$("board-source").hidden=op==="generate";$("move-fields").hidden=op!=="move";$("brief-field").hidden=op!=="generate"}
$("operation").onchange=fields;fields();
function encode(file){return new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>res({name:file.name,data:r.result.split(",")[1]});r.onerror=rej;r.readAsDataURL(file)})}
$("job").onsubmit=async e=>{e.preventDefault();$("error").textContent="";$("submit").disabled=true;
try {const operation=$("operation").value,p={operation,publish_report:$("publish").checked};
if(operation==="generate")p.brief=$("brief").value;else{const fs=[...$("files").files],repo=$("repo").value.trim();if(fs.length&&repo)throw Error("Choose upload or GitHub, not both.");if(repo)p.repo_board=repo;else{if(!fs.length||fs.reduce((n,f)=>n+f.size,0)>6*1024*1024)throw Error("Select PCB files totaling at most 6 MiB.");p.files=await Promise.all(fs.map(encode));}
if(operation==="move")Object.assign(p,{reference:$("ref").value,dx:Number($("dx").value),dy:Number($("dy").value)});}
const {id}=await api("/api/runs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(p)});openRun(id);}
catch(err){$("error").textContent=err.message;$("submit").disabled=false;}};
function node(tag,text,cls){const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el}
function metric(label,value){const e=node("div","","metric");e.append(node("small",label),node("strong",String(value??"—")));return e}
async function refresh(){const id=active;if(!id)return;try{const s=await api("/api/runs/"+id);if(id!==active)return;$("results").hidden=false;$("status").textContent=s.status;$("metrics").replaceChildren(metric("Before findings",s.before_findings),metric("After findings",s.after_findings));$("preview").hidden=!s.board&&!s.artifact;if(!$("preview").hidden&&$("board").getAttribute("src")!=="/api/runs/"+id+"/preview.svg")$("board").src="/api/runs/"+id+"/preview.svg";
$("actions").replaceChildren();if(s.artifact){const a=node("a","Download verified files");a.href="/api/runs/"+id+"/"+s.artifact;$("actions").append(a);}if(s.issue_url){const a=node("a","GitHub report");a.href=s.issue_url;a.target="_blank";a.rel="noopener";$("actions").append(a);}
$("findings").replaceChildren(...(s.findings||[]).map(f=>node("div",f.type+" · "+f.description,"finding")));if(s.error)$("findings").prepend(node("p",s.error));
try{const t=await api("/api/runs/"+id+"/trace.json");if(id===active)$("trace").textContent=t.map(v=>v.time.slice(11,19)+"  "+v.action).join("\n");}catch{}
if(!["queued","running"].includes(s.status)){clearInterval(timer);$("submit").disabled=false;loadHistory();}}
catch(e){$("error").textContent=e.message;}}
function openRun(id){clearInterval(timer);active=id;$("board").removeAttribute("src");$("submit").disabled=true;refresh();timer=setInterval(refresh,1200)}
async function loadHistory(){try{const h=await api("/api/history");$("history").replaceChildren(...h.map(s=>{const b=node("button",s.operation+" · "+s.status+" · "+s.id.slice(0,6),"history-item");b.onclick=()=>openRun(s.id);return b;}));}catch{}}
$("new").onclick=()=>{clearInterval(timer);active=null;$("results").hidden=true;$("submit").disabled=false;$("job").reset();fields()};loadHistory();
