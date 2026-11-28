"""Teknik Servis: servis kayıtları, durum güncelleme ve geçmiş."""

import hmac
import os
import re
import secrets
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import psycopg
from flask import Flask, abort, redirect, render_template, request, session, url_for
from psycopg.rows import dict_row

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
                 k."AD", k."Soyad", m.model_adi, d.seri_no, ds.durum_adi)), lower(%s)) > 0
    ORDER BY s.giris_tarihi DESC, s.servis_id DESC
    LIMIT 100
"""

DEVICE_SQL = """
    SELECT d.cihaz_id AS id, m.model_adi || ' · ' || d.seri_no AS label
    FROM public."Cihaz" d
    JOIN public."Model" m ON m.model_id = d.model_id
    ORDER BY m.model_adi, d.cihaz_id
"""

STAFF_SQL = """
    SELECT p.kisi_id AS id, k."AD" || ' ' || k."Soyad" AS label
    FROM public."Personel" p
    JOIN public."Kisi" k ON k."Kisi_id" = p.kisi_id
    ORDER BY k."Soyad", k."AD", p.kisi_id
"""

CATEGORY_SQL = """
    SELECT kategori_id AS id, kategori_adi AS label
    FROM public."ArizaKategori"
    ORDER BY kategori_adi, kategori_id
"""


DETAIL_SQL = """
    SELECT s.servis_id, s.ariza_aciklamasi, s.giris_tarihi, s.durum_id,
           s."iscilik_ücreti" AS iscilik, d.seri_no, m.model_adi,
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
    SELECT g.islem_tarihi, g."açıklama" AS aciklama, ds.durum_adi
    FROM public."ServisIslemGeçmişi" g
    JOIN public."ServisDurumu" ds ON ds.durum_id = g.durum_id
    WHERE g.servis_id = %s
    ORDER BY g.islem_tarihi DESC, g."geçmiş_id" DESC
"""

# Bu liste yalnızca form seçeneklerini belirler; geçişi PostgreSQL doğrular.
FORM_GECISLERI = {
    "DRM-01": ["DRM-02"],
    "DRM-02": ["DRM-03", "DRM-04"],
    "DRM-03": ["DRM-02", "DRM-04"],
    "DRM-04": ["DRM-05"],
}

DB_YOK = (
    "Veritabanına bağlanılamadı. Proje dizininde "
    "bash scripts/yerel-db.sh baslat komutunu çalıştır."
)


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
        abort(400)


@app.route("/", methods=["GET", "POST"])
def anasayfa():
    arama = request.args.get("q", "").strip()[:120]
    form = {}
    hata = None
    durum = 200

    if request.method == "POST":
        form = request.form
        aciklama = form.get("ariza", "").strip()
        iscilik = form.get("iscilik", "").strip().replace(",", ".") or "0"
        secimler = [form.get(ad, "").strip() for ad in ("cihaz", "personel", "kategori")]
        if not 1 <= len(aciklama) <= 500:
            hata = "Arıza açıklaması 1–500 karakter olmalı."
        elif any(not 1 <= len(secim) <= 120 for secim in secimler):
            hata = "Cihaz, teknisyen ve arıza kategorisi seç."
        elif not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", iscilik):
            hata = "İşçilik tutarı 0 ile 99.999.999,99 TL arasında olmalı; en fazla iki ondalık basamak yaz."
        else:
            servis_id = f"SRV-{uuid4().hex[:12].upper()}"
            try:
                with baglan() as conn:
                    conn.execute(
                        'CALL public."sp_YeniServisKaydiAc"(%s, %s, %s, %s, %s, %s, %s)',
                        (
                            servis_id, f"GCM-{uuid4().hex}", *secimler,
                            aciklama, Decimal(iscilik),
                        ),
                    )
            except psycopg.errors.ForeignKeyViolation:
                hata = "Seçilen cihaz, teknisyen veya kategori bulunamadı. Seçimleri yenile."
            except psycopg.OperationalError:
                return DB_YOK, 503
            else:
                return redirect(url_for("anasayfa", q=servis_id), code=303)
        durum = 400

    try:
        with baglan() as conn:
            kayitlar = conn.execute(LIST_SQL, (arama,)).fetchall()
            cihazlar = conn.execute(DEVICE_SQL).fetchall()
            teknisyenler = conn.execute(STAFF_SQL).fetchall()
            kategoriler = conn.execute(CATEGORY_SQL).fetchall()
    except psycopg.OperationalError:
        return DB_YOK, 503

    return render_template(
        "servis.html", arama=arama, kayitlar=kayitlar,
        secim_listeleri=(
            ("cihaz", "Cihaz", cihazlar),
            ("personel", "Teknisyen", teknisyenler),
            ("kategori", "Arıza kategorisi", kategoriler),
        ),
        form=form, hata=hata,
    ), durum


@app.route("/servis/<servis_id>", methods=["GET", "POST"])
def servis_detayi(servis_id):
    arama = request.args.get("q", "").strip()[:120]
    yeni_durum = request.form.get("durum", "")
    not_metni = request.form.get("aciklama", "").strip()
    hata = None
    kod = 200

    if request.method == "POST":
        if not 1 <= len(not_metni) <= 500 or not 1 <= len(yeni_durum) <= 120:
            hata, kod = "Bir durum seç ve 1–500 karakterlik işlem notu yaz.", 400
        else:
            try:
                with baglan() as conn:
                    conn.execute(
                        'CALL public."sp_ServisDurumGuncelle"(%s, %s, %s, %s)',
                        (servis_id, yeni_durum, f"GCM-{uuid4().hex}", not_metni),
                    )
            except psycopg.errors.RaiseException as exc:
                mesaj = exc.diag.message_primary
                if mesaj == "Teslim için faturanın kapanmış olması gerekir.":
                    hata = mesaj
                else:
                    hata = "Bu durum geçişi yapılamadı. Güncel durumu kontrol edip tekrar dene."
                kod = 409
            except psycopg.OperationalError:
                return DB_YOK, 503
            else:
                return redirect(
                    url_for("servis_detayi", servis_id=servis_id, q=arama or None), code=303
                )

    try:
        with baglan() as conn:
            kayit = conn.execute(DETAIL_SQL, (servis_id,)).fetchone()
            if kayit is None:
                abort(404)
            gecmis = conn.execute(HISTORY_SQL, (servis_id,)).fetchall()
            secenekler = conn.execute(
                'SELECT durum_id, durum_adi FROM public."ServisDurumu" '
                'WHERE durum_id = ANY(%s) ORDER BY durum_id',
                (FORM_GECISLERI.get(kayit["durum_id"], []),),
            ).fetchall()
    except psycopg.OperationalError:
        return DB_YOK, 503

    return render_template(
        "servis_detayi.html", kayit=kayit, gecmis=gecmis,
        secenekler=secenekler, arama=arama, hata=hata,
        yeni_durum=yeni_durum, not_metni=not_metni,
    ), kod


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
