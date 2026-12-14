"""Generate the evaluation set: 50 made-up invoices as images, each with the answer beside it.

Run once, from the repo root; the output is committed, so nobody needs this to run the evaluation.

    pip install playwright pillow && playwright install chromium
    python tools/make_eval_set.py

The same seed gives the same invoices. 30 are clean renders, 20 are roughed up to look like a
phone photo: slightly rotated, blurred, unevenly lit and compressed.
"""

import io
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter
from playwright.sync_api import sync_playwright

OUT = Path("samples/eval")
COUNT, PHOTOS, SEED = 50, 20, 20261214
CENT = Decimal("0.01")

SELLERS = [
    ("Kuzeyrüzgâr Ambalaj San. ve Tic. A.Ş.", "Eskişehir", "KZR"),
    ("Değirmenönü Kırtasiye Ltd. Şti.", "Bursa", "DGR"),
    ("Çınaraltı Hırdavat ve Yapı Malz. A.Ş.", "Kütahya", "CNR"),
    ("Yıldıztepe Gıda Toptan Tic. Ltd. Şti.", "Balıkesir", "YTG"),
    ("Akçağlayan Temizlik Ürünleri San. A.Ş.", "Bilecik", "AKC"),
    ("Özışık Elektrik Malzemeleri Ltd. Şti.", "Afyonkarahisar", "OZI"),
    ("Gökçeöz Mobilya Aksesuarları A.Ş.", "Bandırma", "GKC"),
    ("Şimşekoğlu Lojistik Hizmetleri A.Ş.", "Uşak", "SMS"),
]
BUYER = ("Aurora Dağıtım ve Ticaret A.Ş.", "Atatürk Bulvarı No: 221, Kütahya", "730614825")
PRODUCTS = [
    ("Oluklu mukavva koli 40x30x25 cm", "adet", 18.40),
    ("Streç film 50 cm x 300 m", "rulo", 212.50),
    ("Koli bandı 45 mm x 100 m", "adet", 31.75),
    ("A4 fotokopi kâğıdı 80 g", "paket", 134.90),
    ("Tükenmez kalem mavi", "kutu", 86.00),
    ("Çelik dübel 10x100 mm", "kutu", 249.99),
    ("Ahşap vidası 4x40 mm", "kg", 97.25),
    ("Yüzey temizleyici 5 L", "bidon", 164.50),
    ("Kâğıt havlu 6'lı", "koli", 312.00),
    ("Şeker 25 kg", "çuval", 1185.00),
    ("Ayçiçek yağı 18 L", "teneke", 1420.75),
    ("LED ampul 9 W", "adet", 42.30),
    ("Uzatma kablosu 5 m", "adet", 189.90),
    ("Menteşe 35 mm frenli", "adet", 23.60),
    ("Kulp 128 mm mat siyah", "adet", 37.45),
    ("Şehirlerarası nakliye bedeli", "sefer", 6750.00),
    ("Palet 80x120 cm", "adet", 415.00),
    ("İş eldiveni nitril", "çift", 28.90),
]
LABELS = [
    {
        "no": "Fatura No",
        "date": "Fatura Tarihi",
        "vkn": "VKN",
        "sub": "Ara Toplam",
        "vat": "Hesaplanan KDV",
        "total": "Ödenecek Tutar",
        "order": "Sipariş No",
    },
    {
        "no": "Belge No",
        "date": "Düzenleme Tarihi",
        "vkn": "Vergi No",
        "sub": "Mal Hizmet Toplamı",
        "vat": "KDV",
        "total": "Genel Toplam",
        "order": "Sipariş",
    },
    {
        "no": "Fatura Numarası",
        "date": "Tarih",
        "vkn": "V.K.N.",
        "sub": "Toplam",
        "vat": "KDV Tutarı",
        "total": "Ödenecek Tutar",
        "order": "Sipariş Numarası",
    },
]
FONTS = ["DejaVu Sans", "DejaVu Serif", "Carlito", "Courier 10 Pitch", "DM Sans"]
STYLES = ["grid", "lines", "plain"]


def vkn(first9: str) -> str:
    total = 0
    for i in range(9):
        shifted = (int(first9[i]) + 9 - i) % 10
        weighted = (shifted * 2 ** (9 - i)) % 9
        if shifted != 0 and weighted == 0:
            weighted = 9
        total += weighted
    return first9 + str((10 - total % 10) % 10)


def tr(amount: Decimal) -> str:
    whole, cents = f"{amount:,.2f}".split(".")
    return whole.replace(",", ".") + "," + cents


