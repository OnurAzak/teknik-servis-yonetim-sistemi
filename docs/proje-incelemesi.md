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

## Önerilen sıra

1. **İptal ve onarılamadı akışı.** Şu an durum yordamı yalnızca kabul, tespit, parça bekleme, onarım ve teslim geçişlerine izin veriyor. Tamir edilemeyen veya müşterinin geri aldığı cihaz açık kalıyor. Yeni durumları eklemeden önce parça, stok ve varsa fatura ve ödeme için ne olacağını belirle.
2. **Katalog yönetimi.** Marka, model, cihaz türü, teknisyen, arıza kategorisi ve tedarikçi SQL'de kayıtlı; uygulama bunları seçtiriyor, yönetmiyor. Örnek veriyi aşmak için önce model, teknisyen ve kategori ekleme/düzenleme ekranları değerlendirilebilir. Mevcut kayıt bağlantılarını korumak için kullanımda olan seçenekleri pasife almak daha uygun olabilir.
3. **Mevcut veritabanını güncelleme.** Yerel betik şemayı boş veritabanına kuruyor. Dolu bir veritabanında gelecekteki şema değişiklikleri için sürümlü SQL güncellemeleri ve yükseltme testi ekle.
4. **Çok kullanıcıya açma ancak gerekirse.** Uygulama yalnızca yerel bilgisayarda çalışıyor ve personel ataması giriş hesabı değil. Paylaşımlı kullanım gündeme gelirse kullanıcı girişi, işlem yetkisi ve işlem yapan kişinin kaydını önce tasarla.

Karşılaştırma için [auto-repair-saas](https://github.com/wangonya/auto-repair-saas#modules) iş öncesi teklif/onay ile araç, kişi ve personel yönetimini ayrı modüllerde ele alıyor. Bu ayrım, katalog yönetimi ve gerekirse müşteri onayı için fikir veriyor. [Bucks](https://github.com/nirnejak/store-management-app) da bir tamir dükkânı uygulaması; README kurulumu anlatıyor fakat özellikler hakkında ayrıntı vermiyor.
