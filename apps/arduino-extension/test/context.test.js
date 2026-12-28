const test = require("node:test");
const assert = require("node:assert/strict");
const {capture, rows, render} = require("../context");
test("no provider never invents a board or build",()=>{
  const c = capture(undefined);
  assert.equal(c.provider_available,false); assert.equal(c.board_fqbn,null);
  assert.equal(c.compilation_summary,null);
});
test("actual API fields map to local evidence only",()=>{
  const c = capture({sketchPath:"/tmp/Foo",fqbn:"arduino:avr:uno",port:{address:"/dev/cu.usbmodem1201"},compileSummary:{buildPath:"/private/cache", executableSectionsSize:[{name:".text",size:42,maxSize:100}], source:"private secret"}},{now:"2026-01-01T00:00:00Z"});
  assert.equal(c.sketch,"Foo");assert.equal(c.board_fqbn,"arduino:avr:uno");
  assert.equal(c.selected_port,"/dev/cu.usbmodem1201");assert.equal(c.compilation_summary.sections[0].size,42);
  assert.ok(!JSON.stringify(c).includes("/private/cache"));assert.ok(!JSON.stringify(c).includes("private secret"));assert.ok(!("success" in c));
});
test("bad provider data and HTML injection remain inert",()=>{
  const c=capture({sketchPath:"/tmp/<script>",fqbn:"x\nmalicious",port:{address:"x".repeat(300)},compileSummary:{executableSectionsSize:[{name:"x",size:-1}]}});
  assert.equal(c.board_fqbn,null);assert.equal(c.selected_port,null);assert.equal(c.compilation_summary,null);
  assert.ok(render(c).includes("&lt;script&gt;"));assert.ok(!render(c).includes("<script>"));
  assert.equal(rows(c).length,7);
});
