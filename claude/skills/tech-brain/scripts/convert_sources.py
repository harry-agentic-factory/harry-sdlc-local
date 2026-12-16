#!/usr/bin/env python3
"""Convert source documents to markdown, deterministically, before any model reads them.

    python3 convert_sources.py <file or folder>... --out <cache folder> [--force] [--via-pdf]
    python3 convert_sources.py --check          what this machine can read, and the pip command if needed
    (Windows: py -3 instead of python3; the optional readers are in requirements.txt beside this script)

No model, no network: the conversion costs no tokens. Claude then reads `inventory.md` first (titles, size,
tables, warnings, estimated tokens per document) and opens a converted file only when a question needs it.

- .docx .pptx .xlsx .html : `markitdown` if installed (headings, lists and tables kept), else a built-in
  reader (paragraphs, headings, tables; slides; sheets).
- .doc .ppt .xls (legacy) : LibreOffice headless converts them to docx, pptx or xlsx first.
- .pdf : `pdfplumber` if installed (the text outside the tables, then each detected table as a markdown table:
  a table is never written twice), else
  `markitdown`, else `pdftotext -layout`. A page with almost no text is flagged as a probable scan (OCR needed:
  ocrmypdf or docling).
- .csv : a markdown table (first 500 rows). .md .txt : copied.

Prefer the native file to a PDF export: a PDF loses the headings and often the tables. `--via-pdf` (LibreOffice
then pdfplumber) is the fallback for a docx or pptx whose tables come out badly. The cache (`--out`) stays outside
the brain repository; a file whose sha256 did not change is not converted again.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

SUPPORTED = {".docx", ".pptx", ".xlsx", ".xlsm", ".pdf", ".csv", ".html", ".htm", ".md", ".txt", ".doc", ".ppt", ".xls"}
LEGACY = {".doc": "docx", ".ppt": "pptx", ".xls": "xlsx"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md_table(rows: list[list[str]]) -> str:
    rows = [[(c or "").replace("\n", " ").replace("|", "\\|").strip() for c in r] for r in rows if r]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


# --- built-in readers (no dependency) -------------------------------------------------------------

def docx_builtin(path: Path) -> str:
    root = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    out = []
    for el in root.iter():
        if el.tag == f"{W}p" and el.find(f"../{W}tc") is None:
            pass
    body = root.find(f"{W}body")
    for el in list(body) if body is not None else []:
        if el.tag == f"{W}p":
            text = "".join(t.text or "" for t in el.iter(f"{W}t")).strip()
            if not text:
                continue
            style = el.find(f"{W}pPr/{W}pStyle")
            level = re.search(r"(\d)$", style.get(f"{W}val", "")) if style is not None else None
            out.append(("#" * int(level.group(1)) + " " if level and "eading" in style.get(f"{W}val", "") else "") + text)
        elif el.tag == f"{W}tbl":
            rows = [["".join(t.text or "" for t in tc.iter(f"{W}t")) for tc in tr.iter(f"{W}tc")]
                    for tr in el.iter(f"{W}tr")]
            out.append(md_table(rows))
    return "\n\n".join(out)


def pptx_builtin(path: Path) -> str:
    z = zipfile.ZipFile(path)
    slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                    key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
    out = []
    for i, name in enumerate(slides, 1):
        root = ET.fromstring(z.read(name))
        parts = [f"## Slide {i}"]
        for tbl in root.iter(f"{A}tbl"):
            parts.append(md_table([["".join(t.text or "" for t in tc.iter(f"{A}t")) for tc in tr.iter(f"{A}tc")]
                                   for tr in tbl.iter(f"{A}tr")]))
        for p in root.iter(f"{A}p"):
            text = "".join(t.text or "" for t in p.iter(f"{A}t")).strip()
            if text:
                parts.append(text)
        out.append("\n\n".join(parts))
    return "\n\n".join(out)


def xlsx_builtin(path: Path) -> str:
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(t.text or "" for t in si.iter(f"{S}t"))
                  for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{S}si")]
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    names = [s.get("name") for s in wb.iter(f"{S}sheet")]
    out = []
    for i, name in enumerate(names, 1):
        part = f"xl/worksheets/sheet{i}.xml"
        if part not in z.namelist():
            continue
        rows = []
        for row in ET.fromstring(z.read(part)).iter(f"{S}row"):
            cells = []
            for c in row.iter(f"{S}c"):
                v = c.find(f"{S}v")
                val = v.text if v is not None else "".join(t.text or "" for t in c.iter(f"{S}t"))
                if c.get("t") == "s" and val is not None and val.isdigit():
                    val = shared[int(val)]
                cells.append(val or "")
            rows.append(cells)
        out.append(f"## {name}\n\n" + md_table(rows[:500]))
    return "\n\n".join(out)


# --- converters ----------------------------------------------------------------------------------

def with_markitdown(path: Path) -> str | None:
    try:
        from markitdown import MarkItDown
    except ImportError:
        return None
    return MarkItDown().convert(str(path)).text_content


def _in_box(obj, boxes) -> bool:
    x, y = float(obj.get("x0", 0)), float(obj.get("top", 0))
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes)


WINDOWS_SOFFICE = (r"C:\Program Files\LibreOffice\program\soffice.exe",
                   r"C:\Program Files (x86)\LibreOffice\program\soffice.exe")


def soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    return found or next((p for p in WINDOWS_SOFFICE if Path(p).exists()), None)


def libreoffice(path: Path, fmt: str, workdir: Path) -> Path:
    """Legacy or stubborn Office files: LibreOffice headless converts them (doc -> docx, ppt -> pptx, xls -> xlsx, or pdf)."""
    exe = soffice()
    if not exe:
        raise RuntimeError(f"{path.suffix} : installer LibreOffice pour le convertir")
    workdir.mkdir(parents=True, exist_ok=True)
    subprocess.run([exe, "--headless", "--convert-to", fmt, "--outdir", str(workdir), str(path)],
                   check=True, capture_output=True, timeout=180)
    out = workdir / (path.stem + "." + fmt)
    if not out.exists():
        raise RuntimeError(f"LibreOffice n'a rien produit pour {path.name}")
    return out


def pdf_convert(path: Path, warnings: list[str]) -> tuple[str, str, int]:
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is not None:
        out, scans = [], []
        with pdfplumber.open(str(path)) as pdf:
            for n, page in enumerate(pdf.pages, 1):
                found = [t for t in page.find_tables() if t.bbox]
                tables = [rows for rows in (t.extract() for t in found) if rows and len(rows) > 1]
                boxes = [t.bbox for t in found]
                # Text outside the tables only: a table is never written twice.
                outside = page.filter(lambda o: o.get("object_type") != "char" or not _in_box(o, boxes)) if boxes else page
                text = outside.extract_text() or ""
                if len(text.strip()) < 50 and not tables:
                    scans.append(n)
                part = [f"## Page {n}", text.strip()]
                part += [f"**Tableau p.{n}.{k}**\n\n" + md_table(t) for k, t in enumerate(tables, 1)]
                out.append("\n\n".join(p for p in part if p))
            pages = len(pdf.pages)
        if scans:
            warnings.append(f"pages sans texte (scan probable, OCR à faire) : {scans[:10]}")
        return "\n\n".join(out), "pdfplumber", pages
    text = with_markitdown(path)
    if text is not None:
        warnings.append("tableaux PDF non structurés (markitdown) : installer pdfplumber")
        return text, "markitdown", 0
    if shutil.which("pdftotext"):
        res = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
        warnings.append("tableaux PDF non structurés (pdftotext) : installer pdfplumber")
        return res.stdout, "pdftotext", 0
    raise RuntimeError("aucun lecteur PDF : pip install pdfplumber")


def convert(path: Path, warnings: list[str], workdir: Path | None = None, via_pdf: bool = False) -> tuple[str, str, int]:
    ext = path.suffix.lower()
    if ext in LEGACY:
        modern = libreoffice(path, LEGACY[ext], (workdir or path.parent) / "_libreoffice")
        text, how, pages = convert(modern, warnings, workdir, via_pdf)
        return text, f"libreoffice+{how}", pages
    if via_pdf and ext in (".docx", ".pptx"):
        pdf = libreoffice(path, "pdf", (workdir or path.parent) / "_libreoffice")
        text, how, pages = pdf_convert(pdf, warnings)
        return text, f"libreoffice+{how}", pages
    if ext == ".pdf":
        return pdf_convert(path, warnings)
    if ext in (".md", ".txt"):
        return path.read_text(encoding="utf-8", errors="replace"), "copie", 0
    if ext == ".csv":
        rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8", errors="replace"))))
        if len(rows) > 500:
            warnings.append(f"{len(rows)} lignes : seules les 500 premières sont converties")
        return md_table(rows[:500]), "csv", 0
    text = with_markitdown(path)
    if text is not None:
        return text, "markitdown", 0
    builtin = {".docx": docx_builtin, ".pptx": pptx_builtin, ".xlsx": xlsx_builtin, ".xlsm": xlsx_builtin}.get(ext)
    if builtin is None:
        raise RuntimeError(f"{ext} : installer markitdown")
    return builtin(path), "intégré", 0


def check() -> int:
    """What this machine can read, and what to install."""
    import importlib.util
    import platform
    py = "py -3" if platform.system() == "Windows" else "python3"
    ok = sys.version_info >= (3, 10)
    print(f"python      {platform.python_version()} {'ok' if ok else '(3.10 or later needed)'}")
    have = {m: importlib.util.find_spec(m) is not None for m in ("markitdown", "pdfplumber")}
    print(f"markitdown  {'ok' if have['markitdown'] else 'missing: docx/pptx/xlsx use the built-in readers (fewer details)'}")
    print(f"pdfplumber  {'ok' if have['pdfplumber'] else 'missing: PDF tables are not extracted'}")
    print(f"pdftotext   {'ok' if shutil.which('pdftotext') else 'missing (fallback only)'}")
    print(f"libreoffice {soffice() or 'missing: .doc .ppt .xls and --via-pdf unavailable'}")
    if not all(have.values()):
        req = Path(__file__).with_name("requirements.txt")
        print(f"\ninstall: {py} -m pip install --user -r \"{req}\"")
    pdf_ok = have["pdfplumber"] or have["markitdown"] or shutil.which("pdftotext")
    return 0 if ok and pdf_ok else 1


def main(argv: list[str] | None = None) -> int:
    if argv is None and sys.argv[1:] == ["--check"] or argv == ["--check"]:
        return check()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("inputs", nargs="+", help="files or folders (or --check alone: what this machine can read)")
    ap.add_argument("--out", required=True, help="cache folder, outside the brain repository")
    ap.add_argument("--force", action="store_true", help="convert again even when the file did not change")
    ap.add_argument("--via-pdf", action="store_true",
                    help="docx/pptx: go through a LibreOffice PDF and pdfplumber (tables first, headings lost)")
    args = ap.parse_args(argv)
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "inventory.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    files = []
    for raw in args.inputs:
        p = Path(raw).expanduser().resolve()
        base = p if p.is_dir() else p.parent
        found = [p] if p.is_file() else sorted(q for q in p.rglob("*") if q.is_file())
        files += [(q, base) for q in found if q.suffix.lower() in SUPPORTED and not q.name.startswith("~$")]
    done = skipped = failed = 0
    for path, base in files:
        rel = f"{base.name}/{path.relative_to(base)}"
        digest = sha256(path)
        if not args.force and manifest.get(rel, {}).get("sha256") == digest:
            skipped += 1
            continue
        warnings: list[str] = []
        try:
            text, how, pages = convert(path, warnings, out / "_work", args.via_pdf)
        except Exception as err:  # one bad file must not stop the batch
            manifest[rel] = {"sha256": digest, "error": str(err)[:300], "converted": str(date.today())}
            failed += 1
            continue
        target = out / (rel + ".md")
        target.parent.mkdir(parents=True, exist_ok=True)
        header = f"<!-- source: {rel} | sha256: {digest[:12]} | conversion: {how} | {date.today()} -->\n\n"
        target.write_text(header + text, encoding="utf-8")
        headings = [ln.strip("# ").strip() for ln in text.splitlines() if ln.startswith("#")][:15]
        manifest[rel] = {"sha256": digest, "type": path.suffix.lower().lstrip("."), "converter": how,
                         "pages": pages, "chars": len(text), "tokens_estimate": len(text) // 4,
                         "tables": len(re.findall(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$", text, re.M)), "headings": headings,
                         "warnings": warnings, "markdown": str(target.relative_to(out)),
                         "converted": str(date.today())}
        done += 1
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# Inventaire des sources converties", "",
             "| Fichier | Type | Pages | Tableaux | Tokens (est.) | Titres | Alertes |", "|---|---|---|---|---|---|---|"]
    total = 0
    for rel, m in sorted(manifest.items()):
        if "error" in m:
            lines.append(f"| {rel} | | | | | | ÉCHEC : {m['error']} |")
            continue
        total += m["tokens_estimate"]
        lines.append(f"| {rel} | {m['type']} | {m['pages'] or ''} | {m['tables']} | {m['tokens_estimate']} | "
                     f"{'; '.join(m['headings'][:3])} | {'; '.join(m['warnings'])} |")
    lines += ["", f"Total estimé si tout était lu : {total} tokens. La découverte lit cet inventaire ; un "
              "document converti n'est ouvert que si une question le demande."]
    (out / "inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"converted {done}, unchanged {skipped}, failed {failed} -> {out / 'inventory.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
