const cache = new Map<string, string>();

/** Read a CSS custom property from :root (cached). Scene code uses this instead of raw hex. */
export function readToken(name: string): string {
  const hit = cache.get(name);
  if (hit) return hit;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  if (v) cache.set(name, v);
  return v || "#ffffff";
}

export const HUE_COUNT = 6;
export const hueToken = (hueIndex: number) => readToken(`--hue-${((hueIndex % HUE_COUNT) + HUE_COUNT) % HUE_COUNT}`);
