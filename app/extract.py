"""Turn an uploaded file into plain text the parser can read.

Supports .txt/.eml (as text), .pdf (pdfplumber) and .xlsx/.csv. The .xlsx
reader uses only the standard library, so there is no openpyxl dependency.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def xlsx_to_text(data: bytes) -> str:
    """Read every sheet of an .xlsx into tab-separated lines."""
    out: list[str] = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        for name in sheets:
            root = ET.fromstring(z.read(name))
            for row in root.iter(f"{{{NS['m']}}}row"):
                cells: dict[int, str] = {}
                for c in row.findall("m:c", NS):
                    ref = c.get("r", "")
                    col = _col_index(re.sub(r"\d", "", ref)) if ref else len(cells)
                    t = c.get("t")
                    if t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
                    else:
                        v = c.find("m:v", NS)
                        val = v.text if v is not None and v.text is not None else ""
                        if t == "s" and val.isdigit() and int(val) < len(shared):
                            val = shared[int(val)]
                    cells[col] = val
                if cells:
                    width = max(cells) + 1
                    out.append("\t".join(cells.get(i, "") for i in range(width)).rstrip())
    return "\n".join(out)


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def pdf_to_text(data: bytes) -> str:
    import pdfplumber

    parts: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            parts.append(page.extract_text() or "")
    return "\n".join(parts).strip()


def csv_to_text(data: bytes) -> str:
    text = data.decode("utf-8-sig", errors="replace")
    rows = csv.reader(io.StringIO(text))
    return "\n".join("\t".join(r) for r in rows)


def file_to_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return pdf_to_text(data)
    if ext == ".xlsx":
        return xlsx_to_text(data)
    if ext == ".csv":
        return csv_to_text(data)
    return data.decode("utf-8", errors="replace")
