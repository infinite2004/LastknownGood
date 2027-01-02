const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const os=require("node:os");
const path=require("node:path");
const {makeReceipt,sameContext,classify,saveReceipt}=require("../diagnostic");
const {capture}=require("../context");
const context=capture({sketchPath:"/tmp/Foo",fqbn:"arduino:avr:uno",compileSummary:{buildPath:"/tmp/old-success"}});
test("real host compiler error overrides historical summary without claiming failure or wiring",()=>{
  const r=makeReceipt(context,"fork/exec avr-g++: bad CPU type in executable\nCompilation error: exit status 1");
  assert.equal(r.error_class,"host_architecture");
  assert.ok(!("compilation_summary" in r));
  assert.ok(!("success" in r));
  assert.equal(classify("avrdude: ser_open(): can't open device: Resource busy"),"port_transport");
  assert.equal(classify("fatal error: Wire.h: No such file or directory"),"source_or_library");
  assert.equal(classify("bad CPU type in executable\nerror: expected ';'"),"unknown");
  assert.equal(classify("Sketch uses 123 bytes. Done."),"unknown");
  assert.equal(sameContext(r,{...context,board_fqbn:"esp32:esp32:esp32"}),false);
  assert.throws(()=>makeReceipt(context,"x".repeat(3001)));
  assert.throws(()=>makeReceipt(context,"\x1b[31merror"));
});
test("private receipt atomic save, duplicate and symlink refusal",()=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),"lkg-arduino-test-"));
  try {
    const r=makeReceipt(context,"bad CPU type in executable");
    const name=saveReceipt(r,root);
    const dir=path.join(root,"arduino-inbox");
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(dir,name),"utf8")),r);
    assert.equal(fs.statSync(dir).mode & 0o777,0o700);
    assert.equal(fs.statSync(path.join(dir,name)).mode & 0o777,0o600);
    assert.throws(()=>saveReceipt(r,root));
    fs.rmSync(dir,{recursive:true});
    fs.symlinkSync(root,dir);
    assert.throws(()=>saveReceipt(r,root));
  } finally {fs.rmSync(root,{recursive:true,force:true});}
});
