"""Regenerates the synthetic sample files in data/samples.

Everything here is invented. No client file, no real employee, and no real
account number is used anywhere in this repository. The "bank account" and
"national ID" values are random digit strings that only have to look like
account numbers so the hiding rule has something to hide.

Run from the repository root:

    python scripts/make_samples.py
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from openpyxl import Workbook

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"
random.seed(4010)  # same files every time, so the evidence is reproducible

FIRST = ["Amara", "Devon", "Priya", "Luis", "Nadia", "Tomas", "Grace", "Omar",
         "Ingrid", "Kwame", "Yuki", "Rosa", "Felix", "Hana", "Mateo", "Zoe",
         "Bilal", "Noor", "Pavel", "Leila", "Soren", "Chiara"]
LAST = ["Okafor", "Reyes", "Patel", "Moreau", "Haddad", "Novak", "Bellamy",
        "Silva", "Lindqvist", "Mensah", "Tanaka", "Duarte", "Kaufmann",
        "Ibrahim", "Castellanos", "Whitfield", "Rahimi", "Sorensen", "Varga",
        "Achebe", "Lindgren", "Fontana"]
TITLES = ["Payroll Analyst", "Warehouse Associate", "Field Technician",
          "Account Manager", "Shift Supervisor", "Quality Inspector",
          "Logistics Coordinator", "Benefits Specialist"]
GROUPS = ["MONTHLY-A", "MONTHLY-B", "BIWEEKLY-1", "BIWEEKLY-2"]
STATUSES = ["active", "active", "active", "leave", "terminated"]
CENTERS = ["CC-1100", "CC-1200", "CC-2100", "CC-3400"]


def employee(index: int) -> dict:
    first = FIRST[index % len(FIRST)]
    last = LAST[(index * 7) % len(LAST)]
    return {
        "employee_id": f"E{10_000 + index}",
        "last": last,
        "first": first,
        "dob": f"19{random.randint(60, 99)}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}",
        "hired": f"20{random.randint(10, 24):02d}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}",
        "status": random.choice(STATUSES),
        "group": random.choice(GROUPS),
        "salary": f"{random.randint(32, 145) * 1000}.00",
        "currency": "USD",
        "center": random.choice(CENTERS),
        "title": random.choice(TITLES),
        "email": f"{first.lower()}.{last.lower()}@example-client.test",
        "bank": "".join(str(random.randint(0, 9)) for _ in range(12)),
        "national": f"{random.randint(100, 899)}-{random.randint(10, 99)}-{random.randint(1000, 9999)}",
    }


def write_clean_xlsx(path: Path, count: int = 40) -> None:
    """Every column uses the template's own field names. The easy case."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Employees"
    sheet.append([
        "Employee ID", "Last Name", "First Name", "Date of Birth", "Hire Date",
        "Employment Status", "Pay Group", "Annual Salary", "Currency",
        "Cost Center", "Job Title", "Work Email", "Bank Account Number", "National ID",
    ])
    for index in range(count):
        e = employee(index)
        sheet.append([
            e["employee_id"], e["last"], e["first"], e["dob"], e["hired"],
            e["status"], e["group"], e["salary"], e["currency"],
            e["center"], e["title"], e["email"], e["bank"], e["national"],
        ])
    workbook.save(path)


def write_messy_csv(path: Path, count: int = 35) -> None:
    """A realistic legacy export.

    Three columns the template has no home for (Legacy Union Code, Badge Colour,
    Locker No.), two misleading headers (Reference Date is not a hire date;
    Contact is a manager's name, not the employee's email), and the bank column
    named in an old system's shorthand.
    """
    headers = [
        "PERNR", "Emp Surname", "Given Name", "Birth Dt", "Date of Joining",
        "Active Flag", "Payroll Area", "Gross Annual", "Curr",
        "Dept Code", "Designation", "Reference Date", "Contact",
        "Bank Acct #", "SSN", "Legacy Union Code", "Badge Colour", "Locker No.",
    ]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for index in range(count):
            e = employee(index + 100)
            writer.writerow([
                e["employee_id"], e["last"], e["first"], e["dob"], e["hired"],
                e["status"], e["group"], e["salary"], e["currency"],
                e["center"], e["title"],
                f"20{random.randint(18, 24)}-0{random.randint(1, 9)}-15",
                f"mgr{random.randint(1, 9)}@example-client.test",
                e["bank"], e["national"],
                f"U-{random.randint(100, 999)}",
                random.choice(["blue", "green", "red"]),
                str(random.randint(100, 999)),
            ])


def write_unnamed_bank_csv(path: Path, count: int = 20) -> None:
    """Headers give nothing away, so only the value rule can catch the account column."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Field 1", "Field 2", "Field 3", "Field 7"])
        for index in range(count):
            e = employee(index + 300)
            writer.writerow([e["employee_id"], e["last"], e["first"], e["bank"]])


def write_headers_only_csv(path: Path) -> None:
    """Headers and no rows. Ingestion refuses it."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerow(["Employee ID", "Last Name", "First Name"])


def write_pdf(path: Path) -> None:
    """A tiny valid one-page PDF. Ingestion refuses it by type (FR-01)."""
    body = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
        b"4 0 obj<</Length 58>>stream\n"
        b"BT /F1 10 Tf 12 50 Td (Legacy payroll export 2019) Tj ET\n"
        b"endstream endobj\n"
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF\n"
    )
    path.write_bytes(body)


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    write_clean_xlsx(SAMPLES / "clean_payroll.xlsx")
    write_messy_csv(SAMPLES / "messy_legacy_export.csv")
    write_unnamed_bank_csv(SAMPLES / "unnamed_columns.csv")
    write_headers_only_csv(SAMPLES / "headers_only.csv")
    write_pdf(SAMPLES / "legacy_export.pdf")
    for path in sorted(SAMPLES.iterdir()):
        print(f"  wrote {path.name} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