def make(rng: random.Random, index: int) -> tuple[dict, str]:
    name, city, series = rng.choice(SELLERS)
    day = date(2026, 1, 1) + timedelta(days=rng.randrange(348))
    rate = rng.choice([1, 10, 20, 20, 20])
    paper = index % 10 == 9
    number = (
        f"{rng.choice('ABC')}-{rng.randrange(1000, 999999):06d}"
        if paper
        else f"{series}{day.year}{rng.randrange(1, 999_999_999):09d}"
    )
    order = None if index % 6 == 5 else f"SA-{day.year}-{rng.randrange(1, 9999):04d}"
    lines = []
    for product, unit, price in rng.sample(PRODUCTS, rng.choice([1, 2, 3, 3, 4, 5, 6, 8])):
        quantity = Decimal(rng.choice([1, 2, 3, 5, 8, 12, 20, 24, 40, 60, 120, 250]))
        unit_price = (
            Decimal(str(price)) * Decimal(rng.choice(["0.9", "1", "1", "1.15"]))
        ).quantize(CENT, ROUND_HALF_UP)
        lines.append(
            {
                "ad": product,
                "miktar": quantity,
                "birim": unit,
                "birim_fiyat": unit_price,
                "tutar": (quantity * unit_price).quantize(CENT, ROUND_HALF_UP),
            }
        )
    subtotal = sum((line["tutar"] for line in lines), Decimal(0))
    vat = (subtotal * rate / 100).quantize(CENT, ROUND_HALF_UP)
    seller_vkn = vkn(f"{rng.randrange(10**8, 10**9)}")
    expected = {
        "satici_adi": name,
        "satici_vkn": seller_vkn,
        "alici_adi": BUYER[0],
        "alici_vkn": vkn(BUYER[2]),
        "fatura_no": number,
        "fatura_tarihi": day.strftime("%d.%m.%Y"),
        "siparis_no": order,
        "kalemler": lines,
        "ara_toplam": subtotal,
        "kdv": vat,
        "odenecek_tutar": subtotal + vat,
    }

    label, font, style = rng.choice(LABELS), rng.choice(FONTS), rng.choice(STYLES)
    shown_date = day.strftime(rng.choice(["%d.%m.%Y", "%d.%m.%Y", "%d/%m/%Y"]))
    border = {"grid": "1px solid #777", "lines": "0; border-bottom:1px solid #999", "plain": "0"}[
        style
    ]
    rows = "".join(
        f"<tr><td>{n}</td><td>{line['ad']}</td><td class=r>{line['miktar']}</td><td>{line['birim']}</td>"
        f"<td class=r>{tr(line['birim_fiyat'])}</td><td class=r>%{rate}</td><td class=r>{tr(line['tutar'])}</td></tr>"
        for n, line in enumerate(lines, 1)
    )
    order_row = f"<br>{label['order']}: {order}" if order else ""
    head_left = (
        f"<div><h1>{name}</h1><small>Organize Sanayi Bölgesi {rng.randrange(1, 30)}. Cadde No: "
        f"{rng.randrange(1, 90)}, {city}<br>Vergi Dairesi: {city} · {label['vkn']}: {seller_vkn}</small></div>"
    )
    head_right = (
        f"<div class=meta><h1>{'e-FATURA' if not paper else 'FATURA'}</h1>{label['no']}: <b>{number}</b><br>"
        f"{label['date']}: <b>{shown_date}</b>{order_row}</div>"
    )
    html = f"""<meta charset=utf-8><style>
body{{font:{rng.choice([14, 15, 16])}px '{font}',sans-serif;margin:{rng.choice([30, 40, 56])}px;color:#111;width:920px}}
h1{{font-size:{rng.choice([22, 26])}px;margin:0}} small{{color:#444}}
table{{border-collapse:collapse;width:100%;margin-top:22px}} td,th{{border:{border};padding:7px 9px;text-align:left}}
th{{background:{rng.choice(["#eee", "#dde6ee", "#fff"])};border-bottom:2px solid #333}} .r{{text-align:right}}
.top{{display:flex;justify-content:space-between;gap:24px}} .meta{{text-align:right;white-space:nowrap}}
.box{{border:1px solid #888;padding:10px 14px;margin-top:18px;line-height:1.6}} .tot{{width:400px;margin-left:auto}}
</style>
<div class=top>{head_left}{head_right}</div>
<div class=box><b>SAYIN</b><br>{BUYER[0]}<br>{BUYER[1]}<br>Vergi Dairesi: Kütahya · {label["vkn"]}: {vkn(BUYER[2])}</div>
<table><tr><th>#</th><th>Mal / Hizmet</th><th>Miktar</th><th>Birim</th><th>Birim Fiyat</th><th>KDV</th><th>Tutar (TL)</th></tr>{rows}</table>
<table class=tot><tr><td>{label["sub"]}</td><td class=r>{tr(subtotal)}</td></tr>
<tr><td>{label["vat"]} (%{rate})</td><td class=r>{tr(vat)}</td></tr>
<tr><th>{label["total"]}</th><th class=r>{tr(subtotal + vat)} TL</th></tr></table>
<p><small>Bu belge test amaçlı üretilmiştir, firma ve tutarlar kurgusaldır.</small></p>"""
    return expected, html


def as_photo(rng: random.Random, png: bytes) -> bytes:
    page = Image.open(io.BytesIO(png)).convert("RGB")
    desk = Image.new("RGB", (page.width + 120, page.height + 120), (92, 84, 74))
    desk.paste(page, (60, 60))
    desk = desk.rotate(rng.uniform(-2.5, 2.5), resample=Image.BICUBIC, fillcolor=(92, 84, 74))
    shade = Image.linear_gradient("L").resize(desk.size).rotate(rng.choice([0, 90, 180, 270]))
    shade = shade.point(lambda value: 205 + value // 5)
    desk = ImageChops.multiply(desk, Image.merge("RGB", (shade, shade, shade)))
    desk = desk.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.1)))
    desk = ImageEnhance.Contrast(desk).enhance(rng.uniform(0.85, 0.97))
    out = io.BytesIO()
    desk.save(out, "JPEG", quality=rng.randrange(55, 75))
    return out.getvalue()


def main() -> None:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.*"):
        old.unlink()
    photos = set(rng.sample(range(COUNT), PHOTOS))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1040, "height": 600}, device_scale_factor=1.5)
        for index in range(COUNT):
            expected, html = make(rng, index)
            page.set_content(html)
            png = page.screenshot(full_page=True)
            stem = f"{index + 1:03d}-{'photo' if index in photos else 'clean'}"
            if index in photos:
                (OUT / f"{stem}.jpg").write_bytes(as_photo(rng, png))
            else:
                (OUT / f"{stem}.png").write_bytes(png)
            (OUT / f"{stem}.json").write_text(
                json.dumps(expected, ensure_ascii=False, indent=2, default=str) + "\n",
                encoding="utf-8",
            )
        browser.close()


if __name__ == "__main__":
    main()
