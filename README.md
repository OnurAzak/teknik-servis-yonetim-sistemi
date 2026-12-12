# Teknik Servis ve Onarım Yönetim Sistemi

BSM 211 Veritabanı Yönetim Sistemleri dersi projesi. Veritabanı PostgreSQL üzerinde oluşturulur; uygulama bu şemayı ve saklı yordamları kullanır. Bu depoda servis ekranı, veritabanı şeması, örnek veriler ve SQL doğrulama dosyası bulunur.

## Yerel geliştirme (Linux)

PostgreSQL 18 veya 19 gerektirir. Repo dizininde, normal Linux kullanıcısıyla:

```sh
bash scripts/yerel-db.sh baslat
bash scripts/yerel-db.sh test
```

`baslat`, kullanıcı dizini altında projeye ait PostgreSQL sunucusunu ve örnek verili `teknik_servis_demo` veritabanını hazırlar. Sunucu yalnızca yerel soketten dinler. Komutu tekrar çalıştırmak mevcut demo verisini korur ve uygulanmamış SQL güncellemelerini yükler. İlk kurulumdaki bağlantı komutu terminalde gösterilir.

`test`, her çalıştırmada şemayı ve SQL güncellemelerini geçici bir veritabanına kurar, SQL testlerini çalıştırır ve o veritabanını kaldırır. Demo verisi testlerden etkilenmez. Sunucuyu kapatmak için `bash scripts/yerel-db.sh dur` çalıştırın.

Python ortamını kurduktan sonra `bash scripts/yerel-db.sh test-tumu` ile SQL kontrollerinin ardından müşteri kabulü, stok, fatura, tahsilat ve teslim akışını aynı geçici veritabanında sınayabilirsin. GitHub Actions bu kontrolleri PostgreSQL 18 üzerinde `main` dalına açılan PR'larda ve `main` güncellemelerinde çalıştırır.

## Servis ekranı

Yerel veritabanını başlattıktan sonra, proje dizininde:

```sh
uv venv
uv pip install -r requirements.txt
.venv/bin/python app.py
```

