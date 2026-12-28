import { z } from "zod";

const sha256 = z.string().regex(/^[a-f0-9]{64}$/);
const receiptSchema = z.object({
  format: z.enum(["lkg-external-build-receipt-v0", "lkg-external-build-receipt-v1"]),
  recorded_at: z.string().datetime({ offset: true }),
  tool: z.literal("arduino-cli"),
  tool_version: z.string().regex(/^[A-Za-z0-9.+-]{1,80}$/),
  board_fqbn: z.string().regex(/^[A-Za-z0-9_.:-]{3,160}$/).refine(value => value.split(":").length >= 3),
  platform_version: z.string().regex(/^[A-Za-z0-9.+-]{1,80}$/).nullable(),
  sketch: z.string().min(1).max(160).refine(value => !/[\\/]/.test(value) && Array.from(value).every(char => char.charCodeAt(0) >= 32)),
  source_sha256: sha256,
  source_scope: z.enum(["sketch-file", "sketch-tree"]).optional(),
  exit_code: z.number().int().min(-255).max(255),
  success: z.boolean(),
  error_class: z.enum(["none", "host_toolchain_architecture", "build_failed", "source_changed", "tool_timeout", "tool_output_invalid"]),
  error: z.string().max(2000),
  upload_performed: z.literal(false),
  physical_test_performed: z.literal(false),
}).strict().superRefine((value, ctx) => {
  if (value.success !== (value.error_class === "none") || (value.success && value.exit_code !== 0)) {
    ctx.addIssue({ code: "custom", message: "Contradictory build outcome" });
  }
  if ((value.success && value.error !== "") || (!value.success && !value.error.trim()) ||
      (["build_failed", "host_toolchain_architecture"].includes(value.error_class) && value.exit_code === 0)) {
    ctx.addIssue({ code: "custom", message: "Inconsistent error details" });
  }
  if (value.format === "lkg-external-build-receipt-v1" && value.source_scope !== "sketch-tree") {
    ctx.addIssue({ code: "custom", message: "Missing sketch-tree fingerprint scope" });
  }
  if (value.format === "lkg-external-build-receipt-v0" && value.source_scope && value.source_scope !== "sketch-file") {
    ctx.addIssue({ code: "custom", message: "Invalid legacy fingerprint scope" });
  }
});

export type BuildReceipt = z.infer<typeof receiptSchema>;

export function parseBuildReceipt(text: string | null | undefined): BuildReceipt | null {
  if (!text || text.length > 16000) return null;
  try {
    const result = receiptSchema.safeParse(JSON.parse(text));
    return result.success ? result.data : null;
  } catch { return null; }
}
