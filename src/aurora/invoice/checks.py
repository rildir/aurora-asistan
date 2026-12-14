"""Checks an extracted invoice must pass before a person is asked to approve it.

The model reads; this file decides whether what it read can be true. Every rule is plain
arithmetic or a published format, so a failure points at one field and says why. A finding never
blocks on its own: it marks the field for the person who approves the invoice.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from aurora.invoice.schema import Invoice

# One kuruş: a printed invoice rounds each line, so sums may differ by one rounding step.
TOLERANCE = Decimal("0.01")

# An e-invoice number is 16 characters: a 3-character series, the 4-digit year, a 9-digit sequence.
E_INVOICE_NO = re.compile(r"^[A-Z0-9]{3}(\d{4})\d{9}$")


@dataclass(frozen=True)
class Finding:
    field: str
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"


def is_valid_vkn(vkn: str) -> bool:
    """True if `vkn` is a 10-digit Turkish tax number whose last digit matches its checksum."""
    if len(vkn) != 10 or not vkn.isdigit():
        return False
    total = 0
    for i in range(9):
        shifted = (int(vkn[i]) + 9 - i) % 10
        weighted = (shifted * 2 ** (9 - i)) % 9
        if shifted != 0 and weighted == 0:
            weighted = 9
        total += weighted
    return (10 - total % 10) % 10 == int(vkn[9])


def _differs(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) > TOLERANCE


def check_invoice(invoice: Invoice) -> list[Finding]:
    """Every reason this invoice cannot be posted as read; an empty list means none was found."""
    findings: list[Finding] = []

    for field in ("satici_vkn", "alici_vkn"):
        if not is_valid_vkn(getattr(invoice, field)):
            findings.append(Finding(field, "vkn_checksum", "Tax number fails its checksum."))

    match = E_INVOICE_NO.match(invoice.fatura_no)
    if match is None:
        findings.append(
            Finding(
                "fatura_no",
                "invoice_no_format",
                "Not a 16-character e-invoice number; a paper invoice, or a misread.",
                "warning",
            )
        )
    elif int(match.group(1)) != invoice.fatura_tarihi.year:
        findings.append(
            Finding(
                "fatura_no",
                "invoice_no_year",
                f"The number carries year {match.group(1)}, the invoice is dated "
                f"{invoice.fatura_tarihi.year}.",
            )
        )

    for index, line in enumerate(invoice.kalemler):
        if _differs(line.miktar * line.birim_fiyat, line.tutar):
            findings.append(
                Finding(
                    f"kalemler[{index}].tutar",
                    "line_total",
                    "Quantity times unit price is not the line total.",
                )
            )

    if _differs(sum((line.tutar for line in invoice.kalemler), Decimal(0)), invoice.ara_toplam):
        findings.append(
            Finding("ara_toplam", "subtotal", "The lines do not add up to the subtotal.")
        )

    if _differs(invoice.ara_toplam + invoice.kdv, invoice.odenecek_tutar):
        findings.append(
            Finding("odenecek_tutar", "grand_total", "Subtotal plus VAT is not the amount payable.")
        )

    return findings
