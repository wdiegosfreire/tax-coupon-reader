"""Roda o NfceHtmlParser sobre um HTML salvo em target/, sem navegador.

Uso:
    python parse_html.py "target/2026-11-17 1328 MK BENFICA.html"

Imprime o JSON gerado pelo parser. Se existir um .json com o mesmo nome (gerado pelos
readers), mostra as diferencas entre os dois.
"""
import json
import sys

from pathlib import Path

from src.parsers.NfceHtmlParser import NfceHtmlParser
from src.utils.JsonComparator import JsonComparator

if len(sys.argv) != 2:
    print(__doc__)
    sys.exit(1)

htmlPath = Path(sys.argv[1])
parser = NfceHtmlParser()
result = parser.parse(htmlPath.read_text(encoding="utf-8"))

print(json.dumps(result, indent=4, ensure_ascii=False))

for warning in parser.warnings:
    print(f"\033[33mAviso: {warning}\033[0m")

jsonPath = htmlPath.with_suffix(".json")
if jsonPath.exists():
    expected = json.loads(jsonPath.read_text(encoding="utf-8"))
    differences = JsonComparator().differences(expected, result)

    if differences:
        print(f"\n\033[31m{len(differences)} diferenca(s) em relacao a {jsonPath.name}:\033[0m")
        for difference in differences:
            print(f"  {difference}")
    else:
        print(f"\n\033[32mSaida identica a {jsonPath.name}.\033[0m")
