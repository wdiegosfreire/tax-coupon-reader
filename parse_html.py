"""Roda o NfceHtmlParser sobre um HTML salvo em target/, sem navegador.

Uso:
    python parse_html.py "target/2026-11-17 1328 MK BENFICA.html"

Imprime o JSON gerado pelo parser e os avisos de campos encontrados pela posicao.
Util para ajustar o parser sem precisar consultar a SEFAZ (e resolver o CAPTCHA) de novo.
"""
import json
import sys

from pathlib import Path

from src.parsers.NfceHtmlParser import NfceHtmlParser

if len(sys.argv) != 2:
    print(__doc__)
    sys.exit(1)

parser = NfceHtmlParser()
html = Path(sys.argv[1]).read_text(encoding="utf-8")
result = parser.parse(html)

print(json.dumps(result, indent=4, ensure_ascii=False))

for warning in parser.warnings:
    print(f"\033[33mAviso: {warning}\033[0m")

for mismatch in parser.accessKeyMismatches(html, result["cfeKey"]):
    print(f"\033[31mChave divergente: {mismatch}\033[0m")
