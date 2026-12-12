"""Teknik Servis: servis kayıtları, kullanılan parçalar ve tahsilat."""

import hmac
import os
import re
import secrets
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import psycopg
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from psycopg.rows import dict_row

import katalog

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_hex(32),
    TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    MAX_CONTENT_LENGTH=16_384,
    SESSION_COOKIE_SAMESITE="Strict",
)

LIST_SQL = """
    SELECT s.servis_id, s.ariza_aciklamasi, s.giris_tarihi,
           k."AD" || ' ' || k."Soyad" AS musteri, m.model_adi,
           d.seri_no, ds.durum_adi
    FROM public."ServisKaydi" s
    JOIN public."Cihaz" d ON d.cihaz_id = s.cihaz_id
    JOIN public."Model" m ON m.model_id = d.model_id
    JOIN public."Kisi" k ON k."Kisi_id" = d.musteri_id
    JOIN public."ServisDurumu" ds ON ds.durum_id = s.durum_id
    WHERE strpos(lower(concat_ws(' ', s.servis_id, s.ariza_aciklamasi,
                 k."AD", k."Soyad", m.model_adi, d.seri_no, ds.durum_adi)), lower(%(arama)s)) > 0
      AND CASE %(filtre)s
        WHEN '' THEN true
        WHEN 'aktif' THEN s.durum_id <> ALL(%(kapali)s)
        WHEN 'tahsilat' THEN EXISTS (
            SELECT 1 FROM public."Fatura" f
            WHERE f.servis_id = s.servis_id
              AND f."ödeme_durumu" IN ('Ödenmedi', 'Kısmi Ödendi')
        )
        ELSE s.durum_id = %(filtre)s
      END
    ORDER BY s.giris_tarihi DESC, s.servis_id DESC
    LIMIT 100
"""

OZET_SQL = """
    SELECT
        (SELECT count(*) FROM public."ServisKaydi" WHERE durum_id <> ALL(%(kapali)s)) AS aktif,
        (SELECT count(*) FROM public."ServisKaydi" WHERE durum_id = 'DRM-03') AS parca_bekleyen,
        (SELECT COALESCE(sum(f."genel_ödeme" - COALESCE((
            SELECT sum(o.odenen_tutar) FROM public."Odeme" o WHERE o.fatura_id = f.fatura_id
        ), 0)), 0)
         FROM public."Fatura" f
         WHERE f."ödeme_durumu" IN ('Ödenmedi', 'Kısmi Ödendi')) AS kalan_tahsilat,
        (SELECT count(*) FROM public."YedekParça" WHERE stok_adedi <= %(stok_esigi)s) AS az_stok
"""

DURUM_LISTESI_SQL = """
    SELECT durum_id, durum_adi FROM public."ServisDurumu" ORDER BY durum_id
"""

DEVICE_SQL = """
    SELECT d.cihaz_id AS id,
           m.model_adi || ' · ' || d.seri_no || ' · ' || k."AD" || ' ' || k."Soyad" AS label
    FROM public."Cihaz" d
    JOIN public."Model" m ON m.model_id = d.model_id
    JOIN public."Kisi" k ON k."Kisi_id" = d.musteri_id
    ORDER BY m.model_adi, d.seri_no, d.cihaz_id
"""

MUSTERI_SQL = """
    SELECT m.kisi_id AS id, k."AD" || ' ' || k."Soyad" || ' · ' || k."Telefon" AS label
    FROM public."Musteri" m
    JOIN public."Kisi" k ON k."Kisi_id" = m.kisi_id
    ORDER BY k."Soyad", k."AD", m.kisi_id
"""

MODEL_SQL = """
    SELECT model_id AS id, model_adi AS label
    FROM public."Model"
    WHERE aktif
    ORDER BY model_adi, model_id
"""

CIHAZ_TURU_SQL = """
    SELECT tur_id AS id, tur_adi AS label
    FROM public."CihazTuru"
    ORDER BY tur_adi, tur_id
"""

TEDARIKCI_SQL = """
    SELECT tedarikci_id AS id, firma_id AS label
    FROM public."Tedarikci"
    ORDER BY firma_id, tedarikci_id
"""

PARCA_KATALOGU_SQL = """
    SELECT p.parca_id, p.parca_adi, p.stok_adedi, p.alis_fiyati, p.satis_fiyati,
           m.model_adi, t.firma_id AS tedarikci
    FROM public."YedekParça" p
    JOIN public."Model" m ON m.model_id = p.model_id
    JOIN public."Tedarikci" t ON t.tedarikci_id = p."tedarikçi_id"
    WHERE (%s::integer IS NULL OR p.stok_adedi <= %s)
    ORDER BY m.model_adi, p.parca_adi, p.parca_id
"""

AZ_STOK_ESIGI = 2
AZAMI_STOK = 2_147_483_647  # PostgreSQL integer alanının üst sınırı.

STAFF_SQL = """
    SELECT p.kisi_id AS id, k."AD" || ' ' || k."Soyad" AS label
    FROM public."Personel" p
    JOIN public."Kisi" k ON k."Kisi_id" = p.kisi_id
    WHERE p.aktif
    ORDER BY k."Soyad", k."AD", p.kisi_id
"""

CATEGORY_SQL = """
    SELECT kategori_id AS id, kategori_adi AS label
    FROM public."ArizaKategori"
    WHERE aktif
    ORDER BY kategori_adi, kategori_id
"""

MUSTERI_TIPLERI = ("Bireysel", "Kurumsal")
GARANTI_DURUMLARI = ("Garantili", "Garanti Dışı")

