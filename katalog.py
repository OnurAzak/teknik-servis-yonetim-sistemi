"""Model, teknisyen ve arıza kategorisi yönetimi."""

import re
from decimal import Decimal

from psycopg import sql

KATALOG = {
    "model": ("Modeller", "Model", "model_id"),
    "teknisyen": ("Teknisyenler", "Personel", "kisi_id"),
    "kategori": ("Arıza kategorileri", "ArizaKategori", "kategori_id"),
}

# Alan adı, ekrandaki etiket, HTML giriş türü, uzunluk sınırı.
ALANLAR = {
    "model": (
        ("model_adi", "Model adı", "text", 120),
        ("marka_id", "Marka", "select", 120),
    ),
    "teknisyen": (
        ("ad", "Ad", "text", 80),
        ("soyad", "Soyad", "text", 80),
        ("sicil_no", "Sicil no", "text", 40),
        ("unvan", "Unvan", "text", 120),
        ("uzmanlik", "Uzmanlık alanı", "text", 120),
        ("telefon", "Telefon", "tel", 32),
        ("eposta", "E-posta", "email", 254),
        ("adres", "Adres", "text", 300),
        ("maas", "Maaş (TL)", "decimal", 11),
    ),
    "kategori": (("kategori_adi", "Arıza kategorisi adı", "text", 120),),
}

LISTELER = {
    "model": """
        SELECT m.model_id AS id, m.model_adi AS etiket, m.model_adi,
               m.marka_id, b.marka_adi AS ek_bilgi, m.aktif
        FROM public."Model" m JOIN public."Marka" b USING (marka_id)
        ORDER BY m.aktif DESC, m.model_adi, m.model_id
    """,
    "teknisyen": """
        SELECT p.kisi_id AS id, k."AD" || ' ' || k."Soyad" AS etiket, p.unvan AS ek_bilgi,
               k."AD" AS ad, k."Soyad" AS soyad, k."Telefon" AS telefon, k."E-mail" AS eposta,
               k.adres, p.sicil_no, p."uzmanlık_alani" AS uzmanlik, p.unvan, p.maas, p.aktif,
               EXISTS (SELECT 1 FROM public."Musteri" m WHERE m.kisi_id = p.kisi_id) AS musteri_de
        FROM public."Personel" p JOIN public."Kisi" k ON k."Kisi_id" = p.kisi_id
        ORDER BY p.aktif DESC, k."Soyad", k."AD", p.kisi_id
    """,
    "kategori": """
        SELECT kategori_id AS id, kategori_adi AS etiket, kategori_adi, aktif
        FROM public."ArizaKategori"
        ORDER BY aktif DESC, kategori_adi, kategori_id
    """,
}

MARKALAR_SQL = '''
    SELECT marka_id AS id, COALESCE(marka_adi, marka_id) AS label
    FROM public."Marka" ORDER BY marka_adi, marka_id
'''


class KatalogHatasi(ValueError):
    def __init__(self, mesaj, kod=400):
        super().__init__(mesaj)
        self.kod = kod


def tablo_kimligi(tur):
    _, tablo, kimlik = KATALOG[tur]
    return sql.Identifier("public", tablo), sql.Identifier(kimlik)


def kayit_getir(conn, tur, kayit_id):
    sorgu = sql.SQL("SELECT * FROM ({}) AS kayitlar WHERE id = %s").format(sql.SQL(LISTELER[tur]))
    return conn.execute(sorgu, (kayit_id,)).fetchone()


def aktiflik_kaydet(conn, tur, kayit_id, aktif):
    tablo, kimlik = tablo_kimligi(tur)
    sonuc = conn.execute(
        sql.SQL("UPDATE {} SET aktif = %s WHERE {} = %s").format(tablo, kimlik),
        (aktif, kayit_id),
    )
    if sonuc.rowcount == 0:
        raise KatalogHatasi("Katalog kaydı bulunamadı.", 404)


def model_aktif_mi(conn, model_id):
    satir = conn.execute(
        'SELECT aktif FROM public."Model" WHERE model_id = %s FOR SHARE', (model_id,),
    ).fetchone()
    return satir is not None and satir["aktif"]


