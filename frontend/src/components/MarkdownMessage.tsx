import React from "react";

interface MarkdownMessageProps {
  content: string;
}

const SAFE_URL_RE = /^https?:\/\/[^\s<>"]+$/i;

function isSafeUrl(url: string): boolean {
  return SAFE_URL_RE.test(url.trim());
}

/**
 * Unescape CommonMark backslash-escaped punctuation (e.g., \- or \*)
 * in plain text segments outside inline code spans.
 */
function unescapeMarkdownText(text: string): string {
  return text.replace(/\\([\\`*_{}[\]()#+\-.!|])/g, "$1");
}

/**
 * Render inline Markdown tokens (inline code, bold, italic, safe links)
 * as React nodes without ever using dangerouslySetInnerHTML.
 * Unclosed tokens during SSE streaming degrade gracefully to plain text.
 */
function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  let remaining = text;
  let idx = 0;

  // Match escaped punctuation first, then inline code, bold, italic, or [label](url)
  const tokenRe =
    /(\\[\\`*_{}[\]()#+\-.!|]|`[^`]+`|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*|\[[^\]\n]+\]\([^)\s]+\))/;

  while (remaining.length > 0) {
    const match = tokenRe.exec(remaining);
    if (!match || match.index === undefined) {
      nodes.push(unescapeMarkdownText(remaining));
      break;
    }

    if (match.index > 0) {
      nodes.push(unescapeMarkdownText(remaining.slice(0, match.index)));
    }

    const token = match[0];
    const key = `${keyPrefix}_${idx++}`;

    if (token.startsWith("\\") && token.length === 2) {
      nodes.push(token[1]);
    } else if (token.startsWith("`") && token.endsWith("`") && token.length >= 2) {
      // Preserve literal backslashes inside inline code
      nodes.push(
        <code
          key={key}
          className="font-mono text-xs bg-stone-100 text-[#3B1F5E] px-1.5 py-0.5 rounded border border-stone-200"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**") && token.endsWith("**") && token.length >= 4) {
      nodes.push(
        <strong key={key} className="font-semibold text-stone-900">
          {renderInline(token.slice(2, -2), `${key}_b`)}
        </strong>
      );
    } else if (token.startsWith("*") && token.endsWith("*") && token.length >= 2) {
      nodes.push(
        <em key={key} className="italic">
          {renderInline(token.slice(1, -1), `${key}_i`)}
        </em>
      );
    } else if (token.startsWith("[")) {
      const linkMatch = /^\[([^\]\n]+)\]\(([^)\s]+)\)$/.exec(token);
      if (linkMatch && isSafeUrl(linkMatch[2])) {
        nodes.push(
          <a
            key={key}
            href={linkMatch[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[#3B1F5E] underline hover:text-[#E85D2A]"
          >
            {unescapeMarkdownText(linkMatch[1])}
          </a>
        );
      } else {
        // Unsafe URL schemes (e.g., javascript:, data:) render as plain text
        nodes.push(unescapeMarkdownText(linkMatch ? linkMatch[1] : token));
      }
    } else {
      nodes.push(unescapeMarkdownText(token));
    }

    remaining = remaining.slice(match.index + token.length);
  }

  return nodes;
}

/**
 * Strip a CommonMark hard-line-break trailing backslash (`\` at EOL)
 * while preserving doubled `\\` or inline code backslashes.
 */
function stripTrailingHardBreak(line: string): { text: string; hadBreak: boolean } {
  if (/(?<!\\)\\$/.test(line)) {
    return { text: line.slice(0, -1).trimEnd(), hadBreak: true };
  }
  return { text: line, hadBreak: false };
}

interface OrderedItem {
  num: number;
  lines: string[];
  subItems: string[];
}

const ORDERED_RE = /^(\d+)[.)]\s+(.*)$/;
const UNORDERED_RE = /^\s*(?:\\?[-*])\s+(.*)$/;
const INDENTED_UNORDERED_RE = /^\s+(?:\\?[-*])\s+(.*)$/;

export const MarkdownMessage: React.FC<MarkdownMessageProps> = ({ content }) => {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockIdx = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Skip blank lines
    if (!line.trim()) {
      i++;
      continue;
    }

    // Ordered list block (supports both `1.` and `2)`, plus nested `-` / `\-` sub-items)
    const olMatch = ORDERED_RE.exec(line);
    if (olMatch) {
      const startNum = Number(olMatch[1]);
      const items: OrderedItem[] = [];

      while (i < lines.length) {
        const cur = lines[i];

        // Allow blank lines inside an ordered list if followed by another item or indented sub-item
        if (!cur.trim()) {
          let look = i + 1;
          while (look < lines.length && !lines[look].trim()) {
            look++;
          }
          if (
            look < lines.length &&
            (ORDERED_RE.test(lines[look]) ||
              INDENTED_UNORDERED_RE.test(lines[look]) ||
              (/^\s{2,}\S/.test(lines[look]) && items.length > 0))
          ) {
            i = look;
            continue;
          }
          break;
        }

        const m = ORDERED_RE.exec(cur);
        if (m) {
          const { text } = stripTrailingHardBreak(m[2]);
          items.push({ num: Number(m[1]), lines: [text], subItems: [] });
          i++;
          continue;
        }

        const subM = INDENTED_UNORDERED_RE.exec(cur);
        if (subM && items.length > 0) {
          const { text } = stripTrailingHardBreak(subM[1]);
          items[items.length - 1].subItems.push(text);
          i++;
          continue;
        }

        // Indented continuation line under current ordered item
        if (/^\s{2,}\S/.test(cur) && items.length > 0) {
          const { text } = stripTrailingHardBreak(cur.trim());
          items[items.length - 1].lines.push(text);
          i++;
          continue;
        }

        break;
      }

      const key = `ol_${blockIdx++}`;
      blocks.push(
        <ol
          key={key}
          start={startNum}
          className="list-decimal pl-5 space-y-2.5 my-1.5"
        >
          {items.map((item, idx) => (
            <li key={`${key}_${idx}`} value={item.num} className="leading-relaxed">
              <div>
                {item.lines.map((itemLine, lIdx) => (
                  <React.Fragment key={`${key}_${idx}_l_${lIdx}`}>
                    {lIdx > 0 && <br />}
                    {renderInline(itemLine, `${key}_${idx}_l_${lIdx}`)}
                  </React.Fragment>
                ))}
              </div>
              {item.subItems.length > 0 && (
                <ul className="list-disc pl-5 mt-1 space-y-1 text-stone-700">
                  {item.subItems.map((sub, sIdx) => (
                    <li key={`${key}_${idx}_s_${sIdx}`}>
                      {renderInline(sub, `${key}_${idx}_s_${sIdx}`)}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Top-level unordered list block (supports `-`, `*`, `\-`, `\*`)
    if (UNORDERED_RE.test(line)) {
      const items: string[] = [];
      while (i < lines.length) {
        const m = UNORDERED_RE.exec(lines[i]);
        if (!m) break;
        const { text } = stripTrailingHardBreak(m[1]);
        items.push(text);
        i++;
      }
      const key = `ul_${blockIdx++}`;
      blocks.push(
        <ul key={key} className="list-disc pl-5 space-y-1 my-1.5">
          {items.map((item, idx) => (
            <li key={`${key}_${idx}`} className="leading-relaxed">
              {renderInline(item, `${key}_${idx}`)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Paragraph block (collect consecutive non-blank, non-list lines)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !ORDERED_RE.test(lines[i]) &&
      !UNORDERED_RE.test(lines[i])
    ) {
      const { text } = stripTrailingHardBreak(lines[i]);
      paraLines.push(text);
      i++;
    }

    const key = `p_${blockIdx++}`;
    blocks.push(
      <p key={key} className="leading-relaxed">
        {paraLines.map((pLine, lIdx) => (
          <React.Fragment key={`${key}_${lIdx}`}>
            {lIdx > 0 && <br />}
            {renderInline(pLine, `${key}_${lIdx}`)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return <div className="space-y-2">{blocks}</div>;
};