DETAIL_SQL = """
    SELECT s.servis_id, s.ariza_aciklamasi, s.giris_tarihi, s.durum_id,
           s."iscilik_ücreti" AS iscilik, d.seri_no, d.model_id, m.model_adi,
           k."AD" || ' ' || k."Soyad" AS musteri,
           kp."AD" || ' ' || kp."Soyad" AS teknisyen,
           a.kategori_adi, ds.durum_adi
    FROM public."ServisKaydi" s
    JOIN public."Cihaz" d ON d.cihaz_id = s.cihaz_id
    JOIN public."Model" m ON m.model_id = d.model_id
    JOIN public."Kisi" k ON k."Kisi_id" = d.musteri_id
    JOIN public."Kisi" kp ON kp."Kisi_id" = s.teknisyen_id
    JOIN public."ArizaKategori" a ON a.kategori_id = s.kategori_id
    JOIN public."ServisDurumu" ds ON ds.durum_id = s.durum_id
    WHERE s.servis_id = %s
"""

HISTORY_SQL = """
    SELECT g.islem_tarihi, g.durum_id, g."açıklama" AS aciklama, ds.durum_adi
    FROM public."ServisIslemGeçmişi" g
    JOIN public."ServisDurumu" ds ON ds.durum_id = g.durum_id
    WHERE g.servis_id = %s
    ORDER BY g.islem_tarihi DESC, g."geçmiş_id" DESC
"""

KULLANILAN_PARCALAR_SQL = """
    SELECT k."kullanım_id" AS id, p.parca_adi, k.adet,
           k.birim_fiyat, k.adet * k.birim_fiyat AS toplam
    FROM public."KullanılanParça" k
    JOIN public."YedekParça" p ON p.parca_id = k."parça_id"
    WHERE k.servis_id = %s
    ORDER BY p.parca_adi, k."kullanım_id"
"""

STOKTAKI_PARCALAR_SQL = """
    SELECT parca_id, parca_adi, stok_adedi, satis_fiyati
    FROM public."YedekParça"
    WHERE model_id = %s AND stok_adedi > 0
    ORDER BY parca_adi, parca_id
"""

PARCA_HATALARI = {
    "Faturalanmış veya teslim edilmiş servisin parçaları değiştirilemez.",
    "İptal edilen veya onarılamayan servisin parçaları değiştirilemez.",
    "Parça cihazın modeliyle uyumlu değil.",
}

INVOICE_SQL = """
    SELECT f.fatura_id, f.fatura_tarihi, f.parca_toplam,
           f."iscilik_tutarı" AS iscilik, f."genel_ödeme" AS toplam,
           f."ödeme_durumu" AS odeme_durumu,
           o.odeme_id, o.odeme_turu, o.odenen_tutar, o.odeme_tarihi
    FROM public."Fatura" f
    LEFT JOIN public."Odeme" o ON o.fatura_id = f.fatura_id
    WHERE f.servis_id = %s
    ORDER BY o.odeme_tarihi DESC, o.odeme_id DESC
"""

TAHSILAT_RAPORU_SQL = """
    WITH faturalar AS (
        SELECT count(*) AS fatura_adedi, COALESCE(sum("genel_ödeme"), 0) AS faturalanan
        FROM public."Fatura"
        WHERE fatura_tarihi >= %(baslangic)s
          AND fatura_tarihi < %(bitis)s::date + INTERVAL '1 day'
    ), tahsilatlar AS (
        SELECT odeme_turu, count(*) AS odeme_adedi, sum(odenen_tutar) AS tahsil_edilen
        FROM public."Odeme"
        WHERE odeme_tarihi >= %(baslangic)s
          AND odeme_tarihi < %(bitis)s::date + INTERVAL '1 day'
        GROUP BY odeme_turu
    )
    SELECT fatura_adedi, faturalanan, odeme_turu, odeme_adedi, tahsil_edilen
    FROM faturalar LEFT JOIN tahsilatlar ON true
    ORDER BY odeme_turu
"""

ODEME_TURLERI = ("Nakit", "Kredi Kartı", "Havale / EFT")
FATURA_HATALARI = {
    "Yalnızca onarımı tamamlanan servise fatura kesilebilir.",
    "Bu servis için zaten fatura var.",
    "Teslim edilmiş servisin tahsilatı değiştirilemez.",
    "Tahsilat toplamı fatura tutarını aşamaz.",
}

ONARIMSIZ_DURUMLAR = {
    "DRM-06": "Servis iptal edildi ve gerekçesi kaydedildi.",
    "DRM-07": "Servis onarılamadı olarak kapatıldı ve gerekçesi kaydedildi.",
}
KAPALI_DURUMLAR = ("DRM-05", *ONARIMSIZ_DURUMLAR)
DURUM_HATALARI = {
    "Teslim için faturanın kapanmış olması gerekir.",
    "Faturalanmış servis onarımsız kapatılamaz.",
    "Kapatmak için 1–500 karakterlik bir gerekçe yaz.",
}

# Bu liste yalnızca form seçeneklerini belirler; geçişi PostgreSQL doğrular.
FORM_GECISLERI = {
    "DRM-01": ["DRM-02", "DRM-06"],
    "DRM-02": ["DRM-03", "DRM-04", *ONARIMSIZ_DURUMLAR],
    "DRM-03": ["DRM-02", "DRM-04", *ONARIMSIZ_DURUMLAR],
    "DRM-04": ["DRM-05", "DRM-06"],
}

DB_YOK = (
    "Veritabanına bağlanılamadı. Proje dizininde "
    "bash scripts/yerel-db.sh baslat komutunu çalıştır."
)


@app.template_filter("para")
def para(tutar):
    return format(tutar, ".2f").replace(".", ",") + " TL"


def baglan():
    # Testlerde bağlantı adresi değiştirilebilir. Normal çalışmada repo betiğiyle
    # aynı soket ve veritabanı kullanılır.
    if app.config.get("TEST_DSN"):
        return psycopg.connect(app.config["TEST_DSN"], row_factory=dict_row)

    veri_dizini = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return psycopg.connect(
        host=str(veri_dizini / "teknik-servis/postgresql"),
        hostaddr="",
        port=55433,
        dbname="teknik_servis_demo",
        connect_timeout=3,
        row_factory=dict_row,
    )


