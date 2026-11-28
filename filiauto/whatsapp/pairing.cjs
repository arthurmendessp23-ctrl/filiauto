function phoneOptions(number) {
  if (!number) return {};
  // One request per user action. The gateway closes unlinked sessions after 180 s.
  return {pairWithPhoneNumber:{phoneNumber:number,showNotification:true,intervalMs:240_000}};
}

function normalizeCode(raw) {
  if (typeof raw!=='string')return null;
  const code=raw.replace('-', '');
  return /^[A-Z0-9]{8}$/.test(code)?code:null;
}

module.exports={phoneOptions,normalizeCode};
