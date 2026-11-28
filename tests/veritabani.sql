\set ON_ERROR_STOP on
BEGIN;

CREATE FUNCTION pg_temp.dogrula(kosul boolean, mesaj text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF kosul IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION 'Doğrulama başarısız: %', mesaj;
    END IF;
END;
$$;

CREATE FUNCTION pg_temp.reddedilmeli(komut text, beklenen_kod text, mesaj_parcasi text DEFAULT '')
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE komut;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE <> ALL(string_to_array(beklenen_kod, '|')) OR position(mesaj_parcasi IN SQLERRM) = 0 THEN
            RAISE;
        END IF;
        RETURN;
    END;
    RAISE EXCEPTION 'İşlem beklenen hatayı vermedi: %', komut;
END;
$$;

-- Yordam ve tetikleyiciler tablo adlarını oturumun ayarına bağlı çözmemeli.
SET LOCAL search_path TO '';

SELECT pg_temp.dogrula(
    (SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = 'public') = 16
    AND (SELECT count(*) FROM pg_catalog.pg_proc WHERE pronamespace = 'public'::regnamespace AND prokind = 'p') = 4
    AND (SELECT count(*) FROM pg_catalog.pg_trigger t JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
         WHERE c.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal) = 4,
    '16 tablo, 4 yordam, 4 tetikleyici'
);

CALL public."sp_YeniServisKaydiAc"('TEST-S1', 'TEST-G1', 'CHZ-01', 'K-03', 'KTG-01', 'Ekran tepki vermiyor', 100);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_YeniServisKaydiAc"('TEST-S0', 'TEST-G0', 'CHZ-01', 'K-03', 'KTG-01', '  ', 100)$q$, '23514'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_ServisDurumGuncelle"('TEST-S1', 'DRM-05', 'TEST-G2', 'Teslim')$q$, 'P0001', 'geçişine'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_FaturaOlustur"('TEST-F0', 'TEST-S1')$q$, 'P0001', 'onarımı tamamlanan'
);
CALL public."sp_ServisDurumGuncelle"('TEST-S1', 'DRM-02', 'TEST-G2', 'Arıza doğrulandı');

SELECT pg_temp.reddedilmeli(
    $q$INSERT INTO public."KullanılanParça" VALUES ('TEST-K0', 'TEST-S1', 'PRC-01', -2, 6200)$q$, '23514'
);
SELECT pg_temp.reddedilmeli(
    $q$INSERT INTO public."KullanılanParça" VALUES ('TEST-K0', 'TEST-S1', 'PRC-03', 1, 1400)$q$, 'P0001', 'uyumlu değil'
);
SELECT pg_temp.reddedilmeli(
    $q$INSERT INTO public."KullanılanParça" VALUES ('TEST-K0', 'TEST-S1', 'PRC-01', 2, 6200)$q$, 'P0001', 'Yetersiz stok'
);
INSERT INTO public."KullanılanParça" VALUES ('TEST-K1', 'TEST-S1', 'PRC-01', 1, 6200);
SELECT pg_temp.dogrula((SELECT stok_adedi = 0 FROM public."YedekParça" WHERE parca_id = 'PRC-01'), 'stok düştü');
SELECT pg_temp.reddedilmeli(
    $q$UPDATE public."KullanılanParça" SET adet = 2 WHERE "kullanım_id" = 'TEST-K1'$q$, 'P0001', 'Yetersiz stok'
);
DELETE FROM public."KullanılanParça" WHERE "kullanım_id" = 'TEST-K1';
SELECT pg_temp.dogrula((SELECT stok_adedi = 1 FROM public."YedekParça" WHERE parca_id = 'PRC-01'), 'stok iade edildi');

INSERT INTO public."KullanılanParça" VALUES ('TEST-K2', 'TEST-S1', 'PRC-02', 2, 1850);
UPDATE public."KullanılanParça" SET adet = 3 WHERE "kullanım_id" = 'TEST-K2';
SELECT pg_temp.dogrula((SELECT stok_adedi = 12 FROM public."YedekParça" WHERE parca_id = 'PRC-02'), 'stok fark kadar düştü');
UPDATE public."KullanılanParça" SET adet = 1 WHERE "kullanım_id" = 'TEST-K2';
SELECT pg_temp.dogrula((SELECT stok_adedi = 14 FROM public."YedekParça" WHERE parca_id = 'PRC-02'), 'azaltılan adet stoka döndü');

