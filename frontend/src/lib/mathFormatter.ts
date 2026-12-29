/**
 * Universal Math and Markdown Normalizer for EduRAG Scholar.
 * Transforms raw LLM output, raw LaTeX delimiters, unwrapped LaTeX commands,
 * backtick-wrapped formulas, and unclosed mermaid blocks into cleanly
 * structured markdown for remark-math & rehype-katex.
 */

export function normalizeMathAndMarkdown(raw: string): string {
  if (!raw) return "";

  let text = raw.replace(/\r\n/g, "\n");

  // 1. Protect fenced code blocks (```...```) so we never corrupt code or mermaid
  const codeBlocks: string[] = [];
  text = text.replace(/```[\s\S]*?```/g, (match) => {
    const idx = codeBlocks.length;
    codeBlocks.push(match);
    return `\uE000CODEBLOCK_${idx}\uE000`;
  });

  // 2. Unwrap accidental backtick-wrapped LaTeX formulas:
  //    e.g. `$\frac{a}{b}$` or `$$x^2$$` or `T_{exec} = IC \times CPI`
  text = text.replace(/`(\$\$?[^`\n]+\$\$?)`/g, "$1");
  text = text.replace(
    /`([^`\n]*\\(?:frac|times|div|cdot|sum|prod|int|iint|iiint|oint|lim|partial|nabla|sqrt|log|ln|exp|sin|cos|tan|csc|sec|cot|arcsin|arccos|arctan|sinh|cosh|tanh|binom|approx|equiv|leq?|geq?|neq?|rightarrow|Rightarrow|leftarrow|leftrightarrow|to|mapsto|iff|implies|forall|exists|in|notin|subset|cup|cap|emptyset|overline|underline|text|mathrm|mathbf|mathbb|mathcal|left|right|alpha|beta|gamma|delta|theta|lambda|mu|sigma|omega|infty)[^`\n]*)`/g,
    (_m, inner: string) => `$${inner.trim()}$`
  );

  // 3. Convert LaTeX display math delimiters: \[ ... \] and \\[ ... \\] -> $$ ... $$
  text = text.replace(/\\{1,2}\[([\s\S]*?)\\{1,2}\]/g, (_m, expr: string) => {
    return `\n\n$$\n${expr.trim()}\n$$\n\n`;
  });

  // 3b. Convert unescaped [ ... ] blocks that clearly contain LaTeX math (e.g. [ i = j \mod m ])
  text = text.replace(
    /\[\s*([^\[\]\n]*?(?:\\(?:frac|mod|pmod|bmod|times|div|cdot|sum|prod|int|iint|oint|lim|partial|nabla|sqrt|log|ln|exp|sin|cos|tan|binom|mathbb|mathcal|left|right|approx|equiv|leq?|geq?|neq?|rightarrow|Rightarrow|to|infty)|_\{[^}]+\}|\^\{[^}]+\})[^\[\]\n]*?)\s*\]/g,
    (_m, expr: string) => `\n\n$$\n${expr.trim()}\n$$\n\n`
  );

  // 4. Convert LaTeX inline math delimiters: \( ... \) and \\( ... \\) -> $...$
  text = text.replace(/\\{1,2}\(([\s\S]*?)\\{1,2}\)/g, (_m, expr: string) => {
    return `$${expr.trim()}$`;
  });

  // 4b. Convert unescaped ( ... ) expressions containing LaTeX commands or braced sub/superscripts (e.g. (m = 2^{14}) or (i = j \mod m))
  text = text.replace(
    /\(\s*([^()\n]*?(?:\\(?:frac|mod|pmod|bmod|times|div|cdot|sum|prod|int|iint|oint|lim|partial|nabla|sqrt|log|ln|exp|sin|cos|tan|binom|mathbb|mathcal|left|right|approx|equiv|leq?|geq?|neq?|rightarrow|Rightarrow|to|infty)|_\{[^}]+\}|\^\{[^}]+\})[^()\n]*?)\s*\)/g,
    (_m, expr: string) => `$${expr.trim()}$`
  );

  // 5. Wrap standalone LaTeX environments in display math $$ if not already inside $$
  const environments = [
    "aligned",
    "align\\*",
    "align",
    "matrix",
    "pmatrix",
    "bmatrix",
    "vmatrix",
    "cases",
    "equation\\*",
    "equation",
  ];

  for (const env of environments) {
    const regex = new RegExp(
      `(?<!\\$\\$\\s*)(\\\\begin\\{${env}\\}[\\s\\S]*?\\\\end\\{${env}\\})(?!\\s*\\$\\$)`,
      "g"
    );
    text = text.replace(regex, (_m, block: string) => `\n\n$$\n${block.trim()}\n$$\n\n`);
  }

  // 6. Promote inline $$...$$ on a line with text into proper block $$\n...\n$$
  text = text.replace(/\$\$([\s\S]*?)\$\$/g, (_m, expr: string) => {
    const trimmed = expr.trim();
    if (!trimmed) return "";
    return `\n\n$$\n${trimmed}\n$$\n\n`;
  });

  // 7. Auto-wrap unwrapped LaTeX expressions in prose (outside $...$, $$...$$, and inline `code`)
  //    Supports 1 level of nested braces like \frac{T_{old}}{T_{new}} and avoids swallowing prose words.
  const segments = text.split(/(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$|`[^`\n]+`)/g);
  const braced = "\\{(?:[^{}]|\\{[^{}]*\\})*\\}";
  const subOrSup = `(?:_(?:${braced}|[A-Za-z0-9]+)|\\^(?:${braced}|[A-Za-z0-9]+))`;
  const latexCmd = `\\\\(?:frac${braced}${braced}|binom${braced}${braced}|sqrt(?:\\[[^\\]]*\\])?${braced}|(?:overline|underline|text|mathrm|mathbf|mathbb|mathcal|hat|bar|vec|dot|ddot|tilde)${braced}|(?:sum|prod|int|iint|iiint|oint|lim|limsup|liminf)${subOrSup}*|(?:log|ln|exp|sin|cos|tan|csc|sec|cot|arcsin|arccos|arctan|sinh|cosh|tanh|det)(?:_${braced}|_[A-Za-z0-9]+)?|partial|nabla|left|right|mod|pmod|bmod|times|div|cdot|pm|mp|approx|equiv|leq?|geq?|neq?|rightarrow|Rightarrow|leftarrow|leftrightarrow|to|mapsto|iff|implies|forall|exists|in|notin|subset|subseteq|cup|cap|emptyset|cdots|ldots|dots|alpha|beta|gamma|delta|epsilon|theta|lambda|mu|pi|rho|sigma|tau|phi|omega|infty|Delta|Sigma|Omega)`;
  const subSup = subOrSup;
  const mathAtom = `(?:${latexCmd}|[A-Za-z0-9]+${subSup}+|\\b[A-Z]{1,5}\\b|\\b[a-z]\\b|[0-9]+(?:\\.[0-9]+)?)`;
  const mathTerm = `(?:${mathAtom}|\\([^()\\n]*${latexCmd}[^()\\n]*\\))`;
  const mathOp = `(?:=|\\+|-|\\*|/|${latexCmd})`;
  const unwrappedLatexRegex = new RegExp(
    `(?:${mathTerm}(?:\\s*${mathOp}\\s*${mathTerm})*\\s*)?${latexCmd}(?:\\s*(?:${mathOp}\\s*)?${mathTerm})*`,
    "g"
  );

  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    if (
      !seg ||
      seg.startsWith("$") ||
      seg.startsWith("`") ||
      seg.includes("\uE000CODEBLOCK_")
    ) {
      continue;
    }
    // Wrap bare exponents like 2^14, 2^24, x^2 outside math blocks first
    let updated = seg.replace(/\b([A-Za-z0-9]+)\^(\{[^}]+\}|[A-Za-z0-9]+)\b/g, (_m, base: string, exp: string) => {
      const cleanExp = exp.startsWith("{") ? exp : `{${exp}}`;
      return `$${base}^${cleanExp}$`;
    });

    // Wrap plain-text log2(...) as $\log_2(\text{...})$
    updated = updated.replace(/\blog2\(([^()\n]+)\)/g, (_m, arg: string) => {
      return `$\\log_2(\\text{${arg.trim()}})$`;
    });

    // Wrap any remaining unwrapped LaTeX commands without touching newly created $...$ spans
    const subSegs = updated.split(/(\$[^$\n]+?\$)/g);
    for (let j = 0; j < subSegs.length; j++) {
      if (!subSegs[j] || subSegs[j].startsWith("$")) continue;
      subSegs[j] = subSegs[j].replace(unwrappedLatexRegex, (match: string) => {
        const trimmed = match.trim();
        if (!trimmed) return match;
        const leadingSpace = match.startsWith(" ") ? " " : "";
        const trailingSpace = match.endsWith(" ") ? " " : "";
        return `${leadingSpace}$${trimmed}$${trailingSpace}`;
      });
    }
    segments[i] = subSegs.join("");
  }
  text = segments.join("");

  // 8. Clean up spaces and fix accidentally double-escaped LaTeX commands inside math delimiters
  text = text.replace(/\$\$([\s\S]*?)\$\$/g, (_m, expr: string) => {
    const fixed = expr.replace(/\\\\(?=[A-Za-z]+)/g, "\\").trim();
    return fixed ? `$$\n${fixed}\n$$` : "";
  });

  //    (remark-math requires no leading/trailing spaces inside single-$ delimiters)
  text = text.replace(/(?<!\$)\$(?!\$)([^\n$]+?)(?<!\$)\$(?!\$)/g, (_m, expr: string) => {
    const fixed = expr.replace(/\\\\(?=[A-Za-z]+)/g, "\\");
    const trimmed = fixed.trim();
    if (!trimmed) return "";
    // Avoid turning currency like "$50 and $100" into math if it starts with a digit and has spaces/words
    if (/^\d[\d,.]*\s+[a-zA-Z]/.test(trimmed)) {
      return `$${fixed}$`;
    }
    return `$${trimmed}$`;
  });

  // 9. Collapse excessive blank lines around display math blocks
  text = text.replace(/\n{3,}/g, "\n\n");

  // 10. Wrap unwrapped Mermaid diagram blocks
  const mermaidKeywords = [
    "flowchart TD",
    "flowchart LR",
    "flowchart TB",
    "flowchart RL",
    "graph TD",
    "graph LR",
    "graph TB",
    "sequenceDiagram",
    "classDiagram",
    "erDiagram",
    "stateDiagram-v2",
    "stateDiagram",
  ];

  for (const kw of mermaidKeywords) {
    if (text.includes(kw)) {
      const regex = new RegExp(
        `(^|\\n)(${kw}[\\s\\S]*?)(?=\\n\\s*\\n\\s*\\d|\\n\\s*\\n\\s*#|\\n\\s*\\n\\s*[A-Z]|$)`,
        "g"
      );
      text = text.replace(regex, "$1```mermaid\n$2\n```\n");
    }
  }

  // 11. Restore protected fenced code blocks
  text = text.replace(/\uE000CODEBLOCK_(\d+)\uE000/g, (_m, idxStr: string) => {
    return codeBlocks[Number(idxStr)] ?? "";
  });

  return text;
}
