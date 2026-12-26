"""Wikipédia : texte complet de l'article d'un artiste, sans balises, découpé en sections."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from ..cache import Cache
from ..config import DAY
from ..http import Http, expecting
from ..text import norm

MAX_CHARS = 200_000
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1$")
# Listes et annexes : sans leurs tableaux ni leurs liens, elles n'ont plus de sens.
_SKIPPED = re.compile(
    r"^(?:.*discograph\w*|.*filmograph\w*|.*videograph\w*|.*bibliograph\w*|notes?\b.*|references?\b.*|annexes?|.*liens externes|"
    r"voir aussi|articles? connexes?|sources?|citations?|external links|see also|further reading|explanatory notes|"
    r"albums?|singles?|videos?|clips?|tournees?|(?:concert )?tours|awards.*|distinctions.*|recompenses.*|palmares.*|nominations.*)$"
)


def _tidy(line: str) -> str:
    """Retire ce que l'extraction laisse derrière elle : espaces et parenthèses vides."""
    line = re.sub(r"\(\s*[;,]?\s*\)", "", line)
    line = re.sub(r"\(\s+", "(", re.sub(r"\s+([),.])", r"\1", line))
    return re.sub(r"  +", " ", line)


def sections(extract: str) -> list[dict[str, Any]]:
    """[{title, level, paragraphs}], l'introduction en premier, sans les sections vides ou annexes."""
    result: list[dict[str, Any]] = [{"title": "", "level": 1, "paragraphs": []}]
    skipping = 0  # niveau de la section écartée en cours : ses sous-sections partent avec elle
    for line in extract[:MAX_CHARS].splitlines():
        line = line.strip()
        if heading := _HEADING.match(line):
            level = len(heading.group(1))
            if skipping and level > skipping:
                continue
            skipping = level if _SKIPPED.match(norm(heading.group(2))) else 0
            if not skipping:
                result.append({"title": heading.group(2), "level": min(level, 4), "paragraphs": []})
        elif line and not skipping:
            result[-1]["paragraphs"].append(_tidy(line))
    # Un titre sans texte reste s'il introduit des sous-sections.
    return [
        s for i, s in enumerate(result)
        if s["paragraphs"] or (s["title"] and i + 1 < len(result) and result[i + 1]["level"] > s["level"])
    ]


class Wikipedia:
    def __init__(self, http: Http, cache: Cache):
        self.http, self.cache = http, cache

    async def article(self, lang: str, title: str) -> dict[str, Any] | None:
        async def produce() -> dict[str, Any] | None:
            data = await self.http.json("wikipedia", f"https://{lang}.wikipedia.org/w/api.php", params={
                "action": "query", "prop": "extracts", "explaintext": 1, "exsectionformat": "wiki",
                "redirects": 1, "format": "json", "formatversion": 2, "titles": title,
            })
            with expecting("wikipedia"):
                page = data["query"]["pages"][0]
                found = sections(page.get("extract") or "")
                if not any(s["paragraphs"] for s in found):
                    return None
                name = str(page["title"])
            return {
                "title": re.sub(r"\s*\([^)]*\)$", "", name), "lang": lang, "sections": found,
                "url": f"https://{lang}.wikipedia.org/wiki/{quote(name.replace(' ', '_'))}",
            }

        return await self.cache.remember("wp_article", f"{lang}|{title}", 7 * DAY, produce)
