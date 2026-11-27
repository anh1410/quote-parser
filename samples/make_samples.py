"""Generate the sample supplier replies used by the demo and the eval.

Writes plain-text emails, two HTML quotes (printed to PDF separately) and a
real .xlsx file built with the standard library only.

All companies, people and numbers here are made up.
"""
import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).parent

EMAILS = {
    "01_szchipsource_email.txt": """From: Kevin Lau <kevin@szchipsource.example>
Date: Mon, 23 Nov 2026 10:12 +0800
Subject: RE: RFQ - STM32F103C8T6 x 500

Dear buyer,

Thanks for your inquiry. Please find our best offer below.

Part: STM32F103C8T6 (ST, LQFP-48), date code 2025+
100-499 pcs: USD 1.85
500-999 pcs: USD 1.62
1000+ pcs:   USD 1.48

MOQ 100 pcs. Lead time 2-3 weeks after payment.
Terms: EXW Shenzhen, 100% T/T in advance.
Offer valid 7 days.

Best regards,
Kevin Lau
SZ ChipSource Co., Ltd.
""",
    "02_hkmega_revised_thread.txt": """From: Sunny <sales@hkmega-elec.example>
Date: Wed, 25 Nov 2026 16:40 +0800
Subject: RE: RE: RE: STM32F103C8T6 qty 500

Hi,
sorry can only do a bigger MOQ on this one. 1000 pcs min @ USD 1.39. lead time 10 days.
valid till 4 Dec.
Regards, S.
HK Mega Electronics

On Tue, 24 Nov 2026 at 11:02, Sunny <sales@hkmega-elec.example> wrote:
> STM32F103C8T6 500pcs @ USD 1.52, 2 weeks. let me confirm with factory.
>
> On Mon, 23 Nov 2026 at 09:15, Procurement <buy@acme-robotics.example> wrote:
> > Hi, please quote STM32F103C8T6 qty 500, need in 3 weeks.
""",
    "05_hongda_casual.txt": """From: Lily <lily@hongdatech.example>
Date: Wed, 25 Nov 2026 14:05 +0800
Subject: re: esp32

hi, esp32-wroom-32e we have 3k pcs. 2.90 usd for 200+, 2.75 for 1k+.
lead 1 wk. pls confirm by friday, price may change after. thx

- Lily, Hongda Tech
""",
    "06_namitronics_inr.txt": """From: Priya Nair <priya@namitronics.example>
Date: Thu, 26 Nov 2026 11:30 +0530
Subject: Quotation - ESP32-WROOM-32E (N4)

Dear Sir/Madam,

Thank you for your enquiry. Our offer:

ESP32-WROOM-32E (N4), Espressif - Rs. 265 per piece + GST
MOQ: 250 nos (full tray only)
Delivery: 3 working days from PO
Quote valid for 15 days.

Regards,
Priya Nair
Namitronics, Bengaluru
""",
    "08_passivehub_reel.txt": """From: Vijay <vijay@passivehub.example>
Date: Tue, 24 Nov 2026 17:20 +0530
Subject: Re: 0805 10k

Hi,

Yageo RC0805FR-0710KL (10k, 1%, 0805) - Rs 380 per reel of 5000.
Min 1 reel. In stock, dispatch same day.
Price valid this month only.

Vijay
PassiveHub
""",
    "09_circuitmart_no_price.txt": """From: Anil <anil@circuitmart.example>
Date: Wed, 25 Nov 2026 12:10 +0530
Subject: RE: RFQ RC0805FR-0710KL

Hi,

For RC0805FR-0710KL 5k pcs, please share your target price and we will check
with our principal. Stock available, lead time approx 1 week.

Thanks,
Anil
CircuitMart
""",
    "10_reelco_forwarded.txt": """From: Mark Tan <mark@reelco.example>
Date: Thu, 26 Nov 2026 09:05 +0800
Subject: Fwd: RE: RE: Quote RC0805FR-0710KL

Hi team,

Updated price below, the earlier one no longer holds.
RC0805FR-0710KL: USD 5.10 per reel (5,000 pcs/reel). Lead time is now 3 weeks
because of the factory backlog. Valid 7 days.

Mark
ReelCo Components

---------- Forwarded message ---------
From: Mark Tan <mark@reelco.example>
Date: Fri, 20 Nov 2026
Subject: RE: Quote RC0805FR-0710KL

RC0805FR-0710KL - USD 4.20/reel, ex-stock.
""",
}

