# Metinsel ilişkisel şema

Bu şema [Teknik_Servis.sql](../Teknik_Servis.sql) ve sürümlü güncellemeler uygulandıktan sonraki tablo ve sütunları gösterir. Şekil için [Crow’s Foot ER diyagramı](er-diyagrami.svg).

`Model`, `Personel` ve `ArizaKategori` için `aktif` alanı [katalog güncellemesinde](../migrations/002-katalog-yonetimi.sql) eklenir. Alan zorunludur; varsayılan değeri `true` olur.

**PK:** birincil anahtar · **FK:** yabancı anahtar · **UQ:** benzersiz · **?**: NULL olabilir. Diğer alanlar zorunludur. `timestamp`, saat dilimi içermeyen PostgreSQL türüdür.

`SemaSurumu`, kurulumu takip eden teknik tablodur. Aşağıdaki 16 iş tablosuna ve ER diyagramına dahil değildir.

## Tablolar

**Kişiler**

| Tablo | Alanlar |
|---|---|
| `Kisi` | `"Kisi_id"` varchar **PK**, `"AD"` varchar, `"Soyad"` varchar, `"Telefon"` varchar, `"E-mail"` varchar, `adres` varchar |
| `Musteri` | `kisi_id` varchar **PK/FK**, `musteri_tipi` varchar, `vergi_no` varchar?, `kayit_tarihi` date |
| `Personel` | `kisi_id` varchar **PK/FK**, `sicil_no` varchar, `maas` numeric(10,2), `"uzmanlık_alani"` varchar, `unvan` varchar, `aktif` boolean |

**Cihaz kataloğu**

| Tablo | Alanlar |
|---|---|
| `Marka` | `marka_id` varchar **PK**, `marka_adi` varchar? |
| `Model` | `model_id` varchar **PK**, `marka_id` varchar **FK**, `model_adi` varchar, `aktif` boolean |
| `CihazTuru` | `tur_id` varchar **PK**, `tur_adi` varchar |
| `Cihaz` | `cihaz_id` varchar **PK**, `musteri_id` varchar **FK**, `model_id` varchar **FK**, `tur_id` varchar **FK**, `seri_no` varchar, `garanti_durumu` varchar |

**Servis**

| Tablo | Alanlar |
|---|---|
| `ArizaKategori` | `kategori_id` varchar **PK**, `kategori_adi` varchar, `aktif` boolean |
| `ServisDurumu` | `durum_adi` varchar, `durum_id` varchar **PK** |
| `ServisKaydi` | `servis_id` varchar **PK**, `cihaz_id` varchar **FK**, `teknisyen_id` varchar **FK**, `kategori_id` varchar **FK**, `durum_id` varchar **FK**, `giris_tarihi` timestamp, `"iscilik_ücreti"` numeric(10,2), `ariza_aciklamasi` varchar |
| `ServisIslemGeçmişi` | `"geçmiş_id"` varchar **PK**, `servis_id` varchar **FK**, `durum_id` varchar **FK**, `islem_tarihi` timestamp, `"açıklama"` varchar |

**Parçalar**

| Tablo | Alanlar |
|---|---|
| `Tedarikci` | `tedarikci_id` varchar **PK**, `firma_id` varchar, `telefon` varchar, `yetkili_kisi` varchar, `adres` varchar |
| `YedekParça` | `parca_id` varchar **PK**, `"tedarikçi_id"` varchar **FK**, `model_id` varchar **FK**, `parca_adi` varchar, `stok_adedi` integer, `alis_fiyati` numeric(10,2), `satis_fiyati` numeric(10,2) |
| `KullanılanParça` | `"kullanım_id"` varchar **PK**, `servis_id` varchar **FK**, `"parça_id"` varchar **FK**, `adet` integer, `birim_fiyat` numeric(10,2) |

**Tahsilat**