@app.before_request
def csrf_kontrolu():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)
    if request.method == "POST" and not hmac.compare_digest(
        request.form.get("csrf", "").encode(), session["csrf"].encode()
    ):
        abort(400, description="Form oturumu geçersiz veya süresi dolmuş. Sayfayı yenileyip tekrar dene.")
    if request.method == "POST" and any("\0" in deger for _, deger in request.form.items(multi=True)):
        abort(400, description="Formda geçersiz bir karakter var. Girdileri kontrol edip tekrar dene.")


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(413)
@app.errorhandler(500)
def istek_hatasi(hata):
    varsayilan = {
        400: ("İşlem tamamlanamadı", "Formu veya adresi kontrol edip tekrar dene."),
        404: ("Sayfa bulunamadı", "Servis listesine dönüp aradığın kaydı kontrol et."),
        405: ("Bu işlem desteklenmiyor", "Sayfayı yeniden açıp işlemi ilgili formdan başlat."),
        413: ("Form çok büyük", "Girilen metni kısaltıp formu tekrar gönder."),
        500: ("Beklenmedik bir hata oluştu", "İşlemi tekrar göndermeden önce ilgili kaydı kontrol et."),
    }
    baslik, mesaj = varsayilan[hata.code]
    if hata.description != type(hata).description:
        mesaj = hata.description
    return render_template("hata.html", baslik=baslik, mesaj=mesaj), hata.code


def veritabani_hatasi():
    return render_template("hata.html", baslik="Veritabanı kullanılamıyor", mesaj=DB_YOK), 503


def servis_filtresi():
    filtre = request.args.get("filtre", "")
    return filtre if filtre in ("aktif", "tahsilat", *FORM_GECISLERI, *KAPALI_DURUMLAR) else ""


def mevcut_servise_don(servis_id):
    flash("Bu form daha önce kaydedildi. Mevcut servis kaydı açıldı.", "servis-tekrari")
    return redirect(url_for("servis_detayi", servis_id=servis_id, q=servis_id), code=303)


@app.route("/", methods=["GET", "POST"])
def anasayfa():
    arama = request.args.get("q", "").replace("\0", "").strip()[:120]
    filtre = servis_filtresi()
    form = {"cihaz": request.args.get("cihaz", "")[:120]}
    servis_istegi = ""
    hata = None
    durum = 200

    if request.method == "POST":
        form = request.form
        servis_istegi = form.get("servis_istegi", "")
        aciklama = form.get("ariza", "").strip()
        iscilik = form.get("iscilik", "").strip().replace(",", ".") or "0"
        secimler = [form.get(ad, "").strip() for ad in ("cihaz", "personel", "kategori")]
        if not re.fullmatch(r"[0-9a-f]{32}", servis_istegi):
            hata = "Servis formunun geçerliliği sona erdi. Bilgileri kontrol edip tekrar gönder."
        elif not 1 <= len(aciklama) <= 500:
            hata = "Arıza açıklaması 1–500 karakter olmalı."
        elif any(not 1 <= len(secim) <= 120 for secim in secimler):
            hata = "Cihaz, teknisyen ve arıza kategorisi seç."
        elif not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", iscilik):
            hata = "İşçilik tutarı 0 ile 99.999.999,99 TL arasında olmalı; en fazla iki ondalık basamak yaz."
        else:
            servis_id = f"SRV-{servis_istegi.upper()}"
            try:
                with baglan() as conn:
                    if conn.execute(
                        'SELECT 1 FROM public."ServisKaydi" WHERE servis_id = %s', (servis_id,),
                    ).fetchone():
                        return mevcut_servise_don(servis_id)
                    conn.execute(
                        'CALL public."sp_YeniServisKaydiAc"(%s, %s, %s, %s, %s, %s, %s)',
                        (
                            servis_id, f"GCM-{uuid4().hex}", *secimler,
                            aciklama, Decimal(iscilik),
                        ),
                    )
            except psycopg.errors.UniqueViolation as exc:
                if exc.diag.constraint_name != "ServisKaydi_pkey":
                    raise
                return mevcut_servise_don(servis_id)
            except psycopg.errors.ForeignKeyViolation:
                hata = "Seçilen cihaz, teknisyen veya kategori bulunamadı. Seçimleri yenile."
            except psycopg.errors.RaiseException as exc:
                hata = exc.diag.message_primary
                if hata not in ("Pasif teknisyen yeni servise atanamaz.", "Pasif arıza kategorisi yeni serviste seçilemez."):
                    raise
                durum = 409
            except psycopg.OperationalError:
                return veritabani_hatasi()
            else:
                flash(f"Servis kaydı açıldı. Servis no: {servis_id}.", "servis-listesi")
                return redirect(url_for("anasayfa", q=servis_id, _anchor="kayitlar"), code=303)
        if durum == 200:
            durum = 400

    try:
        with baglan() as conn:
            kapali = list(KAPALI_DURUMLAR)
            kayitlar = conn.execute(LIST_SQL, {"arama": arama, "filtre": filtre, "kapali": kapali}).fetchall()
            ozet = conn.execute(OZET_SQL, {"stok_esigi": AZ_STOK_ESIGI, "kapali": kapali}).fetchone()
            durumlar = conn.execute(DURUM_LISTESI_SQL).fetchall()
            cihazlar = conn.execute(DEVICE_SQL).fetchall()
            teknisyenler = conn.execute(STAFF_SQL).fetchall()
            kategoriler = conn.execute(CATEGORY_SQL).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    eksikler = [ad for ad, liste in (
        ("kayıtlı cihaz", cihazlar), ("teknisyen", teknisyenler), ("arıza kategorisi", kategoriler),
    ) if not liste]
    return render_template(
        "servis.html", eksikler=eksikler, arama=arama, kayitlar=kayitlar, filtre=filtre,
        ozet=ozet, durumlar=durumlar, az_stok_esigi=AZ_STOK_ESIGI,
        secim_listeleri=(
            ("cihaz", "Cihaz", cihazlar),
            ("personel", "Teknisyen", teknisyenler),
            ("kategori", "Arıza kategorisi", kategoriler),
        ),
        form=form, hata=hata,
        servis_istegi=servis_istegi if re.fullmatch(r"[0-9a-f]{32}", servis_istegi) else uuid4().hex,
    ), durum


