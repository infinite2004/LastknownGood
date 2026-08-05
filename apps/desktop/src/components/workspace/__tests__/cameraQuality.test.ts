import { afterEach, describe, expect, it, vi } from "vitest";
import { inspectCircuitPhoto } from "../cameraQuality";

function installImageMocks(pixel: (x: number, y: number) => number, width = 800, height = 600) {
  const close = vi.fn();
  vi.stubGlobal("createImageBitmap", vi.fn(() => Promise.resolve({ width, height, close })));
  const originalCreateElement = document.createElement.bind(document);
  vi.spyOn(document, "createElement").mockImplementation((tagName: string) => {
    if (tagName !== "canvas") return originalCreateElement(tagName);
    const canvas = {
      width: 0,
      height: 0,
      getContext: () => ({
        drawImage: vi.fn(),
        getImageData: (_x: number, _y: number, sampledWidth: number, sampledHeight: number) => {
          const data = new Uint8ClampedArray(sampledWidth * sampledHeight * 4);
          for (let y = 0; y < sampledHeight; y += 1) {
            for (let x = 0; x < sampledWidth; x += 1) {
              const offset = (y * sampledWidth + x) * 4;
              const value = pixel(x, y);
              data[offset] = value;
              data[offset + 1] = value;
              data[offset + 2] = value;
              data[offset + 3] = 255;
            }
          }
          return { data };
        },
      }),
    };
    return canvas as unknown as HTMLCanvasElement;
  });
  return close;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("inspectCircuitPhoto", () => {
  it("accepts a sharp, well-lit, high-contrast circuit image", async () => {
    const close = installImageMocks((x, y) => ((x + y) % 2 === 0 ? 45 : 210));
    const result = await inspectCircuitPhoto(new File(["image"], "board.jpg", { type: "image/jpeg" }));
    expect(result.acceptable).toBe(true);
    expect(result.issues).toEqual([]);
    expect(close).toHaveBeenCalledOnce();
  });

  it("rejects a dark, blurry, low-resolution image with actionable guidance", async () => {
    installImageMocks(() => 10, 320, 240);
    const result = await inspectCircuitPhoto(new File(["image"], "bad.jpg", { type: "image/jpeg" }));
    expect(result.acceptable).toBe(false);
    expect(result.issues).toEqual(expect.arrayContaining([
      expect.stringContaining("higher-resolution"),
      expect.stringContaining("too dark"),
      expect.stringContaining("blurry"),
    ]));
  });
});
