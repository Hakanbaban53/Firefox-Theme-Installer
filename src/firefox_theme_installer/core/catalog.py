"""The theme list from FirefoxCSS-Store, plus custom repository URLs."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .net import DownloadError, fetch_bytes, is_older_than

STORE_SITE = "https://firefoxcss-store.github.io"
CATALOG_URL = f"{STORE_SITE}/themes.json"
# The store's old raw file. It returns 404 since the store moved to a
# generated /themes.json, but is kept as a fallback in case it comes back.
LEGACY_CATALOG_URL = (
    "https://raw.githubusercontent.com/FirefoxCSS-Store/"
    "FirefoxCSS-Store.github.io/main/docs/themes.json"
)
LEGACY_IMAGE_BASE = (
    "https://raw.githubusercontent.com/FirefoxCSS-Store/"
    "FirefoxCSS-Store.github.io/main/docs/"
)
CATALOG_MAX_AGE = 3 * 24 * 3600
ITEMS_PER_PAGE = 15

SUPPORTED_HOSTS = ("github.com", "gitlab.com", "codeberg.org", "git.gay")
CUSTOM_THEME_IMAGE = (
    "https://github.com/Hakanbaban53/Hakan-ISMAIL/blob/main/public/project.png?raw=true"
)


# Sort orders, as the store's own gallery names them. "store" keeps the
# store's order, which lists the latest shared themes first.
SORTS = ("store", "updated", "stars", "title")


@dataclass
class Theme:
    title: str
    link: str
    description: str = ""
    image: str | None = None
    tags: list[str] = field(default_factory=list)
    # from the store's refreshed metadata (None when unknown, e.g. custom themes)
    slug: str | None = None
    homepage: str | None = None
    images: list[str] = field(default_factory=list)  # every screenshot
    stars: int | None = None
    updated: str | None = None  # ISO 8601, e.g. 2026-12-19T18:35:29Z
    accessible: bool | None = None  # repository reachable at the store's last check
    position: int = 0  # place in the store's list (0 = latest shared)

    @property
    def author(self) -> str | None:
        """Repository owner, e.g. "Naezr" for github.com/Naezr/ShyFox."""
        parts = [p for p in urlparse(self.link).path.split("/") if p]
        return parts[0] if len(parts) >= 2 else None

    @property
    def author_url(self) -> str | None:
        parsed = urlparse(self.link)
        return f"{parsed.scheme}://{parsed.hostname}/{self.author}" if self.author and parsed.hostname else None

    @property
    def store_page(self) -> str | None:
        return f"{STORE_SITE}/themes/{self.slug}/" if self.slug and re.fullmatch(r"[A-Za-z0-9][\w.-]*", self.slug) else None

    @classmethod
    def from_dict(cls, data: dict) -> Theme | None:
        """Accept both the store's current format (repository, screenshots)
        and the old one (link, image). Returns None for unusable entries."""
        if not isinstance(data, dict):
            return None
        title = data.get("title")
        link = data.get("link") or data.get("repository")
        if not isinstance(title, str) or not title.strip() or not isinstance(link, str):
            return None
        tags = data.get("tags") or []
        if not isinstance(tags, list):
            tags = []
        images = []
        for shot in data.get("screenshots") or data.get("images") or []:
            src = shot.get("src") if isinstance(shot, dict) else shot
            if isinstance(src, str) and absolute_image_url(src):
                images.append(absolute_image_url(src))
        image = absolute_image_url(data.get("image")) if isinstance(data.get("image"), str) else None
        image = image or (images[0] if images else None)
        if image and image not in images:
            images.insert(0, image)
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
        stars = stats.get("stars", data.get("stars"))
        updated = stats.get("updatedAt", data.get("updated"))
        accessible = stats.get("accessible", data.get("accessible"))
        homepage = data.get("homepage")
        return cls(
            title=title.strip(),
            link=link.strip(),
            description=str(data.get("description") or ""),
            image=image,
            tags=[str(t) for t in tags],
            slug=data.get("slug") if isinstance(data.get("slug"), str) else None,
            homepage=homepage if isinstance(homepage, str) and homepage.startswith(("https://", "http://")) else None,
            images=images,
            stars=stars if isinstance(stars, int) and not isinstance(stars, bool) else None,
            updated=updated if isinstance(updated, str) and _parse_date(updated) else None,
            accessible=accessible if isinstance(accessible, bool) else None,
            position=data.get("position", 0) if isinstance(data.get("position"), int) else 0,
        )

    @property
    def updated_date(self) -> datetime | None:
        return _parse_date(self.updated) if self.updated else None

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_date(text: str) -> datetime | None:
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def absolute_image_url(image: str | None) -> str | None:
    if not image:
        return None
    if image.startswith(("https://", "http://")):
        return image
    if image.startswith("/"):
        return STORE_SITE + image
    return LEGACY_IMAGE_BASE + image


class ThemeCatalog:
    def __init__(self, themes: Iterable[Theme] = ()):
        self.themes: list[Theme] = list(themes)
        self._by_title = {t.title: t for t in self.themes}

    @classmethod
    def from_json(cls, data) -> ThemeCatalog:
        if isinstance(data, dict):  # tolerate {"themes": [...]}
            data = data.get("themes", [])
        if not isinstance(data, list):
            raise ValueError("theme list is not a JSON array")
        themes = [t for t in (Theme.from_dict(d) for d in data) if t]
        for i, theme in enumerate(themes):
            theme.position = i
        return cls(themes)

    @classmethod
    def load(
        cls,
        cache_file: Path,
        urls: Iterable[str] = (CATALOG_URL, LEGACY_CATALOG_URL),
        fetch=fetch_bytes,
        max_age: float = CATALOG_MAX_AGE,
        force: bool = False,
    ) -> ThemeCatalog:
        """Use the cached list while it's fresh, else download it. If every
        download fails, fall back to a stale cache before giving up."""
        cache_file = Path(cache_file)
        if not force and not is_older_than(cache_file, max_age):
            try:
                cached = cls.from_json(json.loads(cache_file.read_text(encoding="utf-8")))
                if cached.themes:  # an empty list is treated as stale
                    return cached
            except (ValueError, OSError):
                pass

        errors = []
        for url in urls:
            try:
                raw = fetch(url)
                catalog = cls.from_json(json.loads(raw))
                if not catalog.themes:
                    raise ValueError("empty theme list")
            except (DownloadError, ValueError) as exc:
                errors.append(str(exc))
                continue
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_bytes(raw)
            return catalog

        if cache_file.is_file():
            try:
                return cls.from_json(json.loads(cache_file.read_text(encoding="utf-8")))
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
        raise DownloadError("; ".join(errors) or "no theme source")

    # queries -------------------------------------------------------------
    def get(self, title: str) -> Theme | None:
        return self._by_title.get(title)

    def find(self, theme: Theme) -> Theme | None:
        """The store's entry for a theme: same slug, else same repository,
        else same title."""
        if theme.slug:
            for t in self.themes:
                if t.slug == theme.slug:
                    return t
        repo = normalize_repo_url(theme.link) if theme.link else ""
        if repo:
            for t in self.themes:
                if t.link and normalize_repo_url(t.link) == repo:
                    return t
        return self.get(theme.title)

    def newer_version(self, installed: Theme, installed_at: datetime | None = None) -> Theme | None:
        """The store's entry when its repository changed after the installed
        copy: later than the date the store showed when it was downloaded,
        or, for themes installed by older versions of the app, later than
        the install itself."""
        entry = self.find(installed)
        if entry is None or entry.updated_date is None:
            return None
        since = installed.updated_date or installed_at
        if since is None:
            return None
        if since.tzinfo is None:
            since = since.astimezone(timezone.utc)
        return entry if entry.updated_date > since else None

    def all_tags(self) -> list[str]:
        return sorted({tag for t in self.themes for tag in t.tags}, key=str.lower)

    def filter(self, query: str = "", tag: str = "") -> list[Theme]:
        q = query.strip().lower()
        tag = tag.strip().lower()
        return [
            t
            for t in self.themes
            if (not q or q in t.title.lower() or q in t.description.lower())
            and (not tag or tag in (x.lower() for x in t.tags))
        ]

    @staticmethod
    def sort(themes: list[Theme], column: str = "store", descending: bool = False) -> list[Theme]:
        """Sort by one of SORTS (or "description").

        Each order has a natural direction: latest shared, most recently
        updated and most stars come first, names go A to Z. `descending`
        flips that. Themes without stars or a date always go last."""
        if column == "store":
            return sorted(themes, key=lambda t: t.position, reverse=descending)
        if column in ("updated", "stars"):
            known = [t for t in themes if getattr(t, column) is not None]
            unknown = [t for t in themes if getattr(t, column) is None]
            key = (lambda t: t.updated_date) if column == "updated" else (lambda t: t.stars)
            return sorted(known, key=key, reverse=not descending) + unknown
        return sorted(themes, key=lambda t: str(getattr(t, column, "")).lower(), reverse=descending)

    @staticmethod
    def paginate(themes: list[Theme], page: int, per_page: int = ITEMS_PER_PAGE):
        """Return (items on that page, total pages, clamped page)."""
        total_pages = max(1, math.ceil(len(themes) / per_page))
        page = min(max(1, page), total_pages)
        start = (page - 1) * per_page
        return themes[start : start + per_page], total_pages, page


# custom repositories ------------------------------------------------------
def normalize_repo_url(url: str) -> str:
    """https://github.com/a/b/tree/main/ -> https://github.com/a/b"""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if parsed.hostname in ("gitlab.com", "git.gay"):
        if "-" in parts:  # gitlab: /group/sub/repo/-/tree/main
            parts = parts[: parts.index("-")]
    else:
        parts = parts[:2]
    if parts:
        parts[-1] = re.sub(r"\.git$", "", parts[-1])
    return f"https://{parsed.hostname}/{'/'.join(parts)}"


def is_supported_repo_url(url: str) -> bool:
    """A link to a repository on one of the supported hosts."""
    try:
        parsed = urlparse(url.strip() if "://" in url else "https://" + url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or parsed.hostname not in SUPPORTED_HOSTS:
        return False
    parts = [p for p in parsed.path.split("/") if p]
    return len(parts) >= 2


def repo_name(url: str) -> str:
    parts = [p for p in urlparse(normalize_repo_url(url)).path.split("/") if p]
    return parts[-1] if parts else "Custom"


def custom_theme(url: str) -> Theme:
    link = normalize_repo_url(url)
    return Theme(
        title=repo_name(link),
        link=link,
        description="Custom theme",
        image=CUSTOM_THEME_IMAGE,
        tags=["custom"],
    )
