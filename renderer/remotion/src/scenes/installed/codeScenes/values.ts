/*
 * Where a value is used: for the lines a Code Walkthrough step is about, the
 * places where a name can be read as its value, and where that value stands in
 * the code. The walkthrough flies the value there and puts it in the name's
 * place ("hash(key) % size" reads "hash(7) % 8").
 *
 * It must never show a wrong value, so it follows only what one reading of the
 * text settles: a name assigned one plain literal, once, at the top level, and
 * the arguments of the one call a step can mean. Python, JavaScript and
 * TypeScript only. Anything else stays a name.
 */
import type { Lang } from "./contract";

export type Span = { row: number; c0: number; c1: number };
/** The characters `at` read as `text`, which stands at `src`. */
export type Value = { at: Span; text: string; src: Span };

/** A longer value would push the line it lands in off the picture. */
const MAX_VALUE = 16;
const LITERAL = /^(?:-?\d[\d_.]*|"[^"\\]*"|'[^'\\]*'|True|False|None|true|false|null)$/;
const NAME = "[A-Za-z_$][\\w$]*";

/** The code's lines with the characters of strings and comments blanked. */
export function bare(lines: string[], python: boolean): string[] {
  let quote = "";
  return lines.map((line) => {
    let out = "";
    for (let i = 0; i < line.length; ) {
      if (quote) {
        if (line[i] === "\\") {
          out += "  ".slice(0, line.length - i);
          i += 2;
        } else if (line.startsWith(quote, i)) {
          out += quote;
          i += quote.length;
          quote = "";
        } else {
          out += " ";
          i++;
        }
        continue;
      }
      if (python ? line[i] === "#" : line.startsWith("//", i)) return out.padEnd(line.length);
      const open = python ? /^("""|'''|"|')/.exec(line.slice(i)) : /^["'`]/.exec(line.slice(i));
      if (open) {
        quote = open[0];
        out += quote;
        i += quote.length;
      } else out += line[i++];
    }
    if (quote.length === 1 && quote !== "`") quote = "";
    return out;
  });
}

/** The comma-separated parts from `from` to the bracket that closes, on one line. */
function parts(masked: string, row: number, from: number): { spans: Span[]; end: number } | null {
  const spans: Span[] = [];
  let depth = 0;
  let start = from;
  const add = (to: number) => {
    let a = start;
    let b = to;
    while (a < b && masked[a] === " ") a++;
    while (b > a && masked[b - 1] === " ") b--;
    if (b > a) spans.push({ row, c0: a, c1: b });
  };
  for (let i = from; i < masked.length; i++) {
    const c = masked[i];
    if ("([{".includes(c)) depth++;
    else if (")]}".includes(c)) {
      if (depth === 0) {
        add(i);
        return { spans, end: i };
      }
      depth--;
    } else if (c === "," && depth === 0) {
      add(i);
      start = i + 1;
    }
  }
  return null;
}

/** Whole statements: lines joined until their brackets close, with the way back from a character to its row and column. */
function statementsOf(masked: string[]): { text: string; place: (i: number) => [number, number] }[] {
  const out: { text: string; place: (i: number) => [number, number] }[] = [];
  let from = 0, depth = 0;
  masked.forEach((line, r) => {
    for (const c of line) depth += "([{".includes(c) ? 1 : ")]}".includes(c) ? -1 : 0;
    // a block's own brace stays open to the end of the block: what stands before it is a statement
    if (depth > 0 && !/\{\s*$/.test(line) && r < masked.length - 1) return;
    const lines = masked.slice(from, r + 1), first = from;
    out.push({ text: lines.join("\n"), place: (i) => {
      let k = 0;
      while (i > lines[k].length) i -= lines[k++].length + 1;
      return [first + k, i];
    } });
    from = r + 1;
    depth = 0;
  });
  return out;
}

const ASSIGN = /(?:<<|>>>?|\*\*|\/\/|\?\?|\|\||&&|[-+*/%|&^@:])=(?!=)|(?<![=!<>])=(?![=>])/;

/**
 * Whether a statement may give the name standing at `i` another value. It answers no only for a use that is plainly a read:
 * a name left of an assignment, stepped by ++ or --, bound by a loop, an import, a parameter list, an arrow, a catch or a
 * case, or declared again in any other way is one whose value the text does not settle.
 */
function mayBind(text: string, i: number, length: number, python: boolean): boolean {
  const before = text.slice(0, i), after = text.slice(i + length);
  if (ASSIGN.test(after) || /^\s*(?:\+\+|--)/.test(after) || /(?:\+\+|--)\s*$/.test(before)) return true;
  if (/\b(?:import|global|nonlocal|del|case|class)\b/.test(before) || /\bas\s*\(?[^)]*$/.test(before)) return true;
  if (/\bfor\b(?:(?!\b(?:in|of)\b)[^;])*$/.test(before)) return true;
  if (python) return /\bdef\s+[\w$]+\([^)]*$|\blambda\b[^:]*$/.test(before);
  return after.includes("=>") || /\b(?:function|catch)\b[^)]*$/.test(before)
    || (/^\s*(?:(?:async|static|get|set)\s+)*(?!(?:if|while|for|switch|return)\b)[\w$]+\s*\([^)]*$/.test(before) && /^[^(]*\)\s*(?::[^{]*)?\{/.test(after))
    || /^\s*(?:let|var|const)\s[^=]*$/.test(before);
}

type Fn = { name: string; params: string[]; row: number; body: Span[] };

export function valuesFor(code: string[], lang: Lang, focus: number[], hasOutput = false): Value[] {
  const python = lang === "python";
  if (!python && lang !== "javascript" && lang !== "typescript") return [];
  const masked = bare(code, python);
  const at = (s: Span) => code[s.row].slice(s.c0, s.c1);
  const find = (re: string, row: number) => [...masked[row].matchAll(new RegExp(re, "g"))];
  const rows = code.map((_, i) => i);
  const word = (n: string) => `(?<![\\w$.])${n.replace(/\$/g, "\\$&")}(?![\\w$])`;
  const statements = statementsOf(masked);
  /** The statements that may give a name another value, `from` a row and column on: any use that is not plainly a read counts. */
  const writes = (n: string, from: { row: number; c0: number; to: number } = { row: 0, c0: 0, to: code.length },
    skip: (row: number) => boolean = () => false) => statements.filter((s) =>
    [...s.text.matchAll(new RegExp(word(n), "g"))].some((m) => {
      const [row, col] = s.place(m.index!);
      return (row > from.row || (row === from.row && col >= from.c0)) && row <= from.to && !skip(row) && mayBind(s.text, m.index!, n.length, python);
    })).length;

  // Functions whose parameters are plain names, and where their bodies stand.
  const fns: Fn[] = [];
  for (const r of rows) {
    const m = python
      ? new RegExp(`^def (${NAME})\\(([^)]*)\\).*:|^(${NAME}) = lambda ([^:]*):`).exec(masked[r])
      : new RegExp(`^function (${NAME})\\(([^)]*)\\)[^{]*\\{|^const (${NAME}) = \\(?([^)=]*)\\)? =>`).exec(masked[r]);
    if (!m) continue;
    const params = (m[2] ?? m[4] ?? "").split(",").map((p) => p.replace(/:.*/, "").trim()).filter(Boolean);
    if (params.some((p) => !new RegExp(`^${NAME}$`).test(p)) || (m[2] ?? "").includes("=")) continue;
    const body = [{ row: r, c0: m[0].length, c1: code[r].length }];
    for (let q = r + 1; q < code.length && (/^\s/.test(code[q]) || code[q] === ""); q++) {
      body.push({ row: q, c0: 0, c1: code[q].length });
    }
    fns.push({ name: m[1] ?? m[3], params, row: r, body });
  }
  // Top-level names with one plain value.
  const plain = new Map<string, Span>();
  const assign = new RegExp(python ? `^(${NAME}) = ` : `^(?:const|let|var) (${NAME}) = `);
  for (const r of rows) {
    const m = assign.exec(masked[r]);
    // inside a function that has a parameter of this name, the name is the parameter
    const own = (q: number) => fns.some((f) => f.params.includes(m![1]) && f.body.some((b) => b.row === q));
    if (!m || writes(m[1], undefined, own) !== 1) continue;
    const value = { row: r, c0: m[0].length, c1: masked[r].trimEnd().replace(/;$/, "").length };
    if (LITERAL.test(at(value))) plain.set(m[1], value);
  }

  const inBody = (row: number) => fns.some((f) => f.body.some((b, i) => i > 0 && b.row === row));

  const out: Value[] = [];
  const put = (span: Span, value: Span) => {
    let v = value;
    // Inside an f-string or a template the quotes stay with the source.
    if (/^\$?\{/.test(at(span)) && /^["']/.test(at(value))) v = { ...value, c0: value.c0 + 1, c1: value.c1 - 1 };
    const text = at(v);
    const clash = out.some((o) => o.at.row === span.row && o.at.c0 < span.c1 && span.c0 < o.at.c1);
    if (text && text.length <= MAX_VALUE && !clash) out.push({ at: span, text, src: v });
  };
  /** Every reading of a name inside `where`: in code, and in an f-string's or a template's braces. */
  const reads = (n: string, where: Span): Span[] => {
    const inside = (c0: number, len: number) => c0 >= where.c0 && c0 + len <= where.c1;
    const spans = find(`${word(n)}(?!\\s*(?:=(?!=)|\\(|\\[|\\.))`, where.row)
      .map((m) => ({ row: where.row, c0: m.index!, c1: m.index! + n.length }));
    const line = code[where.row];
    const brace = python ? `{${n}}` : `\${${n}}`;
    for (let c = line.indexOf(brace); c >= 0; c = line.indexOf(brace, c + 1)) {
      if (!python || /(?<!\w)f["']/.test(line.slice(0, c))) spans.push({ row: where.row, c0: c, c1: c + brace.length });
    }
    return spans.filter((s) => inside(s.c0, s.c1 - s.c0));
  };

  const lit = focus.map((n) => n - 1).filter((r) => r >= 0 && r < code.length);
  // A call's arguments, in the body of the function it calls.
  for (const f of fns) {
    const calls = rows.filter((r) => !inBody(r) && r !== f.row)
      .flatMap((r) => find(`${word(f.name)}\\(`, r).map((m) => parts(masked[r], r, m.index! + m[0].length)))
      .filter((p) => p !== null).map((p) => p.spans);
    const here = calls.filter((c) => c.length > 0 && lit.includes(c[0].row));
    const call = here.length === 1 ? here[0] : calls.length === 1 ? calls[0] : null;
    if (!call || call.length !== f.params.length) continue;
    const literal = here.length === 1 && !hasOutput && call.some((a) => LITERAL.test(at(a)));
    f.params.forEach((p, i) => {
      if (writes(p, { ...f.body[0], to: f.body[f.body.length - 1].row }) > 0) return;
      const value = LITERAL.test(at(call[i])) ? call[i] : plain.get(at(call[i]));
      if (!value) return;
      for (const b of f.body) if (lit.includes(b.row) || literal) reads(p, b).forEach((s) => put(s, value));
    });
  }
  for (const r of lit) {
    const own = fns.find((f) => f.body.some((b) => b.row === r));
    const line = { row: r, c0: 0, c1: code[r].length };
    for (const [n, value] of plain) {
      if (value.row >= r || own?.params.includes(n)) continue;
      reads(n, line).forEach((s) => put(s, value));
    }
  }
  return out;
}
