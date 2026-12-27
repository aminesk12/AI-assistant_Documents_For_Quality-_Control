"""Official XML guides -> clean pieces of text that can be searched and cited."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from assistant import config

DC = "{http://purl.org/dc/elements/1.1/}"
BODY = ("Introduction", "Texte", "ListeSituations")
# Contact details, forms and links: not part of the answer
SKIPPED = {"TitreRiche", "Condition", "OuSAdresser", "ServiceEnLigne", "RessourceWeb", "NoticeLiee", "Source", "Reference"}
BOXES = {"ASavoir", "ANoter", "Attention", "Rappel", "Exemple"}


@dataclass(frozen=True)
class Chunk:
    guide_id: str
    title: str
    url: str
    updated: str
    text: str


def clean(element: ET.Element) -> str:
    text = re.sub(r"\s+", " ", "".join(element.itertext())).strip()
    return re.sub(r"\s+([,.;)])", r"\1", text)


def blocks(element: ET.Element, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], str]]:
    """Walk the document and yield (headings, text) in reading order."""
    title = element.find("Titre")
    if title is not None and element.tag not in BOXES and clean(title):
        path = (*path, clean(title))
    for child in element:
        if child.tag in SKIPPED or child.tag == "Titre":
            continue
        if child.tag == "Paragraphe":
            if text := clean(child):
                yield path, f"- {text}" if element.tag == "Item" else text
        elif child.tag == "Rangée":
            if text := " | ".join(clean(cell) for cell in child):
                yield path, text
        else:
            yield from blocks(child, path)


def chunks(xml: bytes) -> list[Chunk]:
    root = ET.fromstring(xml)
    title = (root.findtext(DC + "title") or "").strip()
    url = root.get("spUrl") or f"https://www.service-public.gouv.fr/particuliers/vosdroits/{root.get('ID')}"
    updated = (root.findtext(DC + "date") or "").replace("modified", "").strip()

    pieces, current, heading = [], "", None
    for section in BODY:
        for element in root.findall(section):
            for path, text in blocks(element):
                if path != heading:
                    heading = path
                    if len(current) > config.CHUNK_CHARS / 3:
                        pieces.append(current)
                        current = ""
                    if path:  # a passage read alone must say which case it is about
                        current += f"\n{' > '.join(path)} :"
                if current and len(current) + len(text) > config.CHUNK_CHARS:
                    pieces.append(current)
                    current = f"{' > '.join(path)} :" if path else ""
                current += f"\n{text}"
    pieces.append(current)
    # The same paragraph is often repeated for several situations
    unique = list(dict.fromkeys(p.strip() for p in pieces if len(p.strip()) > 40))
    return [Chunk(root.get("ID"), title, url, updated, text) for text in unique[:config.MAX_CHUNKS_PER_GUIDE]]


def topic(xml: bytes) -> str:
    parent = ET.fromstring(xml).find("SousThemePere")
    return parent.get("ID", "") if parent is not None else ""


def download(url: str = config.SOURCE_URL) -> bytes:
    response = httpx.get(url, timeout=120, follow_redirects=True)
    response.raise_for_status()
    return response.content


def load(archive: bytes, topics: list[str] | None = None) -> list[Chunk]:
    """All chunks of the wanted topics. One unreadable guide does not stop the others."""
    topics = config.TOPICS if topics is None else topics
    result, unreadable = [], []
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in sorted(n for n in z.namelist() if re.fullmatch(r"(.*/)?F\d+\.xml", n)):
            xml = z.read(name)
            try:
                if not topics or topic(xml) in topics:
                    result.extend(chunks(xml))
            except ET.ParseError:
                unreadable.append(name)
    if unreadable:
        print(f"{len(unreadable)} unreadable guides: {', '.join(unreadable[:5])}")
    return result
