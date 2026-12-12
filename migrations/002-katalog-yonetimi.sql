\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(20261204, 1);
SELECT NOT EXISTS(SELECT 1 FROM public."SemaSurumu" WHERE surum = 2) AS uygula \gset
\if :uygula

ALTER TABLE public."Model" ADD COLUMN aktif boolean NOT NULL DEFAULT true;
ALTER TABLE public."Personel" ADD COLUMN aktif boolean NOT NULL DEFAULT true;
ALTER TABLE public."ArizaKategori" ADD COLUMN aktif boolean NOT NULL DEFAULT true;

CREATE OR REPLACE PROCEDURE public."sp_YeniServisKaydiAc"(IN p_servis_id character varying, IN p_gecmis_id character varying, IN p_cihaz_id character varying, IN p_teknisyen_id character varying, IN p_kategori_id character varying, IN p_ariza_aciklamasi character varying, IN p_iscilik_ucreti numeric DEFAULT 0)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_aktif boolean;
BEGIN
    SELECT aktif INTO v_aktif
    FROM public."Personel" WHERE kisi_id = p_teknisyen_id
    FOR SHARE;
    IF v_aktif IS FALSE THEN
        RAISE EXCEPTION 'Pasif teknisyen yeni servise atanamaz.';
    END IF;

    SELECT aktif INTO v_aktif
    FROM public."ArizaKategori" WHERE kategori_id = p_kategori_id
    FOR SHARE;
    IF v_aktif IS FALSE THEN
        RAISE EXCEPTION 'Pasif arıza kategorisi yeni serviste seçilemez.';
    END IF;

    INSERT INTO public."ServisKaydi" (
        servis_id, cihaz_id, teknisyen_id, kategori_id, durum_id, giris_tarihi, "iscilik_ücreti", ariza_aciklamasi
    ) VALUES (
        p_servis_id, p_cihaz_id, p_teknisyen_id, p_kategori_id, 'DRM-01', LOCALTIMESTAMP, p_iscilik_ucreti, p_ariza_aciklamasi
    );

    INSERT INTO public."ServisIslemGeçmişi" (
        "geçmiş_id", servis_id, durum_id, islem_tarihi, "açıklama"
    ) VALUES (
        p_gecmis_id, p_servis_id, 'DRM-01', LOCALTIMESTAMP, 'Cihaz servise kabul edildi.'
    );
END;
$$;

INSERT INTO public."SemaSurumu" (surum) VALUES (2);
\endif
COMMIT;
