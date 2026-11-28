"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {PassThrough, Writable} = require("node:stream");
const {rewrite, pipe} = require("./console-links.cjs");

test("staging rewrites only the local action endpoint", () => {
  const input = "Link http://127.0.0.1:19099/emulator/action?oobCode=synthetic";
  assert.equal(rewrite(input, 29099), input.replace(":19099/", ":29099/"));
  assert.equal(rewrite(input, 19099), input);
  assert.equal(rewrite("https://example.test:19099/emulator/action", 29099), "https://example.test:19099/emulator/action");
});
test("invalid public ports fail closed", () => {
  for (const port of [0, 65536, "bad-host", "123\n"]) assert.throws(() => rewrite("", port));
});
test("split output chunks keep action codes intact", async () => {
  const input = new PassThrough();
  let result = "";
  const output = new Writable({write(chunk, _, done) { result += chunk; done(); }});
  pipe(input, output, 29099);
  const ended = new Promise(resolve => input.on("end", resolve));
  input.write("http://127.0.0.1:19");
  input.write("099/emulator/action?oobCode=synthetic\nlast");
  input.end();
  await ended;
  assert.equal(result, "http://127.0.0.1:29099/emulator/action?oobCode=synthetic\nlast");
});
