--
-- PostgreSQL database dump
--


-- Dumped from database version 19.0
-- Dumped by pg_dump version 19.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: fn_fatura_odeme_durumu(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_fatura_odeme_durumu() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_genel_odeme NUMERIC;
    v_toplam_odenen NUMERIC;
BEGIN
    SELECT "genel_ödeme" INTO v_genel_odeme
    FROM "Fatura"
    WHERE fatura_id = NEW.fatura_id;

    SELECT COALESCE(SUM(odenen_tutar), 0) INTO v_toplam_odenen
    FROM "Odeme"
    WHERE fatura_id = NEW.fatura_id;

    IF v_toplam_odenen >= v_genel_odeme THEN
        UPDATE "Fatura"
        SET "ödeme_durumu" = 'Ödendi'
        WHERE fatura_id = NEW.fatura_id;
    ELSE
        UPDATE "Fatura"
        SET "ödeme_durumu" = 'Kısmi Ödendi'
        WHERE fatura_id = NEW.fatura_id;
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.fn_fatura_odeme_durumu() OWNER TO postgres;

--
-- Name: fn_stok_dusur(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_stok_dusur() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE "YedekParça"
    SET stok_adedi = stok_adedi - NEW.adet
    WHERE parca_id = NEW."parça_id";

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.fn_stok_dusur() OWNER TO postgres;

--
-- Name: fn_stok_iade(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_stok_iade() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE "YedekParça"
    SET stok_adedi = stok_adedi + OLD.adet
    WHERE parca_id = OLD."parça_id";

    RETURN OLD;
END;
$$;


ALTER FUNCTION public.fn_stok_iade() OWNER TO postgres;

--
-- Name: fn_stok_kontrol(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_stok_kontrol() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_mevcut_stok INTEGER;
BEGIN
    SELECT stok_adedi INTO v_mevcut_stok
    FROM "YedekParça"
    WHERE parca_id = NEW."parça_id";

    IF v_mevcut_stok IS NULL THEN
        RAISE EXCEPTION 'Seçilen yedek parça (%) sistemde bulunamadı!', NEW."parça_id";
    END IF;

    IF v_mevcut_stok < NEW.adet THEN
        RAISE EXCEPTION 'Yetersiz stok! Mevcut stok: %, İstenen adet: %', v_mevcut_stok, NEW.adet;
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.fn_stok_kontrol() OWNER TO postgres;

--
-- Name: sp_FaturaOlustur(character varying, character varying); Type: PROCEDURE; Schema: public; Owner: postgres
--

CREATE PROCEDURE public."sp_FaturaOlustur"(IN p_fatura_id character varying, IN p_servis_id character varying)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_parca_toplam NUMERIC := 0;
    v_iscilik NUMERIC := 0;
    v_garanti VARCHAR;
BEGIN
    SELECT COALESCE(SUM(adet * birim_fiyat), 0)
    INTO v_parca_toplam
    FROM "KullanılanParça"
    WHERE servis_id = p_servis_id;

    SELECT sk."iscilik_ücreti", c.garanti_durumu
    INTO v_iscilik, v_garanti
    FROM "ServisKaydi" sk
    JOIN "Cihaz" c ON sk.cihaz_id = c.cihaz_id
    WHERE sk.servis_id = p_servis_id;

    IF v_iscilik IS NULL THEN
        RAISE EXCEPTION 'Servis kaydi (%) bulunamadi', p_servis_id;
    END IF;

    IF v_garanti = 'Garantili' THEN
        v_parca_toplam := 0;
        v_iscilik := 0;
    END IF;

    INSERT INTO "Fatura" (
        fatura_id, servis_id, fatura_tarihi, parca_toplam, "iscilik_tutarı", "genel_ödeme", "ödeme_durumu"
    )
    VALUES (
        p_fatura_id, p_servis_id, LOCALTIMESTAMP, v_parca_toplam, v_iscilik, (v_parca_toplam + v_iscilik), 'Ödenmedi'
    );
END;
$$;


ALTER PROCEDURE public."sp_FaturaOlustur"(IN p_fatura_id character varying, IN p_servis_id character varying) OWNER TO postgres;

--
-- Name: sp_OdemeAl(character varying, character varying, character varying, numeric); Type: PROCEDURE; Schema: public; Owner: postgres
--

CREATE PROCEDURE public."sp_OdemeAl"(IN p_odeme_id character varying, IN p_fatura_id character varying, IN p_odeme_turu character varying, IN p_odenen_tutar numeric)
    LANGUAGE plpgsql
    AS $$
BEGIN
    INSERT INTO "Odeme" (
        odeme_id, fatura_id, odeme_turu, odenen_tutar, odeme_tarihi
    )
    VALUES (
        p_odeme_id, p_fatura_id, p_odeme_turu, p_odenen_tutar, LOCALTIMESTAMP
    );
END;
$$;


ALTER PROCEDURE public."sp_OdemeAl"(IN p_odeme_id character varying, IN p_fatura_id character varying, IN p_odeme_turu character varying, IN p_odenen_tutar numeric) OWNER TO postgres;

--
-- Name: sp_ServisDurumGuncelle(character varying, character varying, character varying, character varying); Type: PROCEDURE; Schema: public; Owner: postgres
--

CREATE PROCEDURE public."sp_ServisDurumGuncelle"(IN p_servis_id character varying, IN p_yeni_durum_id character varying, IN p_gecmis_id character varying, IN p_aciklama character varying)
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE "ServisKaydi"
    SET durum_id = p_yeni_durum_id
    WHERE servis_id = p_servis_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Servis kaydi (%) bulunamadi', p_servis_id;
    END IF;

    INSERT INTO "ServisIslemGeçmişi" (
        "geçmiş_id", servis_id, durum_id, islem_tarihi, "açıklama"
    )
    VALUES (
        p_gecmis_id, p_servis_id, p_yeni_durum_id, LOCALTIMESTAMP, p_aciklama
    );
END;
$$;


ALTER PROCEDURE public."sp_ServisDurumGuncelle"(IN p_servis_id character varying, IN p_yeni_durum_id character varying, IN p_gecmis_id character varying, IN p_aciklama character varying) OWNER TO postgres;

--
-- Name: sp_YeniServisKaydiAc(character varying, character varying, character varying, character varying, character varying, numeric); Type: PROCEDURE; Schema: public; Owner: postgres
--

CREATE PROCEDURE public."sp_YeniServisKaydiAc"(IN p_servis_id character varying, IN p_gecmis_id character varying, IN p_cihaz_id character varying, IN p_teknisyen_id character varying, IN p_kategori_id character varying, IN p_iscilik_ucreti numeric DEFAULT 0)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_durum_id VARCHAR;
BEGIN
    SELECT durum_id INTO v_durum_id
    FROM "ServisDurumu"
    WHERE durum_adi = 'Kabul Edildi'
    LIMIT 1;

    IF v_durum_id IS NULL THEN
        RAISE EXCEPTION 'Kabul Edildi durumu bulunamadi';
    END IF;

    INSERT INTO "ServisKaydi" (
        servis_id, cihaz_id, teknisyen_id, kategori_id, durum_id, giris_tarihi, "iscilik_ücreti"
    )
    VALUES (
        p_servis_id, p_cihaz_id, p_teknisyen_id, p_kategori_id, v_durum_id, LOCALTIMESTAMP, p_iscilik_ucreti
    );

    INSERT INTO "ServisIslemGeçmişi" (
        "geçmiş_id", servis_id, durum_id, islem_tarihi, "açıklama"
    )
    VALUES (
        p_gecmis_id, p_servis_id, v_durum_id, LOCALTIMESTAMP, 'Cihaz servise kabul edildi.'
    );
END;
$$;


ALTER PROCEDURE public."sp_YeniServisKaydiAc"(IN p_servis_id character varying, IN p_gecmis_id character varying, IN p_cihaz_id character varying, IN p_teknisyen_id character varying, IN p_kategori_id character varying, IN p_iscilik_ucreti numeric) OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: ArizaKategori; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."ArizaKategori" (
    kategori_id character varying NOT NULL,
    kategori_adi character varying NOT NULL
);


ALTER TABLE public."ArizaKategori" OWNER TO postgres;

--
-- Name: Cihaz; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Cihaz" (
    cihaz_id character varying NOT NULL,
    musteri_id character varying NOT NULL,
    model_id character varying NOT NULL,
    tur_id character varying NOT NULL,
    seri_no character varying NOT NULL,
    garanti_durumu character varying NOT NULL
);


ALTER TABLE public."Cihaz" OWNER TO postgres;

--
-- Name: CihazTuru; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."CihazTuru" (
    tur_id character varying NOT NULL,
    tur_adi character varying NOT NULL
);


ALTER TABLE public."CihazTuru" OWNER TO postgres;

--
-- Name: Fatura; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Fatura" (
    fatura_id character varying NOT NULL,
    servis_id character varying NOT NULL,
    fatura_tarihi timestamp without time zone NOT NULL,
    parca_toplam numeric(10,2) NOT NULL,
    "iscilik_tutarı" numeric(10,2) NOT NULL,
    "genel_ödeme" numeric(10,2) NOT NULL,
    "ödeme_durumu" character varying NOT NULL
);


ALTER TABLE public."Fatura" OWNER TO postgres;

--
-- Name: Kisi; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Kisi" (
    "Kisi_id" character varying NOT NULL,
    "AD" character varying NOT NULL,
    "Soyad" character varying NOT NULL,
    "Telefon" character varying NOT NULL,
    "E-mail" character varying NOT NULL,
    adres character varying NOT NULL
);


ALTER TABLE public."Kisi" OWNER TO postgres;

--
-- Name: KullanılanParça; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."KullanılanParça" (
    "kullanım_id" character varying NOT NULL,
    servis_id character varying NOT NULL,
    "parça_id" character varying NOT NULL,
    adet integer NOT NULL,
    birim_fiyat numeric(10,2) NOT NULL
);


ALTER TABLE public."KullanılanParça" OWNER TO postgres;

--
-- Name: Marka; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Marka" (
    marka_id character varying NOT NULL,
    marka_adi character varying
);