Tarayıcıda [http://127.0.0.1:8000](http://127.0.0.1:8000) adresini aç. Örnek `SRV-01` kaydını arayabilir veya yeni kayıt açabilirsin. Yeni kayıt PostgreSQL’de `sp_YeniServisKaydiAc` yordamını çağırır ve kayıt numarası otomatik üretilir. Listede servis numarasına tıklayarak kayıt bilgilerini ve işlem geçmişini görebilirsin. Durumu değiştirmek için yeni durumu seçip işlem notunu yaz. Geçişleri PostgreSQL’deki `sp_ServisDurumGuncelle` yordamı denetler ve geçmişe ekler.

Uygulama yalnızca yerel bilgisayardan erişilebilir. Kayıt işlemlerinden sonra ilgili bölümde onay görünür. İşlem yapılamadığında veya arama boş döndüğünde ekran nedeni ve uygun sonraki adımı gösterir.

Aynı servis formu tekrar gönderilirse daha önce açılan kayıt gösterilir. Yeni bir servis kaydı açmak için yeni formu kullan.

### Yeni müşteri ve cihaz kaydı

**Yeni servis kaydı** bölümündeki **Yeni müşteri veya cihaz kaydet** bağlantısını aç. Yeni müşteri kaydolduğunda cihaz formunda seçili gelir. Daha önce kaydedilen bir müşteri için doğrudan cihaz formunu kullanabilirsin. Model ve cihaz türü mevcut katalogdan seçilir.

Cihaz kaydolduğunda servis formu açılır ve yeni cihaz seçili gelir. Bir modelde aynı seri numarasını ikinci kez kaydetmek yerine mevcut cihazı seç. Bu ekran mevcut veritabanı şemasıyla çalışır.

### Servis özeti ve filtreler

Ana ekranda aktif servis sayısı, parça bekleyen servisler, faturalardan kalan tahsilat ve az stoklu parçalar görünür. Bir karta tıklayarak ilgili listeye geçebilirsin. Servis listesinde metin aramasını durum filtresiyle birleştirebilirsin. Az stok filtresi 0–2 adet kalan parçaları gösterir.

### Katalog yönetimi

Ana ekrandaki **Katalog yönetimi** bölümünden model, teknisyen ve arıza kategorisi ekleyebilir, düzenleyebilir ve pasife alabilirsin. Listedeki **Düzenle** bağlantısı kaydın kendi sayfasını açar; **Vazgeç** ile değişiklik yapmadan listeye dönebilirsin. Model için mevcut markalardan birini seç. Teknisyen eklemek için kişi ve sicil bilgilerini doldur. Mevcut bir teknisyen aynı zamanda müşteri ise, kişinin ad ve iletişim bilgileri bu iki rolde ortak kullanılır.

Pasif model yeni cihaz ve yedek parça formlarında listelenmez; o modelde daha önce kaydedilen cihazlara servis açılabilir. Pasif teknisyen ve kategori yeni serviste seçilemez. Eski servislerde kişi, kategori ve model bağlantıları korunur. Adı düzeltirsen bu bağlantılar güncel adı gösterir. **Etkinleştir** ile seçeneği yeniden kullanılabilir hâle getirebilirsin.

### Yedek parça kataloğu ve stok

Ana ekrandaki **Yedek parça kataloğu ve stok** bağlantısını aç. Katalogda parçanın modeli, tedarikçisi, stok adedi, alış ve satış fiyatı görünür. **Yeni parça** formunda mevcut model ve tedarikçiyi seçerek yeni parça kaydedebilirsin. Başlangıç stoku sıfır olabilir; parça ancak stok eklenince uyumlu servis kayıtlarında seçilebilir.

Mevcut bir parçanın satırında **Eklenecek adet** alanına gelen miktarı yaz ve **Stok ekle**'ye bas. Bu miktar eldeki stoka eklenir. Ekranı açtığından beri stok değişmişse önce güncel adet gösterilir, ardından girişi yeniden gönderebilirsin.

### Kullanılan parçalar

Servis detayında yalnızca cihaz modeliyle uyumlu ve stokta bulunan parçalar seçilebilir. Adedi yazıp **Parçayı ekle**'ye basınca satış fiyatı servis satırına kaydedilir ve PostgreSQL stoktan düşer. Yanlış bir satırı **Kaldır** ile silebilirsin; adet stoka geri döner. Fatura oluşturulduktan veya cihaz teslim edildikten sonra parça satırları değiştirilemez.

Örnek veride denemek için **iPhone 14 Pro** cihazına yeni bir servis kaydı aç. Örnek `SRV-01` kaydı zaten faturalandığı için parça eklemeye kapalıdır.

### Fatura ve tahsilat

Servis detayında kayıt **Onarıldı** durumuna geldiğinde **Fatura oluştur** düğmesi açılır. PostgreSQL, işçilik ve kayıtlı yedek parça toplamından faturayı hesaplar. Mevcut kurala göre garantili cihaz için tutar sıfır olur ve **Ücret Yok** durumu gösterilir.

**Tahsilatı kaydet** formu, alınan ödemeyi kaydeder ve kalan bakiyeyi günceller. Kısmi ödeme yapılabilir. Fatura tamamen ödendiğinde veya ücret sıfır olduğunda cihaz teslim edilebilir. Ödeme geçmişi aynı servis detayında görünür.

### İptal ve onarılamadı

Servis detayında müşteri vazgeçtiğinde **İptal Edildi**, arıza tespiti başladıktan sonra onarım mümkün değilse **Onarılamadı** seçilebilir. İşlem notuna kapatma gerekçesi yazılır. İki durum da servisi aktif listeden çıkarır; **Servis filtresi** üzerinden kayıt ve geçmişi yine açabilirsin.

Kullanılmayan parçayı kapatmadan önce **Kaldır** ile stoka iade et. Kapatma, kayıtta kalan parçaları ve stok adedini değiştirmez. Kapatılan işlem yeniden açılamaz ve yeni fatura oluşturulamaz. Daha önce fatura kesilmiş bir servis bu yolla kapatılamaz; normal tahsilat ve teslim süreci devam eder.

### Yazdırılabilir teslim fişi

Cihaz **Teslim Edildi** durumuna geçince servis detayında **Teslim fişini aç** bağlantısı görünür. Fişte cihaz, onarım ve teslim notları, kullanılan parçalar ve ödeme özeti yer alır. **Yazdır** ile tarayıcının yazdırma penceresini açıp kâğıda veya PDF olarak kaydedebilirsin.

### Tahsilat raporu

Ana ekrandan **Tahsilat raporu** bağlantısını açıp başlangıç ve bitiş tarihini seç. İki tarih de aralığa dahildir. **Faturalanan tutar** aralıkta oluşturulan faturaları, **Tahsil edilen tutar** ise faturası başka bir tarihte kesilmiş olsa bile aralıkta alınan ödemeleri toplar. Ödemeler ayrıca türlerine göre gösterilir. Seçilen aralıkta fatura veya ödeme kaydı yoksa tarih alanlarının altında açıklama görünür. Sayfa ilk açıldığında bu ayın başından bugüne kadar olan veriler gelir.

## Teslim provası

Python ortamını kurduktan sonra proje klasöründe bir **Bash** terminali aç. Uygulama zaten çalışıyorsa önce `Ctrl+C` ile durdur. Aşağıdaki komutlar günlük verilerden ayrı bir prova veritabanı hazırlar, otomatik testleri çalıştırır ve uygulamayı başlatır.

```bash
prova_dizini="$(mktemp -d)" &&
XDG_DATA_HOME="$prova_dizini" bash scripts/yerel-db.sh test-tumu &&
XDG_DATA_HOME="$prova_dizini" bash scripts/yerel-db.sh baslat &&
XDG_DATA_HOME="$prova_dizini" .venv/bin/python app.py
```

[Servis ekranını](http://127.0.0.1:8000/) aç ve şu adımları izle:

1. Bir örnek müşteri ve garanti dışı **iPhone 14 Pro** kaydet. Cihaz için işçilik alanına `1000` yazarak servis aç; kaydın **Kabul Edildi** durumuyla başladığını kontrol et.
2. Parça kataloğunda iPhone 14 Pro için **Prova Şarj Soketi** ekle: alış `200`, satış `350`, başlangıç stoku `0`. Ardından 3 adet stok gir. Servisi **Arıza Tespitte** durumuna al ve 1 parça ekle. Stok 3’ten 2’ye inmeli.
3. Servisi **Onarıldı** durumuna getir ve faturayı oluştur. Toplam **1.350 TL** olmalı. Önce **500 TL nakit** kaydet; kalan **850 TL** varken teslim yapılamamalı. **850 TL kredi kartı** tahsilatıyla bakiye sıfırlanınca cihazı teslim et. **Teslim fişini aç → Yazdır** üzerinden önizlemeyi kontrol et. Tahsilat raporunda işlem gününü seç; o gün yalnızca prova işlemleri varsa **1 fatura**, **2 ödeme** ve **1.350 TL** tahsilat görünmeli.
4. Aynı müşteriye farklı seri numarasıyla ikinci bir cihaz kaydet. Servisi **Arıza Tespitte** durumuna al, bir parça ekleyip geri kaldır ve stokun eski adedine döndüğünü kontrol et. Gerekçe yazarak **Onarılamadı** durumuna al. Kayıt aktif listeden çıkmalı; **Onarılamadı** filtresinde görünmeli ve fatura ya da teslim fişi açılmamalı.

Prova bitince `Ctrl+C` ile uygulamayı durdur. Aynı Bash terminalinde `XDG_DATA_HOME="$prova_dizini" bash scripts/yerel-db.sh dur` komutu prova veritabanını kapatır.

## Başka bir PostgreSQL sunucusuna kurulum

PostgreSQL **18.7** ve **19.0** ile doğrulandı. Komutları bağlantı yetkisi olan PostgreSQL kullanıcısıyla, repo dizininde çalıştırın. `postgres` yerine gerekiyorsa kendi kullanıcı adınızı yazın.

```sh
createdb -U postgres teknik_servis_demo
psql -X -U postgres -d teknik_servis_demo -v ON_ERROR_STOP=1 --single-transaction -f Teknik_Servis.sql
for migration in migrations/[0-9][0-9][0-9]-*.sql; do
  psql -X -U postgres -d teknik_servis_demo -v ON_ERROR_STOP=1 -f "$migration" || exit 1
done
psql -X -U postgres -d teknik_servis_demo -v ON_ERROR_STOP=1 -f tests/veritabani.sql
```

İlk komut boş bir demo veritabanı oluşturur. İkinci komut şemayı ve örnek kayıtları tek işlemde yükler; hata olursa yüklemeyi geri alır. Döngü sürümlü şema güncellemelerini sırayla uygular; tekrar çalıştırılırsa uygulanmış sürümleri atlar. Son komut iş kurallarını kontrol eder ve test kayıtlarını geri alır. Başarılı çalıştırma `Veritabanı kontrolleri geçti.` mesajını verir. `Teknik_Servis.sql` temiz kurulum içindir. Önceki şema kuruluysa yalnızca `migrations/` altındaki güncelleme dosyalarını numara sırasıyla uygulayın.

## Veritabanı modeli

- [Crow’s Foot ER diyagramı](docs/er-diyagrami.svg) · [düzenlenebilir Graphviz kaynağı](docs/er-diyagrami.dot)
- [Metinsel ilişkisel şema](docs/iliskisel-sema.md)
- [Ekranların incelemesi ve kalan işler](docs/proje-incelemesi.md)

## İş kuralları

- `Kisi` üst türdür. `Musteri` ve `Personel` ortak kişi anahtarını kullanır. Bir kişi iki rolü de taşıyabilir.
- Servis kaydı arıza açıklaması, cihaz, kategori ve teknisyen ile açılır. Durum akışı: **Kabul Edildi → Arıza Tespitte → Onarıldı → Teslim Edildi**. Tespit sırasında kayıt **Parça Bekliyor** durumuna alınabilir. Faturasız servis iptal edilebilir; tespit veya parça bekleme aşamasında onarılamadı olarak kapatılabilir. Yordam her geçişi geçmişe ekler.
- Cihazın modeliyle uyumlu parça kullanılır. Stokta yeterli adet olmalı; kullanım güncellenirse fark işlenir, kayıt silinirse parça stoka döner. Fatura kesildikten sonra parça kullanım satırları sabit kalır.
- Onarımı tamamlanan servise tek fatura kesilir. Tutar, parça kullanım kayıtlarındaki birim fiyatlar ile işçilikten hesaplanır. Bu projenin garanti kuralında garantili cihaz için ücret alınmaz.
- Ödeme tutarı pozitif olmalı ve kalan bakiyeyi aşmamalıdır. Fatura tamamen ödenince veya tutar sıfırsa cihaz teslim edilebilir. Teslimden sonra tahsilat değiştirilmez.
- Başka bir kaydın kullandığı müşteri, cihaz veya katalog girdisinin silinmesi engellenir. Örneğin hiç kullanılmamış bir arıza kategorisi silinebilir.

## Uygulamanın kullandığı yordamlar

| Yordam | Ekrandaki işlem |
|---|---|
| `sp_YeniServisKaydiAc` | Arıza açıklamasıyla servis kaydı açar. |
| `sp_ServisDurumGuncelle` | Durumu değiştirir, geçmişi yazar ve teslim koşulunu kontrol eder. |
| `sp_FaturaOlustur` | Servis için fatura tutarını hesaplar ve faturayı oluşturur. |
| `sp_OdemeAl` | Ödeme ekler; tetikleyici toplamı ve fatura durumunu günceller. |

Şemada 16 tablo ve dört tetikleyici vardır: `trg_StokKontrol`, `trg_StokDusur`, `trg_StokIade` ve `trg_FaturaOdemeDurumuGuncelle`. Uygulama servis durumu, fatura ve yeni ödeme işlemlerinde yukarıdaki yordamları kullanmalıdır.
