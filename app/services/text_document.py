"""Read bounded OOXML parts and UTF-8 Markdown as text without executing content."""

import re
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
MAX_TEXT = 150_000


def _validate_members(container):
    members = container.infolist()
    names = {item.filename for item in members}
    if len(members) > 1600 or len(names) != len(members) or sum(m.file_size for m in members) > 45_000_000:
        raise ValueError("The Office document exceeds the archive limits.")
    for item in members:
        name = item.filename
        if ("\\" in name or ":" in name or name.startswith("/") or ".." in name.split("/")
                or item.flag_bits & 1 or item.file_size > 12_000_000
                or item.file_size > 200 * max(item.compress_size, 1)
                or "vbaproject" in name.lower() or "/activex/" in name.lower()
                or "/embeddings/" in name.lower()):
            raise ValueError("The Office document contains unsupported or unsafe content.")


def _xml(container, part):
    with container.open(part) as stream:
        raw = stream.read(3_000_001)
    if len(raw) > 3_000_000:
        raise ValueError("An Office document section exceeds the processing limit.")
    return ElementTree.fromstring(raw, forbid_dtd=True)


def _paragraphs(root, namespace):
    return ["".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
            for paragraph in root.iter(namespace + "p")]


def _office_pages(path):
    with ZipFile(path) as container:
        _validate_members(container)
        manifest = _xml(container, "[Content_Types].xml")
        parts = {part.get("PartName"): part.get("ContentType", "") for part in manifest.iter(TYPES + "Override")}
        if any("macroenabled" in mime.lower() for mime in parts.values()):
            raise ValueError("Macro-enabled Office documents are unsupported.")
        if path.suffix == ".docx":
            if parts.get("/word/document.xml") != "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml":
                raise ValueError("The selected file is not a DOCX document.")
            root = _xml(container, "word/document.xml")
            body = root.find(W + "body")
            groups = []
            paragraphs = []
            heading = "Document text"
            for node in body:
                style = node.find(f"{W}pPr/{W}pStyle")
                if style is not None and style.get(W + "val", "").lower().startswith("heading"):
                    if paragraphs:
                        groups.append((heading, "\n\n".join(paragraphs)))
                    heading = " ".join(_paragraphs(node, W))[:150] or "Section"
                    paragraphs = [heading + "."]
                elif node.tag == W + "tbl":
                    for row in node.findall(W + "tr"):
                        paragraphs.append(" | ".join(" ".join(filter(None, _paragraphs(cell, W)))
                                                     for cell in row.findall(W + "tc")))
                else:
                    paragraphs.extend(filter(None, _paragraphs(node, W)))
            if paragraphs:
                groups.append((heading, "\n\n".join(paragraphs)))
            return groups
        if parts.get("/ppt/presentation.xml") != "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml":
            raise ValueError("The selected file is not a PPTX presentation.")
        root = _xml(container, "ppt/presentation.xml")
        rels = _xml(container, "ppt/_rels/presentation.xml.rels")
        slides = {rel.get("Id"): rel.get("Target", "") for rel in rels.iter(REL + "Relationship")
                  if rel.get("Type", "").endswith("/slide") and rel.get("TargetMode") != "External"}
        result = []
        for index, item in enumerate(root.findall(f"{P}sldIdLst/{P}sldId"), 1):
            target = slides.get(item.get(R + "id"), "")
            match = re.fullmatch(r"(?:/ppt/)?slides/(slide[1-9][0-9]*\.xml)", target)
            if not match or index > 100:
                raise ValueError("The presentation contains unsupported slide references or more than 100 slides.")
            name = match[1]
            paragraphs = list(filter(None, _paragraphs(_xml(container, f"ppt/slides/{name}"), A)))
            relationship = f"ppt/slides/_rels/{name}.rels"
            if relationship in container.namelist():
                for rel in _xml(container, relationship).iter(REL + "Relationship"):
                    if rel.get("TargetMode") == "External" or not rel.get("Type", "").endswith("/notesSlide"):
                        continue
                    notes = re.fullmatch(r"(?:\.\./|/ppt/)notesSlides/(notesSlide[1-9][0-9]*\.xml)", rel.get("Target", ""))
                    if notes:
                        body = _xml(container, f"ppt/notesSlides/{notes[1]}")
                        for shape in body.iter(P + "sp"):
                            marker = shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                            if marker is not None and marker.get("type") == "body":
                                paragraphs.extend(["Speaker notes", *filter(None, _paragraphs(shape, A))])
            result.append((f"Slide {index}", "\n\n".join(paragraphs)))
        return result


def _markdown_pages(path):
    text = path.read_bytes().decode("utf-8-sig")
    if len(text) > MAX_TEXT or any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        raise ValueError("Markdown must be readable UTF-8 text within the processing limit.")
    heading, paragraph, groups = "Introduction", [], []
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            if fence is None:
                fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            paragraph.append(line)
            continue
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+)$", line)
        if match and fence is None:
            if paragraph:
                groups.append((heading, "\n".join(paragraph).strip()))
            heading, paragraph = match[1].strip()[:150], []
        else:
            paragraph.append(line)
    if paragraph:
        groups.append((heading, "\n".join(paragraph).strip()))
    return groups


def _markdown_blocks(text):
    """Describe simple display blocks so the template can escape all document text."""
    for block in re.split(r"\n[ \t]*\n", text):
        rows = block.splitlines()
        if not rows:
            continue
        bullets = [re.match(r"^\s{0,3}[-+*]\s+(.+)", row) for row in rows]
        ordered = [re.match(r"^\s{0,3}\d+[.)]\s+(.+)", row) for row in rows]
        if all(bullets):
            yield {"kind": "bullets", "items": [row[1] for row in bullets]}
        elif all(ordered):
            yield {"kind": "ordered", "items": [row[1] for row in ordered]}
        elif re.match(r"^\s{0,3}(?:`{3,}|~{3,})", rows[0]):
            yield {"kind": "code", "text": "\n".join(rows[1:-1] if len(rows) > 1 and
                   re.fullmatch(r"\s*(?:`{3,}|~{3,})\s*", rows[-1]) else rows[1:])}
        else:
            yield {"kind": "paragraph", "text": block}


def document_text(path, mode):
    try:
        groups = _markdown_pages(path) if path.suffix == ".md" else _office_pages(path)
        if len(groups) > 100 or sum(len(text) for _, text in groups) > MAX_TEXT:
            raise ValueError("The document exceeds the text processing limit.")
    except (BadZipFile, UnicodeError, KeyError, TypeError, ElementTree.ParseError, DefusedXmlException):
        return {"error": "The file has an invalid or unsupported document structure."}
    if mode == "inspect":
        return {}
    pages = [{"page": index, "label": label, "text": text}
             for index, (label, text) in enumerate(groups, 1) if text.strip()]
    if path.suffix == ".md":
        for page in pages:
            page["blocks"] = list(_markdown_blocks(page["text"]))
    return {"pages": pages} if pages else {"error": "This document contains no extractable text."}
