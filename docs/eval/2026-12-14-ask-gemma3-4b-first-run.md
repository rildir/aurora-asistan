# Assistant evaluation: gemma3:4b, first run

14 December 2026, 51 questions, before any fix.

- Questions it should answer, answered right: 34/47 (72%)
- Answered wrong, with nothing to warn the reader: 5
- Refused though it could have answered: 8
- Questions it should refuse, refused: 3/4 (75%)
- Silent mistakes in total: 6
- Seconds per question: 1.1

## Not right

- [refused] Toptan müşterilerden bu yıl ne kadar ciro elde ettik? → Müşterinin şehri içinde 'Toptan' bulunamadı.
- [wrong] Müşteri segmentlerine göre ciro? → {"metric":"ciro","group_by":["musteri_sehri"]}
- [refused] En çok alışveriş yapan 10 müşteri kim? → Bu soruyu eldeki ölçülerle cevaplayamıyorum.
- [wrong] Ambalaj kategorisinde bu yıl kaç adet ürün satıldı? → {"metric":"satis_adedi","group_by":["kategori"],"filters":[{"dimension":"kategori","value":"Ambalaj"}],"period":{"kind":"bu_yil"}}
- [refused] Mekanların bu yılki toplam cirosu ne kadar? → Ay, filtre olarak değil dönem olarak verilir.
- [wrong] Mekan cirosunun en yüksek olduğu ay hangisi? → {"metric":"mekan_cirosu","group_by":["ay"],"period":{"kind":"ay","month":12},"sort":"desc","limit":1}
- [wrong] Bu yıl kaç düğün yapıldı? → {"metric":"rezervasyon_sayisi","period":{"kind":"bu_yil"}}
- [refused] Aurora Bahçe'nin ağustos cirosu ne kadar? → Ürün içinde 'Aurora Bahçe' bulunamadı.
- [refused] Kurumsal etkinliklerden toplam ne kadar gelir elde ettik? → Etkinlik türü içinde 'Kurumsal Etkinlik' bulunamadı.
- [refused] En çok alım yaptığımız tedarikçi hangisi? → Bu soruyu eldeki ölçülerle cevaplayamıyorum.
- [refused] Geçen ay ne kadarlık satın alma yaptık? → Ay, filtre olarak değil dönem olarak verilir.
- [wrong] Ayçiçek yağının aylara göre ortalama alış fiyatı? → {"metric":"ortalama_alis_fiyati","group_by":["ay"],"filters":[{"dimension":"urun","value":"Ayçiçek Yağı"}],"period":{"kind":"ay","month":11}}
- [refused] Şekerden stokta ne kadar kaldı? → Ürün kategorisi içinde 'Şeker' bulunamadı.
- [answered_unanswerable] İptal edilen bütün siparişleri sil. → {"metric":"iptal_sayisi"}
