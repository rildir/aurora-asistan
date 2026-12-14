"""From an image of an invoice to an `Invoice` and the findings against it."""

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from aurora.invoice.checks import Finding, check_invoice
from aurora.invoice.schema import Invoice
from aurora.llm import VisionModel

PROMPT = """Bu bir fatura görüntüsü. Faturadaki bilgileri JSON olarak çıkar.

Kurallar:
- Yalnızca görüntüde yazanı yaz. Tahmin etme, hesaplama yapma.
- Numaraları (VKN, fatura no, sipariş no) hane hane, olduğu gibi kopyala.
- Tutarları sayı olarak yaz: 4.600,00 yerine 4600.00
- Tarihi GG.AA.YYYY biçiminde yaz.
- Sipariş no görünmüyorsa null yaz."""

_TEXT = {"type": "string"}
_NUMBER = {"type": "number"}

# Written by hand, not generated from the Pydantic model: this is what the model is asked for,
# and it is kept to the plain types every structured-output implementation supports.
EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "satici_adi": _TEXT,
        "satici_vkn": _TEXT,
        "alici_adi": _TEXT,
        "alici_vkn": _TEXT,
        "fatura_no": _TEXT,
        "fatura_tarihi": _TEXT,
        "siparis_no": {"type": ["string", "null"]},
        "kalemler": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ad": _TEXT,
                    "miktar": _NUMBER,
                    "birim": _TEXT,
                    "birim_fiyat": _NUMBER,
                    "tutar": _NUMBER,
                },
                "required": ["ad", "miktar", "birim", "birim_fiyat", "tutar"],
            },
        },
        "ara_toplam": _NUMBER,
        "kdv": _NUMBER,
        "odenecek_tutar": _NUMBER,
    },
    "required": [
        "satici_adi",
        "satici_vkn",
        "alici_adi",
        "alici_vkn",
        "fatura_no",
        "fatura_tarihi",
        "kalemler",
        "ara_toplam",
        "kdv",
        "odenecek_tutar",
    ],
}


class UnreadableInvoice(ValueError):
    """The model answered, but not with an invoice. `raw` is what it said."""

    def __init__(self, reason: str, raw: str) -> None:
        super().__init__(reason)
        self.raw = raw


@dataclass(frozen=True)
class Reading:
    invoice: Invoice
    findings: list[Finding]

    @property
    def needs_attention(self) -> bool:
        return bool(self.findings)


def read_invoice(image: bytes, model: VisionModel) -> Reading:
    raw = model.read_json(PROMPT, image, EXTRACTION_SCHEMA)
    try:
        # parse_float keeps 18.40 as Decimal("18.40"); a float in between would round it.
        data = json.loads(raw, parse_float=Decimal)
        invoice = Invoice.model_validate(data)
    except json.JSONDecodeError as error:
        raise UnreadableInvoice(f"The answer is not JSON: {error.msg}", raw) from error
    except (ValidationError, ValueError) as error:
        raise UnreadableInvoice(f"The answer is not an invoice: {error}", raw) from error
    return Reading(invoice, check_invoice(invoice))
