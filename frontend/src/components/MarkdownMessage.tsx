import React from "react";

interface MarkdownMessageProps {
  content: string;
}

const SAFE_URL_RE = /^https?:\/\/[^\s<>"]+$/i;

function isSafeUrl(url: string): boolean {
  return SAFE_URL_RE.test(url.trim());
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

  // Match inline code, bold **...**, italic *...*, or [label](url)
  const tokenRe =
    /(`[^`]+`|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*|\[[^\]\n]+\]\([^)\s]+\))/;

  while (remaining.length > 0) {
    const match = tokenRe.exec(remaining);
    if (!match || match.index === undefined) {
      nodes.push(remaining);
      break;
    }

    if (match.index > 0) {
      nodes.push(remaining.slice(0, match.index));
    }

    const token = match[0];
    const key = `${keyPrefix}_${idx++}`;

    if (token.startsWith("`") && token.endsWith("`") && token.length >= 2) {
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
            {linkMatch[1]}
          </a>
        );
      } else {
        // Unsafe URL schemes (e.g., javascript:, data:) render as plain text
        nodes.push(linkMatch ? linkMatch[1] : token);
      }
    } else {
      nodes.push(token);
    }

    remaining = remaining.slice(match.index + token.length);
  }

  return nodes;
}

interface OrderedItem {
  num: number;
  text: string;
  subItems: string[];
}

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

    // Ordered list block (with optional indented unordered sub-items)
    const olMatch = /^(\d+)\.\s+(.*)$/.exec(line);
    if (olMatch) {
      const startNum = Number(olMatch[1]);
      const items: OrderedItem[] = [];

      while (i < lines.length) {
        const cur = lines[i];
        const m = /^(\d+)\.\s+(.*)$/.exec(cur);
        if (m) {
          items.push({ num: Number(m[1]), text: m[2], subItems: [] });
          i++;
          continue;
        }
        const subM = /^\s+[-*]\s+(.*)$/.exec(cur);
        if (subM && items.length > 0) {
          items[items.length - 1].subItems.push(subM[1]);
          i++;
          continue;
        }
        // Continuation line indented under current ordered item
        if (/^\s{2,}\S/.test(cur) && items.length > 0) {
          items[items.length - 1].text += ` ${cur.trim()}`;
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
          className="list-decimal pl-5 space-y-2 my-1.5"
        >
          {items.map((item, idx) => (
            <li key={`${key}_${idx}`} value={item.num} className="leading-relaxed">
              <span>{renderInline(item.text, `${key}_${idx}`)}</span>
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

    // Unordered list block
    if (/^[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length) {
        const m = /^\s*[-*]\s+(.*)$/.exec(lines[i]);
        if (!m) break;
        items.push(m[1]);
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
      !/^(\d+)\.\s+/.test(lines[i]) &&
      !/^[-*]\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i]);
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
