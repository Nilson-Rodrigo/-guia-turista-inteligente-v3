import React from "react";

function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_)/g);

  return parts.map((part, index) => {
    if (
      (part.startsWith("**") && part.endsWith("**")) ||
      (part.startsWith("__") && part.endsWith("__"))
    ) {
      return (
        <strong key={index}>
          <bdi dir="auto">{part.slice(2, -2)}</bdi>
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={index}>{part.slice(1, -1)}</code>;
    }
    if (
      (part.startsWith("*") && part.endsWith("*")) ||
      (part.startsWith("_") && part.endsWith("_"))
    ) {
      return (
        <em key={index}>
          <bdi dir="auto">{part.slice(1, -1)}</bdi>
        </em>
      );
    }
    return <bdi key={index} dir="auto">{part}</bdi>;
  });
}

function isListItem(line) {
  return /^\s*(?:[-*+]\s+|\d+[.)]\s+)/.test(line);
}

function GeminiMarkdown({ content, language = "pt" }) {
  if (!content) return null;

  const direction = language === "ar" ? "rtl" : "auto";
  const lines = content.replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let paragraph = [];
  let index = 0;
  let blockId = 0;

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(
        <p key={`p-${blockId++}`}>{renderInline(paragraph.join(" "))}</p>,
      );
      paragraph = [];
    }
  };

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      flushParagraph();
      index += 1;
      continue;
    }

    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    if (heading) {
      flushParagraph();
      const level = heading[1].length;
      const Heading = `h${level}`;
      blocks.push(
        <Heading key={`h-${blockId++}`}>
          {renderInline(heading[2])}
        </Heading>,
      );
      index += 1;
      continue;
    }

    if (isListItem(line)) {
      flushParagraph();
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const List = ordered ? "ol" : "ul";
      const items = [];
      while (index < lines.length && isListItem(lines[index])) {
        items.push(
          <li key={`li-${index}`}>
            {renderInline(
              lines[index].replace(/^\s*(?:[-*+]\s+|\d+[.)]\s+)/, ""),
            )}
          </li>,
        );
        index += 1;
      }
      blocks.push(<List key={`list-${blockId++}`}>{items}</List>);
      continue;
    }

    paragraph.push(line.trim());
    index += 1;
  }
  flushParagraph();

  return (
    <div className="gemini-markdown" dir={direction}>
      {blocks}
    </div>
  );
}

export default GeminiMarkdown;
