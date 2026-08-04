import { describe, expect, it } from "vitest";
import { formatDiffValue } from "../format";

describe("formatDiffValue", () => {
  it("renders scalars as themselves", () => {
    expect(formatDiffValue("GPIO4")).toBe("GPIO4");
    expect(formatDiffValue(115200)).toBe("115200");
    expect(formatDiffValue(true)).toBe("true");
    expect(formatDiffValue(false)).toBe("false");
    expect(formatDiffValue(0)).toBe("0");
  });

  it("shows an em dash for absent values", () => {
    expect(formatDiffValue(null)).toBe("—");
    expect(formatDiffValue(undefined)).toBe("—");
  });

  it("distinguishes an empty string from an absent value", () => {
    expect(formatDiffValue("")).toBe("(empty)");
  });

  it("never renders an object as [object Object]", () => {
    // The defect this guards: a nested diff value used to stringify to
    // "[object Object]", making the checkpoint compare screen useless.
    expect(formatDiffValue({ port: "/dev/ttyUSB0", baud_rate: 115200 })).toBe(
      '{"port":"/dev/ttyUSB0","baud_rate":115200}',
    );
    expect(formatDiffValue(["GPIO4", "GPIO5"])).toBe('["GPIO4","GPIO5"]');
    expect(formatDiffValue({})).toBe("{}");
  });

  it("survives a value that cannot be serialised", () => {
    const circular: Record<string, unknown> = {};
    circular.self = circular;
    expect(formatDiffValue(circular)).toBe("(unrenderable value)");
  });
});
