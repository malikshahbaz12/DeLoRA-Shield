/**
 * ADR-008 guard (I-16 acceptance): no numeric literal is rendered from src/ outside src/test/.
 *
 * Every number on screen must come from an API response. This walks the JSX of every .tsx file in
 * src/ (tests and src/test/ excluded) and fails on:
 *   - JSX text that contains a digit, e.g. <p>Recall 0.94</p>;
 *   - a JSX child expression that is a number or a string/template containing a digit,
 *     e.g. <p>{0.94}</p> or <p>{"94%"}</p>.
 * Names that are labels, not measurements, are allowed: milestones (M1..M7), firewall stages
 * (Stage 0..3), view modes (2D, 3D) and principal-component axes (PC1..PC3).
 *
 * Usage: npm run check:literals
 */
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src");
const ALLOWED = /\b(?:M[1-7]|Stage [0-3]|[23]D|PC[1-3])\b/g;

const hasDigit = (text: string) => /\d/.test(text.replace(ALLOWED, ""));

async function* tsxFiles(dir: string): AsyncGenerator<string> {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (full === path.join(root, "test")) continue;
      yield* tsxFiles(full);
    } else if (entry.name.endsWith(".tsx") && !entry.name.endsWith(".test.tsx")) {
      yield full;
    }
  }
}

export function findLiterals(fileName: string, source: string): string[] {
  const sf = ts.createSourceFile(fileName, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const problems: string[] = [];
  const report = (node: ts.Node, what: string) => {
    const { line, character } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
    problems.push(`${fileName}:${line + 1}:${character + 1} ${what}: ${node.getText(sf).trim()}`);
  };
  const visit = (node: ts.Node) => {
    if (ts.isJsxText(node) && hasDigit(node.text)) report(node, "JSX text with a digit");
    if (ts.isJsxExpression(node) && node.expression !== undefined && ts.isJsxElement(node.parent)) {
      const e = node.expression;
      if (ts.isNumericLiteral(e)) report(node, "numeric literal rendered");
      else if (
        (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) &&
        hasDigit(e.text)
      ) {
        report(node, "string literal with a digit rendered");
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return problems;
}

async function main() {
  const problems: string[] = [];
  let count = 0;
  for await (const file of tsxFiles(root)) {
    count += 1;
    problems.push(
      ...findLiterals(path.relative(process.cwd(), file), await readFile(file, "utf8")),
    );
  }
  if (problems.length > 0) {
    console.error(problems.join("\n"));
    console.error(
      `\n${problems.length} rendered literal(s) found. Numbers must come from the API (ADR-008).`,
    );
    process.exit(1);
  }
  console.log(`check-no-literals: ${count} .tsx files, no rendered numeric literals.`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) void main();
