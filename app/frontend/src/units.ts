/** Quantities are kept in tablets; these only say them in the units people count in. */

export type SaleUnit = "strip" | "tab" | "unit";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** 100 tablets of a 10-tablet strip -> "10 strips"; 103 -> "10 strips + 3 tabs"; a whole item -> "3". */
export function stockLabel(base: number, pack: number): string {
  if (pack <= 1) return String(base);
  const strips = Math.floor(base / pack);
  const rest = base % pack;
  if (strips === 0) return plural(rest, "tab");
  return rest === 0 ? plural(strips, "strip") : `${plural(strips, "strip")} + ${plural(rest, "tab")}`;
}

/** "10 strips = 100 tabs": the count as said and the tablets it makes. */
export function describeQty(qty: number, unit: SaleUnit, pack: number): string {
  if (unit === "strip" && pack > 1) return `${plural(qty, "strip")} = ${plural(qty * pack, "tab")}`;
  if (unit === "tab") return plural(qty, "tab");
  return String(qty);
}

/** Tablets back into a count and unit: whole strips stay strips when the request was in strips. */
export function lineFromBase(base: number, pack: number, preferStrips: boolean): { qty: number; unit: SaleUnit } {
  if (pack <= 1) return { qty: base, unit: "unit" };
  if (preferStrips && base % pack === 0) return { qty: base / pack, unit: "strip" };
  return { qty: base, unit: "tab" };
}
