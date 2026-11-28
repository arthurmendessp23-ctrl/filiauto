"use strict";

// The emulator registry knows the container port, not the host's Compose mapping.
// Translate only its local action URL in console output; never consume the action.
function rewrite(line, port) {
  if (!/^\d{1,5}$/.test(String(port)) || String(port).trim() !== String(port) || Number(port) < 1 || Number(port) > 65535) {
    throw new Error("Porta pública de autenticação inválida.");
  }
  return line.replaceAll(/http:\/\/(?:127\.0\.0\.1|localhost|0\.0\.0\.0):19099\/emulator\/action/g,
    "http://127.0.0.1:" + port + "/emulator/action");
}

function pipe(input, output, port) {
  rewrite("", port);
  let pending = "";
  input.setEncoding("utf8");
  input.on("data", chunk => {
    pending += chunk;
    const lines = pending.split("\n");
    pending = lines.pop();
    for (const line of lines) output.write(rewrite(line, port) + "\n");
  });
  input.on("end", () => { if (pending) output.write(rewrite(pending, port)); });
}

module.exports = {rewrite, pipe};
