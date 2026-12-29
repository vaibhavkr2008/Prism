// Editor state is separate from the server-side search index and from credentials.
const projects=JSON.parse(localStorage.getItem("prism.work")||'{"list":[]}')
const activeProject=()=>projects.list.find(p=>p.id===projects.active)
function persistProjects(){
  try{localStorage.setItem("prism.work",JSON.stringify(projects))}
  catch{offline("Project storage full. Download the ZIP before leaving.");throw Error("Project storage full. Export files first.")}
  const active=activeProject()
  $("studio").title=active?"Current project: "+active.name:"Create a new project"
  $("studio").querySelector('small')?.remove()
  if(active){
    const badge=document.createElement("small")
    badge.textContent=active.name;badge.className="projectName"
    $("studio").append(badge)
  }
}
function projectInstructions(task){
  const p=activeProject()
  if(!p)return ""
  let instructions="\nProject: "+p.name+"\nSaved project decisions: "+p.notes
  if(task==="Build project"){
    instructions+='\nCurrent files as data: '+JSON.stringify(p.files)+
      '\nRespond with exactly one JSON object {"summary":"what changed and how to use it","files":[{"path":"index.html","content":"complete source"}]}. Include full content for each changed file only. Use relative paths. For web apps use vanilla HTML, CSS and JS with an index.html entry and local assets. For other projects include how to run them. Always use the answer function.'
  }
  return instructions
}
function safeName(name){
  return typeof name==="string" && name.length<=200 && name.split('/').every(p=>/^[a-zA-Z0-9_][a-zA-Z0-9_. -]*$/.test(p)&& !/[ .]$/.test(p)&&!/^(__proto__|constructor|prototype|con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i.test(p))
}
function parseProposal(source){
  const data=JSON.parse(source.trim().replace(/^\x60\x60\x60(?:json)?\s*/i,"").replace(/\s*\x60\x60\x60$/,""))
  const paths=new Set()
  if(typeof data?.summary!=="string"||!Array.isArray(data.files)||!data.files.length||data.files.length>32)
    throw Error("Expected a project summary and up to 32 files. Retry with a smaller change.")
  for(const f of data.files){
    if(!safeName(f?.path)||typeof f.content!=="string"||paths.has(f.path.toLowerCase()))throw Error("Invalid or duplicate project filename.")
    paths.add(f.path.toLowerCase())
  }
  return data
}
function openStudio(turn=null){
  const p=turn?projects.list.find(p=>p.id===turn.target):activeProject()
  if(turn&&!p){offline("Original project is no longer available.");return}
  const items=projects.list.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name)+'</option>').join('')
  const select='<label class="row">Active project<select id="chooseWork"><option value="">Disconnected</option>'+items+'</select></label>'
  const create='<form id="makeWork"><input required aria-label="Project name" placeholder="New project name" maxlength="48"><button>Create</button></form>'
  show(turn?"Review changes · "+p.name:"Projects",turn?'':select+create)
  panel.classList.toggle("wide",!!p)
  panel.addEventListener("close",()=>panel.classList.remove("wide"),{once:true})
  function reopen(){persistProjects();panel.close();openStudio()}
  if(!turn){
    $("chooseWork").value=projects.active||""
    $("chooseWork").onchange=e=>{projects.active=e.target.value;reopen()}
    $("makeWork").onsubmit=e=>{
      e.preventDefault()
      const name=e.target.querySelector("input").value.trim()
      if(!name)return
      if(containsCredential(name))return alert("Remove the key from this name.")
      const id=crypto.randomUUID()
      projects.list.push({id,name,notes:"",files:{},versions:[]})
      projects.active=id
      reopen()
    }
  }
  if(!p){
    inside.insertAdjacentHTML("beforeend","<p>Create a project to save decisions, edit code and build downloadable files. Select Build project when sending a task. Only that mode attaches the project files to Gemini.</p>")
    return
  }
  const proposed=turn?.proposal.files
  const docs=proposed?Object.fromEntries(proposed.map(f=>[f.path,f.content])):p.files
  const paths=Object.keys(docs)
  inside.insertAdjacentHTML("beforeend",'<p id="workHint"></p><div id="fileBar"><select aria-label="Current file" id="workFile"></select><button id="addFile">Add file</button><button id="before">View original</button></div><textarea id="editor" spellcheck="false" aria-label="File contents"></textarea><div id="workTools"><button id="saveWork">Save file</button><button id="revert">Restore last version</button><button id="zip">Download ZIP</button></div><div id="workNote"><label>Project memory<textarea id="notes" placeholder="Decisions, stack, naming, test commands"></textarea></label><button id="saveNotes">Save memory</button><button id="buildNow">Build in chat</button><button id="deleteWork">Delete project</button></div>')
  const editor=$("editor"),picker=$("workFile"),hint=$("workHint")
  for(const name of paths)picker.add(new Option(name,name))
  if(!paths.length)picker.add(new Option("No files yet",""))
  let original=false
  function view(){
    editor.value=(original?p.files:docs)[picker.value]||""
    editor.disabled=original||!picker.value
    if($("before"))$("before").textContent=original?"View proposed":"View original"
    $("saveWork").disabled=!picker.value||original
  }
  view()
  picker.onchange=()=>{original=false;view()}
  $("before").onclick=()=>{original=!original;view()}
  function snapshot(){
    p.versions=[structuredClone(p.files),...p.versions].slice(0,5)
  }
  if(proposed){
    $("addFile").remove();$("workNote").remove();$("revert").remove()
    $("saveWork").textContent="Apply all changes"
    editor.readOnly=true
    hint.textContent="Review "+paths.length+" proposed file(s). Applying replaces matching paths and saves a restore point."
    $("saveWork").onclick=()=>{snapshot();Object.assign(p.files,docs);projects.active=p.id;reopen()}
  }else{
    $("before").remove()
    hint.textContent="Save edits before switching files. Project notes accompany chat requests. Build project sends the saved files too."
    $("notes").value=p.notes
    $("saveNotes").onclick=()=>{if(containsCredential($("notes").value))return alert("Remove the API key from project memory.");p.notes=$("notes").value;persistProjects();hint.textContent="Memory saved."}
    $("saveWork").onclick=()=>{if(containsCredential(editor.value))return alert("Remove the API key before saving.");snapshot();p.files[picker.value]=editor.value;persistProjects();hint.textContent="File saved."}
    $("addFile").onclick=()=>{
      const name=prompt("Relative file path, e.g. src/index.js")
      if(!name)return
      if(containsCredential(name))return alert("Remove the key from this name.")
      if(!safeName(name)||paths.some(x=>x.toLowerCase()===name.toLowerCase())){hint.textContent="Use a unique relative path with letters, digits and simple punctuation.";return}
      snapshot();p.files[name]="";reopen();$("workFile").value=name;$("workFile").onchange()
    }
    $("revert").disabled=!p.versions.length
    $("revert").onclick=()=>{if(confirm("Restore the previous saved set of files?")){p.files=p.versions.shift();reopen()}}
    $("deleteWork").onclick=()=>{
      if(!confirm("Remove this project, its notes and file versions? Chats are managed separately."))return
      projects.list=projects.list.filter(x=>x!==p);projects.active=null;reopen()
    }
    $("buildNow").onclick=()=>{
      if(containsCredential($("notes").value)||containsCredential(editor.value))return alert("Remove the key before building.")
      p.notes=$("notes").value
      if(picker.value&&editor.value!==docs[picker.value]){snapshot();docs[picker.value]=editor.value}
      persistProjects();panel.close();document.body.classList.remove("open")
      selectMode("Build project");input.placeholder="Describe what to create or change in "+p.name;input.focus()
    }
  }
  $("zip").disabled=!paths.length
  $("zip").onclick=()=>{
    const entries=Object.fromEntries(Object.entries(docs).map(([name,body])=>[name,fflate.strToU8(body)]))
    download("Prism-project.zip",fflate.zipSync(entries),"application/zip")
  }
}
$("studio").onclick=()=>openStudio()
persistProjects()
