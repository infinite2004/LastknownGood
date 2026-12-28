const test = require("node:test");
const assert = require("node:assert/strict");
const Module = require("node:module");
test("extension reads IDE changes; command saves only after explicit file selection", async()=>{
  const commands = new Map(), listeners = new Map(), writes = [];
  const api = {sketchPath:"/tmp/Foo",fqbn:"arduino:avr:uno",port:{address:"/dev/cu.test"},onDidChange:key=>fn=>{listeners.set(key,fn);return {dispose(){}};}};
  const status = {show(){},dispose(){}};
  let tree, panel, destination;
  class EventEmitter {event=()=>({dispose(){}});fire(){}dispose(){}}
  const fake = {
    EventEmitter,StatusBarAlignment:{Left:0},ViewColumn:{Beside:2},
    TreeItem:class{constructor(label){this.label=label}},
    extensions:{getExtension:id=>id==="dankeboy36.vscode-arduino-api"?{activate:async()=>api}:undefined},
    commands:{registerCommand:(name,cb)=>{commands.set(name,cb);return {dispose(){}}}},
    window:{
      createStatusBarItem:()=>status,
      registerTreeDataProvider:(_id,t)=>{tree=t;return {dispose(){}}},
      createWebviewPanel:(_id,_title,_col,opts)=>{assert.equal(opts.enableScripts,false);panel={webview:{html:""},onDidDispose(){},reveal(){},dispose(){}};return panel},
      showSaveDialog:async()=>destination,showInformationMessage:async()=>{},showWarningMessage:async()=>{},showErrorMessage:async()=>{}
    },
    workspace:{fs:{writeFile:async(uri,bytes)=>writes.push({uri,body:JSON.parse(bytes.toString())})}}
  };
  const load=Module._load;
  Module._load=function(name,...args){return name==="vscode"?fake:load.call(this,name,...args);};
  try{
    const ctx={subscriptions:[]};
    await require("../extension").activate(ctx);
    assert.equal(writes.length,0);
    assert.equal(tree.getChildren().find(row=>row.name==="Board").value,"arduino:avr:uno");
    commands.get("lastknowngood.openBench")();
    assert.match(panel.webview.html,/arduino:avr:uno/);
    api.fqbn="esp32:esp32:esp32c3";listeners.get("fqbn")();
    assert.match(panel.webview.html,/esp32:esp32:esp32c3/);
    await commands.get("lastknowngood.exportContext")();assert.equal(writes.length,0);
    destination={scheme:"file",fsPath:"/tmp/checked.json"};
    await commands.get("lastknowngood.exportContext")();
    assert.equal(writes.length,1);assert.equal(writes[0].body.board_fqbn,"esp32:esp32:esp32c3");
    assert.equal(writes[0].body.origin,"arduino-ide-extension");
    assert.equal(writes[0].body.compilation_summary,null);
    api.sketchPath=undefined;await commands.get("lastknowngood.exportContext")();assert.equal(writes.length,1);
  }finally{Module._load=load;}
});