ALTER TABLE public."Marka" OWNER TO postgres;

--
-- Name: Model; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Model" (
    model_id character varying NOT NULL,
    marka_id character varying NOT NULL,
    model_adi character varying NOT NULL
);


ALTER TABLE public."Model" OWNER TO postgres;

--
-- Name: Musteri; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Musteri" (
    kisi_id character varying NOT NULL,
    musteri_tipi character varying NOT NULL,
    vergi_no character varying,
    kayit_tarihi date NOT NULL
);


ALTER TABLE public."Musteri" OWNER TO postgres;

--
-- Name: Odeme; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Odeme" (
    odeme_id character varying CONSTRAINT "Odeme_odeme_not_null" NOT NULL,
    fatura_id character varying NOT NULL,
    odeme_turu character varying NOT NULL,
    odenen_tutar numeric(10,2) NOT NULL,
    odeme_tarihi timestamp without time zone NOT NULL
);


ALTER TABLE public."Odeme" OWNER TO postgres;

--
-- Name: Personel; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Personel" (
    kisi_id character varying CONSTRAINT "Personel_kisi_İd_not_null" NOT NULL,
    sicil_no character varying NOT NULL,
    maas numeric(10,2) NOT NULL,
    "uzmanlık_alani" character varying NOT NULL,
    unvan character varying NOT NULL
);


