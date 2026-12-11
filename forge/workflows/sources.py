import hashlib
from html.parser import HTMLParser
from typing import Annotated, Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from pydantic import Field, HttpUrl, StringConstraints, model_validator

from forge.errors import WorkflowError
from forge.workflows.text import Strict


class WebsiteInput(Strict):
    url: HttpUrl
    previous_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class WebsiteConfig(Strict):
    visible_text: bool = True


class FeedInput(Strict):
    urls: list[HttpUrl] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def unique(self) -> "FeedInput":
        if len(set(self.urls)) != len(self.urls):
            raise ValueError("Feed URLs must be unique.")
        return self


class FeedConfig(Strict):
    max_items: int = Field(default=20, ge=1, le=100)
    contains: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""


HIDDEN = {"script", "style", "template"}
HEAD_CONTENT = HIDDEN | {"base", "html", "link", "meta", "noscript", "title"}


class VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hidden = 0
        self.head = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in HIDDEN:
            self.hidden += 1
        elif tag == "head":
            self.head = True
        elif tag not in HEAD_CONTENT and not self.hidden:
            # HTML permits omitting </head>. Body content closes it implicitly.
            self.head = False

    def handle_endtag(self, tag: str) -> None:
        if tag in HIDDEN:
            self.hidden = max(self.hidden - 1, 0)
        elif tag == "head":
            self.head = False

    def handle_data(self, data: str) -> None:
        if not self.hidden and not self.head and data.strip():
            self.parts.append(data.strip())


def website(data: WebsiteInput, config: WebsiteConfig, content: bytes) -> dict[str, Any]:
    if config.visible_text:
        parser = VisibleText()
        parser.feed(content.decode("utf-8", errors="replace"))
        parser.close()
        normalized = " ".join(" ".join(parser.parts).split()).encode()
        if not normalized:
            raise WorkflowError(
                "source_no_text",
                "The page has no visible text. Set visible_text to false to compare its bytes.",
            )
    else:
        normalized = content
    digest = hashlib.sha256(normalized).hexdigest()
    return {
        "url": str(data.url),
        "sha256": digest,
        "changed": None if data.previous_sha256 is None else digest != data.previous_sha256,
    }


def read_feed(payload: bytes) -> list[dict[str, str]]:
    try:
        root = ElementTree.fromstring(payload)
    except (ParseError, DefusedXmlException) as exc:
        raise WorkflowError("feed_invalid", "A source is not a safe, valid XML feed.") from exc
    if root.tag.rsplit("}", 1)[-1].lower() not in {"rss", "rdf", "feed"}:
        raise WorkflowError("feed_invalid", "A source is not an RSS or Atom feed.")
    items = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] not in {"item", "entry"}:
            continue
        title = node.find("{*}title")
        if title is None or not title.text:
            continue
        link = next(
            (
                item
                for item in node.findall("{*}link")
                if item.get("rel", "alternate") == "alternate"
            ),
            None,
        )
        date: Element | None = None
        for tag in ("pubDate", "published", "updated"):
            date = node.find(f"{{*}}{tag}")
            if date is not None:
                break
        items.append(
            {
                "title": title.text.strip()[:500],
                "link": (link.get("href") or link.text or "").strip()[:2000]
                if link is not None
                else "",
                "published": (date.text or "").strip()[:100] if date is not None else "",
            }
        )
    return items


def aggregate_feeds(feeds: list[tuple[str, bytes]], config: FeedConfig) -> dict[str, Any]:
    entries: dict[str, dict[str, str]] = {}
    for source, payload in feeds:
        for item in read_feed(payload):
            if config.contains.casefold() in item["title"].casefold():
                entries.setdefault(
                    item["link"] or item["title"].casefold(), item | {"source": source}
                )
    return {"items": list(entries.values())[: config.max_items], "unique_items": len(entries)}
