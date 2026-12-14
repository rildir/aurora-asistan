import json
from pathlib import Path
from typing import Any

import pytest

from aurora.invoice import Invoice, check_invoice, is_valid_vkn

SAMPLE = Path(__file__).parent.parent / "samples/invoices/kzr-2026-0001.expected.json"


def sample(**changes: Any) -> Invoice:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    data.update(changes)
    return Invoice.model_validate(data)


def codes(invoice: Invoice) -> list[str]:
    return [finding.code for finding in check_invoice(invoice)]


def test_a_correctly_read_invoice_has_no_findings() -> None:
    assert check_invoice(sample()) == []


def test_the_printed_date_is_read_as_day_month_year() -> None:
    assert sample().fatura_tarihi.isoformat() == "2026-12-09"


def test_the_misread_gemma3_made_on_the_first_run_is_caught() -> None:
    # 2026-12-14, gemma3:4b, twice in a row: two digits of the invoice number swapped.
    misread = sample(fatura_no="KZR2020600004871")
    findings = check_invoice(misread)
    assert [(f.field, f.code) for f in findings] == [("fatura_no", "invoice_no_year")]


@pytest.mark.parametrize("vkn", ["4812039577", "7306148253"])
def test_valid_tax_numbers_pass(vkn: str) -> None:
    assert is_valid_vkn(vkn)


@pytest.mark.parametrize(
    "vkn", ["4812039578", "4812093577", "481203957", "48120395770", "48120395A7"]
)
def test_a_wrong_digit_a_swap_or_a_wrong_length_fails(vkn: str) -> None:
    assert not is_valid_vkn(vkn)


def test_one_misread_digit_in_a_tax_number_is_reported_on_that_field() -> None:
    assert [(f.field, f.code) for f in check_invoice(sample(alici_vkn="7306148258"))] == [
        ("alici_vkn", "vkn_checksum")
    ]


def test_a_misread_line_total_is_reported_with_the_subtotal_it_breaks() -> None:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    data["kalemler"][1]["tutar"] = 8600.00
    findings = check_invoice(Invoice.model_validate(data))
    assert [(f.field, f.code) for f in findings] == [
        ("kalemler[1].tutar", "line_total"),
        ("ara_toplam", "subtotal"),
    ]


def test_a_misread_grand_total_is_caught() -> None:
    assert codes(sample(odenecek_tutar=20992.00)) == ["grand_total"]


def test_a_paper_invoice_number_is_a_warning_not_an_error() -> None:
    (finding,) = check_invoice(sample(fatura_no="A-004871"))
    assert (finding.code, finding.severity) == ("invoice_no_format", "warning")


def test_spaces_inside_numbers_are_dropped_before_checking() -> None:
    assert check_invoice(sample(satici_vkn="481 203 9577", fatura_no="KZR 2026 000004871")) == []


@pytest.mark.parametrize("printed", ["09.12.2026", "09/12/2026", "9-12-2026", "2026-12-09"])
def test_the_usual_ways_a_date_is_printed_are_all_read(printed: str) -> None:
    assert sample(fatura_tarihi=printed).fatura_tarihi.isoformat() == "2026-12-09"