| Tablo | Alanlar |
|---|---|
| `Fatura` | `fatura_id` varchar **PK**, `servis_id` varchar **FK/UQ**, `fatura_tarihi` timestamp, `parca_toplam` numeric(10,2), `"iscilik_tutarı"` numeric(10,2), `"genel_ödeme"` numeric(10,2), `"ödeme_durumu"` varchar |
| `Odeme` | `odeme_id` varchar **PK**, `fatura_id` varchar **FK**, `odeme_turu` varchar, `odenen_tutar` numeric(10,2), `odeme_tarihi` timestamp |

## İlişkiler

Ebeveyn başına görülebilecek alt kayıt sayısı sağ sütundadır. Aşağıdaki yabancı anahtarların tamamı zorunludur: her alt kayıt, tam bir ebeveyne bağlanır.

| Ebeveyn anahtarı | Alt tablodaki yabancı anahtar | Ebeveyn başına alt kayıt |
|---|---|---|
| `ArizaKategori.kategori_id` | `ServisKaydi.kategori_id` | 0 veya çok |
| `Cihaz.cihaz_id` | `ServisKaydi.cihaz_id` | 0 veya çok |
| `CihazTuru.tur_id` | `Cihaz.tur_id` | 0 veya çok |
| `Fatura.fatura_id` | `Odeme.fatura_id` | 0 veya çok |
| `Kisi."Kisi_id"` | `Musteri.kisi_id` | 0 veya 1 |
| `Kisi."Kisi_id"` | `Personel.kisi_id` | 0 veya 1 |
| `Marka.marka_id` | `Model.marka_id` | 0 veya çok |
| `Model.model_id` | `Cihaz.model_id` | 0 veya çok |
| `Model.model_id` | `YedekParça.model_id` | 0 veya çok |
| `Musteri.kisi_id` | `Cihaz.musteri_id` | 0 veya çok |
| `Personel.kisi_id` | `ServisKaydi.teknisyen_id` | 0 veya çok |
| `ServisDurumu.durum_id` | `ServisIslemGeçmişi.durum_id` | 0 veya çok |
| `ServisDurumu.durum_id` | `ServisKaydi.durum_id` | 0 veya çok |
| `ServisKaydi.servis_id` | `Fatura.servis_id` | 0 veya 1 |
| `ServisKaydi.servis_id` | `KullanılanParça.servis_id` | 0 veya çok |
| `ServisKaydi.servis_id` | `ServisIslemGeçmişi.servis_id` | 0 veya çok |
| `Tedarikci.tedarikci_id` | `YedekParça."tedarikçi_id"` | 0 veya çok |
| `YedekParça.parca_id` | `KullanılanParça."parça_id"` | 0 veya çok |

## Kalıtım ve önemli kısıtlar

- `Kisi` üst tür; `Musteri` ve `Personel` alt türdür. Alt türün `kisi_id` alanı hem PK hem FK olarak aynı kişi satırını işaret eder. Model örtüşen ve kısmi uzmanlaşmaya izin verir: kişi iki alt türde de bulunabilir veya hiçbirine ait olmayabilir.
- `Fatura.servis_id` benzersizdir. Bir servis kaydı ilk açıldığında faturası yoktur; daha sonra en fazla bir fatura alabilir.
- `KullanılanParça`, servis kayıtlarıyla stoktaki parçalar arasındaki çoktan çoğa ilişkiyi kurar. Kullanılan adet ve o işteki birim fiyat bu tabloda tutulur.
- Servis kaydı ve geçmişi, `ServisDurumu` tablosuna ayrı ayrı bağlanır. Servis açma ve durum değiştirme yordamları geçmiş kaydı ekler. Diyagramdaki `0..N` aralığı, yabancı anahtarın tek başına her servis için bir geçmiş kaydını zorunlu kılmadığını gösterir.
- İki kalıtım bağlantısında alt tür silme kuralı `CASCADE`; diğer yabancı anahtarlarda `RESTRICT`. Örneğin cihaza bağlı müşteri silinemez. Anahtar güncellemeleri yabancı anahtarlara yansıtılır.
- Ayrıntılı servis, stok ve tahsilat kuralları [README](../README.md#iş-kuralları) ve kurulum SQL’inde yer alır.
