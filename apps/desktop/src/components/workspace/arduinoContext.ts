import { z } from "zod";
const text = (max:number)=>z.string().min(1).max(max).refine(s=>!/\p{Cc}/u.test(s));
const schema = z.object({
  format:z.literal("lkg-arduino-context-v1"),
  origin:z.literal("arduino-ide-extension"),
  captured_at:z.string().datetime({offset:true}),
  provider_api:z.literal("dankeboy36.vscode-arduino-api"),
  provider_available:z.literal(true),
  sketch:text(1024), sketch_path:text(1024),
  board_fqbn:text(256).nullable(),
  selected_port:text(256).nullable(),
  compilation_summary:z.object({available:z.literal(true),
    sections:z.array(z.object({name:text(80),size:z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER),
      max_size:z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER).nullable()}).strict()).max(32),
    scope:z.literal("IDE-reported latest summary; not a fresh compile, upload or hardware test.")
  }).strict().nullable(),
  scope:z.literal("Operator-saved IDE context, not an attested build result. No source contents or build logs captured.")
}).strict();
export function parseArduinoContext(raw:string|null|undefined) {
  if (!raw || raw.length>16000) return null;
  try { const parsed=schema.safeParse(JSON.parse(raw)); return parsed.success?parsed.data:null; } catch { return null; }
}
export function matchesArduinoSketch(linked:string|null|undefined,observed:string) {
  // Intentionally lexical: no implicit filesystem authorization or symlink resolution.
  return !!linked && linked.replace(/\/+$/,"")===observed.replace(/\/+$/,"");
}

const diagnosticSchema = z.object({
  format:z.literal("lkg-arduino-diagnostic-v1"), origin:z.literal("arduino-ide-extension"),
  captured_at:z.string().datetime({offset:true}), sketch_path:text(1024),
  board_fqbn:text(256), selected_port:text(256).nullable(),
  output:z.string().min(1).max(3000).refine(s => !!s.trim() && !Array.from(s).some(c => (c.charCodeAt(0)<32 && c!=="\n" && c!=="\t") || c.charCodeAt(0)===127)),
  error_class:z.enum(["host_architecture","source_or_library","port_transport","unknown"]),
  scope:z.literal("Operator-reviewed copied output; not an attested latest Verify, upload or hardware test.")
}).strict();
export function parseArduinoDiagnostic(raw:string|null|undefined) {
  if (!raw || raw.length>12000) return null;
  try { const parsed=diagnosticSchema.safeParse(JSON.parse(raw)); return parsed.success?parsed.data:null; } catch { return null; }
}
