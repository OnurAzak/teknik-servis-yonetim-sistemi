# Teknik Servis ve Onarim Yonetim Sistemi

BSM 211 Veritabani Yonetim Sistemleri dersi projesi.

## Veritabani Kurulumu

Asagidaki adimlar PostgreSQL kurulu bir bilgisayarda veritabanini sifirdan olusturur.

### 1. PostgreSQL'e baglan

Komut satirini (cmd) ac ve PostgreSQL'e baglan:

```
psql -U postgres
```

Sifre sorarsa PostgreSQL kurulumunda belirledigin sifreyi gir.

### 2. Veritabanini olustur

psql icinde su komutu calistir:

```sql
CREATE DATABASE teknik_servis;
```

Sonra cik:

```
\q
```

### 3. SQL dosyasini ice aktar

Komut satirinda (psql degil, normal cmd), SQL dosyasinin bulundugu klasore gidip su komutu calistir:

```
psql -U postgres -d teknik_servis -f Teknik_Servis.sql
```

Sifre soracak, gir. Hata vermeden biterse kurulum tamam.

### 4. Kontrol et

Tekrar psql'e baglanip tablolari kontrol edebilirsin:

```
psql -U postgres -d teknik_servis
```

Tablolari listele:

```
\dt
```

16 tablo gorunuyorsa her sey dogru kurulmus demektir.

## Icerik

- **16 Tablo:** Kisi, Musteri, Personel, Marka, Model, CihazTuru, Cihaz, ArizaKategori, ServisDurumu, ServisKaydi, ServisIslemGecmisi, Tedarikci, YedekParca, KullanilanParca, Fatura, Odeme
- **4 Stored Procedure:** sp_YeniServisKaydiAc, sp_ServisDurumGuncelle, sp_FaturaOlustur, sp_OdemeAl
- **4 Trigger:** trg_StokKontrol, trg_StokDusur, trg_StokIade, trg_FaturaOdemeDurumuGuncelle
- **Ornek veriler** her tabloda mevcut
