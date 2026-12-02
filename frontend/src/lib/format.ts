export function number(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? "Unavailable" : new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value);
}
export function date(value: string | null | undefined): string {
  if (!value)
    return "Unavailable";
  return new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}
export function humanize(value: string): string { return value.replaceAll("_", " ").replaceAll(".", " · "); }
export function money(value: number | null | undefined): string { return value == null ? "Not estimated" : new Intl.NumberFormat("en", { style: "currency", currency: "USD" }).format(value); }
export function shortHash(value?: string | null): string { return value ? `${value.slice(0, 12)}…${value.slice(-6)}` : "Unavailable"; }
