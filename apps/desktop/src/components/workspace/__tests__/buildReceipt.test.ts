import { describe, expect, it } from "vitest";
import { parseBuildReceipt } from "../buildReceipt";
const fixture = {
  format: "lkg-external-build-receipt-v1", recorded_at: "2026-12-28T07:24:43.961701+00:00",
  tool: "arduino-cli", tool_version: "1.6.0", board_fqbn: "arduino:avr:uno",
  platform_version: "1.8.8", sketch: "Example.ino", source_sha256: "a".repeat(64), source_scope: "sketch-tree",
  exit_code: 1, success: false, error_class: "host_toolchain_architecture", error: "Host compiler architecture",
  upload_performed: false, physical_test_performed: false,
};
describe("untrusted external build receipts", () => {
  it("recognizes a reported architecture failure and legacy receipt", () => {
    expect(parseBuildReceipt(JSON.stringify(fixture))?.error_class).toBe("host_toolchain_architecture");
    const legacy = {...fixture, source_scope: undefined};
    expect(parseBuildReceipt(JSON.stringify({...legacy, format: "lkg-external-build-receipt-v0"}))).not.toBeNull();
  });
  it("rejects malformed, contradictory or physical-success claims", () => {
    for (const changed of [
      { success: true }, { exit_code: 0, error_class: "none" }, { upload_performed: true },
      { physical_test_performed: true }, { source_sha256: "invalid" }, { source_scope: "sketch-file" },
      { sketch: "../../secret.ino" }, { unrelated: "arbitrary data" },
    ]) expect(parseBuildReceipt(JSON.stringify({...fixture, ...changed}))).toBeNull();
    expect(parseBuildReceipt("not json")).toBeNull();
    expect(parseBuildReceipt(JSON.stringify({...fixture, error: "x".repeat(2001)}))).toBeNull();
  });
  it("accepts bounded complete v2 file manifests and refuses duplicate or traversal paths",()=>{
    const v2={...fixture,format:"lkg-external-build-receipt-v2",source_files:[{relative_path:"Example.ino",sha256:"a".repeat(64),bytes:30}]};
    expect(parseBuildReceipt(JSON.stringify(v2))?.source_files).toHaveLength(1);
    expect(parseBuildReceipt(JSON.stringify({...v2,source_files:[...v2.source_files,...v2.source_files]}))).toBeNull();
    expect(parseBuildReceipt(JSON.stringify({...v2,source_files:[{relative_path:"../Example.ino",sha256:"a".repeat(64),bytes:30}]}))).toBeNull();
  });
  it("accepts a reported successful compile without inferring upload", () => {
    expect(parseBuildReceipt(JSON.stringify({...fixture, success:true, exit_code:0, error_class:"none", error:""}))?.physical_test_performed).toBe(false);
  });
});