def katalog_kaydet(conn, tur, kayit_id, form, istek):
    duzenleme = bool(kayit_id)
    if not duzenleme:
        if not re.fullmatch(r"[0-9a-f]{32}", istek):
            raise KatalogHatasi("Sayfayı yenileyip ekleme formunu yeniden gönder.")
        onek = {"model": "MDL", "teknisyen": "K", "kategori": "KTG"}[tur]
        kayit_id = f"{onek}-{istek}"

    degerler = {}
    for alan, etiket, _, sinir in ALANLAR[tur]:
        deger = form.get(alan, "").strip()
        if not 1 <= len(deger) <= sinir:
            raise KatalogHatasi(f"{etiket} alanını doldur (en fazla {sinir} karakter).")
        degerler[alan] = deger
    if tur == "teknisyen":
        telefon, eposta = degerler["telefon"], degerler["eposta"]
        if not re.fullmatch(r"\+?[0-9 ()-]{7,31}", telefon) or not 7 <= sum(c.isdigit() for c in telefon) <= 15:
            raise KatalogHatasi("Geçerli bir telefon numarası yaz.")
        if not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", eposta):
            raise KatalogHatasi("Geçerli bir e-posta adresi yaz.")
        maas = degerler["maas"].replace(",", ".")
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", maas):
            raise KatalogHatasi("Maaşı sıfır veya daha büyük bir tutar olarak, en fazla iki ondalıkla yaz.")
        degerler["maas"] = Decimal(maas)

    tablo, kimlik = tablo_kimligi(tur)
    # Aynı anda gönderilen iki form, aynı katalog adını ya da sicili birlikte ekleyemez.
    conn.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(tablo))
    if duzenleme and not conn.execute(
        sql.SQL("SELECT 1 FROM {} WHERE {} = %s").format(tablo, kimlik), (kayit_id,),
    ).fetchone():
        raise KatalogHatasi("Katalog kaydı bulunamadı.", 404)

    benzersiz_alan = {"model": "model_adi", "teknisyen": "sicil_no", "kategori": "kategori_adi"}[tur]
    tekrar_sql = sql.SQL("SELECT 1 FROM {} WHERE lower(btrim({})) = lower(%s) AND {} <> %s").format(
        tablo, sql.Identifier(benzersiz_alan), kimlik,
    )
    tekrar_veri = (degerler[benzersiz_alan], kayit_id)
    if tur == "model":
        tekrar_sql += sql.SQL(" AND marka_id = %s")
        tekrar_veri += (degerler["marka_id"],)
    if conn.execute(tekrar_sql, tekrar_veri).fetchone():
        raise KatalogHatasi({
            "model": "Bu markada aynı adlı bir model zaten var.",
            "teknisyen": "Bu sicil numarası zaten kayıtlı.",
            "kategori": "Bu adlı bir arıza kategorisi zaten var.",
        }[tur], 409)

    if tur == "model":
        alanlar = {"marka_id": degerler["marka_id"], "model_adi": degerler["model_adi"]}
    elif tur == "kategori":
        alanlar = {"kategori_adi": degerler["kategori_adi"]}
    else:
        kisi = {sutun: degerler[alan] for sutun, alan in (
            ("AD", "ad"), ("Soyad", "soyad"), ("Telefon", "telefon"), ("E-mail", "eposta"), ("adres", "adres"),
        )}
        satir_yaz(conn, sql.Identifier("public", "Kisi"), sql.Identifier("Kisi_id"), kayit_id, kisi, duzenleme)
        alanlar = {"sicil_no": degerler["sicil_no"], "unvan": degerler["unvan"],
                   "uzmanlık_alani": degerler["uzmanlik"], "maas": degerler["maas"]}
    satir_yaz(conn, tablo, kimlik, kayit_id, alanlar, duzenleme)


def satir_yaz(conn, tablo, kimlik, kayit_id, alanlar, duzenleme):
    sutunlar = [sql.Identifier(sutun) for sutun in alanlar]
    parametreler = tuple(alanlar.values())
    if duzenleme:
        guncellenecek = sql.SQL(", ").join(sql.SQL("{} = %s").format(sutun) for sutun in sutunlar)
        sorgu = sql.SQL("UPDATE {} SET {} WHERE {} = %s").format(tablo, guncellenecek, kimlik)
        conn.execute(sorgu, (*parametreler, kayit_id))
    else:
        sorgu = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            tablo, sql.SQL(", ").join([kimlik, *sutunlar]),
            sql.SQL(", ").join([sql.Placeholder()] * (len(sutunlar) + 1)),
        )
        conn.execute(sorgu, (kayit_id, *parametreler))
