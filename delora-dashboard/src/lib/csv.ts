/**
 * A table as a file (N-7): UTF-8, quoted where needed, and safe to open. The rules are those of the
 * API's own exports (delora_api/csv_text.py); a test writes the same file with both.
 */
export type CsvCell = string | number | null | undefined;

/**
 * A spreadsheet reads a cell that starts like this as a formula and may run it. Names in a table
 * come from the nodes, so such text gets an apostrophe in front, which the program shows as text.
 */
const FORMULA = /^[=+\-@\t\r]/;

function cell(value: CsvCell): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return String(value);
  const text = FORMULA.test(value) ? `'${value}` : value;
  return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

/** Numbers keep their full precision; null and undefined are empty cells. */
export function toCsv(header: readonly string[], rows: readonly (readonly CsvCell[])[]): string {
  return [header, ...rows].map((r) => `${r.map(cell).join(",")}\n`).join("");
}

/** Saves text under a name, as the browser saves any download. */
export function downloadText(name: string, text: string, type = "text/csv"): void {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // The browser has taken the file once the click's own task is over.
  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 0);
}
