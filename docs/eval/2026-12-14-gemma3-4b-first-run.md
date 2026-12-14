# Reader evaluation: gemma3:4b

| | Invoices | Fully correct | Unreadable | Seconds each |
| --- | --- | --- | --- | --- |
| all | 50 | 0/50 (0%) | 0 | 10.0 |
| clean | 30 | 0/30 (0%) | 0 | 9.9 |
| photo | 20 | 0/20 (0%) | 0 | 10.2 |

## What the checks did

- Invoices with a wrong field that were stopped (a failed check, or no usable answer): 31/50 (62%)
- Invoices with a wrong field that passed every check: 19
- Correct invoices stopped by mistake: 0/0

## By field

| Field | Right |
| --- | --- |
| satici_adi | 30/50 (60%) |
| satici_vkn | 35/50 (70%) |
| alici_adi | 43/50 (86%) |
| alici_vkn | 43/50 (86%) |
| fatura_no | 16/50 (32%) |
| fatura_tarihi | 49/50 (98%) |
| siparis_no | 18/50 (36%) |
| ara_toplam | 41/50 (82%) |
| kdv | 40/50 (80%) |
| odenecek_tutar | 39/50 (78%) |
| kalem.ad | 143/191 (75%) |
| kalem.miktar | 191/191 (100%) |
| kalem.birim | 181/191 (95%) |
| kalem.birim_fiyat | 172/191 (90%) |
| kalem.tutar | 171/191 (90%) |

## Wrong fields

- 001-clean (PASSED): fatura_no
- 002-photo (stopped): satici_adi, satici_vkn, siparis_no, kalemler[2].tutar
- 003-photo (stopped): satici_vkn, siparis_no, kalemler[0].ad, kalemler[1].ad, kalemler[2].birim_fiyat
- 004-photo (PASSED): satici_adi, siparis_no, kalemler[3].ad
- 005-photo (stopped): satici_adi, satici_vkn, alici_adi, alici_vkn, fatura_no, fatura_tarihi …
- 006-photo (stopped): satici_adi, alici_adi, fatura_no, kalemler[1].ad, kalemler[3].tutar, kalemler[7].ad
- 007-clean (stopped): fatura_no, siparis_no, kdv, odenecek_tutar, kalemler[1].ad, kalemler[2].birim …
- 008-photo (stopped): satici_adi, satici_vkn, fatura_no, siparis_no, kdv, odenecek_tutar …
- 009-clean (PASSED): siparis_no, kalemler[3].birim
- 010-clean (stopped): siparis_no, ara_toplam, kdv, odenecek_tutar, kalemler[0].ad, kalemler[1].ad …
- 011-photo (PASSED): satici_adi, fatura_no, kalemler[0].ad
- 012-photo (PASSED): satici_adi, satici_vkn, alici_adi, alici_vkn, kalemler[0].ad
- 013-clean (PASSED): fatura_no
- 014-clean (PASSED): fatura_no, siparis_no
- 015-clean (PASSED): fatura_no, siparis_no, kalemler[0].ad
- 016-photo (stopped): satici_adi, satici_vkn, alici_vkn, fatura_no, siparis_no, kalemler[1].ad …
- 017-clean (stopped): fatura_no, siparis_no, kalemler[0].birim_fiyat
- 018-clean (stopped): satici_adi, fatura_no, ara_toplam, kalemler[1].ad, kalemler[2].ad
- 019-clean (PASSED): fatura_no, kalemler[0].birim
- 020-photo (stopped): satici_vkn, siparis_no, kalemler[2].ad
- 021-clean (PASSED): fatura_no, kalemler[1].ad
- 022-photo (PASSED): satici_adi, fatura_no, siparis_no
- 023-clean (stopped): satici_adi, alici_vkn, fatura_no, siparis_no, kdv, kalemler[2].ad …
- 024-clean (stopped): satici_adi, fatura_no, kalemler[0].tutar
- 025-photo (stopped): fatura_no, siparis_no, ara_toplam, kdv, odenecek_tutar, kalemler[2].birim_fiyat …
- 026-clean (PASSED): fatura_no, siparis_no, kalemler[2].birim
- 027-photo (stopped): siparis_no, kalemler[0].tutar, kalemler[1].birim, kalemler[2].ad, kalemler[3].ad
- 028-clean (stopped): satici_vkn, fatura_no, ara_toplam
- 029-clean (stopped): satici_adi, satici_vkn, siparis_no, ara_toplam, odenecek_tutar, kalemler[0].tutar
- 030-clean (stopped): satici_adi, odenecek_tutar
- 031-clean (stopped): satici_adi, fatura_no, siparis_no, kdv, odenecek_tutar, kalemler[3].ad
- 032-clean (stopped): satici_adi, fatura_no, ara_toplam, kdv, odenecek_tutar, kalemler[0].ad …
- 033-clean (PASSED): fatura_no, siparis_no, kalemler[3].ad
- 034-photo (stopped): alici_adi, fatura_no, siparis_no, kalemler[0].birim_fiyat, kalemler[1].ad, kalemler[1].birim_fiyat
- 035-clean (PASSED): fatura_no, siparis_no
- 036-photo (stopped): satici_adi, satici_vkn, alici_adi, alici_vkn, fatura_no
- 037-photo (stopped): satici_vkn, fatura_no, kalemler[2].ad, kalemler[3].ad
- 038-clean (stopped): satici_adi, siparis_no, ara_toplam, kdv, kalemler[1].tutar, kalemler[2].tutar …
- 039-clean (stopped): odenecek_tutar
- 040-clean (stopped): satici_vkn, alici_vkn, fatura_no, siparis_no, kalemler[0].ad, kalemler[0].tutar …
- 041-photo (stopped): satici_vkn, fatura_no, siparis_no, ara_toplam, kdv, odenecek_tutar …
- 042-clean (PASSED): fatura_no
- 043-clean (stopped): satici_adi, siparis_no, kalemler[0].ad, kalemler[1].birim_fiyat, kalemler[2].birim_fiyat
- 044-clean (PASSED): siparis_no
- 045-clean (PASSED): fatura_no, siparis_no
- 046-photo (stopped): satici_adi, satici_vkn, alici_adi, alici_vkn, fatura_no, siparis_no …
- 047-clean (stopped): fatura_no, ara_toplam, odenecek_tutar, kalemler[1].tutar, kalemler[2].ad
- 048-clean (PASSED): fatura_no, kalemler[2].ad
- 049-photo (PASSED): siparis_no
- 050-photo (stopped): satici_vkn, alici_adi, siparis_no, kalemler[3].ad