ALTER TABLE public."Personel" OWNER TO postgres;

--
-- Name: ServisDurumu; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."ServisDurumu" (
    durum_adi character varying CONSTRAINT "ServisDurumu_cihaz_id_not_null" NOT NULL,
    durum_id character varying NOT NULL
);


ALTER TABLE public."ServisDurumu" OWNER TO postgres;

--
-- Name: ServisIslemGeçmişi; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."ServisIslemGeçmişi" (
    "geçmiş_id" character varying CONSTRAINT "ServisİŞlemGeçmişi_geçmiş_id_not_null" NOT NULL,
    servis_id character varying CONSTRAINT "ServisİŞlemGeçmişi_servis_id_not_null" NOT NULL,
    durum_id character varying CONSTRAINT "ServisİŞlemGeçmişi_durum_id_not_null" NOT NULL,
    islem_tarihi timestamp without time zone CONSTRAINT "ServisİŞlemGeçmişi_İslem_tarihi_not_null" NOT NULL,
    "açıklama" character varying CONSTRAINT "ServisİŞlemGeçmişi_açıklama_not_null" NOT NULL
);


ALTER TABLE public."ServisIslemGeçmişi" OWNER TO postgres;

--
-- Name: ServisKaydi; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."ServisKaydi" (
    servis_id character varying NOT NULL,
    cihaz_id character varying NOT NULL,
    teknisyen_id character varying NOT NULL,
    kategori_id character varying NOT NULL,
    durum_id character varying NOT NULL,
    giris_tarihi timestamp without time zone NOT NULL,
    "iscilik_ücreti" numeric(10,2) NOT NULL
);


