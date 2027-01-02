import { describe, expect, it } from "vitest";
import { parseArduinoContext, matchesArduinoSketch } from "../arduinoContext";
const record={format:"lkg-arduino-context-v1",origin:"arduino-ide-extension",
  captured_at:"2026-01-01T00:00:00Z",provider_api:"dankeboy36.vscode-arduino-api",
  provider_available:true,sketch:"Foo",sketch_path:"/tmp/Foo",board_fqbn:"arduino:avr:uno",
  selected_port:null,compilation_summary:null,
  scope:"Operator-saved IDE context, not an attested build result. No source contents or build logs captured."};
describe("Arduino context evidence",()=>{
  it("recognizes only the distinct context format",()=>{
    expect(parseArduinoContext(JSON.stringify(record))?.sketch).toBe("Foo");
    expect(parseArduinoContext(JSON.stringify({...record,success:true}))).toBeNull();
    expect(parseArduinoContext(JSON.stringify({...record,provider_available:false}))).toBeNull();
    expect(parseArduinoContext(JSON.stringify({...record,sketch_path:"\u0000"}))).toBeNull();
  });
  it("never treats different linked paths as matches",()=>{
    expect(matchesArduinoSketch("/tmp/Foo/","/tmp/Foo")).toBe(true);
    expect(matchesArduinoSketch("/tmp/Foo","/tmp/Other")).toBe(false);
    expect(matchesArduinoSketch(null,"/tmp/Foo")).toBe(false);
  });
});
