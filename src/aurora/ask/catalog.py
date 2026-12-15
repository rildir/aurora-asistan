"""Everything that can be asked: the measures, and the ways to slice them.

This is the whole vocabulary. The model never writes SQL; it picks a measure and dimensions from
here, and `query.py` turns that into a query. What is not in this file cannot be asked, which is
also why nothing can be deleted or made up.
"""

from dataclasses import dataclass
from typing import Literal

Unit = Literal["kurus", "adet"]


@dataclass(frozen=True)
class Dimension:
    name: str
    label: str
    sql: str  # {date} is replaced with the metric's own date column
    values: str | None = None  # a query listing every stored value; None for dates


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    description: str
    unit: Unit
    value: str
    source: str
    dimensions: tuple[str, ...]
    date: str | None = None  # None: a snapshot of now, a period makes no sense
    where: str | None = None


DIMENSIONS = {
    d.name: d
    for d in (
        Dimension("ay", "Ay", "substr({date}, 1, 7)"),
        Dimension("sube", "Şube", "b.name", "SELECT name FROM branches"),
        Dimension("urun", "Ürün", "p.name", "SELECT name FROM products"),
        Dimension(
            "kategori", "Ürün kategorisi", "p.category", "SELECT DISTINCT category FROM products"
        ),
        Dimension("musteri", "Müşteri", "c.name", "SELECT name FROM customers"),
        Dimension(
            "segment", "Müşteri segmenti", "c.segment", "SELECT DISTINCT segment FROM customers"
        ),
        Dimension(
            "musteri_sehri", "Müşterinin şehri", "c.city", "SELECT DISTINCT city FROM customers"
        ),
        Dimension("tedarikci", "Tedarikçi", "s.name", "SELECT name FROM suppliers"),
        Dimension(
            "etkinlik_turu", "Etkinlik türü", "v.kind", "SELECT DISTINCT kind FROM venue_bookings"
        ),
        # one row per booking, for "which wedding earned the least"
        Dimension("etkinlik", "Etkinlik", "v.event_date || ', ' || b.name || ', ' || v.kind"),
    )
}

_SALES = (
    "sales_lines l JOIN sales_orders o ON o.id = l.order_id"
    " JOIN products p ON p.id = l.product_id"
    " JOIN customers c ON c.id = o.customer_id"
    " JOIN branches b ON b.id = o.branch_id"
)
_SALES_DIMS = ("ay", "sube", "urun", "kategori", "musteri", "segment", "musteri_sehri")
_PURCHASES = (
    "purchase_lines l JOIN purchase_orders o ON o.id = l.order_id"
    " JOIN products p ON p.id = l.product_id"
    " JOIN suppliers s ON s.id = o.supplier_id"
)
_PURCHASE_DIMS = ("ay", "urun", "kategori", "tedarikci")
_VENUES = "venue_bookings v JOIN branches b ON b.id = v.branch_id"
_VENUE_DIMS = ("ay", "sube", "etkinlik_turu", "etkinlik")
_INVOICES = (
    "invoices i JOIN sales_orders o ON o.id = i.order_id"
    " JOIN customers c ON c.id = o.customer_id"
    " JOIN branches b ON b.id = o.branch_id"
)
_INVOICE_DIMS = ("ay", "sube", "musteri", "segment", "musteri_sehri")

