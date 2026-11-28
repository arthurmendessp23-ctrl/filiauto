const {test}=require('node:test');
const assert=require('node:assert/strict');
const {runInNewContext}=require('node:vm');
const {sendOffer,PreflightError,MediaUnconfirmed}=require('./sender.cjs');
function setup(){
 const calls=[];const value={revision:'a'.repeat(32),request_id:'b'.repeat(32)+':'+ 'c'.repeat(32),recipient:'123456789@g.us',message:'Produto R$ 10 https://shopee.com.br/product/1/2'};
 const entry={revision:value.revision,ready:true,client:{getState:async()=> 'CONNECTED',getChatById:async id=>({id:{_serialized:id},isGroup:true}),sendMessage:async(...args)=>{calls.push(args);return {id:{}};}}};
 return {calls,value,entry};
}
function announcements(client, model){
 client.getChatById=async id=>({id:{_serialized:id},isGroup:true,isReadOnly:true});
 client.pupPage={evaluate:async (check,id)=>runInNewContext('('+check.toString()+')(id)',{
  id,window:{require:()=>({Chat:{get:()=>model}})},
 })};
}
test('text dispatch preserves content and rejects duplicate attempt',async()=>{
 const {entry,value,calls}=setup();assert.equal(await sendOffer(entry,value),'sent');
 assert.equal(calls[0][0],value.recipient);assert.equal(calls[0][1],value.message);
 await assert.rejects(sendOffer(entry,value));assert.equal(calls.length,1);
});
test('stale revision, private recipient, read-only group and disconnection cannot send',async()=>{
 for(const mutate of [x=>x.value.revision='d'.repeat(32),x=>x.value.recipient='123456789@c.us',x=>x.entry.client.getState=async()=> 'DISCONNECTED',x=>x.entry.client.getChatById=async id=>({id:{_serialized:id},isGroup:true,isReadOnly:true})]){
  const x=setup();mutate(x);await assert.rejects(sendOffer(x.entry,x.value));assert.equal(x.calls.length,0);
 }
});
test('ambiguous provider exception is never automatically repeated',async()=>{
 const x=setup();let attempts=0;x.entry.client.sendMessage=async()=>{attempts++;throw Error('uncertain')};
 await assert.rejects(sendOffer(x.entry,x.value),error=>!(error instanceof PreflightError));
 await assert.rejects(sendOffer(x.entry,x.value));assert.equal(attempts,1);
});
test('group lookup rejection is distinct from a send with unknown result',async()=>{
 const x=setup();
 x.entry.client.getChatById=async()=>{throw Error('private provider details')};
 await assert.rejects(sendOffer(x.entry,x.value),error=>error instanceof PreflightError&&error.message==='lookup_failed');
 assert.equal(x.calls.length,0);
});
test('admins can post to an announcements-only group',async()=>{
 const {entry,value,calls}=setup();
 announcements(entry.client,{groupMetadata:{announce:true},isReadOnly:false,iAmAdmin:()=>true});
 assert.equal(await sendOffer(entry,value),'sent');
 assert.equal(calls.length,1);
});
test('members without posting rights and read-only chats cannot send',async()=>{
 for(const [isReadOnly,admin] of [[false,false],[true,true]]){
  const {entry,value,calls}=setup();
  announcements(entry.client,{groupMetadata:{announce:true},isReadOnly,iAmAdmin:()=>admin});
  await assert.rejects(sendOffer(entry,value),error=>error instanceof PreflightError&&error.message==='read_only');
  assert.equal(calls.length,0);
 }
});
test('unverified permission never reaches sendMessage',async()=>{
 const {entry,value,calls}=setup();
 announcements(entry.client,{groupMetadata:{announce:true},isReadOnly:false});
 await assert.rejects(sendOffer(entry,value),error=>error instanceof PreflightError&&error.message==='permission_unverified');
 assert.equal(calls.length,0);
});
test('PNG uses caption without mutating commercial message',async()=>{
 const x=setup();x.value.media='iVBORw0KGgoAAA==';x.value.require_media=true;
 x.entry.client.sendMessage=async(...args)=>{x.calls.push(args);return {id:{},type:'image'}};
 class Media{constructor(mime,data){this.mime=mime;this.data=data;}}
 await sendOffer(x.entry,x.value,Media);assert.equal(x.calls[0][1].mime,'image/png');assert.equal(x.calls[0][2].caption,x.value.message);
});
test('required media cannot fall back to text',async()=>{
 for(const media of [null,'not-a-png']){
  const x=setup();Object.assign(x.value,{require_media:true,media});
  await assert.rejects(sendOffer(x.entry,x.value),error=>error instanceof PreflightError&&error.message==='invalid_media');
  assert.equal(x.calls.length,0);
 }
});
test('long caption is sent as a reply linked to the accepted image',async()=>{
 const x=setup();Object.assign(x.value,{require_media:true,media:'iVBORw0KGgoAAA==',message:'produto '.repeat(140)+x.value.message});
 class Media {}
 x.entry.client.sendMessage=async(...args)=>{x.calls.push(args);return {id:{_serialized:'fixture-message'},type:x.calls.length===1?'image':'chat'}};
 assert.equal(await sendOffer(x.entry,x.value,Media),'sent');
 assert.equal(x.calls[1][1],x.value.message);
 assert.equal(x.calls[1][2].quotedMessageId,'fixture-message');
 assert.equal(x.calls[1][2].ignoreQuoteErrors,false);
});
test('media transport failure remains uncertain and sends no text',async()=>{
 const x=setup();Object.assign(x.value,{require_media:true,media:'iVBORw0KGgoAAA=='});
 class Media {}
 x.entry.client.sendMessage=async(...args)=>{x.calls.push(args);throw Error('SDK private diagnostic')};
 await assert.rejects(sendOffer(x.entry,x.value,Media),MediaUnconfirmed);
 await assert.rejects(sendOffer(x.entry,x.value,Media));
 assert.equal(x.calls.length,1);
});
