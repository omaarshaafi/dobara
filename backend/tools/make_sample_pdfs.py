"""Turn the sample text files into PDFs. Run from backend/:  python tools/make_sample_pdfs.py"""

import re
from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF

FOLDER = Path(__file__).resolve().parent.parent / "samples"


class Sheet(FPDF):
    running = ""

    def footer(self):
        self.set_y(-14)
        self.set_font("Times", size=9)
        self.cell(0, 6, f"{self.running}Page {self.page_no()}", align="C")


def make(source: Path) -> None:
    policy = source.stem == "policy"
    doc = Sheet(format="A4")
    doc.running = "Parivar Health Shield, sample policy wording (fictional). " if policy else ""
    doc.set_margins(22, 20)
    doc.set_auto_page_break(True, margin=20)
    doc.set_creation_date(datetime(2026, 12, 26, tzinfo=UTC))
    doc.add_page()
    for line in source.read_text("utf-8").splitlines():
        if not line.strip():
            doc.ln(3)
            continue
        heading = policy and (re.match(r"SECTION|\d+\. [A-Z]", line) or line.isupper())
        doc.set_font("Times", style="B" if heading else "", size=11)
        doc.multi_cell(0, 5.6, line, new_x="LMARGIN", new_y="NEXT", align="L")
    doc.output(str(source.with_suffix(".pdf")))


if __name__ == "__main__":
    for path in sorted(FOLDER.glob("*.txt")):
        make(path)
        print(path.with_suffix(".pdf").name)
