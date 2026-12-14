"""What an invoice looks like once it has been read.

A vision model fills this shape from a photo or a scan. Nothing here trusts the model: the types
only say what a well-formed answer is, and `checks.py` decides whether the answer can be right.
Money is `Decimal`, never `float`: 0.1 + 0.2 must be 0.3 in a ledger.
"""

import re
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_DAY_FIRST = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})")


class LineItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad: str
    miktar: Decimal
    birim: str
    birim_fiyat: Decimal
    tutar: Decimal


class Invoice(BaseModel):
    """One purchase invoice, with the field names the extraction prompt asks for."""

    model_config = ConfigDict(frozen=True)

    satici_adi: str
    satici_vkn: str
    alici_adi: str
    alici_vkn: str
    fatura_no: str
    fatura_tarihi: date
    siparis_no: str | None = None
    kalemler: list[LineItem] = Field(min_length=1)
    ara_toplam: Decimal
    kdv: Decimal
    odenecek_tutar: Decimal

    @field_validator("fatura_tarihi", mode="before")
    @classmethod
    def _turkish_date(cls, value: object) -> object:
        # Invoices print 09.12.2026 or 09/12/2026; ISO dates pass through untouched.
        if isinstance(value, str):
            match = _DAY_FIRST.fullmatch(value.strip())
            if match:
                day, month, year = (int(part) for part in match.groups())
                return date(year, month, day)
        return value

    @field_validator("satici_vkn", "alici_vkn", "fatura_no", mode="before")
    @classmethod
    def _no_spaces(cls, value: object) -> object:
        return "".join(value.split()) if isinstance(value, str) else value