METRICS = {
    m.name: m
    for m in (
        Metric(
            "ciro",
            "Satış cirosu",
            "Tamamlanan satış siparişlerinin tutarı. Mağaza satışları, mekanlar dahil değil."
            " Şöyle de sorulur: satış tutarı, hasılat, müşterinin yaptığı alışveriş.",
            "kurus",
            "sum(l.quantity * l.unit_price_kurus)",
            _SALES,
            _SALES_DIMS,
            "o.order_date",
            "o.status = 'tamamlandi'",
        ),
        Metric(
            "satis_adedi",
            "Satılan miktar",
            "Tamamlanan siparişlerde satılan ürün miktarı.",
            "adet",
            "sum(l.quantity)",
            _SALES,
            _SALES_DIMS,
            "o.order_date",
            "o.status = 'tamamlandi'",
        ),
        Metric(
            "siparis_sayisi",
            "Sipariş sayısı",
            "Tamamlanan satış siparişlerinin sayısı.",
            "adet",
            "count(DISTINCT o.id)",
            _SALES,
            _SALES_DIMS,
            "o.order_date",
            "o.status = 'tamamlandi'",
        ),
        Metric(
            "musteri_sayisi",
            "Alışveriş yapan müşteri sayısı",
            "En az bir tamamlanan siparişi olan farklı müşterilerin sayısı."
            " Şöyle de sorulur: kaç müşteri alışveriş yaptı, kaç müşteriyle çalıştık.",
            "adet",
            "count(DISTINCT c.id)",
            _SALES,
            ("ay", "sube", "urun", "kategori", "segment", "musteri_sehri"),
            "o.order_date",
            "o.status = 'tamamlandi'",
        ),
        Metric(
            "iptal_sayisi",
            "İptal edilen sipariş sayısı",
            "İptal edilen satış siparişlerinin sayısı.",
            "adet",
            "count(DISTINCT o.id)",
            _SALES,
            _SALES_DIMS,
            "o.order_date",
            "o.status = 'iptal'",
        ),
        Metric(
            "alis_tutari",
            "Satın alma tutarı",
            "Tedarikçilerden yapılan alımların tutarı."
            " Şöyle de sorulur: satın alma, alım, tedarikçiye yapılan harcama.",
            "kurus",
            "sum(l.quantity * l.unit_price_kurus)",
            _PURCHASES,
            _PURCHASE_DIMS,
            "o.order_date",
        ),
        Metric(
            "ortalama_alis_fiyati",
            "Ortalama alış fiyatı",
            "Bir ürünün birim alış fiyatı, alınan miktara göre ağırlıklı ortalama.",
            "kurus",
            "sum(l.quantity * l.unit_price_kurus) / sum(l.quantity)",
            _PURCHASES,
            _PURCHASE_DIMS,
            "o.order_date",
        ),
        Metric(
            "mekan_cirosu",
            "Mekan cirosu",
            "Düğün ve etkinlik mekanlarının rezervasyon geliri."
            " Şöyle de sorulur: etkinlik geliri, mekanların cirosu, düğün geliri.",
            "kurus",
            "sum(v.revenue_kurus)",
            _VENUES,
            _VENUE_DIMS,
            "v.event_date",
        ),
        Metric(
            "rezervasyon_sayisi",
            "Rezervasyon sayısı",
            "Mekanlarda yapılan etkinlik sayısı. Şöyle de sorulur: kaç düğün, kaç etkinlik.",
            "adet",
            "count(*)",
            _VENUES,
            _VENUE_DIMS,
            "v.event_date",
        ),
        Metric(
            "misafir_sayisi",
            "Misafir sayısı",
            "Mekanlardaki etkinliklere gelen toplam misafir.",
            "adet",
            "sum(v.guests)",
            _VENUES,
            _VENUE_DIMS,
            "v.event_date",
        ),
        Metric(
            "acik_alacak",
            "Açık alacak",
            "Henüz tahsil edilmemiş faturaların tutarı. Dönem fatura tarihine göredir."
            " Şöyle de sorulur: müşterinin bize borcu, tahsil edilmemiş tutar.",
            "kurus",
            "sum(i.amount_kurus)",
            _INVOICES,
            _INVOICE_DIMS,
            "i.invoice_date",
            "i.paid_date IS NULL",
        ),
        Metric(
            "vadesi_gecmis_alacak",
            "Vadesi geçmiş alacak",
            "Vadesi geçtiği hâlde tahsil edilmemiş faturaların tutarı.",
            "kurus",
            "sum(i.amount_kurus)",
            _INVOICES,
            _INVOICE_DIMS,
            "i.invoice_date",
            "i.paid_date IS NULL AND i.due_date < :today",
        ),
        Metric(
            "stok",
            "Eldeki stok",
            "Depoda şu an bulunan miktar. Dönem verilmez. Şöyle de sorulur: stokta kalan, eldeki.",
            "adet",
            "sum(m.quantity)",
            "stock_movements m JOIN products p ON p.id = m.product_id",
            ("urun", "kategori"),
        ),
    )
}

# "En çok alışveriş yapan 10 müşteri": customers are to be ranked, and the model picked a measure
# that has no customers to rank. Counting customers per customer is always 1, and "alışveriş"
# reads as "alış" to a model but purchases come from suppliers. Both mean revenue per customer.
RANKS_CUSTOMERS_BY = {"musteri_sayisi": "ciro", "alis_tutari": "ciro"}

# The same kind of measure on the other side of the business. A question about "Aurora Bahçe'nin
# cirosu" means venue revenue even though it says "ciro", because Aurora Bahçe is a venue.
SIBLINGS = {
    "ciro": "mekan_cirosu",
    "mekan_cirosu": "ciro",
    "siparis_sayisi": "rezervasyon_sayisi",
    "rezervasyon_sayisi": "siparis_sayisi",
}
