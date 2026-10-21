"""Read Pixel Crushers Dialogue System CSV and ChatMapper XML exports."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from itertools import product
import xml.etree.ElementTree as ET
from pathlib import Path


MAX_EXPORT_BYTES = 10 * 1024 * 1024
MAX_XML_BYTES = MAX_EXPORT_BYTES
MAX_LINE_CHARS = 1200
# Dialogue System substitutions include [lua(...)]. Other common placeholder
# forms are held for manual recording instead of being spoken literally.
PLACEHOLDER = re.compile(
    r"\[[^\[\]\r\n]+\]|\{\{[^{}]+\}\}|\{[A-Za-z_][^{}]*\}"
    r"|\$\{[^{}]+\}|\$[A-Za-z_]\w*|%[A-Za-z_]\w*%|\\[vV]\[\d+\]"
)
MARKUP = re.compile(r"</?[A-Za-z][^>]*>")
SPACE = re.compile(r"\s+")
ESCAPED_WHITESPACE = re.compile(r"\\[nrt]")


class DialogueParseError(ValueError):
    pass


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element if _tag(child) == name]


def _first(element: ET.Element, name: str) -> ET.Element | None:
    return next((child for child in element if _tag(child) == name), None)


def _fields(element: ET.Element) -> dict[str, str]:
    fields = _first(element, "Fields")
    if fields is None:
        return {}
    result: dict[str, str] = {}
    for field in _children(fields, "Field"):
        title = _first(field, "Title")
        value = _first(field, "Value")
        if title is not None:
            result["".join(title.itertext()).strip()] = "".join(value.itertext()) if value is not None else ""
    return result


def _spoken_text(raw: str) -> str:
    return SPACE.sub(" ", MARKUP.sub("", ESCAPED_WHITESPACE.sub(" ", raw))).strip()


def safe_name(value: str, fallback: str = "dialogue") -> str:
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_-")[:60]
    return name or fallback


def variable_name(token: str) -> str:
    match = re.search(r"BoatText\(\s*['\"]([^'\"]+)['\"]\s*\)", token)
    if match:
        return match.group(1)
    return token.strip("[]{}$% ") or "variable"


def _folder_names(items: dict[str, str], limit: int) -> dict[str, str]:
    bases = {key: safe_name(name)[:limit] for key, name in items.items()}
    names = {}
    reserved = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$", re.I)
    for key, base in bases.items():
        if reserved.fullmatch(base):
            base = "_" + base
        if sum(other.casefold() == bases[key].casefold() for other in bases.values()) > 1:
            digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]
            base = base[:limit - 9] + "_" + digest
        names[key] = base
    return names


def _annotate_directories(preview: dict) -> dict:
    actor_dirs = _folder_names({actor["id"]: actor["name"] for actor in preview["actors"]}, 24)
    dialogue_names = {line["conversation_id"]: line["conversation"] for line in preview["lines"]}
    dialogue_dirs = _folder_names(dialogue_names, 28)
    variable_dirs = _folder_names({item["token"]: variable_name(item["token"])
                                   for item in preview["variables"]}, 24)
    for actor in preview["actors"]:
        actor["directory"] = actor_dirs[actor["id"]]
    for item in preview["variables"]:
        item["name"] = variable_name(item["token"])
        item["directory"] = variable_dirs[item["token"]]
    for line in preview["lines"]:
        line["actor_directory"] = actor_dirs.get(line["actor_id"], "Unknown_actor")
        line["dialogue_directory"] = dialogue_dirs[line["conversation_id"]]
    preview["dialogues"] = [{"id": key, "name": name, "directory": dialogue_dirs[key]}
                            for key, name in dialogue_names.items()]
    return preview


def _add_line(
    lines: list[dict], counts: dict[str, int], used_actors: dict[str, dict],
    variables: dict[str, int], conversation_id: str, conversation_title: str,
    entry_id: str, actor_id: str, actor: str, raw_text: str,
    raw_description: str = "",
) -> None:
    text = _spoken_text(raw_text)
    description = _spoken_text(raw_description)
    placeholders = list(dict.fromkeys(PLACEHOLDER.findall(text)))
    if not text:
        status = "empty"
    elif placeholders:
        status = "variable"
    elif len(text) > MAX_LINE_CHARS:
        status = "too_long"
    else:
        status = "ready"
    if status != "empty":
        used_actors.setdefault(actor_id, {"id": actor_id, "name": actor, "count": 0})["count"] += 1
    for token in placeholders:
        variables[token] = variables.get(token, 0) + 1
    counts[status] += 1
    ordinal = len(lines) + 1
    lines.append({
        "key": f"{conversation_id}:{entry_id}:{ordinal}",
        "conversation_id": conversation_id,
        "conversation": conversation_title,
        "entry_id": entry_id,
        "actor_id": actor_id,
        "actor": actor,
        "text": text,
        "description": description,
        "variables": placeholders,
        "status": status,
        "filename": (
            f"{ordinal:04d}_C{safe_name(conversation_id)}"
            f"_E{safe_name(entry_id)}_{safe_name(actor)}.wav"
        ),
    })


def _parse_xml(data: bytes, source_name: str) -> dict:
    # No DTD or document instructions are needed to read Dialogue System data.
    upper = data.upper()
    if any(
        marker in upper
        for marker in (b"<!DOCTYPE", "<!DOCTYPE".encode("utf-16-le"), "<!DOCTYPE".encode("utf-16-be"))
    ):
        raise DialogueParseError("XML documents with a DOCTYPE are not supported")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise DialogueParseError(f"Could not parse XML: {exc}") from exc
    if _tag(root) != "ChatMapperProject":
        raise DialogueParseError("This is not a ChatMapper/Pixel Crushers dialogue export")

    assets = _first(root, "Assets")
    if assets is None:
        raise DialogueParseError("The export has no Assets section")
    actors_node = _first(assets, "Actors")
    conversations_node = _first(assets, "Conversations")
    if conversations_node is None:
        raise DialogueParseError("The export has no Conversations section")

    actor_names = {}
    if actors_node is not None:
        for actor in _children(actors_node, "Actor"):
            actor_id = actor.get("ID", "")
            actor_names[actor_id] = _fields(actor).get("Name", "").strip() or f"Actor {actor_id}"

    lines = []
    used_actors: dict[str, dict] = {}
    variables: dict[str, int] = {}
    counts = {"ready": 0, "variable": 0, "empty": 0, "too_long": 0}
    conversations = _children(conversations_node, "Conversation")
    for conversation_index, conversation in enumerate(conversations, start=1):
        conversation_id = conversation.get("ID", str(conversation_index))
        conversation_title = _fields(conversation).get("Title", "").strip() or f"Conversation {conversation_id}"
        entries_node = _first(conversation, "DialogEntries")
        if entries_node is None:
            continue
        for entry_index, entry in enumerate(_children(entries_node, "DialogEntry"), start=1):
            fields = _fields(entry)
            entry_id = entry.get("ID", str(entry_index))
            actor_id = fields.get("Actor", "").strip()
            actor = actor_names.get(actor_id, f"Actor {actor_id or '?'}")
            _add_line(
                lines, counts, used_actors, variables,
                conversation_id, conversation_title, entry_id, actor_id, actor,
                fields.get("Dialogue Text", ""),
                fields.get("Description", ""),
            )

    return {
        "source_name": Path(source_name).name,
        "summary": {"conversations": len(conversations), "entries": len(lines), **counts},
        "actors": list(used_actors.values()),
        "variables": [{"token": token, "count": count} for token, count in variables.items()],
        "lines": lines,
    }


def _parse_csv(data: bytes, source_name: str) -> dict:
    try:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            decoded = data.decode("utf-16")
        else:
            decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DialogueParseError("Could not read CSV text; export as UTF-8 or UTF-16") from exc
    try:
        rows = list(csv.reader(io.StringIO(decoded, newline=""), strict=True))
    except csv.Error as exc:
        raise DialogueParseError(f"Could not parse CSV: {exc}") from exc
    lines: list[dict] = []
    used_actors: dict[str, dict] = {}
    variables: dict[str, int] = {}
    counts = {"ready": 0, "variable": 0, "empty": 0, "too_long": 0}
    in_conversations = False
    conversations = 0
    conversation_id = ""
    conversation_title = ""
    columns: dict[str, int] | None = None
    found_header = False
    for row in rows:
        first = row[0].strip() if row else ""
        if first == "---Conversations---":
            in_conversations = True
            columns = None
            continue
        if not in_conversations:
            continue
        if first.startswith("---"):
            columns = None
            continue
        if re.fullmatch(r"Conversation\s+\d+", first, flags=re.IGNORECASE):
            conversations += 1
            conversation_id = first
            conversation_title = row[1].strip() if len(row) > 1 and row[1].strip() else first
            columns = None
            continue
        header = {cell.strip().casefold(): index for index, cell in enumerate(row)}
        if {"entrytag", "actor", "dialogue text"}.issubset(header):
            if not conversation_id:
                raise DialogueParseError("CSV dialogue table has no conversation")
            columns = header
            found_header = True
            continue
        if columns is None or not any(cell.strip() for cell in row):
            continue
        def cell(name: str) -> str:
            index = columns[name]
            return row[index] if index < len(row) else ""
        entry_id = cell("entrytag").strip() or str(len(lines) + 1)
        actor = cell("actor").strip() or "Unknown actor"
        _add_line(
            lines, counts, used_actors, variables,
            conversation_id, conversation_title, entry_id, actor, actor,
            cell("dialogue text"),
            cell("description") if "description" in columns else "",
        )
    if not found_header:
        raise DialogueParseError("This is not a Pixel Crushers voice-over CSV export")
    return {
        "source_name": Path(source_name).name,
        "summary": {"conversations": conversations, "entries": len(lines), **counts},
        "actors": list(used_actors.values()),
        "variables": [{"token": token, "count": count} for token, count in variables.items()],
        "lines": lines,
    }


def parse_dialogue(data: bytes, source_name: str = "dialogue.xml") -> dict:
    if not data or len(data) > MAX_EXPORT_BYTES:
        raise DialogueParseError("Export file must be between 1 byte and 10 MB")
    extension = Path(source_name).suffix.lower()
    if extension == ".csv":
        return _annotate_directories(_parse_csv(data, source_name))
    if extension == ".xml":
        return _annotate_directories(_parse_xml(data, source_name))
    raise DialogueParseError("Choose a Pixel Crushers .csv or .xml export")


def build_batch_plan(preview: dict, actors: dict[str, dict], replacements: dict[str, list[str]]) -> dict:
    """Expand replacement lists and omit muted or unresolved dialogue entries."""
    selected: list[dict] = []
    skipped: list[dict] = []
    _annotate_directories(preview)
    groups = {"\0".join(line["variables"]): "__".join(variable_name(token) for token in line["variables"])
              for line in preview["lines"] if line["variables"]}
    variable_dirs = _folder_names(groups, 24)
    for line in preview["lines"]:
        if line["status"] == "empty":
            continue
        reason = None
        settings = actors.get(line["actor_id"])
        if settings is None:
            raise DialogueParseError(f"Missing voice setup for {line['actor']}")
        if settings["mode"] == "mute":
            reason = "muted"
        elif line["status"] == "too_long":
            reason = "too_long"
        elif line["status"] == "variable" and any(not replacements.get(token) for token in line["variables"]):
            reason = "unresolved_variable"
        if reason:
            skipped.append({
                "conversation_id": line["conversation_id"], "conversation": line["conversation"],
                "entry_id": line["entry_id"], "actor_id": line["actor_id"],
                "actor": line["actor"], "text": line["text"], "reason": reason,
            })
            continue
        tokens = line["variables"]
        combinations = product(*(replacements[token] for token in tokens)) if tokens else [()]
        for variant, values in enumerate(combinations, start=1):
            # Variable entries are labels in the export; speak only the chosen
            # values (e.g. "Name: [lua(...)]" becomes "Athena").
            spoken = " ".join(values) if tokens else line["text"]
            spoken = SPACE.sub(" ", spoken).strip()
            if not spoken or len(spoken) > MAX_LINE_CHARS:
                skipped.append({
                    "conversation_id": line["conversation_id"], "conversation": line["conversation"],
                    "entry_id": line["entry_id"], "actor_id": line["actor_id"],
                    "actor": line["actor"], "text": spoken or line["text"],
                    "reason": "too_long" if spoken else "empty_replacement",
                })
                continue
            basename = line["filename"].split("_", 1)[0] + "_" + safe_name(line["entry_id"])[:40]
            directory = f"{line['actor_directory']}/{line['dialogue_directory']}"
            if tokens:
                directory += "/variables/" + variable_dirs["\0".join(tokens)]
                basename += f"_V{variant:02d}"
            filename = f"{directory}/{basename}.wav"
            selected.append({**line, "source_text": line["text"], "text": spoken,
                             "variant": variant if tokens else 0, "filename": filename})
    return {"selected": selected, "skipped": skipped, "total": len(selected)}