def musteri_kaydet(form):
    ad, soyad, telefon, eposta, adres, tip, vergi_no = (
        form.get(alan, "").strip()
        for alan in ("ad", "soyad", "telefon", "eposta", "adres", "musteri_tipi", "vergi_no")
    )
    if not (1 <= len(ad) <= 80 and 1 <= len(soyad) <= 80 and 1 <= len(adres) <= 300):
        return None, "Ad, soyad ve adres alanlarını doldur.", 400
    if not re.fullmatch(r"\+?[0-9 ()-]{7,31}", telefon) or not 7 <= sum(c.isdigit() for c in telefon) <= 15:
        return None, "Geçerli bir telefon numarası yaz.", 400
    if len(eposta) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", eposta):
        return None, "Geçerli bir e-posta adresi yaz.", 400
    if tip not in MUSTERI_TIPLERI:
        return None, "Müşteri tipini seç.", 400
    if tip == "Kurumsal" and not re.fullmatch(r"[0-9]{10}", vergi_no):
        return None, "Kurumsal müşteri için 10 rakamlı vergi numarası yaz.", 400

    istek = form.get("musteri_istegi", "")
    if not re.fullmatch(r"[0-9a-f]{32}", istek):
        return None, "Sayfayı yenileyip müşteri formunu tekrar doldur.", 400
    musteri_id = f"K-{istek}"
    try:
        with baglan() as conn:
            conn.execute(
                'INSERT INTO public."Kisi" ("Kisi_id", "AD", "Soyad", "Telefon", "E-mail", adres) '
                'VALUES (%s, %s, %s, %s, %s, %s)',
                (musteri_id, ad, soyad, telefon, eposta, adres),
            )
            conn.execute(
                'INSERT INTO public."Musteri" (kisi_id, musteri_tipi, vergi_no, kayit_tarihi) '
                'VALUES (%s, %s, %s, CURRENT_DATE)',
                (musteri_id, tip, vergi_no if tip == "Kurumsal" else None),
            )
    except psycopg.errors.UniqueViolation:
        return None, "Bu müşteri formu daha önce kaydedildi. Cihaz formundan müşteriyi seç.", 409
    return musteri_id, None, 200


def cihaz_kaydet(form):
    musteri_id, model_id, tur_id, seri_no, garanti = (
        form.get(alan, "").strip() for alan in ("musteri", "model", "tur", "seri_no", "garanti")
    )
    if any(not 1 <= len(deger) <= 120 for deger in (musteri_id, model_id, tur_id)):
        return None, "Müşteri, model ve cihaz türünü seç.", 400
    if not re.fullmatch(r"\S{1,80}", seri_no) or garanti not in GARANTI_DURUMLARI:
        return None, "Boşluksuz bir seri numarası yaz ve garanti durumunu seç.", 400

    cihaz_id = f"CHZ-{uuid4().hex}"
    try:
        with baglan() as conn:
            if not katalog.model_aktif_mi(conn, model_id):
                return None, "Seçilen model pasif veya artık kayıtlı değil. Aktif bir model seç.", 409
            # Mevcut şemada seri numarası benzersiz değil. Kontrol ile eklemeyi
            # sıraya alarak iki kabul formunun aynı cihazı açmasını önle.
            conn.execute('LOCK TABLE public."Cihaz" IN SHARE ROW EXCLUSIVE MODE')
            if conn.execute(
                'SELECT 1 FROM public."Cihaz" WHERE model_id = %s AND lower(seri_no) = lower(%s) LIMIT 1',
                (model_id, seri_no),
            ).fetchone():
                return None, "Bu model ve seri numarası zaten kayıtlı. Servis formunda mevcut cihazı seç.", 409
            conn.execute(
                'INSERT INTO public."Cihaz" (cihaz_id, musteri_id, model_id, tur_id, seri_no, garanti_durumu) '
                'VALUES (%s, %s, %s, %s, %s, %s)',
                (cihaz_id, musteri_id, model_id, tur_id, seri_no, garanti),
            )
    except psycopg.errors.ForeignKeyViolation:
        return None, "Seçilen müşteri, model veya cihaz türü bulunamadı. Seçimleri yenile.", 400
    return cihaz_id, None, 200


@app.route("/kabul", methods=["GET", "POST"])
def kabul():
    islem = request.form.get("islem")
    musteri_hatasi = cihaz_hatasi = None
    durum = 200
    try:
        if request.method == "POST":
            if islem == "musteri":
                musteri_id, musteri_hatasi, durum = musteri_kaydet(request.form)
                if musteri_id:
                    flash("Müşteri kaydedildi ve cihaz formunda seçildi.", "cihaz-formu")
                    return redirect(url_for("kabul", musteri=musteri_id, _anchor="yeni-cihaz"), code=303)
            elif islem == "cihaz":
                cihaz_id, cihaz_hatasi, durum = cihaz_kaydet(request.form)
                if cihaz_id:
                    flash("Cihaz kaydedildi ve yeni servis formunda seçildi.", "servis-formu")
                    return redirect(url_for("anasayfa", cihaz=cihaz_id, _anchor="yeni"), code=303)
            else:
                abort(400)
        with baglan() as conn:
            musteriler = conn.execute(MUSTERI_SQL).fetchall()
            modeller = conn.execute(MODEL_SQL).fetchall()
            turler = conn.execute(CIHAZ_TURU_SQL).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    cihaz_formu = (
        request.form if islem == "cihaz" else {"musteri": request.args.get("musteri", "")[:120]}
    )
    musteri_istegi = request.form.get("musteri_istegi", "")
    if not re.fullmatch(r"[0-9a-f]{32}", musteri_istegi):
        musteri_istegi = uuid4().hex
    eksikler = [ad for ad, liste in (
        ("kayıtlı müşteri", musteriler), ("cihaz modeli", modeller), ("cihaz türü", turler),
    ) if not liste]
    return render_template(
        "kabul.html", eksikler=eksikler, musteri_formu=request.form if islem == "musteri" else {},
        cihaz_formu=cihaz_formu, musteri_hatasi=musteri_hatasi, cihaz_hatasi=cihaz_hatasi,
        musteri_tipleri=MUSTERI_TIPLERI, garanti_durumlari=GARANTI_DURUMLARI, musteri_istegi=musteri_istegi,
        cihaz_secimleri=(
            ("musteri", "Müşteri", musteriler), ("model", "Model", modeller), ("tur", "Cihaz türü", turler),
        ),
    ), durum


