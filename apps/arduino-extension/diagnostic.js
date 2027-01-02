"use strict";
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const crypto = require("node:crypto");
const MAX = 3000;
const scope = "Operator-reviewed copied output; not an attested latest Verify, upload or hardware test.";
const descriptions = {
  host_architecture: ["Host compiler architecture", "Check compiler executable architecture and host compatibility before changing wiring."],
  source_or_library: ["Source or library diagnostic", "Inspect the reported compiler error and dependency selection; do not change wiring based on this log."],
  port_transport: ["Serial or transport diagnostic", "Check port selection, competing serial monitors and cable; this does not establish a circuit fault."],
  unknown: ["Unclassified output", "Review the full Arduino Output and reproduce Verify explicitly. No hardware conclusion."]
};
function classify(output) {
  const categories = [];
  if (/bad CPU type in executable|exec format error|cannot execute binary file/i.test(output)) categories.push("host_architecture");
  if (/fatal error:.*no such file or directory|undefined reference to|error: (?:expected|was not declared|invalid conversion|no matching function|redefinition)/i.test(output)) categories.push("source_or_library");
  if (/avrdude:.*(?:ser_open|can't open device)|could not open port|resource busy|serial port.*(?:busy|denied|not found)/i.test(output)) categories.push("port_transport");
  return categories.length === 1 ? categories[0] : "unknown";
}
function makeReceipt(current, raw, now = new Date().toISOString()) {
  if (!current.provider_available || !current.sketch_path || !path.isAbsolute(current.sketch_path) || !current.board_fqbn) throw Error("Select a sketch and board in Arduino first.");
  if (typeof raw !== "string" || !raw.trim() || raw.length > MAX || Buffer.byteLength(raw, "utf8") > 12000 || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(raw)) throw Error("Copy a nonempty text log of at most 3,000 characters, without terminal control codes.");
  const output = raw.replace(/\r\n?/g, "\n");
  return {format:"lkg-arduino-diagnostic-v1", origin:"arduino-ide-extension", captured_at:now, sketch_path:current.sketch_path.replace(/\/+$/,""), board_fqbn:current.board_fqbn, selected_port:current.selected_port,
    output, error_class:classify(output), scope};
}
function sameContext(receipt, current) {
  return current.provider_available && receipt.sketch_path === current.sketch_path?.replace(/\/+$/,"") && receipt.board_fqbn === current.board_fqbn && receipt.selected_port === current.selected_port;
}
function digest(value) { return crypto.createHash("sha256").update(value).digest("hex"); }
function inboxRoot() {
  // No access to the desktop launch token, user DB or source files.
  if (process.platform !== "darwin") throw Error("Automatic local handoff is currently supported on macOS only.");
  return path.join(os.homedir(), "Library", "Application Support", "LastKnownGood");
}
function saveReceipt(receipt, root = inboxRoot()) {
  const parent = fs.lstatSync(root);
  if (!parent.isDirectory() || parent.isSymbolicLink() || parent.uid !== process.getuid()) throw Error("Open the local LastKnownGood desktop first.");
  const base = path.join(root,"arduino-inbox");
  try { fs.mkdirSync(base,{mode:0o700}); } catch(e) { if(e.code !== "EEXIST") throw e; }
  const st = fs.lstatSync(base);
  if (!st.isDirectory() || st.isSymbolicLink() || st.uid !== process.getuid() || (st.mode & 0o077)) throw Error("Private handoff directory is unavailable.");
  const bytes = Buffer.from(JSON.stringify(receipt),"utf8");
  const name = digest(receipt.sketch_path) + "-" + digest(bytes) + ".json";
  const out = path.join(base,name);
  if (fs.existsSync(out)) throw Error("This exact receipt was already saved. Open LastKnownGood to import it.");
  if (fs.readdirSync(base).length >= 64) throw Error("Arduino inbox is full; review saved receipts before adding more.");
  const temp = path.join(base, "." + crypto.randomUUID() + ".pending");
  try {
    const fd = fs.openSync(temp, "wx", 0o600);
    try { fs.writeFileSync(fd,bytes); fs.fsyncSync(fd); } finally {fs.closeSync(fd);}
    fs.linkSync(temp,out);
  } finally { try {fs.unlinkSync(temp);} catch(e) {if(e.code !== "ENOENT") throw e;} }
  return name;
}
module.exports={makeReceipt,sameContext,classify,descriptions,saveReceipt,scope};
