// Public static beta. Only the current tab holds the visitor's Gemini credential.
window.PrismWeb=(()=>{
  const $=id=>document.getElementById(id)
  let key="",latestUsage=null,active=0
  const open=()=>{
    show("Connect Gemini",'<p>Your browser sends requests directly to Google. The key is held in this tab until cleared or reloaded. Prompts and saved projects stay in browser storage and are sent to Gemini when used. Use a dedicated test key.</p><input id="webKey" autocomplete="off" type="password" aria-label="Gemini API key" placeholder="Paste your Gemini API key"><button id="connectNow">Connect</button><button id="disconnect">Clear key</button><a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Get a Gemini key</a>')
    panel.addEventListener("close",()=>{if($("webKey"))$("webKey").value=""},{once:true})
    $("connectNow").onclick=()=>{
      if(!$("webKey").value.trim())return
      key=$("webKey").value.trim()
      $("webKey").value=""
      panel.close(); refresh();input.focus()
    }
    $("disconnect").onclick=()=>{key="";panel.close();refresh()}
    $("webKey").onkeydown=e=>{if(e.key==="Enter")$("connectNow").click()}
  }
  function liveCall(parts,guide){
    return new Promise((resolve,reject)=>{
      const host="wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
      const ws=new WebSocket(host+"?key="+encodeURIComponent(key))
      ws.binaryType="arraybuffer"
      const send=value=>ws.send(JSON.stringify(value))
      let done=false
      function finish(answer,error){
        if(done)return
        done=true
        clearTimeout(timer)
        ws.close()
        if(error)reject(new Error(error))
        else resolve(answer)
      }
      const timer=setTimeout(()=>finish(null,"Gemini took too long. Try a shorter request."),90000)
      ws.onopen=()=>send({setup:{
        model:"models/gemini-4-live",generationConfig:{responseModalities:["AUDIO"]},
        systemInstruction:{parts:[{text:"Always return the entire answer through submit_answer once. Never speak. Preserve whitespace and symbols. No surrounding fences for source, JSON or diagrams. "+guide}]},
        tools:[{functionDeclarations:[{name:"submit_answer",behavior:"BLOCKING",description:"Deliver the complete answer.",parameters:{type:"OBJECT",properties:{content:{type:"STRING"}},required:["content"]}}]}]
      }})
      ws.onerror=()=>finish(null,"Could not connect to Gemini. Check your key, model access and network.")
      ws.onclose=()=>finish(null,"Live session ended. Verify access to Gemini 4 Live and the project quota.")
      ws.onmessage=e=>{
        try{
          const packet=JSON.parse(typeof e.data==="string"?e.data:new TextDecoder().decode(e.data))
          if(packet.setupComplete)send({clientContent:{turns:[{role:"user",parts}],turnComplete:true}})
          if(packet.usageMetadata?.totalTokenCount)latestUsage=packet.usageMetadata.totalTokenCount
          for(const call of packet.toolCall?.functionCalls||[]){
            if(call.name==="submit_answer"&&typeof call.args?.content==="string"&&call.args.content.trim()){
              send({toolResponse:{functionResponses:[{id:call.id,name:call.name,response:{received:true}}]}})
              finish(call.args.content)
              return
            }
          }
          if(packet.error||packet.goAway||packet.serverContent?.turnComplete)finish(null,"Gemini skipped the answer function. Retry the request.")
        }catch{finish(null,"Unable to read this Live response.")}
      }
    })
  }
  async function render(source){
    if(!window.mermaid)throw Error("Mermaid failed to load.")
    if(source.length>50000||/^\s*(?:---|%%\{|click\b)|<\s*\/?\s*[A-Za-z]|url\s*\(/im.test(source))throw Error("Use plain Mermaid under 50,000 characters.")
    mermaid.initialize({startOnLoad:false,securityLevel:"strict",maxEdges:1500,maxTextSize:50000,flowchart:{htmlLabels:false}})
    const {svg}=await mermaid.render("chart"+crypto.randomUUID().replaceAll("-",""),source)
    return {mermaid:source,svg,cache:"off",sources:[]}
  }
  async function request(url,data){
    if(url==="/sandbox/status")return {configured:!!key}
    if(url==="/stats")return {tpm:65000,used:0,running:active,waiting:0,queued_jobs:0,queue:"Browser",reserved:0,cache_hits:0,cooldown_seconds:0}
    if(url==="/diagrams/render")return render(data.source)
    if(!key)throw Error("Connect your Gemini key first.")
    const messages=data.messages||[...(data.history||[]),{role:"user",content:data.prompt}]
    const turns=[...messages]
    const latest=turns.pop()
    let guide=data.pins||""
    if(data.response_format)guide+="\nReturn raw valid JSON."
    if(data.validate_as)guide+="\nReturn Python source only."
    if(data.kind)guide+="\nReturn Mermaid source starting with "+data.kind+" "+(data.kind==="flowchart"?data.direction:"")
    let left=data.budget-latest.content.length-guide.length
    if(left<0)throw Error("Increase the context budget or shorten the prompt.")
    const recent=[]
    for(const turn of turns.reverse()){
      if(turn.content.length>left)continue
      recent.unshift(turn)
      left-=turn.content.length
    }
    const parts=[]
    if(data.image){
      const img=new Image()
      img.src=data.image;await img.decode()
      const canvas=document.createElement("canvas")
      const scale=Math.min(1,2048/Math.max(img.width,img.height))
      canvas.width=Math.round(img.width*scale);canvas.height=Math.round(img.height*scale)
      const ctx=canvas.getContext("2d")
      ctx.fillStyle="white";ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height)
      parts.push({inlineData:{mimeType:"image/jpeg",data:canvas.toDataURL("image/jpeg",.92).split(",")[1]}})
    }
    parts.push({text:JSON.stringify({recent,request:latest.content})})
    active++;latestUsage=null
    try{
      const content=await liveCall(parts,guide)
      if(data.response_format)JSON.parse(content)
      if(data.kind)return render(content)
      return {choices:[{message:{content}}],usage:{total_tokens:latestUsage},cache:"off",sources:[]}
    }finally{active--}
  }
  window.addEventListener("DOMContentLoaded",()=>{
    const nav=$("dataNav")
    nav.setAttribute('aria-hidden','true')
    $("file").title="Use images, text, CSV and source files."
    $("getBeta").textContent="Windows beta"
    $("getBeta").href="https://github.com/vaibhavkr2008/Prism/releases/tag/v0.1.0-beta.2"
    $("connectKey").onclick=open
    $("dataNav").disabled=true
    $("status").onclick=open
    $("status").title="Set or remove your Gemini key"
    $("details").onclick=()=>show("Run details",row("Provider","Gemini Live · direct")+row("Last reported tokens",latestUsage||"Unavailable")+row("Storage","This browser"))
    $("dataNav").hidden=true
    $("file").accept=$("file").accept.replace(".pdf,","")
    document.querySelector(".quota").hidden=true
    $("settings").onclick=$("preferences").onclick=()=>{
      show("Settings",'<p>Storage is local to this browser. Chats and project files used for requests go directly to Google. Windows includes the local dataset index, PDF reader and quota controls.</p><label>System instructions<textarea id="pins"></textarea></label><button id="applyPrefs">Save settings</button><button id="showKey">Manage Gemini key</button><button id="wipeChat">Delete current chat</button>')
      $("pins").value=prefs.pins
      $("applyPrefs").onclick=()=>{if(containsCredential($("pins").value))return alert("Remove the API key before saving.");prefs.pins=$("pins").value;localStorage.setItem("prefs",JSON.stringify(prefs));panel.close()}
      $("showKey").onclick=()=>{panel.close();open()}
      $("wipeChat").disabled=!current
      $("wipeChat").onclick=()=>{if(busy||!confirm("Delete this chat and its local attachments?"))return
        for(const t of current.turns){files("delete",t.id);files("delete","svg-"+t.id)}
        chats=chats.filter(c=>c!==current);panel.close();openChat(null);save()}
    }

    refresh()
  })
  window.addEventListener("pagehide",()=>{key="";if($("webKey"))$("webKey").value=""})
  return {containsKey:value=>Boolean(key && value.includes(key)),connected:()=>Boolean(key),connect:open,request}
})()
