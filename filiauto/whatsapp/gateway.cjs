// Private stdio adapter. Sending requires a backend-authorized, fenced job.
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const {Client, LocalAuth, MessageMedia} = require('whatsapp-web.js');
const {sendOffer,PreflightError,MediaUnconfirmed,checkGroup} = require('./sender.cjs');
const QRCode = require('qrcode');
const {phoneOptions,normalizeCode}=require('./pairing.cjs');
const ROOT = '/data/whatsapp';
process.umask(0o077);
fs.mkdirSync(ROOT, {recursive:true, mode:0o700});
const clients = new Map();
const maxClients = 2; // Technical local pilot capacity, never advertised as a plan quota.
const emit = (key, revision, value) => process.stdout.write(JSON.stringify({key,revision,...value})+'\n');
function valid(command) {
  return command && /^[a-f0-9]{64}:[a-f0-9]{32}$/.test(command.key) && /^[a-f0-9]{32}$/.test(command.revision)
    && ['connect','disconnect','logout','refresh','send','check_groups'].includes(command.action)
    && (command.restore===undefined || (command.action==='connect' && command.restore===true && command.phone_number===undefined))
    && (command.phone_number===undefined || (command.action==='connect' && typeof command.phone_number==='string' && /^[1-9][0-9]{7,14}$/.test(command.phone_number)));
}
function profile(key) {
  const [tenant, id] = key.split(':');
  const target = path.join(ROOT,tenant,id);
  for(const directory of [ROOT,path.join(ROOT,tenant),target]) {
    if(fs.existsSync(directory) && fs.lstatSync(directory).isSymbolicLink()) throw new Error('invalid_path');
    fs.mkdirSync(directory,{recursive:true,mode:0o700});
    fs.chmodSync(directory,0o700);
  }
  return target;
}
async function inventory(entry) {
  if(!entry.ready || entry.stopped || entry.refreshing) return;
  entry.refreshing=true;
  try {
    const chats=await entry.client.getChats();
    if(entry.stopped)return;
    const groups = chats.filter(c=>c.isGroup && /^[0-9-]{5,80}@g\.us$/.test(c.id?._serialized||''))
      .map(c=>({id:c.id._serialized,name:String(c.name||'Grupo sem nome').slice(0,128)}));
    entry.groups=groups.slice(0,500);entry.truncated=groups.length>500;entry.groupsAt=Date.now();entry.inventoryError=false;
    entry.nextInventory=Date.now()+60000;
    void portraits(entry);
  }catch{
    entry.inventoryError=true;
    entry.nextInventory=Date.now()+30000;
  }finally{
    entry.refreshing=false;
    state(entry);
  }
}
async function portraits(entry) {
  if(entry.portraitsBusy || !entry.groups.length || entry.stopped) return;
  entry.portraitsBusy=true;
  const cache=entry.portraits ||= new Map();
  try {
    for(let count=0;count<8 && !entry.stopped;count++){
      const group=entry.groups[(entry.portraitCursor || 0)%entry.groups.length];
      entry.portraitCursor=(entry.portraitCursor || 0)+1;
      if(cache.get(group.id)?.until>Date.now()) continue;
      const url=await entry.client.getProfilePicUrl(group.id).catch(()=>null);
      if(cache.size>=120) cache.delete(cache.keys().next().value);
      cache.set(group.id,{url:typeof url==='string' && url.length<=1400?url:null,until:Date.now()+60*60*1000});
    }
    if(!entry.stopped) state(entry);
  }finally{entry.portraitsBusy=false;}
}
async function number(client) {
  const wid=client.info?.wid?._serialized||'';
  if(/^\d+@c\.us$/.test(wid)) return '+'+wid.split('@')[0];
  const [contact]=await client.getContactLidAndPhone([wid]).catch(()=>[]);
  return /^\d+@c\.us$/.test(contact?.pn||'')?'+'+contact.pn.split('@')[0]:null;
}
function state(entry,value={}) {
  if(entry.stopped)return;
  const photos=Object.fromEntries([...(entry.portraits || [])].filter(([,photo])=>photo.url && photo.until>Date.now()).map(([id,photo])=>[id,photo.url]));
  const status=entry.ready&&Date.now()-(entry.transportAt||0)>=25000?'reconnecting':entry.transportState||'connecting';
  const inventoryFresh=Date.now()-(entry.groupsAt||0)<120000;
  emit(entry.key,entry.revision,{state:status,number:entry.number||null,groups:inventoryFresh?entry.groups:[],photos,truncated:entry.truncated||false,inventory_error:!!entry.inventoryError||!inventoryFresh,...value});
}
async function heartbeat(entry) {
  if(!entry.ready||entry.stopped)return;
  const stalledSince=entry.unavailableSince??entry.pulsingAt;
  if(stalledSince!==undefined && Date.now()-stalledSince>=45000){
    await close(entry.key,entry.revision,false,'error');
    return;
  }
  if(entry.pulsing)return;
  entry.pulsing=true;entry.pulsingAt=Date.now();
  try{
    const current=await entry.client.getState().catch(()=>null);
    entry.transportState=current==='CONNECTED'?'connected':'reconnecting';
    entry.transportAt=Date.now();
    entry.unavailableSince=current==='CONNECTED'?undefined:entry.unavailableSince??entry.transportAt;
    state(entry);
    if(current==='CONNECTED'&&Date.now()>=(entry.nextInventory||0))void inventory(entry);
  }finally{entry.pulsing=false;entry.pulsingAt=undefined;}
}
async function close(key,revision,logout=false,result='disconnected') {
  const entry=clients.get(key);
  if(entry) {
    if(!entry.closing){
      entry.stopped=true;clearTimeout(entry.timeout);
      entry.closing=(async()=>{
        if(logout) await entry.client.logout().catch(()=>{});
        await entry.client.destroy().catch(()=>{});
      })();
    }
    await entry.closing;
    if(clients.get(key)===entry)clients.delete(key);
  }
  if(logout) {
    const directory=profile(key); // Validated own profile only; never resolves a legacy path.
    fs.rmSync(directory,{recursive:true,force:true});
  }
  if(result)emit(key,revision,{state:result,groups:[],number:null});
}
async function connect(command) {
  const previous=clients.get(command.key);
  if(previous?.revision===command.revision) return;
  if(previous && previous.revision!==command.previous_revision)return;
  if(previous) await close(command.key,previous.revision,false,null);
  if(clients.size>=maxClients) return emit(command.key,command.revision,{state:'capacity',groups:[],number:null});
  const phone=command.phone_number;
  const client=new Client({authStrategy:new LocalAuth({dataPath:profile(command.key),clientId:'filiauto'}),
    ...phoneOptions(phone),
    webVersionCache:{type:'none'},takeoverOnConflict:false,qrMaxRetries:8,
    puppeteer:{headless:true,executablePath:'/usr/bin/chromium',args:['--no-sandbox','--disable-setuid-sandbox','--disable-dev-shm-usage']}});
  const entry={client,key:command.key,revision:command.revision,groups:[],ready:false,stopped:false};
  clients.set(command.key,entry);
  entry.timeout=setTimeout(()=>{if(!entry.ready)void close(entry.key,entry.revision,false,'timeout');},180000);
  client.on('qr',async qr=>{
    if(entry.stopped||phone)return;
    if(command.restore){await close(entry.key,entry.revision,false,'link_required');return;}
    try {const png=await QRCode.toDataURL(qr,{width:320,margin:2});if(!entry.stopped)state(entry,{state:'qr',qr:png});}
    catch {state(entry,{state:'error'});}
  });
  client.on('code',raw=>{
    if(entry.stopped||entry.authenticated||!phone||entry.codeIssued)return;
    const code=normalizeCode(raw);
    if(code){entry.codeIssued=true;state(entry,{state:'pairing',pairing_code:code});}
  });
  client.on('authenticated',()=>{entry.authenticated=true;state(entry,{state:'syncing'});});
  client.on('loading_screen',()=>{if(!phone||entry.authenticated)state(entry,{state:'syncing'});});
  client.on('ready',async()=>{
    if(entry.stopped||entry.ready||entry.verifying)return;
    entry.verifying=true;
    entry.number=await number(client).catch(()=>null);
    if(entry.stopped)return;
    if(phone&&entry.number!=='+'+phone){
      await close(entry.key,entry.revision,false,'auth_failure');return;
    }
    entry.ready=true;clearTimeout(entry.timeout);
    await heartbeat(entry);
  });
  client.on('auth_failure',()=>{if(!entry.stopped)void close(entry.key,entry.revision,false,command.restore?'link_required':'auth_failure');});
  client.on('disconnected',()=>{if(!entry.stopped)void close(entry.key,entry.revision);});
  // No incoming messages, group joins, anti-detection flags or account takeover.
  void client.initialize().catch(()=>{if(!entry.stopped)void close(entry.key,entry.revision,false,'error');});
}
const pending=new Map();
async function command(value) {
  if(!valid(value))return;
  if(value.action==='check_groups'){
    const entry=clients.get(value.key);
    if(entry?.transportState!=='connected'||entry.stopped||entry.probing||entry.revision!==value.revision||!Array.isArray(value.groups))return;
    entry.probing=true;
    try{
      for(const recipient of value.groups.slice(0,10)){
        if(entry.stopped||!entry.groups.some(group=>group.id===recipient))continue;
        let result='ready';
        try{await checkGroup(entry,recipient);}
        catch(error){result=error instanceof PreflightError?error.message:'lookup_failed';}
        if(!entry.stopped)emit(entry.key,entry.revision,{group_probe:true,recipient,result});
      }
    }finally{
      entry.probing=false;
    }
    return;
  }
  if(value.action==='send'){
    if(!/^[a-f0-9]{32}:[a-f0-9]{32}$/.test(value.request_id||''))return;
    let state='unknown',reason;
    try{state=await sendOffer(clients.get(value.key),value,MessageMedia);}
    catch(error){
      if(error instanceof PreflightError){state='rejected';reason=error.message;}
      else if(error instanceof MediaUnconfirmed)reason='media_send_unconfirmed';
    }
    emit(value.key,value.revision,{request_id:value.request_id,state,reason});return;
  }
  if(value.action==='connect')return connect(value);
  if(value.action==='disconnect'||value.action==='logout'){
    const current=clients.get(value.key);
    if(current && current.revision!==value.previous_revision && current.revision!==value.revision)return;
    return close(value.key,value.revision,value.action==='logout');
  }
  const entry=clients.get(value.key);
  if(entry && entry.revision===value.revision && entry.transportState==='connected')void inventory(entry);
}
readline.createInterface({input:process.stdin,terminal:false}).on('line',line=>{
  if(line.length>7_000_000)return;
  let value;try{value=JSON.parse(line);}catch{return;}
  if(!valid(value))return;
  if(value.action==='check_groups'){void command(value).catch(()=>{});return;}
  const next=(pending.get(value.key)||Promise.resolve()).then(()=>command(value)).catch(()=>emit(value.key,value.revision,{state:'error',groups:[],number:null}));
  pending.set(value.key,next);void next.finally(()=>{if(pending.get(value.key)===next)pending.delete(value.key);});
});
setInterval(()=>{for(const entry of clients.values())void heartbeat(entry);},10000).unref();
let shuttingDown=false;
async function shutdown(){
  if(shuttingDown)return;
  shuttingDown=true;
  await Promise.all([...clients.values()].map(e=>close(e.key,e.revision,false,null)));
  process.exit(0);
}
process.on('SIGTERM',()=>void shutdown());process.on('SIGINT',()=>void shutdown());
process.stdin.on('end',()=>void shutdown());
