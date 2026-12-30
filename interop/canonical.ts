// Canonical JSON shared by model checks: keys sorted by UTF-8 bytes.
export function canonicalJson(v: any): string {
  if (Array.isArray(v)) return "[" + v.map(canonicalJson).join(",") + "]";
  if (v === null || typeof v !== "object") return JSON.stringify(v);
  const keys = Object.keys(v).sort((a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)));
  return "{" + keys.map((k) => JSON.stringify(k) + ":" + canonicalJson(v[k])).join(",") + "}";
}