@app.route("/katalog/<tur>", methods=["GET", "POST"])
@app.route("/katalog/<tur>/<kayit_id>/duzenle", methods=["GET", "POST"])
def katalog_yonetimi(tur, kayit_id=None):
    if tur not in katalog.KATALOG:
        abort(404)
    if kayit_id and (len(kayit_id) > 120 or "\0" in kayit_id):
        abort(404, description="Katalog kaydı bulunamadı.")
    if request.method == "GET" and not kayit_id and request.args.get("duzenle"):
        return redirect(url_for("katalog_yonetimi", tur=tur, kayit_id=request.args["duzenle"]))

    hata, kod = None, 200
    kayitlar, secili = [], None
    islem = request.form.get("islem")
    istek = request.form.get("katalog_istegi", "")

    try:
        with baglan() as conn:
            if request.method == "POST":
                form_kimligi = request.form.get("kayit_id", "").strip()
                if len(form_kimligi) > 120:
                    abort(400)
                try:
                    with conn.transaction():
                        if islem == "kaydet":
                            if form_kimligi and not kayit_id:
                                abort(400, description="Kaydı düzenlemek için listeden Düzenle'yi aç.")
                            katalog.katalog_kaydet(conn, tur, kayit_id, request.form, istek)
                            mesaj = "Katalog kaydı güncellendi." if kayit_id else "Katalog kaydı eklendi."
                        elif not kayit_id and islem in ("etkinlestir", "pasiflestir"):
                            aktif = islem == "etkinlestir"
                            katalog.aktiflik_kaydet(conn, tur, form_kimligi, aktif)
                            mesaj = "Katalog kaydı etkinleştirildi." if aktif else "Katalog kaydı pasife alındı."
                        else:
                            abort(400)
                except katalog.KatalogHatasi as exc:
                    hata, kod = str(exc), exc.kod
                except psycopg.errors.ForeignKeyViolation:
                    hata, kod = "Seçilen marka artık kayıtlı değil. Başka bir marka seç.", 409
                except psycopg.errors.UniqueViolation:
                    hata, kod = "Bu form daha önce kaydedildi. Listeyi kontrol et.", 409
                else:
                    flash(mesaj, "ayar-katalog")
                    return redirect(url_for("katalog_yonetimi", tur=tur, _anchor="liste"), code=303)

            if kayit_id:
                secili = katalog.kayit_getir(conn, tur, kayit_id)
                if secili is None:
                    abort(404, description="Katalog kaydı bulunamadı.")
            else:
                kayitlar = conn.execute(katalog.LISTELER[tur]).fetchall()
            markalar = conn.execute(katalog.MARKALAR_SQL).fetchall() if tur == "model" else []
    except psycopg.OperationalError:
        return veritabani_hatasi()

    if islem == "kaydet":
        form = request.form
    else:
        form = dict(secili) if secili else {}
        if "maas" in form:
            form["maas"] = format(form["maas"], ".2f").replace(".", ",")
    return render_template(
        "katalog.html", tur=tur, kataloglar=katalog.KATALOG, kayitlar=kayitlar,
        form=form, secili=secili, kayit_id=kayit_id, markalar=markalar, alanlar=katalog.ALANLAR[tur],
        hata=hata, istek=istek if re.fullmatch(r"[0-9a-f]{32}", istek) else uuid4().hex,
    ), kod


def stok_adedi(metin):
    if re.fullmatch(r"[0-9]{1,10}", metin):
        adet = int(metin)
        if adet <= AZAMI_STOK:
            return adet
    return None