CALL public."sp_ServisDurumGuncelle"('TEST-S1', 'DRM-04', 'TEST-G3', 'Onarım tamamlandı');
CALL public."sp_FaturaOlustur"('TEST-F1', 'TEST-S1');
SELECT pg_temp.dogrula(
    (SELECT "genel_ödeme" = 1950 AND "ödeme_durumu" = 'Ödenmedi' FROM public."Fatura" WHERE fatura_id = 'TEST-F1'),
    '1 parça ve 100 TL işçilik'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_FaturaOlustur"('TEST-F2', 'TEST-S1')$q$, 'P0001', 'zaten fatura'
);
SELECT pg_temp.reddedilmeli(
    $q$DELETE FROM public."KullanılanParça" WHERE "kullanım_id" = 'TEST-K2'$q$, 'P0001', 'parçaları değiştirilemez'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_OdemeAl"('TEST-O0', 'TEST-F1', 'Nakit', 1951)$q$, 'P0001', 'aşamaz'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_OdemeAl"('TEST-O0', 'TEST-F1', 'Nakit', -1)$q$, '23514'
);
CALL public."sp_OdemeAl"('TEST-O1', 'TEST-F1', 'Nakit', 500);
SELECT pg_temp.dogrula(
    (SELECT "ödeme_durumu" = 'Kısmi Ödendi' FROM public."Fatura" WHERE fatura_id = 'TEST-F1'), 'kısmi tahsilat'
);
SELECT pg_temp.reddedilmeli(
    $q$CALL public."sp_ServisDurumGuncelle"('TEST-S1', 'DRM-05', 'TEST-G4', 'Teslim')$q$, 'P0001', 'faturanın kapanmış'
);
UPDATE public."Odeme" SET odenen_tutar = 1950 WHERE odeme_id = 'TEST-O1';
SELECT pg_temp.dogrula(
    (SELECT "ödeme_durumu" = 'Ödendi' FROM public."Fatura" WHERE fatura_id = 'TEST-F1'), 'ödeme güncellemesi'
);
DELETE FROM public."Odeme" WHERE odeme_id = 'TEST-O1';
SELECT pg_temp.dogrula(
    (SELECT "ödeme_durumu" = 'Ödenmedi' FROM public."Fatura" WHERE fatura_id = 'TEST-F1'), 'silme sonrası bakiye'
);
CALL public."sp_OdemeAl"('TEST-O1', 'TEST-F1', 'Nakit', 500);
CALL public."sp_OdemeAl"('TEST-O2', 'TEST-F1', 'Nakit', 1450);
CALL public."sp_ServisDurumGuncelle"('TEST-S1', 'DRM-05', 'TEST-G4', 'Teslim');
SELECT pg_temp.dogrula(
    (SELECT count(*) FROM public."ServisIslemGeçmişi" WHERE servis_id = 'TEST-S1') = 4
    AND (SELECT durum_id = 'DRM-05' FROM public."ServisKaydi" WHERE servis_id = 'TEST-S1'),
    'kabulden teslime dört geçmiş satırı'
);
SELECT pg_temp.reddedilmeli(
    $q$DELETE FROM public."Odeme" WHERE odeme_id = 'TEST-O1'$q$, 'P0001', 'tahsilatı değiştirilemez'
);

CALL public."sp_YeniServisKaydiAc"('TEST-S2', 'TEST-G5', 'CHZ-02', 'K-04', 'KTG-02', 'Şarj olmuyor', 200);
CALL public."sp_ServisDurumGuncelle"('TEST-S2', 'DRM-02', 'TEST-G6', 'Test edildi');
CALL public."sp_ServisDurumGuncelle"('TEST-S2', 'DRM-04', 'TEST-G7', 'Onarıldı');
CALL public."sp_FaturaOlustur"('TEST-F2', 'TEST-S2');
SELECT pg_temp.dogrula(
    (SELECT "genel_ödeme" = 0 AND "ödeme_durumu" = 'Ücret Yok' FROM public."Fatura" WHERE fatura_id = 'TEST-F2'),
    'garantili servis ücretsiz'
);
CALL public."sp_ServisDurumGuncelle"('TEST-S2', 'DRM-05', 'TEST-G8', 'Ücretsiz teslim');

SELECT pg_temp.reddedilmeli($q$DELETE FROM public."Musteri" WHERE kisi_id = 'K-01'$q$, '23503|23001');
SELECT pg_temp.reddedilmeli($q$DELETE FROM public."ArizaKategori" WHERE kategori_id = 'KTG-01'$q$, '23503|23001');
INSERT INTO public."ArizaKategori" VALUES ('TEST-KTG', 'Deneme kategorisi');
DELETE FROM public."ArizaKategori" WHERE kategori_id = 'TEST-KTG';
SELECT pg_temp.dogrula(
    EXISTS(SELECT 1 FROM public."Odeme" WHERE odeme_id = 'ODM-01')
    AND NOT EXISTS(SELECT 1 FROM public."ArizaKategori" WHERE kategori_id = 'TEST-KTG'),
    'geçmiş korundu ve kullanılmamış katalog girdisi silinebildi'
);

ROLLBACK;
\echo Veritabanı kontrolleri geçti.
