import os
import re
import unittest
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from psycopg.conninfo import conninfo_to_dict

from app import app, baglan


class ServisAkisiTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dsn = os.environ.get("TEKNIK_SERVIS_TEST_DSN", "")
        dbname = conninfo_to_dict(dsn).get("dbname", "")
        if not re.fullmatch(r"teknik_servis_test(?:_[0-9]+_[0-9]+)?", dbname):
            raise RuntimeError("Bu testleri geçici bir teknik_servis_test veritabanında çalıştır.")
        onceki_ayarlar = {ad: app.config.get(ad) for ad in ("TEST_DSN", "TESTING")}
        cls.addClassCleanup(app.config.update, onceki_ayarlar)
        app.config.update(TESTING=True, TEST_DSN=dsn)

    def setUp(self):
        self.client = app.test_client()

    def sayfa(self, yol):
        yanit = self.client.get(yol)
        self.assertEqual(yanit.status_code, 200)
        return yanit.get_data(as_text=True)

    def gonder(self, yol, beklenen=303, **form):
        with self.client.session_transaction() as oturum:
            csrf = oturum["csrf"]
        yanit = self.client.post(yol, data={**form, "csrf": csrf})
        self.assertEqual(yanit.status_code, beklenen, f"{yol}: {beklenen} bekleniyordu")
        return yanit

    def form_istegi(self, html, alan):
        eslesme = re.search(fr'name="{alan}" value="([0-9a-f]{{32}})"', html)
        self.assertIsNotNone(eslesme, f"Form alanı bulunamadı: {alan}")
        return eslesme[1]

    def stok(self, parca_id):
        with baglan() as conn:
            return conn.execute(
                'SELECT stok_adedi FROM public."YedekParça" WHERE parca_id = %s', (parca_id,),
            ).fetchone()["stok_adedi"]

    def test_musteri_kabulunden_teslime(self):
        seri = f"TEST-{uuid4().hex[:12]}"
        musteri = self.gonder(
            "/kabul", islem="musteri", ad="Deneme", soyad="Müşterisi",
            telefon="0555 101 20 30", eposta="test@example.com", adres="Örnek adres",
            musteri_tipi="Bireysel", musteri_istegi=self.form_istegi(self.sayfa("/kabul"), "musteri_istegi"),
        )
        musteri_id = parse_qs(urlsplit(musteri.location).query)["musteri"][0]
        html = self.sayfa(musteri.location)
        self.assertIn(f'value="{musteri_id}" selected', html)
        self.assertIn("Müşteri kaydedildi ve cihaz formunda seçildi.", html)
        cihaz = self.gonder(
            "/kabul", islem="cihaz", musteri=musteri_id, model="MDL-01", tur="TUR-01",
            seri_no=seri, garanti="Garanti Dışı",
        )
        cihaz_id = parse_qs(urlsplit(cihaz.location).query)["cihaz"][0]
        html = self.sayfa(cihaz.location)
        self.assertIn(f'value="{cihaz_id}" selected', html)
        self.assertIn("Cihaz kaydedildi ve yeni servis formunda seçildi.", html)
        servis = self.gonder(
            "/", cihaz=cihaz_id, personel="K-03", kategori="KTG-01", ariza="Şarj olmuyor", iscilik="1000",
            servis_istegi=self.form_istegi(html, "servis_istegi"),
        )
        servis_id = parse_qs(urlsplit(servis.location).query)["q"][0]
        detay = f"/servis/{servis_id}"
        self.assertIn(f"Servis kaydı açıldı. Servis no: {servis_id}.", self.sayfa(servis.location))
        self.assertNotIn("Servis kaydı açıldı.", self.sayfa(servis.location))
        self.assertIn(seri, self.sayfa(detay))

        parca = self.form_istegi(self.sayfa("/parcalar"), "parca_istegi")
        parca_id = f"PRC-{parca}"
        katalog = self.gonder(
            "/parcalar", islem="yeni_parca", parca_istegi=parca, parca_adi=f"Şarj soketi {seri}",
            model="MDL-01", tedarikci="TDR-01", baslangic="0", alis="200", satis="350",
        )
        self.assertIn("Yeni parça kataloğa eklendi.", self.sayfa(katalog.location))
        self.assertNotIn(f'value="{parca_id}"', self.sayfa(detay))
        self.assertIn(f"Şarj soketi {seri}", self.sayfa("/parcalar?stok=az"))
        stok_girisi = dict(islem="stok_ekle", parca_id=parca_id, gorunen_stok="0", adet="3")
        stoklandi = self.gonder("/parcalar?stok=az", **stok_girisi)
        html = self.sayfa(stoklandi.location)
        self.assertIn("Parça artık az stoklu listesinde görünmüyor.", html)
        self.assertNotIn(f"Şarj soketi {seri}", html)
        tekrar = self.gonder("/parcalar", 409, **stok_girisi)
        self.assertIn("Stok değişti veya parça artık bulunamıyor.", tekrar.get_data(as_text=True))
        self.assertEqual(self.stok(parca_id), 3)
        self.assertNotIn(f"Şarj soketi {seri}", self.sayfa("/parcalar?stok=az"))
        html = self.sayfa(detay)
        self.assertIn(f'value="{parca_id}"', html)
        parca_istegi = self.form_istegi(html, "parca_istegi")
        eklendi = self.gonder(detay, islem="parca_ekle", parca_id=parca_id, adet="1", parca_istegi=parca_istegi)
        html = self.sayfa(eklendi.location)
        self.assertIn("Parça servise eklendi ve stoktan düşüldü.", html)
        silindi = self.gonder(detay, islem="parca_kaldir", kullanim_id=f"KLM-{parca_istegi}")
        html = self.sayfa(silindi.location)
        self.assertIn("Parça kaldırıldı ve adet stoka iade edildi.", html)
        self.assertEqual(self.stok(parca_id), 3)
        self.gonder(detay, islem="parca_ekle", parca_id=parca_id, adet="1",
                    parca_istegi=self.form_istegi(html, "parca_istegi"))
        self.assertEqual(self.stok(parca_id), 2)
        self.gonder(detay, durum="DRM-02", aciklama="Arıza tespit edildi.")
        self.assertIn(f"Şarj soketi {seri}", self.sayfa("/parcalar?stok=az"))
        self.gonder(detay, durum="DRM-03", aciklama="Parça bekleniyor.")
        filtreli_liste = f"/?q={seri}&filtre=DRM-03"
        filtreli_detay = f"{detay}?q={seri}&filtre=DRM-03"
        self.assertIn(filtreli_detay.replace("&", "&amp;"), self.sayfa(filtreli_liste))
        self.assertIn(filtreli_liste.replace("&", "&amp;"), self.sayfa(filtreli_detay))
        self.assertNotIn(detay, self.sayfa(f"/?q={seri}&filtre=DRM-01"))
        self.assertIn(detay, self.sayfa(f"/?q={seri}&filtre=aktif"))
        gecis = self.gonder(filtreli_detay, durum="DRM-04", aciklama="Onarım tamamlandı.")
        self.assertEqual(gecis.location, f"{filtreli_detay}#durum-baslik")
        html = self.sayfa(gecis.location)
        self.assertIn("Servis durumu güncellendi", html)
        self.assertIn("Cihazı teslim etmek için önce fatura oluştur.", html)
        self.assertIn("seçili filtreye uyan servis yok", self.sayfa(filtreli_liste))
        fatura = self.gonder(detay, islem="fatura_olustur")
        html = self.sayfa(fatura.location)
        self.assertIn("Fatura oluşturuldu.", html)
        self.assertIn("Cihazı teslim etmek için kalan 1350,00 TL tahsilatı kaydet.", html)
        self.assertNotIn('value="DRM-05"', html)
        self.assertIn("<dt>Fatura toplamı</dt><dd>1350,00 TL</dd>", html)
        self.assertNotIn('name="kullanim_id"', html)
        self.assertIn(detay, self.sayfa(f"/?q={seri}&filtre=tahsilat"))
        self.gonder(detay, 409, durum="DRM-05", aciklama="Teslim denemesi.")
        fis = f"{detay}/teslim-fisi"
        self.assertNotIn(fis, html)
        fis_yaniti = self.client.get(fis)
        self.assertEqual(fis_yaniti.status_code, 404)
        self.assertIn("Teslim fişi ancak cihaz teslim edildikten sonra açılabilir.", fis_yaniti.get_data(as_text=True))

        odeme = dict(islem="odeme_al", odeme_turu="Nakit", odeme_istegi=self.form_istegi(html, "odeme_istegi"))
        reddedilen = self.gonder(detay, 409, tutar="1350,01", **odeme).get_data(as_text=True)
        self.assertIn("Tahsilat toplamı fatura tutarını aşamaz.", reddedilen)
        self.assertNotIn("Tahsilat kaydedildi.", reddedilen)
        tahsilat = self.gonder(detay, tutar="500", **odeme)
        html = self.sayfa(tahsilat.location)
        self.assertIn("Tahsilat kaydedildi.", html)
        self.assertIn("<dt>Kalan bakiye</dt><dd>850,00 TL</dd>", html)
        self.gonder(
            detay, islem="odeme_al", odeme_turu="Kredi Kartı", tutar="850",
            odeme_istegi=self.form_istegi(html, "odeme_istegi"),
        )
        html = self.sayfa(detay)
        self.assertIn("<dt>Kalan bakiye</dt><dd>0,00 TL</dd>", html)
        self.assertIn('value="DRM-05"', html)
        self.assertNotIn(detay, self.sayfa(f"/?q={seri}&filtre=tahsilat"))
        teslim = self.gonder(detay, durum="DRM-05", aciklama="Cihaz teslim edildi.")
        html = self.sayfa(teslim.location)
        self.assertIn("Cihaz teslim edildi. Teslim fişi hazır.", html)
        self.assertNotIn(detay, self.sayfa(f"/?q={seri}&filtre=aktif"))
        self.assertIn("<dt>Durum</dt><dd>Teslim Edildi</dd>", html)
        self.assertIn(fis, html)
        teslim_fisi = self.sayfa(fis)
        for bilgi in (
            "Servis teslim fişi", "Deneme Müşterisi", seri, "Onarım tamamlandı.",
            "Cihaz teslim edildi.", f"Şarj soketi {seri}", "1350,00 TL",
            "500,00 TL", "850,00 TL", "0,00 TL",
        ):
            with self.subTest(fiste=bilgi):
                self.assertIn(bilgi, teslim_fisi)

    def test_ayni_servis_formu_ikinci_kayit_acmaz(self):
        alanlar = dict(cihaz="CHZ-01", personel="K-03", kategori="KTG-01", ariza=f"Çift gönderim {uuid4().hex}")
        istek = self.form_istegi(self.sayfa("/"), "servis_istegi")
        self.gonder("/", 400, **alanlar)
        hatali = self.gonder("/", 400, servis_istegi=istek, iscilik="-1", **alanlar)
        self.assertEqual(self.form_istegi(hatali.get_data(as_text=True), "servis_istegi"), istek)
        ilk = self.gonder("/", servis_istegi=istek, **alanlar)
        servis_id = parse_qs(urlsplit(ilk.location).query)["q"][0]
        sonraki_form = self.form_istegi(self.sayfa(ilk.location), "servis_istegi")

        tekrar = self.gonder("/", servis_istegi=istek, **alanlar)
        self.assertEqual(urlsplit(tekrar.location).path, f"/servis/{servis_id}")
        self.assertIn("Bu form daha önce kaydedildi.", self.sayfa(tekrar.location))
        with baglan() as conn:
            kayitlar = conn.execute(
                'SELECT servis_id FROM public."ServisKaydi" WHERE ariza_aciklamasi = %s', (alanlar["ariza"],),
            ).fetchall()
            self.assertEqual(kayitlar, [{"servis_id": servis_id}])
            gecmis = conn.execute(
                'SELECT count(*) AS adet FROM public."ServisIslemGeçmişi" WHERE servis_id = %s', (servis_id,),
            ).fetchone()
            self.assertEqual(gecmis["adet"], 1)

        yeni = self.gonder("/", servis_istegi=sonraki_form, **alanlar)
        self.assertNotEqual(yeni.location, ilk.location)
        self.assertIn("Servis kaydı açıldı.", self.sayfa(yeni.location))

    def test_onarimsiz_kapatilan_servisler_aktif_listede_yok(self):
        for durum, etiket, gerekli_tespit in (
            ("DRM-06", "İptal Edildi", False),
            ("DRM-07", "Onarılamadı", True),
        ):
            with self.subTest(durum=durum):
                servis = self.gonder(
                    "/", cihaz="CHZ-01", personel="K-03", kategori="KTG-01", ariza="Onarımsız kapanış testi",
                    servis_istegi=self.form_istegi(self.sayfa("/"), "servis_istegi"),
                )
                servis_id = parse_qs(urlsplit(servis.location).query)["q"][0]
                detay = f"/servis/{servis_id}"
                aktif = f"/?q={servis_id}&filtre=aktif"
                self.assertIn(detay, self.sayfa(aktif))
                if gerekli_tespit:
                    self.assertNotIn(f'value="{durum}"', self.sayfa(detay))
                    self.gonder(detay, durum="DRM-02", aciklama="Arıza incelendi.")
                self.assertIn(f'value="{durum}"', self.sayfa(detay))
                bos_not = self.gonder(detay, 400, durum=durum, aciklama="  ")
                self.assertIn("gerekçe yaz", bos_not.get_data(as_text=True))
                sonuc = self.gonder(detay, durum=durum, aciklama="İşlem tamamlanmadan kapatıldı.")
                html = self.sayfa(sonuc.location)
                self.assertIn(f"<dt>Durum</dt><dd>{etiket}</dd>", html)
                self.assertIn("gerekçesi kaydedildi.", html)
                self.assertIn("İşlem tamamlanmadan kapatıldı.", html)
                self.assertNotIn("Durumu kaydet", html)
                self.assertNotIn("Fatura oluştur</button>", html)
                self.assertNotIn(detay, self.sayfa(aktif))
                self.assertIn(detay, self.sayfa(f"/?q={servis_id}&filtre={durum}"))
                self.assertEqual(self.client.get(f"{detay}/teslim-fisi").status_code, 404)

    def test_katalog_ekleme_duzenleme_ve_pasiflestirme(self):
        ad = f"Ornek {uuid4().hex[:12]}"
        alanlar = {
            "model": dict(model_adi=ad, marka_id="MRK-01"),
            "kategori": dict(kategori_adi=ad),
            "teknisyen": dict(
                ad=ad, soyad="Teknisyen", sicil_no=ad, unvan="Teknisyen", uzmanlik="Test",
                telefon="0555 101 20 30", eposta="test@example.com", adres="Örnek adres", maas="500,25",
            ),
        }
        sorgular = {
            "model": 'SELECT model_id AS id FROM public."Model" WHERE model_adi = %s',
            "kategori": 'SELECT kategori_id AS id FROM public."ArizaKategori" WHERE kategori_adi = %s',
            "teknisyen": 'SELECT kisi_id AS id FROM public."Personel" WHERE sicil_no = %s',
        }
        yeni_etiket = {"model": "model_adi", "kategori": "kategori_adi", "teknisyen": "ad"}
        kimlikler = {}
        for tur, form in alanlar.items():
            with self.subTest(tur=tur):
                yol = f"/katalog/{tur}"
                istek = self.form_istegi(self.sayfa(yol), "katalog_istegi")
                sonuc = self.gonder(yol, islem="kaydet", katalog_istegi=istek, **form)
                self.assertIn("Katalog kaydı eklendi.", self.sayfa(sonuc.location))
                with baglan() as conn:
                    kimlik = conn.execute(sorgular[tur], (ad,)).fetchone()["id"]
                kimlikler[tur] = kimlik

                tekrar = self.form_istegi(self.sayfa(yol), "katalog_istegi")
                self.gonder(yol, 409, islem="kaydet", katalog_istegi=tekrar, **form)
                duzenleme_yolu = f"{yol}/{kimlik}/duzenle"
                liste_html = self.sayfa(yol)
                self.assertIn(f'href="{duzenleme_yolu}"', liste_html)
                self.assertIn("Yeni kayıt ekle", liste_html)
                self.assertNotIn("Değişiklikleri kaydet", liste_html)
                duzenleme_html = self.sayfa(duzenleme_yolu)
                self.assertIn("Kaydı düzenle:", duzenleme_html)
                self.assertIn(f'value="{ad}"', duzenleme_html)
                self.assertIn(f'href="{yol}#liste">Vazgeç', duzenleme_html)
                self.assertNotIn("Yeni kayıt ekle", duzenleme_html)
                duzenlendi = self.gonder(duzenleme_yolu, islem="kaydet",
                                        **{**form, yeni_etiket[tur]: f"{ad} Guncel"})
                self.assertEqual(duzenlendi.location, f"{yol}#liste")
                self.assertIn("Katalog kaydı güncellendi.", self.sayfa(duzenlendi.location))
                self.assertIn(f"{ad} Guncel", self.sayfa(yol))

        model = kimlikler["model"]
        personel = kimlikler["teknisyen"]
        kategori = kimlikler["kategori"]
        seri = f"TEST-{uuid4().hex[:12]}"
        cihaz_bilgisi = dict(islem="cihaz", musteri="K-01", model=model, tur="TUR-01",
                             seri_no=seri, garanti="Garanti Dışı")
        self.assertIn(f'value="{model}"', self.sayfa("/kabul"))
        self.assertIn(f'value="{model}"', self.sayfa("/parcalar"))
        cihaz = self.gonder("/kabul", **cihaz_bilgisi)
        cihaz_id = parse_qs(urlsplit(cihaz.location).query)["cihaz"][0]
        yeni_servis = dict(cihaz=cihaz_id, personel=personel, kategori=kategori, ariza="Test servisi")
        kullanilan_istek = self.form_istegi(self.sayfa("/"), "servis_istegi")
        sonuc = self.gonder("/", servis_istegi=kullanilan_istek, **yeni_servis)
        servis_id = parse_qs(urlsplit(sonuc.location).query)["q"][0]

        for tur, kimlik in kimlikler.items():
            sonuc = self.gonder(f"/katalog/{tur}", islem="pasiflestir", kayit_id=kimlik)
            self.assertIn("Katalog kaydı pasife alındı.", self.sayfa(sonuc.location))

        self.assertNotIn(f'value="{model}"', self.sayfa("/kabul"))
        self.assertNotIn(f'value="{model}"', self.sayfa("/parcalar"))
        self.gonder("/kabul", 409, **{**cihaz_bilgisi, "seri_no": f"{seri}-YENI"})
        parca_istegi = self.form_istegi(self.sayfa("/parcalar"), "parca_istegi")
        self.gonder("/parcalar", 409, islem="yeni_parca", parca_istegi=parca_istegi,
                    parca_adi=ad, model=model, tedarikci="TDR-01", baslangic="0", alis="10", satis="20")
        kayit_formu = self.sayfa("/")
        self.assertNotIn(f'value="{personel}"', kayit_formu)
        self.assertNotIn(f'value="{kategori}"', kayit_formu)
        self.assertIn(f'value="{cihaz_id}"', kayit_formu)
        tekrar = self.gonder("/", servis_istegi=kullanilan_istek, **yeni_servis)
        self.assertEqual(urlsplit(tekrar.location).path, f"/servis/{servis_id}")
        yeni_istek = self.form_istegi(kayit_formu, "servis_istegi")
        self.assertIn("Pasif teknisyen", self.gonder(
            "/", 409, servis_istegi=yeni_istek, **yeni_servis,
        ).get_data(as_text=True))
        self.assertIn("Pasif arıza kategorisi", self.gonder(
            "/", 409, servis_istegi=yeni_istek, **{**yeni_servis, "personel": "K-03"},
        ).get_data(as_text=True))
        detay = self.sayfa(f"/servis/{servis_id}")
        self.assertIn(f"{ad} Guncel Teknisyen", detay)
        self.assertIn(f"<dt>Kategori</dt><dd>{ad} Guncel</dd>", detay)
        self.assertIn(f"{ad} Guncel · {seri}", detay)
        for tur, kimlik in kimlikler.items():
            self.gonder(f"/katalog/{tur}", islem="etkinlestir", kayit_id=kimlik)
        self.assertIn(f'value="{model}"', self.sayfa("/kabul"))
        self.gonder("/", servis_istegi=yeni_istek, **yeni_servis)

    def test_raporda_fatura_ve_odeme_tarihleri(self):
        kimlik = uuid4().hex
        servis_id, fatura_id = f"SRV-{kimlik}", f"FTR-{kimlik}"
        with baglan() as conn:
            conn.execute(
                'CALL public."sp_YeniServisKaydiAc"(%s, %s, %s, %s, %s, %s, %s)',
                (servis_id, f"GCM-A-{kimlik}", "CHZ-01", "K-03", "KTG-01", "Rapor testi", 1000),
            )
            for sira, durum in enumerate(("DRM-02", "DRM-04")):
                conn.execute(
                    'CALL public."sp_ServisDurumGuncelle"(%s, %s, %s, %s)',
                    (servis_id, durum, f"GCM-{sira}-{kimlik}", "Rapor testi"),
                )
            conn.execute('CALL public."sp_FaturaOlustur"(%s, %s)', (fatura_id, servis_id))
            conn.execute(
                'UPDATE public."Fatura" SET fatura_tarihi = %s WHERE fatura_id = %s',
                ("2031-01-31 23:59:59.999999", fatura_id),
            )
            for sira, (tur, tutar, tarih) in enumerate((
                ("Nakit", 200, "2031-02-01 00:00:00"),
                ("Kredi Kartı", 100, "2031-02-28 23:59:59.999999"),
                ("Nakit", 250, "2031-03-01 00:00:00"),
            )):
                conn.execute(
                    'INSERT INTO public."Odeme" (odeme_id, fatura_id, odeme_turu, odenen_tutar, odeme_tarihi) '
                    'VALUES (%s, %s, %s, %s, %s)',
                    (f"ODM-{sira}-{kimlik}", fatura_id, tur, tutar, tarih),
                )

        yol = "/raporlar/tahsilat"
        self.assertIn("Tarih aralığı", self.sayfa(yol))
        ocak = self.sayfa(f"{yol}?baslangic=2031-01-31&bitis=2031-01-31")
        self.assertIn("<dt>Faturalanan tutar</dt><dd>1000,00 TL · 1 fatura</dd>", ocak)
        self.assertIn("<dt>Tahsil edilen tutar</dt><dd>0,00 TL · 0 ödeme</dd>", ocak)
        self.assertIn("Bu tarih aralığında tahsilat yok.", ocak)
        self.assertLess(ocak.index("Bu tarih aralığında tahsilat yok."), ocak.index("Dönem özeti"))
        subat = self.sayfa(f"{yol}?baslangic=2031-02-01&bitis=2031-02-28")
        self.assertIn("<dt>Faturalanan tutar</dt><dd>0,00 TL · 0 fatura</dd>", subat)
        self.assertIn("<dt>Tahsil edilen tutar</dt><dd>300,00 TL · 2 ödeme</dd>", subat)
        self.assertIn("<td>Nakit</td><td>1</td><td>200,00 TL</td>", subat)
        self.assertIn("<td>Kredi Kartı</td><td>1</td><td>100,00 TL</td>", subat)
        self.assertIn("Bu tarih aralığında fatura kesilmedi.", subat)
        bos = self.sayfa(f"{yol}?baslangic=2031-04-01&bitis=2031-04-30")
        self.assertIn("Bu tarih aralığında fatura veya ödeme kaydı bulunamadı.", bos)
        ikisi = self.sayfa(f"{yol}?baslangic=2031-01-31&bitis=2031-02-28")
        self.assertIn("Rapor hazır: 1 fatura ve 2 ödeme kaydı bulundu.", ikisi)
        for aralik in (
            "baslangic=2031-02-30&bitis=2031-03-01",
            "baslangic=2031-03-01&bitis=2031-02-28",
            "baslangic=2031-02-01",
        ):
            with self.subTest(aralik=aralik):
                yanit = self.client.get(f"{yol}?{aralik}")
                self.assertEqual(yanit.status_code, 400)
                self.assertIn('role="alert"', yanit.get_data(as_text=True))

    def test_istek_hatalari_kullaniciya_aciklanir(self):
        istekler = (
            (self.client.post("/kabul", data={"islem": "cihaz"}), 400, "Form oturumu geçersiz"),
            (self.client.get("/servis/bulunmayan-servis"), 404, "Bu servis kaydı bulunamadı."),
            (self.client.post("/", data={"ariza": "a" * 17000}), 413, "Form çok büyük"),
        )
        for yanit, kod, mesaj in istekler:
            with self.subTest(kod=kod):
                self.assertEqual(yanit.status_code, kod)
                self.assertIn(mesaj, yanit.get_data(as_text=True))
