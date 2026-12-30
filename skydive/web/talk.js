"use strict";
(() => {
  const md=navigator.mediaDevices, video=$("camera-preview");
  let active=null;
  function status(s){ $("talk-status").textContent=s; }
  function release(stream){ stream?.getTracks().forEach(t=>t.stop()); }

  const chosen={mic:localStorage.getItem("skydive.mic") || "", cam:"off"};
  let scan=0, native=null, retry;
  function deviceState(note=""){
    const names=[];
    for(const [key,title] of [["mic","麦克风"],["cam","摄像头"]]){
      const track=active?.[key]?.getTracks()[0];
      if(track?.readyState==="live")names.push(title+" · "+track.label);
    }
    $("device-state").textContent=[...names,note].filter(Boolean).join(" ｜ ");
  }
  function checkTrack(stream,id){
    const track=stream.getTracks()[0], actual=track.getSettings().deviceId;
    if(id && actual && actual!==id){
      release(stream);
      throw new Error("浏览器打开了其他设备，已拒绝替换");
    }
  }
  async function devices(system=false){
    const generation=++scan;
    const scanNative=system?api("/api/devices").catch(()=>null):null;
    const all=await md.enumerateDevices();
    if(generation!==scan)return;
    const counts=[];
    let missing=false,hidden=false;
    for(const [key,kind,label] of [["mic","audioinput","麦克风"],["cam","videoinput","摄像头"]]){
      const el=$(key),old=chosen[key];
      const options=key==="cam"?[new Option("关闭","off")]:[];
      options.push(new Option("系统默认",""));
      const found=new Set();
      for(const d of all.filter(d=>d.kind===kind)){
        if(!d.deviceId || !d.label)hidden=true;
        if(!d.deviceId || ["communications","default"].includes(d.deviceId) || found.has(d.deviceId))continue;
        found.add(d.deviceId);
        const last=localStorage.getItem("skydive."+key)===d.deviceId;
        options.push(new Option(found.size+". "+(d.label || label)+(last?" · 上次选择":""),d.deviceId));
      }
      counts.push(label+" "+found.size);
      if(old && old!=="off" && !found.has(old)){
        missing=true;
        options.push(new Option("选定设备不可见，请授权或重新连接",old));
      }
      el.replaceChildren(...options);el.value=old;
    }
    $("device-count").textContent="浏览器可选 · "+counts.join(" / ")+"　查看系统列表";
    if(scanNative)native=await scanNative;
    $("native-devices").textContent=native?.video?
      "Windows 视频："+(native.video.join("、")||"无")+"。音频："+(native.audio.join("、")||"无"):
      (native?.error || "点击刷新设备可检查 Windows 列表");
    $("device-tip").textContent=missing||hidden?
      "部分设备未授权或已离线。点击“授权并列出设备”，再从下拉框指定设备。":
      "若系统也缺少设备，换一个 USB 口直连后刷新。虚拟相机不代表外接硬件。";
    if(missing)$("equipment").open=true;
    deviceState();
  }
  const rescan=()=>{clearTimeout(retry);retry=setTimeout(()=>devices(true).catch(e=>toast(e.message)),450);};
  $("grant").onclick=async()=>{
    const errors=[];
    $("grant").disabled=true;
    try{
      for(const [k,t] of [["audio","麦克风"],["video","摄像头"]]){
        if(active?.[k==="audio"?"mic":"cam"])continue;
        let stream;
        try{
          stream=await md.getUserMedia({[k]:true});
          await devices();
        }catch(e){errors.push(t+" "+e.name);}
        finally{release(stream);}
      }
      await devices(true);
      $("equipment").open=true;
      deviceState(errors.join("；")||"授权检查完成，请按名称选择");
    }finally{$("grant").disabled=false;}
  };
  function cancelAudio(c){
    for(const src of c.playing) src.stop();
    c.playing.clear();
    c.end=0;
  }
  function close(c,reason="已结束"){
    if(!c || active!==c)return;
    window.speechSynthesis?.cancel();
    $("task-stop").disabled=true;
    note("已断开。下次开始对话后，明确的电脑指令会自动截图并操作键鼠。");
    active=null; window.inTalk=false;$("screen-once").disabled=true;
    clearInterval(c.interval);
    if(c.ws?.readyState===1)c.ws.send("stop");
    c.ws?.close();
    release(c.mic);release(c.cam);
    cancelAudio(c);c.ctx?.close();
    video.srcObject=null;video.hidden=true;
    $("level").value=0;
    $("snap").disabled=$("continuous").disabled=true;
    $("continuous").checked=false;
    $("talk").textContent="开始对话并允许操作";$("talk").className="start";
    deviceState();status(reason);refreshStatus();
  }
  async function camera(c){
    const v=++c.camVersion;
    release(c.cam);c.cam=null;video.srcObject=null;video.hidden=true;
    $("snap").disabled=$("continuous").disabled=true;
    const id=chosen.cam;
    if(id==="off"){ $("continuous").checked=false;deviceState();return; }
    try {
      const stream=await md.getUserMedia({video:{deviceId:id?{exact:id}:undefined,
        width:{ideal:640},height:{ideal:480},frameRate:{ideal:10}}});
      if(active!==c || v!==c.camVersion){release(stream);return;}
      checkTrack(stream,id);
      c.cam=stream;video.srcObject=stream;video.hidden=false;
      await video.play();
      if(active!==c || v!==c.camVersion)return;
      stream.getVideoTracks()[0].onended=()=>{
        if(active!==c || c.cam!==stream)return;
        c.cam=null;video.hidden=true;video.srcObject=null;
        $("snap").disabled=$("continuous").disabled=true;
        $("continuous").checked=false;
        toast("摄像头已断开，重新连接后请刷新设备");rescan();
      };
      $("snap").disabled=$("continuous").disabled=!c.ready;
      await devices();
    }catch(e){
      if(active===c && v===c.camVersion){
        release(c.cam);c.cam=null;video.hidden=true;video.srcObject=null;deviceState("未连接选定摄像头");
        toast("摄像头无法启用，继续语音对话 "+e.name);
      }
    }
  }
  async function microphone(c){
    const v=++c.micVersion;
    const id=chosen.mic;
    const stream=await md.getUserMedia({audio:{deviceId:id?{exact:id}:undefined,
      channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
    if(active!==c || v!==c.micVersion){release(stream);return;}
    checkTrack(stream,id);
    c.source?.disconnect();release(c.mic);
    c.mic=stream;c.source=c.ctx.createMediaStreamSource(stream);
    stream.getAudioTracks()[0].onended=()=>{if(c.mic===stream)close(c,"麦克风断开");};
    c.source.connect(c.worklet);
    await devices();
  }
  function snapshot(c){
    if(!c?.ready || !c.cam || !video.videoWidth || c.ws.readyState!==1)return;
    const canvas=document.createElement("canvas");
    const scale=Math.min(1,640/Math.max(video.videoWidth,video.videoHeight));
    canvas.width=Math.round(video.videoWidth*scale);
    canvas.height=Math.round(video.videoHeight*scale);
    canvas.getContext("2d").drawImage(video,0,0,canvas.width,canvas.height);
    const cam=c.cam;
    canvas.toBlob(blob=>{
      if(active===c && c.cam===cam && blob && c.ws.readyState===1)c.ws.send(blob);
    },"image/jpeg",.82);
  }
  function capture(c,a){
    if(c!==active)return;
    const rms=Math.sqrt(a.reduce((n,x)=>n+x*x,0)/a.length);
    $("level").value=rms;
    if(!c.ready || c.ws.readyState!==1)return;
    c.pre.push(a); if(c.pre.length>5)c.pre.shift();
    // Follow the ambient floor instead of assuming all USB mics have equal gain.
    c.floor ??= .002;
    const threshold=Math.min(.035,Math.max(.005,c.floor*2.8));
    if(!c.speaking && rms<threshold)c.floor=.97*c.floor+.03*rms;
    c.loud=rms>threshold ? c.loud+1 : 0;
    if(c.loud>=2){
      if(!c.speaking){
        c.speaking=true;c.last=c.pre.slice(0,-1);
        c.cut=c.sent;
        c.muteReply=false;c.hold=[];
        note("听到语音，正在收音…");
        window.speechSynthesis?.cancel();
        cancelAudio(c);
      }
      c.quiet=0;
    }
    if(c.speaking){
      if(++c.quiet>=15 || c.last.length>=600){
        c.speaking=false;
        c.last=[];c.overflow=false;
        note("已说完 · 等待全双工模型判断（操作指令会由模型自己发出）");
        c.pre=[];
      }
    }
    c.pcm.set(a,c.offset);
    c.offset+=a.length;
    if(c.offset===16000){
      if(c.ws.bufferedAmount>512000){close(c,"处理积压，请重试");return;}
      c.ws.send(c.pcm);c.offset=0;c.sent++;
    }
  }
  function reply(c,e){
    if(c!==active)return;
    if(e.kind==="error"){close(c,e.message);return;}
    if(e.kind==="ready"){
      window.speechSynthesis?.getVoices();
      note("已就绪 · 说话时这里应显示「正在收音」，随后显示听写结果和任务状态");
      c.sid=e.sid;c.turn=0;$("task-stop").disabled=false;c.ready=true;$("screen-once").disabled=false;status("聆听中 · 可打断");
      $("snap").disabled=$("continuous").disabled=!c.cam;
      c.interval=setInterval(()=>{if($("continuous").checked)snapshot(c);},5000);
      return;
    }
    if(e.kind==="task"){
      note("全双工模型 → 执行："+(e.text||""));
      log("模型判定执行 · "+(e.text||""));
      if(e.run_id)follow(c,e.run_id,c.turn).catch(err=>log(err.message));
      return;
    }
    if(e.kind==="say"){
      note(e.text||"");
      report(c,e.text||"");
      return;
    }
    if(e.id<c.cut || c.muteReply)return;
    if(c.hold){
      if(c.hold.length<100)c.hold.push(e);
      return;
    }
    if(e.kind==="text"){
      const el=$("spoken");
      el.textContent=(el.textContent+(c.newTurn?"\n":"")+e.text).slice(-1000);
      el.scrollTop=el.scrollHeight;c.newTurn=false;
    }
    if(e.kind==="listen"){c.newTurn=true;return;}
    if(e.kind!=="audio" || !e.audio || c.speaking)return;
    const samples=new Float32Array(Uint8Array.from(atob(e.audio),x=>x.charCodeAt(0)).buffer);
    const buf=c.ctx.createBuffer(1,samples.length,24000);
    buf.copyToChannel(samples,0);
    const src=c.ctx.createBufferSource();src.buffer=buf;src.connect(c.ctx.destination);
    c.playing.add(src);src.onended=()=>c.playing.delete(src);
    c.end=Math.max(c.ctx.currentTime+.02,c.end);
    src.start(c.end);c.end+=buf.duration;
  }
  async function start(){
    const c={playing:new Set(),offset:0,sent:0,cut:0,end:0,loud:0,quiet:0,
      pre:[],last:[],pcm:new Float32Array(16000),camVersion:0,micVersion:0};
    active=c;window.inTalk=true;$("btn-start").disabled=true;
    $("talk").textContent="结束对话";$("talk").className="stop";$("spoken").textContent="";
    try{
      status("正在连接设备…");
      c.ctx=new AudioContext({sampleRate:16000});
      await c.ctx.resume();
      if(c.ctx.sampleRate!==16000)throw Error("浏览器不支持 16 kHz 采集");
      await c.ctx.audioWorklet.addModule("/pcm.js");
      if(active!==c)return;
      c.worklet=new AudioWorkletNode(c.ctx,"skydive-mic");
      c.worklet.port.onmessage=ev=>capture(c,ev.data);
      c.worklet.connect(c.ctx.destination);
      await microphone(c);
      if(active!==c)return;
      await camera(c);
      const {url}=await api("/api/talk");
      if(active!==c)return;
      if(!url)throw Error("未安装 websockets");
      status("正在加载本机 Q3…");
      c.ws=new WebSocket(url);
      c.ws.onmessage=ev=>reply(c,JSON.parse(ev.data));
      c.ws.onclose=()=>close(c,"连接已关闭");
      c.ws.onerror=()=>close(c,"连接失败，请重新开启");
    }catch(e){close(c,e.message);}
  }
  $("talk").onclick=()=>active?close(active):start();
  $("screen-once").onclick=async()=>{
    const c=active;
    if(!c?.ready)return;
    try{
      const image=await createImageBitmap(await (await fetch("/api/preview",{cache:"no-store"})).blob());
      const canvas=document.createElement("canvas");
      const scale=Math.min(1,960/Math.max(image.width,image.height));
      canvas.width=image.width*scale;canvas.height=image.height*scale;
      canvas.getContext("2d").drawImage(image,0,0,canvas.width,canvas.height);
      image.close();
      $("continuous").checked=false;
      canvas.toBlob(blob=>{
        if(active===c && blob && c.ws.readyState===1){
          c.ws.send(blob);toast("已发到本机 Q3，摄像头连续取帧已暂停");
        }
      },"image/jpeg",.78);
    }catch{toast("无法读取桌面");}
  };
  $("snap").onclick=()=>{snapshot(active);toast("画面将随下一段声音发送到本机");};
  $("continuous").onchange=()=>{if($("continuous").checked)snapshot(active);};
  $("mic").onchange=async()=>{
    const old=chosen.mic;
    chosen.mic=$("mic").value;
    try{
      if(active?.worklet)await microphone(active);
      localStorage.setItem("skydive.mic",chosen.mic);
    }catch(e){chosen.mic=old;$("mic").value=old;deviceState("切换麦克风失败 "+e.message);}
  };
  $("cam").onchange=()=>{
    chosen.cam=$("cam").value;
    if(chosen.cam!=="off")localStorage.setItem("skydive.cam",chosen.cam);
    if(active)camera(active);
  };
  $("devices").onclick=async()=>{
    await devices(true);
    $("equipment").open=true;
    if(active && !active.cam && chosen.cam!=="off")await camera(active);
  };
  const note=msg=>{$("handoff-status").textContent=msg;};
  function report(c,text){
    if(c!==active)return;
    const el=$("spoken");
    el.textContent=(el.textContent+"\n[桌面] "+text).slice(-1000);
    el.scrollTop=el.scrollHeight;
    log(text);
    const synth=window.speechSynthesis;
    const voice=synth?.getVoices().find(v=>v.localService && /^zh[-_]CN/i.test(v.lang));
    if(voice && !c.speaking && !c.playing.size){
      const msg=new SpeechSynthesisUtterance(text);
      msg.voice=voice;msg.lang=voice.lang;synth.speak(msg);
    }
  }
  async function follow(c,id,turn){
    c.run=id;
    while(active===c && c.run===id){
      await new Promise(r=>setTimeout(r,600));
      const st=await api("/api/status");
      if(active!==c || st.run_id!==id || c.run!==id)return;
      if(!st.running){
        const text=st.status==="done" && st.detail ? String(st.detail).slice(0,240) :
          ({done:"执行器报告任务完成",stopped:"桌面操作已停止"}[st.status]||"任务未完成，请查看控制台");
        if(c.turn===turn)note(text);
        report(c,text);
        return;
      }
    }
  }
  async function understand(c,frames){
    const turn=++c.turn,held=c.hold;
    const flush=(mute)=>{
      if(held!==c.hold)return;
      c.hold=null;c.muteReply=mute;
      if(!mute)for(const e of held||[])reply(c,e);
    };
    try{
      let body;
      if(frames){
        body=new Int16Array(frames.length*800);
        frames.forEach((a,i)=>a.forEach((x,j)=>body[i*800+j]=Math.max(-32768,Math.min(32767,x*32767))));
        note("正在判断这句话是否需要操作…");
      }
      const data=await api(frames?"/api/understand":"/api/task-stop",{
        method:"POST",headers:{"X-Voice":c.sid,"X-Plan":$("voice-cloud").checked?"auto":"local","X-Turn":String(turn)},body});
      if(active!==c || turn!==c.turn)return;
      flush(data.intent!=="chat");
      if(data.intent==="expired"){note("语句已过期，请重试");return;}
      if(data.intent==="status"){note(data.reply);report(c,data.reply);return;}
      if(data.raw && data.raw!==data.text)log("原话 · "+data.raw+" → 理解 · "+data.text);
      const label={chat:"对话",act:"已提交桌面操作",review:"涉及敏感操作，未自动执行",stop:"已请求停止操作，对话继续"};
      note(label[data.intent]+(data.text?" · "+data.text:""));
      log("听写 · "+(data.text||"未识别")+" → "+label[data.intent]);
      if(data.intent==="act"){
        follow(c,data.run_id,turn).catch(e=>log(e.message));
      }else if(data.intent==="review")report(c,label.review);
      else if(data.intent==="stop"){c.run=null;report(c,label.stop);}
      else if(!data.text)note("没有听清，未操作。请检查麦克风音量。");
      refreshStatus();
    }catch(e){if(active===c && turn===c.turn){flush(false);note(e.message);log(e.message);}}
  }
  $("task-stop").onclick=()=>{if(active?.ready)understand(active,null);};
  $("btn-start").onclick=async()=>{
    const command=$("task").value.trim(),auto=$("auto").checked,dry=$("dry").checked;
    const planner=$("planner").value,brain=$("brain").value;
    if(!command)return toast("请输入任务");
    if(auto && (!dry || planner!=="local") && !confirm((dry?"单步演练":"允许控制键鼠")+
      (planner==="local"?"":"，可能发送任务文字到 DeepSeek")+"？\n"+command))return;
    try{
      await api("/api/start",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({command,auto,dry_run:dry,planner,brain,sid:active?.sid})});
      log("文字任务 · "+command);refreshStatus();
    }catch(e){toast(e.message);}
  };
  $("btn-stop").addEventListener("click",()=>close(active));
  window.addEventListener("pagehide",()=>close(active));
  if(md){
    devices().catch(()=>{});devices(true).catch(()=>{});
    md.addEventListener("devicechange",rescan);
    window.addEventListener("focus",()=>devices().catch(()=>{}));
  }
  else{status("请在本机浏览器打开");$("talk").disabled=true;}
})();
