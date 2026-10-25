#!/usr/bin/env python3
"""
Converte locales/*.json em locales/<lang>/LC_MESSAGES/fastfile.po.
Uso: python scripts/convert_json_to_po.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "locales"

HEADER = '''msgid ""
msgstr ""
"Project-Id-Version: fastfilecli 1.0.5\\n"
"Content-Type: text/plain; charset=UTF-8\\n"
"Language: {lang}\\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\\n"

'''


def _esc(s: str) -> str:
    return (s.replace("\\", "\\\\")
             .replace('"', '\\"')
             .replace("\n", "\\n")
             .replace("\t", "\\t"))


def _write_po(lang: str, data: dict, all_keys: list, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        f.write(HEADER.format(lang=lang))
        for key in all_keys:
            value = data.get(key)
            if value is None:
                f.write("#, fuzzy\n")
                value = ""
            f.write(f'msgid "{_esc(key)}"\n')
            f.write(f'msgstr "{_esc(value)}"\n\n')


def main() -> None:
    en_data = json.loads((LOCALES / "en.json").read_text(encoding="utf-8"))
    all_keys = list(en_data.keys())

    for jf in sorted(LOCALES.glob("*.json")):
        lang = jf.stem
        data = json.loads(jf.read_text(encoding="utf-8"))
        po_path = LOCALES / lang / "LC_MESSAGES" / "fastfile.po"
        _write_po(lang, data, all_keys, po_path)
        print(f"  ✔ {po_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()