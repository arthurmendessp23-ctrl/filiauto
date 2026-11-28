const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const {readFileSync} = require('node:fs');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');

function gateway(restore=false) {
  const input=new EventEmitter();
  const events=[];
  let browser, pulse, clock=1000000;
  class Client extends EventEmitter {
    constructor(){super();browser=this;}
    initialize(){return Promise.resolve();}
    destroy(){return Promise.resolve();}
    getState(){return Promise.resolve(this.transport);}
    async getChats(){
      if(this.catalogueError)throw Error('provider error');
      return [{isGroup:true,id:{_serialized:'123456789@g.us'},name:'Grupo de teste'}];
    }
    async getProfilePicUrl(){return null;}
  }
  const key='a'.repeat(64)+':'+ 'b'.repeat(32);
  runInNewContext(readFileSync(require.resolve('./gateway.cjs'),'utf8'),{
    require:(name)=>({
      'node:fs':{mkdirSync(){},chmodSync(){},existsSync(){return false;}},
      'node:path':require('node:path'),
      'node:readline':{createInterface:()=>input},
      'whatsapp-web.js':{Client,LocalAuth:class{}},
      './sender.cjs':{},
      './pairing.cjs':{phoneOptions:()=>({})},
      'qrcode':{},
    })[name],
    process:{umask(){},stdout:{write:line=>events.push(JSON.parse(line))},stdin:new EventEmitter(),on(){}},
    Date:{now:()=>clock},setTimeout:()=>null,clearTimeout(){},
    setInterval:callback=>{pulse=callback;return {unref(){}};},
  });
  input.emit('line',JSON.stringify({key,revision:'c'.repeat(32),action:'connect',...(restore?{restore:true}:{})}));
  return {events, client:()=>browser, tick:(elapsed)=>{clock+=elapsed;pulse();}};
}

const drain = () => new Promise(resolve=>setImmediate(resolve));

test('saved-session restore reports when WhatsApp asks to link again',async()=>{
  const app=gateway(true);
  await drain();
  app.client().emit('qr','fixture');
  await drain();
  assert.deepEqual(app.events.map(event=>event.state),['link_required']);
});

test('gateway checks transport readiness independently of group inventory',async()=>{
  const app=gateway();
  await drain();
  const client=app.client();
  client.info={wid:{_serialized:'5511000000000@c.us'}};
  client.emit('authenticated');
  assert.equal(app.events.at(-1).state,'syncing');
  client.emit('ready');
  await drain();
  assert.equal(app.events.at(-1).state,'reconnecting');
  client.transport='CONNECTED';
  app.tick(10000);
  await drain();
  assert.equal(app.events.at(-1).state,'connected');
  assert.equal(app.events.at(-1).groups.length,1);
  client.catalogueError=true;
  app.tick(60000);
  await drain();
  assert.equal(app.events.at(-1).state,'connected');
  assert.equal(app.events.at(-1).groups.length,1);
  assert.equal(app.events.at(-1).inventory_error,true);
  app.tick(61000);
  await drain();
  assert.equal(app.events.at(-1).state,'connected');
  assert.equal(app.events.at(-1).groups.length,0);
  client.transport='DISCONNECTED';
  app.tick(10000);
  await drain();
  assert.equal(app.events.at(-1).state,'reconnecting');
});
