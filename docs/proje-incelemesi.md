# Teknik servis: ekranlar ve kalan işler

İnceleme kapsamı: Flask rotaları, Jinja ekranları ve yazdırma şablonu, PostgreSQL yordamları ve kısıtları, yerel kurulum, testler ve GitHub Actions. İnceleme sırasında GitHub'daki [ana dalın test koşumu](https://github.com/OnurAzak/teknik-servis-yonetim-sistemi/actions/runs/47358694563) başarılıydı. Yeni ekranlar ve bildirimler yerel özellik dalında doğrulandı.

## Kullanıcıya verilen dönütler

| Akış | Başarılı durumda | Boş, eksik veya başarısız durumda |
|---|---|---|
| Servis listesi ve filtreler | Sonuçlar ve liste sınırı görünür. | Henüz kayıt olmaması ile arama veya filtrenin sonuç vermemesi ayrı açıklanır. |
| Müşteri ve cihaz kabulü | Müşteri cihaz formuna, cihaz servis formuna seçili taşınır; ilgili formda onay görünür. | Hatalı alan, kayıtlı seri numarası veya eksik müşteri/model/tür açıklanır. |
| Servis kaydı ve durum | Açılan kaydın numarası, durum güncellemesi ve teslim onayı gösterilir. | Geçersiz geçiş reddedilir. Fatura veya tahsilat eksikse teslimden önce yapılacak iş gösterilir. |
| Parça kataloğu ve stok | Yeni parça veya stok girişi onaylanır; parça az stok listesinden çıkmışsa nedeni yazılır. | Eksik katalog bilgisi, boş liste, geçersiz adet ve arada değişen stok açıklanır. |
| Serviste parça kullanımı | Stoktan düşme ve stoka iade onaylanır. | Stokta uyumlu parça yoksa, adet yetersizse veya kayıt faturalanmışsa nedeni gösterilir. |
| Fatura ve tahsilat | Fatura ve tahsilat ayrı onaylanır; bakiye güncellenir. | Onarım, fatura veya bakiye koşulları açıklanır. Fazla tahsilat başarılı gösterilmez. |
| Tahsilat raporu | Veri varsa dönem özeti; özel tarih aralığında her iki veri türü varsa bulunan adetler gösterilir. | Yalnız fatura, yalnız ödeme ve iki türün de bulunmaması ayrıdır. Tarih hatası formda görünür. |
| Teslim fişi | Teslimden sonra fişe ulaşılır. Yazdırma önizlemesini tarayıcı açar. | Erken veya bulunamayan fiş isteğinde neden açıklanır. Tarayıcı, baskının yapıldığını uygulamaya doğrulamaz. |
| Genel hatalar | — | Geçersiz form, bulunamayan sayfa, fazla büyük form ve veritabanına bağlanamama durumları Türkçe açıklanır. |

İşlem onayları başarılı kayıttan sonra bir kez gösterilir. Rapor okumaya ve aramaya yapılan normal boş sonuçlar bilgi olarak gösterilir; form ve istek hataları ayrıdır.

## Yol haritası

| Sıra | Aşama | Durum ve bitiş ölçütü |
|---|---|---|
| 1 | Servis kapanışı ve veritabanı güncellemesi | Tamamlandı: İptal/Onarılamadı geçmişe yazılır, aktif listeden çıkar, faturalı kayıt korunur. İlk sürümlü SQL güncellemesi mevcut veriye uygulanabilir. |
| 2 | Katalog yönetimi | Tamamlandı: model, teknisyen ve arıza kategorisi uygulamadan eklenebilir, düzenlenebilir ve pasife alınabilir. Pasif seçenekler yeni formlarda görünmez; geçmiş kayıtların bağlantıları korunur. Cihaz türü ve tedarikçi yönetimi ihtiyaç olursa eklenir. |
| 3 | Teslim provası ve testler | PostgreSQL 18.7 üzerinde SQL kontrolleri, 6 uygulama testi ve mevcut veritabanından yükseltme doğrulandı. Tarayıcıda teslim ve onarımsız kapanış ile A4 PDF önizlemesi denendi. Garuda’da son kontrol için [teslim provası](../README.md#teslim-provası) adımlarını izle. |
| 4 | Paylaşımlı kullanım | İhtiyaç olursa başla: kullanıcı hesabı, işlem yetkileri ve işlem yapan kişinin kaydı. Faturalı servis iptali, para iadesi veya onarımsız cihaz için iade belgesi gerekiyorsa kuralları ayrı belirle. |

Karşılaştırma için [auto-repair-saas](https://github.com/wangonya/auto-repair-saas#modules) iş öncesi teklif/onay ile araç, kişi ve personel yönetimini ayrı modüllerde ele alıyor. Bu ayrım, katalog yönetimi ve gerekirse müşteri onayı için fikir veriyor. [Bucks](https://github.com/nirnejak/store-management-app) da bir tamir dükkânı uygulaması; README kurulumu anlatıyor fakat özellikler hakkında ayrıntı vermiyor.