PDF_HTML = {
    "03_electrocomp_quote.html": """<!doctype html><html><head><meta charset="utf-8"><style>
body{font-family:Arial;font-size:11pt;margin:30px} table{border-collapse:collapse;width:100%}
td,th{border:1px solid #999;padding:6px;text-align:left} h1{font-size:16pt}</style></head><body>
<h1>Electrocomp India Pvt. Ltd.</h1>
<p>No. 14, 2nd Cross, SP Road, Bengaluru 560002 &middot; GSTIN 29ABCDE1234F1Z5</p>
<p><b>Quotation No.</b> EQ/2611/0457 &nbsp;&nbsp; <b>Date:</b> 24-11-2026</p>
<p><b>To:</b> Acme Robotics, Procurement</p>
<table><tr><th>S.No</th><th>Item</th><th>Make</th><th>Qty</th><th>Rate (INR)</th></tr>
<tr><td>1</td><td>STM32F103C8T6</td><td>ST</td><td>250+</td><td>172.00</td></tr>
<tr><td></td><td></td><td></td><td>500+</td><td>168.00</td></tr>
<tr><td></td><td></td><td></td><td>1000+</td><td>155.00</td></tr></table>
<p><b>Terms &amp; Conditions</b></p>
<ol><li>MOQ: 250 pcs.</li><li>Delivery: 4-5 weeks from date of PO.</li>
<li>Prices are exclusive of GST @ 18%.</li><li>Payment: 50% advance, balance before dispatch.</li>
<li>Validity: 15 days from the date of this quotation.</li></ol>
<p>For Electrocomp India Pvt. Ltd.<br>Authorised Signatory</p></body></html>""",
    "07_arrowline_quote.html": """<!doctype html><html><head><meta charset="utf-8"><style>
body{font-family:Arial;font-size:11pt;margin:30px} table{border-collapse:collapse;width:100%}
td,th{border:1px solid #999;padding:6px;text-align:left} h1{font-size:16pt}</style></head><body>
<h1>Arrowline Distribution Pte. Ltd.</h1><p>Singapore</p>
<p><b>Quote:</b> Q-88213 &nbsp;&nbsp; <b>Quote date:</b> 23 Nov 2026 &nbsp;&nbsp; <b>Valid until:</b> 31 Dec 2026</p>
<table><tr><th>Manufacturer part</th><th>Description</th><th>Quantity</th><th>Unit price (USD)</th></tr>
<tr><td>ESP32-WROOM-32E-N4</td><td>Espressif Wi-Fi/BT module, 4MB flash</td><td>1-99</td><td>3.40</td></tr>
<tr><td></td><td></td><td>100-499</td><td>3.10</td></tr>
<tr><td></td><td></td><td>500+</td><td>2.95</td></tr></table>
<p>Factory lead time: 4 weeks. Incoterms: DDP Bengaluru (duties and freight included).</p>
</body></html>""",
}

XLSX_ROWS = [
    ["Golden Bridge Components (HK) - stock offer", "", "", "", "", "", ""],
    ["Date: 25 Nov 2026. Offer valid 3 days.", "", "", "", "", "", ""],
    ["Part", "Mfr", "Qty Available", "Unit Price (USD)", "Date Code", "Lead Time", "Remarks"],
    ["STM32F103C8T6", "ST", "2400", "1.55", "23+", "Stock, ships in 3 days",
     "No manufacturer warranty, 30-day replacement only"],
    ["ESP32-WROOM-32E", "Espressif", "900", "3.05", "24+", "Stock, ships in 3 days", ""],
]


def _col(i: int) -> str:
    return chr(ord("A") + i)


def write_xlsx(path: Path, rows: list[list[str]]) -> None:
    """Write a minimal but valid .xlsx using inline strings (no openpyxl needed)."""
    sheet_rows = []
    for r, row in enumerate(rows, start=1):
        cells = []
        for c, val in enumerate(row):
            if val == "":
                continue
            ref = f"{_col(c)}{r}"
            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(val)}</t></is></c>')
        sheet_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    )
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Offer" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": sheet,
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def main() -> None:
    for name, text in EMAILS.items():
        (HERE / name).write_text(text, encoding="utf-8")
    html_dir = HERE / "_html"
    html_dir.mkdir(exist_ok=True)
    for name, html in PDF_HTML.items():
        (html_dir / name).write_text(html, encoding="utf-8")
    write_xlsx(HERE / "04_goldenbridge_stock.xlsx", XLSX_ROWS)
    print("Wrote samples. Print samples/_html/*.html to PDF to get 03 and 07.")


if __name__ == "__main__":
    main()
