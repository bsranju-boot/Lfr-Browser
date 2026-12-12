"""One-click Page-to-Markdown offline archiver powered by readability-lxml."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from markdownify import markdownify as html_to_markdown
from readability import Document

_FILENAME_CLEAN_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _slugify(text: str, max_len: int = 64) -> str:
    slug = _FILENAME_CLEAN_RE.sub("-", text.strip()).strip("-._")
    return (slug[:max_len] or "archived-page").lower()


def extract_readable_markdown(html: str, url: str = "", title_hint: str = "") -> tuple[str, str]:
    """Extract main readable content from HTML and convert it to Markdown with frontmatter.

    Returns:
        Tuple of (resolved_title, full_markdown_document).
    """
    doc = Document(html)
    extracted_title = (doc.short_title() or doc.title() or title_hint or url or "Untitled").strip()
    summary_html = doc.summary(html_partial=True)

    # Strip leftover script/style tags before Markdown conversion.
    soup = BeautifulSoup(summary_html, "lxml")
    for tag in soup(["script", "style", "noscript", "iframe"]):
        tag.decompose()

    body_md = html_to_markdown(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["script", "style"],
    )
    body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()

    archived_at = datetime.now(timezone.utc).isoformat()
    safe_title = extracted_title.replace('"', '\\"')
    frontmatter = (
        f"---\n"
        f'title: "{safe_title}"\n'
        f"url: {url}\n"
        f"archived_at: {archived_at}\n"
        f"---\n\n"
        f"# {extracted_title}\n\n"
    )
    return extracted_title, frontmatter + body_md + "\n"


def archive_page_to_markdown(
    html: str,
    url: str,
    output_dir: Path,
    title_hint: str = "",
) -> Path:
    """Extract readable article content and write a timestamped .md file to output_dir."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    title, markdown_doc = extract_readable_markdown(html=html, url=url, title_hint=title_hint)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"{stamp}_{_slugify(title)}.md"
    target = output_dir / filename
    target.write_text(markdown_doc, encoding="utf-8")
    return target
