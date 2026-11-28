const {test}=require('node:test');
const assert=require('node:assert/strict');
const {phoneOptions,normalizeCode}=require('./pairing.cjs');

test('QR remains the default and phone pairing requests one notification',()=>{
  assert.deepEqual(phoneOptions(undefined),{});
  const {pairWithPhoneNumber:options}=phoneOptions('5511912345678');
  assert.equal(options.phoneNumber,'5511912345678');
  assert.equal(options.showNotification,true);
  assert.ok(options.intervalMs>180_000);
});

test('only canonical eight-character codes are exposed',()=>{
  assert.equal(normalizeCode('A1B2-C3D4'),'A1B2C3D4');
  assert.equal(normalizeCode('A1B2C3D4'),'A1B2C3D4');
  for (const value of [null,'not a code','A1B2!C3D4','A1B2C3D4E'])assert.equal(normalizeCode(value),null);
});
