#!/usr/bin/env python3
"""
Compila todos os locales/<lang>/LC_MESSAGES/fastfile.po em .mo.
Uso: python scripts/compile_mo.py
"""
import array
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "locales"


def _unquote(s: str) -> str:
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    # Substitui apenas os caracteres de escape reais, sem quebrar acentos
    return (s.replace('\\"', '"')
             .replace('\\n', '\n')
             .replace('\\t', '\t')
             .replace('\\\\', '\\'))


def _parse_po(text: str) -> dict:
    entries, msgid, msgstr, mode = {}, None, [], None
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            if msgid is not None:
                entries[msgid] = "".join(msgstr)
            msgid, msgstr, mode = _unquote(line[6:]), [], "id"
        elif line.startswith("msgstr "):
            msgstr, mode = [_unquote(line[7:])], "str"
        elif line.startswith('"'):
            if mode == "id":
                msgid += _unquote(line)
            else:
                msgstr.append(_unquote(line))
    if msgid is not None:
        entries[msgid] = "".join(msgstr)
    return entries


def compile_po(po_path: Path, mo_path: Path) -> None:
    entries = _parse_po(po_path.read_text(encoding="utf-8"))
    keys = sorted(k for k in entries if entries[k])
    ids, strs, offsets = b"", b"", []
    for k in keys:
        kb, vb = k.encode("utf-8"), entries[k].encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids  += kb + b"\x00"
        strs += vb + b"\x00"

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    ko, vo = [], []
    for o1, l1, o2, l2 in offsets:
        ko += [l1, o1 + keystart]
        vo += [l2, o2 + valuestart]

    out  = struct.pack("Iiiiiii", 0x950412de, 0, len(keys),
                       7 * 4, 7 * 4 + len(keys) * 8, 0, 0)
    out += array.array("i", ko + vo).tobytes()
    out += ids + strs
    mo_path.write_bytes(out)


def main() -> None:
    for po in LOCALES.glob("*/LC_MESSAGES/*.po"):
        mo = po.with_suffix(".mo")
        compile_po(po, mo)
        print(f"  ✔ {mo.relative_to(ROOT)}")


if __name__ == "__main__":
    main()