ALTER TABLE public."ServisKaydi" OWNER TO postgres;

--
-- Name: Tedarikci; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."Tedarikci" (
    tedarikci_id character varying CONSTRAINT "Tedarikçi_tedarikçi_id_not_null" NOT NULL,
    firma_id character varying CONSTRAINT "Tedarikçi_model_id_not_null" NOT NULL,
    telefon character varying CONSTRAINT "Tedarikçi_parca_adi_not_null" NOT NULL,
    yetkili_kisi character varying CONSTRAINT "Tedarikçi_stok_adedi_not_null" NOT NULL,
    adres character varying CONSTRAINT "Tedarikçi_satis_fiyati_not_null" NOT NULL
);


ALTER TABLE public."Tedarikci" OWNER TO postgres;

--
-- Name: YedekParça; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public."YedekParça" (
    parca_id character varying NOT NULL,
    "tedarikçi_id" character varying NOT NULL,
    model_id character varying NOT NULL,
    parca_adi character varying NOT NULL,
    stok_adedi integer NOT NULL,
    alis_fiyati numeric(10,2) NOT NULL,
    satis_fiyati numeric(10,2) NOT NULL
);


ALTER TABLE public."YedekParça" OWNER TO postgres;

--
-- Data for Name: ArizaKategori; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."ArizaKategori" (kategori_id, kategori_adi) FROM stdin;
KTG-01	Ekran ve Dokunmatik Arızası
KTG-02	Batarya ve Şarj Sorunu
KTG-03	Anakart ve Sıvı Teması
KTG-04	Yazılım ve Sistem Güncelleme
\.


--
-- Data for Name: Cihaz; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Cihaz" (cihaz_id, musteri_id, model_id, tur_id, seri_no, garanti_durumu) FROM stdin;
CHZ-01	K-01	MDL-01	TUR-01	SN-APL-9981	Garanti Dışı
CHZ-02	K-01	MDL-03	TUR-02	SN-LNV-4420	Garantili
CHZ-03	K-02	MDL-02	TUR-01	SN-SMS-7731	Garanti Dışı
\.


--
-- Data for Name: CihazTuru; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."CihazTuru" (tur_id, tur_adi) FROM stdin;
TUR-01	Akıllı Telefon
TUR-02	Dizüstü Bilgisayar
TUR-03	Tablet
\.


--
-- Data for Name: Fatura; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Fatura" (fatura_id, servis_id, fatura_tarihi, parca_toplam, "iscilik_tutarı", "genel_ödeme", "ödeme_durumu") FROM stdin;
FTR-01	SRV-01	2026-11-27 15:22:21.457947	6200.00	1500.00	7700.00	Ödendi
\.


