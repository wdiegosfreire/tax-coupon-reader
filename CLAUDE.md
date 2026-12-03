# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

An interactive, Windows-only console tool that scrapes an **NFC-e** (consumer electronic invoice) from the SEFAZ-CE portal (`http://nfce.sefaz.ce.gov.br/pages/consultaNota.jsf`) with Selenium (the user picks **Microsoft Edge** or **Mozilla Firefox** at startup), writes it as a JSON file to `target/`, and then checks that the item totals add up to the paid total. User-facing messages and commit messages are in Portuguese.

## Commands

```powershell
.\venv\Scripts\Activate.ps1          # venv lives in ./venv (git-ignored)
pip install -r requirements.txt
python main.py                       # must run from repo root (relative paths: companies.txt, target/)
.\executar.bat                       # double-click launcher: cd to repo root + venv python main.py (no activation needed)
pyinstaller main.spec                # builds dist/main.exe (console app)
```

There are no tests, linter, or formatter configured.

Running `main.py` is interactive and needs a human: it asks for the browser (1 = Edge, 2 = Firefox), then the 44-digit access key, then the **CAPTCHA** shown in the browser window (up to 5 attempts), and loops until you type `exit`. You can't run it end-to-end non-interactively. The access key and the CAPTCHA are read key by key through `InputUtils.readUntilValid` (`msvcrt`). It silently ignores ENTER until the value is valid (44 digits or `exit` for the key, 4 characters for the CAPTCHA) It also ignores keystrokes beyond that length and drops spaces as they are typed.

## Runtime requirements

- WebDriver selection (`createDriver` in `main.py`): if `driver/msedgedriver.exe` or `driver/geckodriver.exe` exists, that file is used and must match the installed browser version. Otherwise Selenium Manager finds the driver or downloads it into `~/.cache/selenium` (this needs internet access). `driver/` is git-ignored. Remove a stale `msedgedriver.exe` from `driver/` to let Selenium Manager take over.
- Selenium is only used to fill in the access key and CAPTCHA and to capture the result page, with standard WebDriver calls, so it works the same in both browsers. To add another browser, add an entry to `BROWSERS` and a branch in `createDriver`.
- `target/` must exist (it's git-ignored, and the code does not create it).

## Architecture

`main.py` is a flat script with no `main()` function. At import time it starts the WebDriver, then runs the input loop. Each loop iteration:

1. Submits the access key and CAPTCHA. It knows the result page has loaded when the CAPTCHA field (`acompanhamentoForm:codigoAcesso`) can no longer be found (`NoSuchElementException`).
2. `PageCaptureUtils.capture` clicks each result-page tab and joins the section HTML (`NFe`, `Emitente`, `Prod`, `Totais`, `Cobranca`, `Inf`) into one document, with the access key in `<meta name="access-key">`.
3. `NfceHtmlParser.accessKeyMismatches` compares the typed key (CNPJ `[6:20]`, model `[20:22]`, series `[22:25]`, number `[25:34]`) with the NFe tab. The SEFAZ site sometimes shows a different invoice than the one requested. When that happens, the page is saved as `target/<accessKey> (chave divergente).html`, no JSON is written, and the loop asks for the key again.
4. `NfceHtmlParser.parse` (BeautifulSoup, no browser) builds the JSON dict from that HTML. If it raises, the HTML is saved as `target/<accessKey>.html` and the loop moves on.
5. Picks the output filename: fantasy name, then company name, then the access key. The name is then normalized through `companies.txt`.
6. Writes `target/<YYYY-MM-DD HHMM> <company>.json` and `.html`, the HTML under the same name.
7. Runs `DataValidator` with `ROUND_HALF_UP`, and if that doesn't match, runs it again with truncation.

**`NfceHtmlParser`** (`src/parsers/`):
- Fields are found by their accent-insensitive `<label>` text within a section. When a label isn't found, it falls back to a fixed positional index (`tr[6]` / `td[3]`, as the old Selenium readers did) and adds a message to `parser.warnings`, which `main.py` prints in yellow. Labels for Totais, Emitente and Troco were inferred from the standard NF-e layout and are not fully confirmed yet.
- Items and payments pair the `table.toggle.box` summary rows with the `table.toggable.box` detail rows.
- Text is whitespace-collapsed on purpose (for example in `address.street`).
- Some fields come from the access key, not the page: tax ID `[6:20]`, MF-e serial `[22:31]`, extract number `[31:37]`.
- `items[].codeEan` is the item's "Código EAN Comercial" (detail `table1`) as a string, or `null` for "SEM GTIN". `code`/`codeTrafic` are the store's own "Código do Produto". The backend (`sisfin-transaction`) matches products by `code`, so never put the EAN there.
- Many JSON fields are constant placeholders (`increase`, `totalTaxes`, `customer`, …). The JSON schema keeps fields and spellings from an earlier CF-e/SAT format (`satNumber`, `cfeKey`, `costumerTaxIdNumber`). Don't rename them, because the output format is consumed elsewhere.

`python parse_html.py "target/<file>.html"` runs the parser offline on a saved HTML (no browser, no CAPTCHA) and prints the JSON and the warnings. Use it to adjust labels.

**`ConverterUtils.toDecimal`** converts Brazilian-formatted numbers (`1.234,56`) to a `float`, and returns `0` on failure. `DataValidator` converts values back to `Decimal` through `str()` before doing arithmetic.

**`companies.txt`**: lines of `<CNPJ>;<standardized name>` (UTF-8). It is matched as a *substring* of the tax ID taken from the access key. If no line matches, `main.py` **appends** `<taxId>;<name> (nao padronizado)` to the file, so this tracked file changes as a side effect of running the tool. Those lines are meant to be edited by hand into proper names.
