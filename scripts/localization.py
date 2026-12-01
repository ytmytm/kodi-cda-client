"""Compile singular PO entries for runtime gettext, alongside Kodi PO labels."""

import ast
import struct


def messages(path):
    result = {}
    entry = {}
    field = None
    for line in path.read_text(encoding="utf-8").splitlines() + [""]:
        if not line.strip():
            if "msgid" in entry:
                result[entry["msgid"]] = entry.get("msgstr") or entry["msgid"]
            entry, field = {}, None
        elif line.startswith(("msgid ", "msgstr ")):
            field, value = line.split(" ", 1)
            entry[field] = ast.literal_eval(value)
        elif line.startswith('"') and field:
            entry[field] += ast.literal_eval(line)
    return result


def compile_po(path):
    # Kodi uses numeric msgctxt labels; runtime gettext uses the same English
    # msgids without contexts. This project has no plural/context variants.
    entries = sorted((key.encode("utf-8"), value.encode("utf-8")) for key, value in messages(path).items())
    count = len(entries)
    offset = 28 + count * 16
    ids = b"".join(key + b"\0" for key, _ in entries)
    values = b"".join(value + b"\0" for _, value in entries)
    id_table, value_table = [], []
    cursor = offset
    for key, _ in entries:
        id_table.extend((len(key), cursor))
        cursor += len(key) + 1
    cursor = offset + len(ids)
    for _, value in entries:
        value_table.extend((len(value), cursor))
        cursor += len(value) + 1
    header = struct.pack("<7I", 0x950412DE, 0, count, 28, 28 + count * 8, 0, 0)
    tables = struct.pack("<" + "I" * count * 4, *(id_table + value_table))
    path.with_suffix(".mo").write_bytes(header + tables + ids + values)