--
-- Data for Name: Kisi; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Kisi" ("Kisi_id", "AD", "Soyad", "Telefon", "E-mail", adres) FROM stdin;
K-01	Burak	Karahan	05364189210	burak.krhn@gmail.com	Serdivan / Sakarya
K-02	Selin	Yıldız	05418923411	selinyildiz54@hotmail.com	Adapazarı / Sakarya
K-03	Emre	Çelik	05527419630	emre.celik@servis.local	Erenler / Sakarya
K-04	Oğuzhan	Aydın	05073698520	oguz.aydin@servis.local	Serdivan / Sakarya
\.


--
-- Data for Name: KullanılanParça; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."KullanılanParça" ("kullanım_id", servis_id, "parça_id", adet, birim_fiyat) FROM stdin;
KLM-01	SRV-01	PRC-01	1	6200.00
\.


--
-- Data for Name: Marka; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Marka" (marka_id, marka_adi) FROM stdin;
MRK-01	Apple
MRK-02	Samsung
MRK-03	Lenovo
\.


--
-- Data for Name: Model; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Model" (model_id, marka_id, model_adi) FROM stdin;
MDL-01	MRK-01	iPhone 14 Pro
MDL-02	MRK-02	Galaxy S23 Ultra
MDL-03	MRK-03	ThinkPad X1 Carbon
\.


--
-- Data for Name: Musteri; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Musteri" (kisi_id, musteri_tipi, vergi_no, kayit_tarihi) FROM stdin;
K-01	Bireysel	\N	2026-10-15
K-02	Kurumsal	1234567890	2026-11-02
\.


--
-- Data for Name: Odeme; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Odeme" (odeme_id, fatura_id, odeme_turu, odenen_tutar, odeme_tarihi) FROM stdin;
ODM-01	FTR-01	Kredi Kartı	7700.00	2026-11-27 15:22:21.457947
\.


--
-- Data for Name: Personel; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Personel" (kisi_id, sicil_no, maas, "uzmanlık_alani", unvan) FROM stdin;
K-03	SIC-101	38500.00	Mobil Cihaz ve Ekran Onarımı	Kıdemli Teknisyen
K-04	SIC-102	42000.00	Anakart ve Bilgisayar Donanımı	Baş Teknisyen
\.


--
-- Data for Name: ServisDurumu; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."ServisDurumu" (durum_adi, durum_id) FROM stdin;
Kabul Edildi	DRM-01
Arıza Tespitte	DRM-02
Parça Bekliyor	DRM-03
Onarıldı	DRM-04
Teslim Edildi	DRM-05
\.


--
-- Data for Name: ServisIslemGeçmişi; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."ServisIslemGeçmişi" ("geçmiş_id", servis_id, durum_id, islem_tarihi, "açıklama") FROM stdin;
GCM-01	SRV-01	DRM-01	2026-11-27 15:22:21.457947	Cihaz servise kabul edildi.
GCM-02	SRV-01	DRM-04	2026-11-27 15:22:21.457947	Ekran degisimi tamamlandi, cihaz test edildi.
\.


--
-- Data for Name: ServisKaydi; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."ServisKaydi" (servis_id, cihaz_id, teknisyen_id, kategori_id, durum_id, giris_tarihi, "iscilik_ücreti") FROM stdin;
SRV-01	CHZ-01	K-03	KTG-01	DRM-04	2026-11-27 15:22:21.457947	1500.00
\.


--
-- Data for Name: Tedarikci; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."Tedarikci" (tedarikci_id, firma_id, telefon, yetkili_kisi, adres) FROM stdin;
TDR-01	Marmara Elektronik Ltd.	02124441020	Hakan Öztürk	Kadıköy / İstanbul
TDR-02	Sakarya GSM Tedarik	02642223040	Deniz Koç	Adapazarı / Sakarya
\.


--
-- Data for Name: YedekParça; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public."YedekParça" (parca_id, "tedarikçi_id", model_id, parca_adi, stok_adedi, alis_fiyati, satis_fiyati) FROM stdin;
PRC-02	TDR-01	MDL-01	iPhone 14 Pro Orijinal Batarya	15	1100.00	1850.00
PRC-03	TDR-02	MDL-03	ThinkPad X1 65W Type-C Adaptör	10	850.00	1400.00
PRC-01	TDR-01	MDL-01	iPhone 14 Pro OLED Ekran	1	4500.00	6200.00
\.