def katalog_parcasi_kaydet(form, istek):
    ad = form.get("parca_adi", "").strip()
    model = form.get("model", "")
    tedarikci = form.get("tedarikci", "")
    baslangic = stok_adedi(form.get("baslangic", "").strip())
    fiyatlar = [form.get(alan, "").strip().replace(",", ".") for alan in ("alis", "satis")]

    if not (1 <= len(ad) <= 120 and 1 <= len(model) <= 120 and 1 <= len(tedarikci) <= 120):
        return "Parça adını yaz, model ve tedarikçiyi seç.", 400
    if baslangic is None:
        return "Başlangıç stoku sıfır veya pozitif bir tam sayı olmalı.", 400
    if any(not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", fiyat) for fiyat in fiyatlar):
        return "Alış ve satış fiyatlarını en fazla iki ondalık basamakla yaz.", 400
    if not re.fullmatch(r"[0-9a-f]{32}", istek):
        return "Sayfayı yenileyip parça formunu tekrar doldur.", 400

    try:
        with baglan() as conn:
            if not katalog.model_aktif_mi(conn, model):
                return "Seçilen model pasif veya artık kayıtlı değil. Aktif bir model seç.", 409
            conn.execute(
                'INSERT INTO public."YedekParça" '
                '(parca_id, "tedarikçi_id", model_id, parca_adi, stok_adedi, alis_fiyati, satis_fiyati) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s)',
                (f"PRC-{istek}", tedarikci, model, ad, baslangic, *map(Decimal, fiyatlar)),
            )
    except psycopg.errors.UniqueViolation:
        return "Bu parça formu daha önce kaydedildi. Kataloğu kontrol et.", 409
    except psycopg.errors.ForeignKeyViolation:
        return "Seçilen model veya tedarikçi bulunamadı. Seçimleri yenile.", 400
    return None, 200


def stok_ekle(form):
    parca = form.get("parca_id", "")
    gorunen_stok = stok_adedi(form.get("gorunen_stok", ""))
    adet = stok_adedi(form.get("adet", "").strip())
    if not 1 <= len(parca) <= 120 or gorunen_stok is None or adet is None or adet == 0:
        return "Stok girişi için pozitif bir tam sayı yaz.", 400
    if gorunen_stok + adet > AZAMI_STOK:
        return "Yeni stok adedi desteklenen üst sınırı aşıyor.", 400

    # Eski ekrandan gönderilen bir giriş stok değişmişse tekrar uygulanmaz.
    with baglan() as conn:
        sonuc = conn.execute(
            'UPDATE public."YedekParça" SET stok_adedi = stok_adedi + %s '
            'WHERE parca_id = %s AND stok_adedi = %s',
            (adet, parca, gorunen_stok),
        )
        if sonuc.rowcount == 0:
            return "Stok değişti veya parça artık bulunamıyor. Güncel adedi kontrol edip tekrar dene.", 409
    return None, 200


@app.route("/parcalar", methods=["GET", "POST"])
def parca_katalogu():
    az_stok = request.args.get("stok") == "az"
    stok_esigi = AZ_STOK_ESIGI if az_stok else None
    islem = request.form.get("islem")
    istek = request.form.get("parca_istegi", "")
    hata, durum = None, 200
    try:
        if request.method == "POST":
            if islem == "yeni_parca":
                hata, durum = katalog_parcasi_kaydet(request.form, istek)
            elif islem == "stok_ekle":
                hata, durum = stok_ekle(request.form)
            else:
                abort(400)
            if hata is None:
                if islem == "yeni_parca":
                    mesaj = "Yeni parça kataloğa eklendi."
                elif az_stok and int(request.form["gorunen_stok"]) + int(request.form["adet"]) > AZ_STOK_ESIGI:
                    mesaj = "Stok girişi kaydedildi. Parça artık az stoklu listesinde görünmüyor."
                else:
                    mesaj = "Stok girişi kaydedildi."
                flash(mesaj, "katalog")
                return redirect(
                    url_for("parca_katalogu", stok="az" if az_stok and islem == "stok_ekle" else None,
                            _anchor="katalog"), code=303,
                )
        with baglan() as conn:
            parcalar = conn.execute(PARCA_KATALOGU_SQL, (stok_esigi, stok_esigi)).fetchall()
            modeller = conn.execute(MODEL_SQL).fetchall()
            tedarikciler = conn.execute(TEDARIKCI_SQL).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    eksikler = [ad for ad, liste in (("parça modeli", modeller), ("tedarikçi", tedarikciler)) if not liste]
    return render_template(
        "parca_katalogu.html", eksikler=eksikler, parcalar=parcalar, hata=hata, islem=islem, azami_stok=AZAMI_STOK,
        az_stok=az_stok, az_stok_esigi=AZ_STOK_ESIGI,
        form=request.form if islem == "yeni_parca" else {},
        parca_istegi=istek if re.fullmatch(r"[0-9a-f]{32}", istek) else uuid4().hex,
        secim_listeleri=(("model", "Model", modeller), ("tedarikci", "Tedarikçi", tedarikciler)),
    ), durum


def fatura_islemi(servis_id, islem):
    if islem == "odeme_al":
        tutar_metni = request.form.get("tutar", "").strip().replace(",", ".")
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", tutar_metni):
            return "Geçerli bir tutar yaz. Örnek: 125,50", 400
        tutar = Decimal(tutar_metni)
        tur = request.form.get("odeme_turu", "")
        istek = request.form.get("odeme_istegi", "")
        if tutar <= 0 or tur not in ODEME_TURLERI or not re.fullmatch(r"[0-9a-f]{32}", istek):
            return "Pozitif bir tutar ve ödeme türü seç. Gerekirse sayfayı yenile.", 400

    try:
        with baglan() as conn:
            if islem == "fatura_olustur":
                conn.execute(
                    'CALL public."sp_FaturaOlustur"(%s, %s)',
                    (f"FTR-{uuid4().hex}", servis_id),
                )
            else:
                fatura = conn.execute(
                    'SELECT fatura_id FROM public."Fatura" WHERE servis_id = %s',
                    (servis_id,),
                ).fetchone()
                if fatura is None:
                    return "Önce bu servis için fatura oluştur.", 409
                conn.execute(
                    'CALL public."sp_OdemeAl"(%s, %s, %s, %s)',
                    (f"ODM-{istek}", fatura["fatura_id"], tur, tutar),
                )
    except psycopg.errors.UniqueViolation:
        if islem == "odeme_al":
            return "Bu tahsilat isteği zaten kaydedildi. Ödeme geçmişini kontrol et.", 409
        return "Fatura oluşturulamadı. Güncel fatura bilgilerini kontrol et.", 409
    except psycopg.errors.ForeignKeyViolation:
        return "Fatura artık bulunamıyor. Güncel kayıt bilgilerini kontrol et.", 409
    except psycopg.errors.NumericValueOutOfRange:
        return "Fatura tutarı desteklenen üst sınırı aşıyor.", 409
    except psycopg.errors.RaiseException as exc:
        mesaj = exc.diag.message_primary
        return mesaj if mesaj in FATURA_HATALARI else "Fatura işlemi tamamlanamadı.", 409
    return None, 200


def parca_islemi(servis_id, islem):
    if islem == "parca_ekle":
        parca_id = request.form.get("parca_id", "").strip()
        adet_metni = request.form.get("adet", "").strip()
        istek = request.form.get("parca_istegi", "")
        if not 1 <= len(parca_id) <= 120 or not re.fullmatch(r"[0-9a-f]{32}", istek):
            return "Bir parça seç. Gerekirse sayfayı yenile.", 400
        if not re.fullmatch(r"[0-9]{1,10}", adet_metni) or not 1 <= int(adet_metni) <= 2147483647:
            return "Geçerli bir adet yaz.", 400
    else:
        kullanim_id = request.form.get("kullanim_id", "")
        if not 1 <= len(kullanim_id) <= 120:
            return "Kaldırılacak parça kaydı geçersiz.", 400

    try:
        with baglan() as conn:
            if islem == "parca_ekle":
                sonuc = conn.execute(
                    'INSERT INTO public."KullanılanParça" '
                    '("kullanım_id", servis_id, "parça_id", adet, birim_fiyat) '
                    'SELECT %s, %s, parca_id, %s, satis_fiyati '
                    'FROM public."YedekParça" WHERE parca_id = %s',
                    (f"KLM-{istek}", servis_id, int(adet_metni), parca_id),
                )
                if sonuc.rowcount == 0:
                    return "Seçilen parça artık katalogda bulunmuyor.", 409
            else:
                sonuc = conn.execute(
                    'DELETE FROM public."KullanılanParça" WHERE servis_id = %s AND "kullanım_id" = %s',
                    (servis_id, kullanim_id),
                )
                if sonuc.rowcount == 0:
                    return "Bu serviste kaldırılacak parça kaydı bulunamadı.", 409
    except psycopg.errors.UniqueViolation:
        return "Bu parça isteği zaten kaydedildi. Listeyi kontrol edip sayfayı yenile.", 409
    except psycopg.errors.NoDataFound:
        abort(404)
    except psycopg.errors.ForeignKeyViolation:
        return "Parça veya servis kaydı değişmiş. Sayfayı yenile.", 409
    except psycopg.errors.RaiseException as exc:
        mesaj = exc.diag.message_primary
        if mesaj.startswith("Yetersiz stok:"):
            return "Stok yetersiz. Güncel stok adedini kontrol et.", 409
        return mesaj if mesaj in PARCA_HATALARI else "Parça işlemi tamamlanamadı.", 409
    return None, 200


def fatura_ozeti(fatura_satirlari):
    fatura = fatura_satirlari[0] if fatura_satirlari else None
    odemeler = [satir for satir in fatura_satirlari if satir["odeme_id"] is not None]
    odenen = sum((satir["odenen_tutar"] for satir in odemeler), Decimal("0.00"))
    bakiye = fatura["toplam"] - odenen if fatura is not None else None
    return fatura, odemeler, odenen, bakiye


@app.route("/servis/<servis_id>", methods=["GET", "POST"])
def servis_detayi(servis_id):
    arama = request.args.get("q", "").replace("\0", "").strip()[:120]
    filtre = servis_filtresi()
    yeni_durum = request.form.get("durum", "")
    not_metni = request.form.get("aciklama", "").strip()
    hata = None
    fatura_hatasi = None
    parca_hatasi = None
    kod = 200

    if request.method == "POST":
        islem = request.form.get("islem", "durum")
        if islem in ("fatura_olustur", "odeme_al"):
            try:
                fatura_hatasi, kod = fatura_islemi(servis_id, islem)
            except psycopg.OperationalError:
                return veritabani_hatasi()
            if fatura_hatasi is None:
                flash("Fatura oluşturuldu." if islem == "fatura_olustur" else "Tahsilat kaydedildi.", "fatura")
                return redirect(
                    url_for("servis_detayi", servis_id=servis_id, q=arama or None, filtre=filtre or None, _anchor="fatura"),
                    code=303,
                )
        elif islem in ("parca_ekle", "parca_kaldir"):
            try:
                parca_hatasi, kod = parca_islemi(servis_id, islem)
            except psycopg.OperationalError:
                return veritabani_hatasi()
            if parca_hatasi is None:
                flash(
                    "Parça servise eklendi ve stoktan düşüldü."
                    if islem == "parca_ekle" else "Parça kaldırıldı ve adet stoka iade edildi.",
                    "parcalar",
                )
                return redirect(
                    url_for("servis_detayi", servis_id=servis_id, q=arama or None, filtre=filtre or None, _anchor="parcalar"),
                    code=303,
                )
        elif islem != "durum":
            abort(400)
        elif not 1 <= len(not_metni) <= 500 or not 1 <= len(yeni_durum) <= 120:
            hata = (
                "Kapatmak için 1–500 karakterlik bir gerekçe yaz."
                if yeni_durum in ONARIMSIZ_DURUMLAR else "Bir durum seç ve 1–500 karakterlik işlem notu yaz."
            )
            kod = 400
        else:
            try:
                with baglan() as conn:
                    conn.execute(
                        'CALL public."sp_ServisDurumGuncelle"(%s, %s, %s, %s)',
                        (servis_id, yeni_durum, f"GCM-{uuid4().hex}", not_metni),
                    )
            except psycopg.errors.RaiseException as exc:
                mesaj = exc.diag.message_primary
                if mesaj in DURUM_HATALARI:
                    hata = mesaj
                else:
                    hata = "Bu durum geçişi yapılamadı. Güncel durumu kontrol edip tekrar dene."
                kod = 409
            except psycopg.OperationalError:
                return veritabani_hatasi()
            else:
                if yeni_durum == "DRM-05":
                    mesaj = "Cihaz teslim edildi. Teslim fişi hazır."
                else:
                    mesaj = ONARIMSIZ_DURUMLAR.get(yeni_durum, "Servis durumu güncellendi ve işlem notu kaydedildi.")
                flash(mesaj, "durum")
                return redirect(
                    url_for("servis_detayi", servis_id=servis_id, q=arama or None,
                            filtre=filtre or None, _anchor="durum-baslik"), code=303,
                )

    try:
        with baglan() as conn:
            kayit = conn.execute(DETAIL_SQL, (servis_id,)).fetchone()
            if kayit is None:
                abort(404, description="Bu servis kaydı bulunamadı. Servis numarasını kontrol et.")
            gecmis = conn.execute(HISTORY_SQL, (servis_id,)).fetchall()
            fatura_satirlari = conn.execute(INVOICE_SQL, (servis_id,)).fetchall()
            kullanilan_parcalar = conn.execute(KULLANILAN_PARCALAR_SQL, (servis_id,)).fetchall()
            onarimsiz_kapali = kayit["durum_id"] in ONARIMSIZ_DURUMLAR
            parca_duzenlenebilir = not fatura_satirlari and kayit["durum_id"] not in KAPALI_DURUMLAR
            stok_parcalari = (
                conn.execute(STOKTAKI_PARCALAR_SQL, (kayit["model_id"],)).fetchall()
                if parca_duzenlenebilir else []
            )
            secenekler = conn.execute(
                'SELECT durum_id, durum_adi FROM public."ServisDurumu" '
                'WHERE durum_id = ANY(%s) ORDER BY durum_id',
                (FORM_GECISLERI.get(kayit["durum_id"], []),),
            ).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    fatura, odemeler, odenen, bakiye = fatura_ozeti(fatura_satirlari)
    teslim_engeli = None
    if kayit["durum_id"] == "DRM-04":
        if fatura is None:
            teslim_engeli = "Cihazı teslim etmek için önce fatura oluştur."
        elif fatura["odeme_durumu"] not in ("Ödendi", "Ücret Yok"):
            teslim_engeli = f"Cihazı teslim etmek için kalan {para(bakiye)} tahsilatı kaydet."

    secenekler = [
        s for s in secenekler
        if not (teslim_engeli and s["durum_id"] == "DRM-05")
        and not (fatura and s["durum_id"] in ONARIMSIZ_DURUMLAR)
    ]
    kapatma_secenegi_var = any(s["durum_id"] in ONARIMSIZ_DURUMLAR for s in secenekler)

    odeme_istegi = request.form.get("odeme_istegi", "")
    if not re.fullmatch(r"[0-9a-f]{32}", odeme_istegi):
        odeme_istegi = uuid4().hex
    parca_istegi = request.form.get("parca_istegi", "")
    if not re.fullmatch(r"[0-9a-f]{32}", parca_istegi):
        parca_istegi = uuid4().hex
    return render_template(
        "servis_detayi.html", kayit=kayit, gecmis=gecmis,
        secenekler=secenekler, teslim_engeli=teslim_engeli, arama=arama, filtre=filtre, hata=hata,
        onarimsiz_kapali=onarimsiz_kapali, kapatma_secenegi_var=kapatma_secenegi_var,
        yeni_durum=yeni_durum, not_metni=not_metni,
        fatura=fatura, odemeler=odemeler, odenen=odenen, bakiye=bakiye,
        fatura_hatasi=fatura_hatasi, odeme_turleri=ODEME_TURLERI,
        odeme_istegi=odeme_istegi,
        kullanilan_parcalar=kullanilan_parcalar, stok_parcalari=stok_parcalari,
        parca_duzenlenebilir=parca_duzenlenebilir, parca_hatasi=parca_hatasi,
        parca_istegi=parca_istegi,
    ), kod


@app.get("/servis/<servis_id>/teslim-fisi")
def teslim_fisi(servis_id):
    try:
        with baglan() as conn:
            kayit = conn.execute(DETAIL_SQL, (servis_id,)).fetchone()
            if kayit is None:
                abort(404, description="Bu servis kaydı bulunamadı. Servis numarasını kontrol et.")
            if kayit["durum_id"] in ONARIMSIZ_DURUMLAR:
                abort(404, description="Onarımsız kapatılan servisler için onarım teslim fişi oluşturulmaz.")
            if kayit["durum_id"] != "DRM-05":
                abort(404, description="Teslim fişi ancak cihaz teslim edildikten sonra açılabilir.")
            gecmis = conn.execute(HISTORY_SQL, (servis_id,)).fetchall()
            parcalar = conn.execute(KULLANILAN_PARCALAR_SQL, (servis_id,)).fetchall()
            fatura_satirlari = conn.execute(INVOICE_SQL, (servis_id,)).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    teslim = next((islem for islem in gecmis if islem["durum_id"] == "DRM-05"), None)
    onarim = next((islem for islem in gecmis if islem["durum_id"] == "DRM-04"), None)
    fatura, odemeler, odenen, bakiye = fatura_ozeti(fatura_satirlari)
    return render_template(
        "teslim_fisi.html", kayit=kayit, teslim=teslim, onarim=onarim,
        parcalar=parcalar, fatura=fatura, odemeler=odemeler, odenen=odenen, bakiye=bakiye,
        arama=request.args.get("q", "").replace("\0", "").strip()[:120], filtre=servis_filtresi(),
    )


@app.get("/raporlar/tahsilat")
def tahsilat_raporu():
    baslangic = request.args.get("baslangic", "")
    bitis = request.args.get("bitis", "")
    hata = None
    if "baslangic" in request.args or "bitis" in request.args:
        try:
            ilk_gun, son_gun = date.fromisoformat(baslangic), date.fromisoformat(bitis)
            if ilk_gun.isoformat() != baslangic or son_gun.isoformat() != bitis:
                raise ValueError
        except ValueError:
            hata = "Geçerli bir başlangıç ve bitiş tarihi seç."
        else:
            if ilk_gun > son_gun:
                hata = "Başlangıç tarihi bitiş tarihinden sonra olamaz."

    if hata:
        return render_template("tahsilat_raporu.html", baslangic=baslangic, bitis=bitis, hata=hata), 400

    try:
        with baglan() as conn:
            if not baslangic:
                son_gun = conn.execute("SELECT CURRENT_DATE AS bugun").fetchone()["bugun"]
                ilk_gun = son_gun.replace(day=1)
            satirlar = conn.execute(
                TAHSILAT_RAPORU_SQL, {"baslangic": ilk_gun, "bitis": son_gun},
            ).fetchall()
    except psycopg.OperationalError:
        return veritabani_hatasi()

    odeme_turleri = [satir for satir in satirlar if satir["odeme_turu"] is not None]
    return render_template(
        "tahsilat_raporu.html", baslangic=ilk_gun.isoformat(), bitis=son_gun.isoformat(),
        fatura_adedi=satirlar[0]["fatura_adedi"], faturalanan=satirlar[0]["faturalanan"],
        odeme_adedi=sum(satir["odeme_adedi"] for satir in odeme_turleri),
        tahsil_edilen=sum((satir["tahsil_edilen"] for satir in odeme_turleri), Decimal("0.00")),
        odeme_turleri=odeme_turleri,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
