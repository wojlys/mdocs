"""Heading-aware Markdown and paragraph-based text chunking."""
import re

HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")


def split_text(text: str, max_chars: int, markdown: bool = False) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    headings: list[tuple[int, str]] = []
    lines: list[str] = []
    fence = None

    def flush() -> None:
        body = "\n".join(lines).strip()
        if body:
            sections.append((" / ".join(h for _, h in headings), body))
        lines.clear()

    for line in text.splitlines():
        stripped = line.lstrip()
        if markdown and stripped.startswith(("```", "~~~")):
            marker = stripped[0]
            if fence == marker:
                fence = None
            elif fence is None:
                fence = marker
            lines.append(line)
            continue
        match = HEADING.match(line) if markdown and fence is None else None
        if match:
            flush()
            level = len(match[1])
            headings[:] = [(n, h) for n, h in headings if n < level]
            headings.append((level, match[2]))
            lines.append(line)
        else:
            lines.append(line)
    flush()

    result = []
    for heading, body in sections:
        rest = body
        while len(rest) > max_chars:
            cut = max(rest.rfind("\n\n", 0, max_chars + 1),
                      rest.rfind("\n", 0, max_chars + 1))
            if cut < max_chars // 2:
                cut = rest.rfind(" ", 0, max_chars + 1)
            if cut < max_chars // 2:
                cut = max_chars
            piece = rest[:cut].strip()
            if piece:
                result.append((heading, piece))
            rest = rest[cut:].lstrip()
        if rest:
            result.append((heading, rest))
    return result