--
-- Name: ArizaKategori ArizaKategori_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ArizaKategori"
    ADD CONSTRAINT "ArizaKategori_pkey" PRIMARY KEY (kategori_id);


--
-- Name: CihazTuru CihazTuru_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."CihazTuru"
    ADD CONSTRAINT "CihazTuru_pkey" PRIMARY KEY (tur_id);


--
-- Name: Cihaz Cihaz_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Cihaz"
    ADD CONSTRAINT "Cihaz_pkey" PRIMARY KEY (cihaz_id);


--
-- Name: Fatura Fatura_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Fatura"
    ADD CONSTRAINT "Fatura_pkey" PRIMARY KEY (fatura_id);


--
-- Name: Kisi Kisi_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Kisi"
    ADD CONSTRAINT "Kisi_pkey" PRIMARY KEY ("Kisi_id");


--
-- Name: KullanılanParça KullanılanParça_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."KullanılanParça"
    ADD CONSTRAINT "KullanılanParça_pkey" PRIMARY KEY ("kullanım_id");


--
-- Name: Marka Marka_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Marka"
    ADD CONSTRAINT "Marka_pkey" PRIMARY KEY (marka_id);


--
-- Name: Model Model_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Model"
    ADD CONSTRAINT "Model_pkey" PRIMARY KEY (model_id);


--
-- Name: Musteri Musteri_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Musteri"
    ADD CONSTRAINT "Musteri_pkey" PRIMARY KEY (kisi_id);


--
-- Name: Odeme Odeme_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Odeme"
    ADD CONSTRAINT "Odeme_pkey" PRIMARY KEY (odeme_id);


--
-- Name: Personel Personel_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Personel"
    ADD CONSTRAINT "Personel_pkey" PRIMARY KEY (kisi_id);


--
-- Name: ServisDurumu ServisDurumu_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisDurumu"
    ADD CONSTRAINT "ServisDurumu_pkey" PRIMARY KEY (durum_id);


--
-- Name: ServisIslemGeçmişi ServisIslemGeçmişi_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisIslemGeçmişi"
    ADD CONSTRAINT "ServisIslemGeçmişi_pkey" PRIMARY KEY ("geçmiş_id");


--
-- Name: ServisKaydi ServisKaydi_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisKaydi"
    ADD CONSTRAINT "ServisKaydi_pkey" PRIMARY KEY (servis_id);


--
-- Name: Tedarikci Tedarikci_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Tedarikci"
    ADD CONSTRAINT "Tedarikci_pkey" PRIMARY KEY (tedarikci_id);


--
-- Name: YedekParça YedekParça_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."YedekParça"
    ADD CONSTRAINT "YedekParça_pkey" PRIMARY KEY (parca_id);


--
-- Name: Odeme trg_FaturaOdemeDurumuGuncelle; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER "trg_FaturaOdemeDurumuGuncelle" AFTER INSERT ON public."Odeme" FOR EACH ROW EXECUTE FUNCTION public.fn_fatura_odeme_durumu();


--
-- Name: KullanılanParça trg_StokDusur; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER "trg_StokDusur" AFTER INSERT ON public."KullanılanParça" FOR EACH ROW EXECUTE FUNCTION public.fn_stok_dusur();


--
-- Name: KullanılanParça trg_StokIade; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER "trg_StokIade" AFTER DELETE ON public."KullanılanParça" FOR EACH ROW EXECUTE FUNCTION public.fn_stok_iade();


--
-- Name: KullanılanParça trg_StokKontrol; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER "trg_StokKontrol" BEFORE INSERT ON public."KullanılanParça" FOR EACH ROW EXECUTE FUNCTION public.fn_stok_kontrol();


