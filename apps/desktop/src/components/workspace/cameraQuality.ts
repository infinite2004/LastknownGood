export interface CaptureQuality {
  width: number;
  height: number;
  brightness: number;
  contrast: number;
  edgeScore: number;
  acceptable: boolean;
  issues: string[];
}

export async function inspectCircuitPhoto(file: File): Promise<CaptureQuality> {
  const bitmap = await createImageBitmap(file);
  try {
    const maxSample = 320;
    const scale = Math.min(1, maxSample / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("Image quality analysis is unavailable.");
    context.drawImage(bitmap, 0, 0, width, height);
    const pixels = context.getImageData(0, 0, width, height).data;
    const gray = new Float32Array(width * height);
    let sum = 0;
    for (let pixel = 0, index = 0; pixel < pixels.length; pixel += 4, index += 1) {
      const value = 0.2126 * pixels[pixel] + 0.7152 * pixels[pixel + 1] + 0.0722 * pixels[pixel + 2];
      gray[index] = value;
      sum += value;
    }
    const brightness = sum / gray.length;
    let variance = 0;
    for (const value of gray) variance += (value - brightness) ** 2;
    const contrast = Math.sqrt(variance / gray.length);
    let edges = 0;
    let edgeSamples = 0;
    for (let y = 1; y < height; y += 1) {
      for (let x = 1; x < width; x += 1) {
        const index = y * width + x;
        edges += Math.abs(gray[index] - gray[index - 1]) + Math.abs(gray[index] - gray[index - width]);
        edgeSamples += 2;
      }
    }
    const edgeScore = edgeSamples ? edges / edgeSamples : 0;
    const issues: string[] = [];
    if (bitmap.width < 640 || bitmap.height < 480) issues.push("Use a higher-resolution image (at least 640×480).");
    if (brightness < 35) issues.push("The image is too dark; add light without covering the board.");
    if (brightness > 225) issues.push("The image is overexposed; reduce glare or direct light.");
    if (contrast < 18) issues.push("The board and wiring do not stand out clearly from the background.");
    if (edgeScore < 7) issues.push("The image appears blurry; steady the camera and focus on the board.");
    return {
      width: bitmap.width,
      height: bitmap.height,
      brightness,
      contrast,
      edgeScore,
      acceptable: issues.length === 0,
      issues,
    };
  } finally {
    bitmap.close();
  }
}
