\set ON_ERROR_STOP on

BEGIN;
SET LOCAL client_min_messages = warning;
SELECT pg_advisory_xact_lock(20261204, 1);

-- Bu tablo kurulum geçmişini tutar; iş modelinin bir parçası değildir.
CREATE TABLE IF NOT EXISTS public."SemaSurumu" (
    surum integer PRIMARY KEY,
    uygulama_tarihi timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
SELECT NOT EXISTS(SELECT 1 FROM public."SemaSurumu" WHERE surum = 1) AS uygula \gset
\if :uygula

INSERT INTO public."ServisDurumu" (durum_id, durum_adi)
VALUES ('DRM-06', 'İptal Edildi'), ('DRM-07', 'Onarılamadı');

CREATE OR REPLACE FUNCTION public.fn_stok_kontrol() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_servis_id varchar;
    v_model_id varchar;
    v_durum_id varchar;
BEGIN
    IF TG_OP = 'UPDATE' AND (
        OLD.servis_id <> NEW.servis_id OR OLD."parça_id" <> NEW."parça_id"
    ) THEN
        RAISE EXCEPTION 'Kullanımın servisi ve parçası değiştirilemez.';
    END IF;
    IF TG_OP = 'DELETE' THEN
        v_servis_id := OLD.servis_id;
    ELSE
        v_servis_id := NEW.servis_id;
    END IF;

    -- Faturalama ve servis durumuyla aynı servis satırı üzerinden eşgüdüm.
    SELECT c.model_id, sk.durum_id
    INTO STRICT v_model_id, v_durum_id
    FROM public."ServisKaydi" sk
    JOIN public."Cihaz" c ON c.cihaz_id = sk.cihaz_id
    WHERE sk.servis_id = v_servis_id
    FOR NO KEY UPDATE OF sk;

    IF v_durum_id IN ('DRM-06', 'DRM-07') THEN
        RAISE EXCEPTION 'İptal edilen veya onarılamayan servisin parçaları değiştirilemez.';
    END IF;

    IF v_durum_id = 'DRM-05' OR EXISTS (
        SELECT 1 FROM public."Fatura" WHERE servis_id = v_servis_id
    ) THEN
        RAISE EXCEPTION 'Faturalanmış veya teslim edilmiş servisin parçaları değiştirilemez.';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public."YedekParça"
        WHERE parca_id = NEW."parça_id" AND model_id = v_model_id
    ) THEN
        RAISE EXCEPTION 'Parça cihazın modeliyle uyumlu değil.';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE PROCEDURE public."sp_ServisDurumGuncelle"(IN p_servis_id character varying, IN p_yeni_durum_id character varying, IN p_gecmis_id character varying, IN p_aciklama character varying)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_eski_durum varchar;
    v_odeme_durumu varchar;
BEGIN
    SELECT durum_id INTO v_eski_durum
    FROM public."ServisKaydi"
    WHERE servis_id = p_servis_id
    FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Servis kaydı (%) bulunamadı.', p_servis_id;
    END IF;
    IF p_yeni_durum_id IS NULL OR NOT (
        (v_eski_durum = 'DRM-01' AND p_yeni_durum_id IN ('DRM-02', 'DRM-06'))
        OR (v_eski_durum = 'DRM-02' AND p_yeni_durum_id IN ('DRM-03', 'DRM-04', 'DRM-06', 'DRM-07'))
        OR (v_eski_durum = 'DRM-03' AND p_yeni_durum_id IN ('DRM-02', 'DRM-04', 'DRM-06', 'DRM-07'))
        OR (v_eski_durum = 'DRM-04' AND p_yeni_durum_id IN ('DRM-05', 'DRM-06'))
    ) THEN
        RAISE EXCEPTION 'Bu servis durumu geçişine izin verilmiyor.';
    END IF;

    IF p_yeni_durum_id IN ('DRM-06', 'DRM-07') THEN
        IF p_aciklama IS NULL OR NOT (p_aciklama ~ '[^[:space:]]')
            OR char_length(p_aciklama) > 500 THEN
            RAISE EXCEPTION 'Kapatmak için 1–500 karakterlik bir gerekçe yaz.';
        END IF;
        IF EXISTS (SELECT 1 FROM public."Fatura" WHERE servis_id = p_servis_id) THEN
            RAISE EXCEPTION 'Faturalanmış servis onarımsız kapatılamaz.';
        END IF;
        -- Kullanılmış parça satırları ve stok korunur.
    END IF;

    IF p_yeni_durum_id = 'DRM-05' THEN
        SELECT "ödeme_durumu" INTO v_odeme_durumu
        FROM public."Fatura" WHERE servis_id = p_servis_id
        FOR NO KEY UPDATE;
        IF NOT FOUND OR v_odeme_durumu NOT IN ('Ödendi', 'Ücret Yok') THEN
            RAISE EXCEPTION 'Teslim için faturanın kapanmış olması gerekir.';
        END IF;
    END IF;

    UPDATE public."ServisKaydi"
    SET durum_id = p_yeni_durum_id
    WHERE servis_id = p_servis_id;

    INSERT INTO public."ServisIslemGeçmişi" (
        "geçmiş_id", servis_id, durum_id, islem_tarihi, "açıklama"
    ) VALUES (
        p_gecmis_id, p_servis_id, p_yeni_durum_id, LOCALTIMESTAMP, p_aciklama
    );
END;
$$;

INSERT INTO public."SemaSurumu" (surum) VALUES (1);
\endif
COMMIT;