--
-- Name: ServisKaydi link_ArizaKategori_ServisKaydi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisKaydi"
    ADD CONSTRAINT "link_ArizaKategori_ServisKaydi" FOREIGN KEY (kategori_id) REFERENCES public."ArizaKategori"(kategori_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Cihaz link_CihazTuru_Cihaz; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Cihaz"
    ADD CONSTRAINT "link_CihazTuru_Cihaz" FOREIGN KEY (tur_id) REFERENCES public."CihazTuru"(tur_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ServisKaydi link_Cihaz_ServisKaydi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisKaydi"
    ADD CONSTRAINT "link_Cihaz_ServisKaydi" FOREIGN KEY (cihaz_id) REFERENCES public."Cihaz"(cihaz_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Odeme link_Fatura_Odeme; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Odeme"
    ADD CONSTRAINT "link_Fatura_Odeme" FOREIGN KEY (fatura_id) REFERENCES public."Fatura"(fatura_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Musteri link_Kisi_Musteri; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Musteri"
    ADD CONSTRAINT "link_Kisi_Musteri" FOREIGN KEY (kisi_id) REFERENCES public."Kisi"("Kisi_id") MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Personel link_Kisi_Personel; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Personel"
    ADD CONSTRAINT "link_Kisi_Personel" FOREIGN KEY (kisi_id) REFERENCES public."Kisi"("Kisi_id") MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Model link_Marka_Model; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Model"
    ADD CONSTRAINT "link_Marka_Model" FOREIGN KEY (marka_id) REFERENCES public."Marka"(marka_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Cihaz link_Model_Cihaz; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Cihaz"
    ADD CONSTRAINT "link_Model_Cihaz" FOREIGN KEY (model_id) REFERENCES public."Model"(model_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: YedekParça link_Model_YedekParça; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."YedekParça"
    ADD CONSTRAINT "link_Model_YedekParça" FOREIGN KEY (model_id) REFERENCES public."Model"(model_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Cihaz link_Musteri_Cihaz; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Cihaz"
    ADD CONSTRAINT "link_Musteri_Cihaz" FOREIGN KEY (musteri_id) REFERENCES public."Musteri"(kisi_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ServisKaydi link_Personel_ServisKaydi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisKaydi"
    ADD CONSTRAINT "link_Personel_ServisKaydi" FOREIGN KEY (teknisyen_id) REFERENCES public."Personel"(kisi_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ServisIslemGeçmişi link_ServisDurumu_ServisIslemGeçmişi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisIslemGeçmişi"
    ADD CONSTRAINT "link_ServisDurumu_ServisIslemGeçmişi" FOREIGN KEY (durum_id) REFERENCES public."ServisDurumu"(durum_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ServisKaydi link_ServisDurumu_ServisKaydi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisKaydi"
    ADD CONSTRAINT "link_ServisDurumu_ServisKaydi" FOREIGN KEY (durum_id) REFERENCES public."ServisDurumu"(durum_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: Fatura link_ServisKaydi_Fatura; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."Fatura"
    ADD CONSTRAINT "link_ServisKaydi_Fatura" FOREIGN KEY (servis_id) REFERENCES public."ServisKaydi"(servis_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: KullanılanParça link_ServisKaydi_KullanılanParça; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."KullanılanParça"
    ADD CONSTRAINT "link_ServisKaydi_KullanılanParça" FOREIGN KEY (servis_id) REFERENCES public."ServisKaydi"(servis_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ServisIslemGeçmişi link_ServisKaydi_ServisIslemGeçmişi; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."ServisIslemGeçmişi"
    ADD CONSTRAINT "link_ServisKaydi_ServisIslemGeçmişi" FOREIGN KEY (servis_id) REFERENCES public."ServisKaydi"(servis_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: YedekParça link_Tedarikci_YedekParça; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."YedekParça"
    ADD CONSTRAINT "link_Tedarikci_YedekParça" FOREIGN KEY ("tedarikçi_id") REFERENCES public."Tedarikci"(tedarikci_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: KullanılanParça link_YedekParça_KullanılanParça; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public."KullanılanParça"
    ADD CONSTRAINT "link_YedekParça_KullanılanParça" FOREIGN KEY ("parça_id") REFERENCES public."YedekParça"(parca_id) MATCH FULL ON UPDATE CASCADE ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--


