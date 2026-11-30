/**
 * MIA chat formatting: turns the light markdown the model writes (### headings, * / - / 1. lists,
 * **bold**, *italics*, --- dividers, > quotes, [links](https://...)) into clean HTML, so buyers never
 * see raw #, * or --- symbols. Every character is HTML-escaped first; only http(s) links become <a>.
 * Used by app.js (window.MIAFormat) and by tests/test_chat_format.py (Node, module.exports).
 */
(function (root) {
  "use strict";

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  /** One line of text -> safe inline HTML. `cite(num)` returns the HTML for a [num] citation. */
  function inline(text, cite) {
    let s = escapeHtml(text);
    const links = [];
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
      links.push(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
      return `\u0000${links.length - 1}\u0000`;
    });
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*\*(.+?)\*\*\*/g, "<strong><em>$1</em></strong>");
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/__(.+?)__/g, "<strong>$1</strong>");
    s = s.replace(/(^|[\s(])\*(?![\s*])([^*]+?)\*(?=[\s).,;:!?]|$)/g, "$1<em>$2</em>");
    s = s.replace(/(^|[\s(])_(?![\s_])([^_]+?)_(?=[\s).,;:!?]|$)/g, "$1<em>$2</em>");
    s = s.replace(/\*\*/g, "");                                   // unmatched bold markers
    if (cite) s = s.replace(/\[(\d+)\]/g, (_, num) => cite(num));
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => links[Number(i)]);
  }

  /** A whole answer -> HTML blocks (paragraphs, headings, nested lists, dividers, quotes). */
  function render(text, cite) {
    const lines = String(text ?? "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    const stack = [];                                             // open lists: {type, indent}
    let para = [];
    const closeOne = () => out.push(stack.pop().type === "ol" ? "</li></ol>" : "</li></ul>");
    const closeLists = (toIndent = -1) => { while (stack.length && stack[stack.length - 1].indent > toIndent) closeOne(); };
    const flushPara = () => {
      if (para.length) out.push(`<p>${para.map((l) => inline(l, cite)).join("<br/>")}</p>`);
      para = [];
    };

    for (const rawLine of lines) {
      const line = rawLine.replace(/\s+$/, "");
      if (!line.trim()) { flushPara(); closeLists(); continue; }

      const heading = line.match(/^\s*#{1,6}\s+(.*?)\s*#*$/);
      if (heading) {
        flushPara(); closeLists();
        out.push(`<h4 class="msg-heading">${inline(heading[1], cite)}</h4>`);
        continue;
      }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
        flushPara(); closeLists();
        out.push('<hr class="msg-rule"/>');
        continue;
      }
      const item = line.match(/^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/);
      if (item) {
        flushPara();
        const indent = Math.min(Math.floor(item[1].replace(/\t/g, "    ").length / 2), 3);
        const type = /\d/.test(item[2]) ? "ol" : "ul";
        closeLists(indent);
        const top = stack[stack.length - 1];
        if (top && top.indent === indent && top.type === type) {
          out.push("</li><li>");
        } else {
          if (top && top.indent === indent) closeOne();       // same level, other list type
          const start = type === "ol" ? parseInt(item[2], 10) : 1;
          out.push(type === "ol" ? `<ol${start > 1 ? ` start="${start}"` : ""}><li>` : "<ul><li>");
          stack.push({ type, indent });
        }
        out.push(inline(item[3], cite));
        continue;
      }
      const quote = line.match(/^\s*>\s?(.*)$/);
      if (quote) {
        flushPara(); closeLists();
        out.push(`<blockquote class="msg-quote">${inline(quote[1], cite)}</blockquote>`);
        continue;
      }
      if (stack.length && /^\s+\S/.test(rawLine)) {               // indented continuation of a list item
        out.push(`<br/>${inline(line.trim(), cite)}`);
        continue;
      }
      closeLists();
      para.push(line.trim());
    }
    flushPara();
    closeLists();
    return out.join("");
  }

  const api = { render, inline, escapeHtml };
  root.MIAFormat = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
