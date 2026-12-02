import ts from "typescript";
import { readdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

function jsxText(value) {
  const lines = value.split(/\r\n|\n|\r/);
  let output = "";
  const lastNonEmpty = lines.findLastIndex(line => /[^ \t]/.test(line));
  lines.forEach((line, index) => {
    let text = line.replaceAll("\t", " ");
    if (index !== 0) text = text.replace(/^ +/, "");
    if (index !== lines.length - 1) text = text.replace(/ +$/, "");
    if (text) output += text + (index !== lastNonEmpty ? " " : "");
  });
  return output;
}

async function formatFile(filename) {
  let source = await readFile(filename, "utf8");
  const file = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, filename.endsWith("tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const edits = [];
  function visit(node) {
    if (ts.isJsxText(node)) {
      const text = jsxText(node.getFullText(file));
      edits.push({ start: node.pos, end: node.end, text: text ? `{${JSON.stringify(text)}}\n` : "\n" });
      return;
    }
    if (ts.isJsxOpeningElement(node) || ts.isJsxClosingElement(node) || ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningFragment(node) || ts.isJsxClosingFragment(node)) edits.push({ start: node.end, end: node.end, text: "\n" });
    if (ts.isJsxExpression(node) && (ts.isJsxElement(node.parent) || ts.isJsxFragment(node.parent))) edits.push({ start: node.end, end: node.end, text: "\n" });
    ts.forEachChild(node, visit);
  }
  visit(file);
  edits.sort((first, second) => second.start - first.start || second.end - first.end).forEach(edit => { source = source.slice(0, edit.start) + edit.text + source.slice(edit.end); });
  const expanded = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, filename.endsWith("tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  function expandLiterals(node) {
    if (ts.isArrayLiteralExpression(node) && node.elements.length > 2 || ts.isObjectLiteralExpression(node) && node.properties.length > 2) ts.setEmitFlags(node, ts.EmitFlags.MultiLine);
    ts.forEachChild(node, expandLiterals);
  }
  expandLiterals(expanded);
  source = ts.createPrinter({ newLine: ts.NewLineKind.LineFeed, removeComments: false }).printFile(expanded);
  const host = {
    getScriptFileNames: () => [filename], getScriptVersion: () => "1", getScriptSnapshot: name => name === filename ? ts.ScriptSnapshot.fromString(source) : undefined,
    getCurrentDirectory: () => process.cwd(), getCompilationSettings: () => ({ jsx: ts.JsxEmit.Preserve }), getDefaultLibFileName: () => "lib.d.ts",
    fileExists: ts.sys.fileExists, readFile: ts.sys.readFile, readDirectory: ts.sys.readDirectory,
  };
  const service = ts.createLanguageService(host);
  const formatting = service.getFormattingEditsForDocument(filename, { indentSize: 2, tabSize: 2, newLineCharacter: "\n", convertTabsToSpaces: true, insertSpaceAfterCommaDelimiter: true, insertSpaceAfterSemicolonInForStatements: true, insertSpaceBeforeAndAfterBinaryOperators: true, insertSpaceAfterKeywordsInControlFlowStatements: true, insertSpaceAfterFunctionKeywordForAnonymousFunctions: true, insertSpaceAfterOpeningAndBeforeClosingNonemptyBraces: true });
  formatting.sort((first, second) => second.span.start - first.span.start).forEach(edit => { source = source.slice(0, edit.span.start) + edit.newText + source.slice(edit.span.start + edit.span.length); });
  service.dispose();
  await writeFile(filename, source.replace(/\n\s*\n\s*\n/g, "\n\n"));
}

async function walk(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const filename = path.join(directory, entry.name);
    if (entry.isDirectory()) await walk(filename);
    else if (/\.tsx?$/.test(entry.name)) await formatFile(filename);
  }
}
await walk(path.resolve("src"));
console.log("Formatted TypeScript and JSX while preserving rendered text.");
