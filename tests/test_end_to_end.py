"""
OrionMail – Uçtan Uca Otomatik Doğrulama Paketi
================================================
Geçici bir dizinde tüm iş kurallarını ve uç durumları doğrular:
  1) Baştaki sıfırlı VKN korunumu (0050522168) ve sayı olarak saklanmış VKN uyarısı
  2) VKN boş olan 4 mükellef (MİCE, TAŞ KEMER, FATİH TÜRKMEN, L'ATELİER) -> yanlış eşleşme yok
  3) Pasif kayıt (Sıra 42: KBR KAPLAMA - DİKKAT: KDV GİTMİYOR) -> otomatik gönderim engelli
  4) KDV2 işaretli mükellefler (AMAZON, MONTAG A.Ş, VEGA DESİNG, YEŞİL PVC) ve (SMM) unvan korunumu
  5) EMEL / EMEL HANIM personel notu (DEKO, KARDEŞLER, PİKSORA, YQ UNİON)
  6) Metin tabanlı PDF oluşturma + pdfplumber ile okuma:
     - KDV + 5035 damga vergisi birlikte (kalem dökümü + genel toplam)
     - Yalnızca damga vergisi (0015=0,00, 1048>0 -> açık uyarı metni)
     - Sıfır tutar / tam mahsup (0,00 TL -> bilgilendirme kalıbı)
     - Dosya adı VKN ≠ PDF VKN çakışması -> Kontrol Gerekli
     - Standart dışı dosya adı -> PDF metninden VKN/tutar/vade kurtarma
  7) SQLite <-> onay_kuyrugu.xlsx çift yönlü senkronizasyon
  8) Yerel sahte SMTP sunucusu ile:
     - TEST_MODU=True gönderimi (orijinal alıcı/CC korunarak TEST_MAIL'e yönlendirme + PDF eki)
     - TEST_MODU=False canlı gönderim + gonderim_gecmisi.xlsx + mükerrer gönderim koruması
  9) Vade tarihi 3 gün içinde olan kayıt için Vade Hatırlatma üretimi
 10) HTTP API / PIN güvenlik kontrolü
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def build_minimal_text_pdf(path: Path, lines: list[str]) -> None:
    """Saf Python ile gerçek, metin katmanlı (WinAnsi/ASCII) tek sayfalık PDF üretir (pdfplumber okur)."""
    def esc_pdf(s: str) -> str:
        # Türkçe karakterleri PDF standart Type1 Helvetica'da sorunsuz okunması için ASCII karşılıkla yazalım
        tr = str.maketrans("İıŞşĞğÜüÖöÇç–", "IiSsGgUuOoCc-")
        s = s.translate(tr)
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream_lines = ["BT", "/F1 10 Tf", "40 790 Td", "14 TL"]
    for i, ln in enumerate(lines):
        if i == 0:
            stream_lines.append(f"({esc_pdf(ln)}) Tj")
        else:
            stream_lines.append(f"T* ({esc_pdf(ln)}) Tj")
    stream_lines.append("ET")
    stream_bytes = "\n".join(stream_lines).encode("latin-1", errors="replace")

    objs: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    path.write_bytes(bytes(out))


import email


class InMemorySMTP:
    """Bellek içi sahte SMTP istemcisi: send_message çağrılarını gerçek MIME çıktısıyla kaydeder."""

    def __init__(self, sink: list) -> None:
        self.sink = sink

    def send_message(self, msg, to_addrs=None, **_kw) -> None:
        self.sink.append((msg["From"], list(to_addrs or []), msg.as_bytes()))

    def quit(self) -> None:
        pass


def create_sample_rehber(path: Path) -> None:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Musteri_Rehberi"
    ws.append([
        "Sıra", "Vergi No / T.C. No", "Müşteri / Firma Adı", "Kısa Kod (Dosya Adı)",
        "Ana Mail Adresi", "CC Mail Adresleri", "Özel Hitap / Kısa Not", "Durum", "Kontrol",
    ])
    sample_rows = [
        # Baştaki sıfırlı VKN + çoklu CC (; ve , karışık) + SMM unvanı
        (1, "0050522168", "ARSLAN UZUN (SMM)", "ARSLANUZUN", "arslan@ornek.com", "muhasebe@ornek.com; finans@ornek.com", "", "Aktif", "OK"),
        # Pasif kayıt (Sıra 42: KBR KAPLAMA)
        (42, "1234567890", "KBR KAPLAMA", "KBRKAPLAMA", "kbr@ornek.com", "", "DİKKAT: KDV GİTMİYOR (Listede işaretli)", "Pasif", "PASİF"),
        # VKN boş 4 kayıt
        (60, "", "MİCE ENDÜSTRİSİ DERNEĞİ", "MICEENDUSTRI", "mice@ornek.com", "", "", "Aktif", "VKN EKSİK"),
        (94, "", "TAŞ KEMER ADİ ORTAKLIK", "TASKEMER", "taskemer@ornek.com", "", "", "Aktif", "VKN EKSİK"),
        (127, "", "FATİH TÜRKMEN", "FATIHTURKMEN", "fatih@ornek.com", "", "", "Aktif", "VKN EKSİK"),
        (134, "", "L'ATELİER", "LATELIER", "latelier@ornek.com", "", "", "Aktif", "VKN EKSİK"),
        # KDV2 işaretli mükellef
        (15, "2222222222", "MONTAG A.Ş (KDV2)", "MONTAG", "montag@ornek.com", "", "", "Aktif", "OK"),
        # EMEL personel notlu mükellef (damga senaryosu)
        (28, "3333333333", "PİKSORA TASARIM LTD. ŞTİ.", "PIKSORA", "piksora@ornek.com", "ekip@ornek.com", "EMEL HANIM kontrol", "Aktif", "OK"),
        # Tam mahsup / sıfır tutar mükellefi
        (35, "4444444444", "BARIŞ TAŞKIN (SMM)", "BARISTASKIN", "baris@ornek.com", "", "", "Aktif", "OK"),
        # Bozuk CC içeren mükellef
        (50, "5555555555", "DEKO YAPI LTD. ŞTİ.", "DEKO", "deko@ornek.com", "gecerli@ornek.com, bozuk_adres", "EMEL", "Aktif", "OK"),
    ]
    for r in sample_rows:
        ws.append(list(r))
        ws.cell(row=ws.max_row, column=2).number_format = "@"
    wb.save(path)


def run_tests() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="orionmail_test_"))
    sent_messages: list[tuple[str, list[str], bytes]] = []
    try:
        watch_dir = tmp / "gelen"
        data_dir = tmp / "veri"
        rehber_path = tmp / "Musteri_Rehberi_Birlesik_VKN.xlsx"
        kuyruk_path = tmp / "onay_kuyrugu.xlsx"
        gecmis_path = tmp / "gonderim_gecmisi.xlsx"
        watch_dir.mkdir()
        create_sample_rehber(rehber_path)

        # Ortam değişkenlerini ayarla
        os.environ.update({
            "WATCH_DIR": str(watch_dir),
            "DATA_DIR": str(data_dir),
            "REHBER_XLSX": str(rehber_path),
            "ONAY_KUYRUGU_XLSX": str(kuyruk_path),
            "GONDERIM_GECMISI_XLSX": str(gecmis_path),
            "SMTP_HOST": "smtp.ornek.local",
            "SMTP_PORT": "587",
            "SMTP_SECURITY": "starttls",
            "SMTP_USER": "info@ofistest.com",
            "SMTP_PASSWORD": "testpassword",
            "MAIL_FROM": "info@ofistest.com",
            "MAIL_FROM_NAME": "Örnek Mali Müşavirlik",
            "TEST_MODU": "True",
            "TEST_MAIL": "kontrol@ofistest.com",
            "SEND_INTERVAL_SECONDS": "0.5",
            "APP_PIN": "2468",
            "PORT": "8765",
        })

        from orion.config import settings
        settings.reload()
        from orion.engine import App
        from orion import server

        app = App()
        app.mailer._baglan = lambda: InMemorySMTP(sent_messages)  # type: ignore[method-assign]
        app.rehber.yukle()

        # 1) Rehber kuralları
        oz = app.rehber.ozet()
        assert oz["toplam"] == 10, oz
        assert oz["vkn_eksik"] == 4, oz
        assert oz["pasif"] == 1, oz
        m0 = app.rehber.bul_vkn("0050522168")[0]
        assert m0.vkn == "0050522168", "Baştaki sıfırlar korunmalı!"
        assert m0.mail_firma_adi == "ARSLAN UZUN (SMM)", "(SMM) ibaresi korunmalı!"
        assert len(m0.cc) == 2

        vade_yakin = (date.today() + timedelta(days=2)).strftime("%d/%m/%Y")
        vade_uzak = (date.today() + timedelta(days=20)).strftime("%d/%m/%Y")

        # 2) Senaryo A: KDV + 5035 Damga birlikte (vade 2 gün sonra -> Vade Hatırlatma listesine de girer)
        build_minimal_text_pdf(watch_dir / "0050522168_KDV_KASIM_THK_ARSLANUZUN.pdf", [
            "T.C. HAZINE VE MALIYE BAKANLIGI - TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 0050522168",
            "SOYADI (UNVANI) : UZUN",
            "ADI : ARSLAN",
            "ANA VERGI KODU / ADI : 0015 - GERCEK USULDE KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            "TURU MATRAH TAHAKKUK EDEN MAHSUP EDILEN ODENECEK OLAN VADESI",
            f"0015 - KATMA DEGER VERGISI 100.000,00 20.000,00 5.000,00 15.000,00 {vade_yakin}",
            f"1048 - 5035 SAYILI KANUNA GORE DAMGA VERGISI 0,00 443,70 0,00 443,70 {vade_yakin}",
            "TOPLAM 20.443,70 5.000,00 15.443,70",
        ])

        # 3) Senaryo B: Yalnızca Damga Vergisi (0015 = 0,00, 1048 = 443,70) + EMEL notu
        build_minimal_text_pdf(watch_dir / "3333333333_KDV_KASIM_THK_PIKSORA.pdf", [
            "TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 3333333333",
            "SOYADI (UNVANI) : PIKSORA TASARIM LTD. STI.",
            "ANA VERGI KODU / ADI : 0015 - GERCEK USULDE KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            f"0015 - KATMA DEGER VERGISI 50.000,00 10.000,00 10.000,00 0,00 {vade_uzak}",
            f"1048 - 5035 DAMGA VERGISI 0,00 443,70 0,00 443,70 {vade_uzak}",
            "TOPLAM 10.443,70 10.000,00 443,70",
        ])

        # 4) Senaryo C: Sıfır tutar / tam mahsup
        build_minimal_text_pdf(watch_dir / "4444444444_KDV_KASIM_THK_BARISTASKIN.pdf", [
            "TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 4444444444",
            "SOYADI (UNVANI) : TASKIN",
            "ADI : BARIS",
            "ANA VERGI KODU / ADI : 0015 - KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            f"0015 - KATMA DEGER VERGISI 0,00 0,00 0,00 0,00 {vade_uzak}",
            "TOPLAM 0,00 0,00 0,00",
        ])

        # 5) Senaryo D: Pasif kayıt (KBR KAPLAMA)
        build_minimal_text_pdf(watch_dir / "1234567890_KDV_KASIM_THK_KBRKAPLAMA.pdf", [
            "TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 1234567890",
            "SOYADI (UNVANI) : KBR KAPLAMA LTD STI",
            "ANA VERGI KODU / ADI : 0015 - KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            f"0015 - KATMA DEGER VERGISI 10.000,00 2.000,00 0,00 2.000,00 {vade_uzak}",
            "TOPLAM 2.000,00 0,00 2.000,00",
        ])

        # 6) Senaryo E: VKN çakışması (dosya adında 2222222222, PDF içinde 9999999999)
        build_minimal_text_pdf(watch_dir / "2222222222_KDV_KASIM_THK_MONTAG.pdf", [
            "TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 9999999999",
            "SOYADI (UNVANI) : BAMBASKA FIRMA AS",
            "ANA VERGI KODU / ADI : 0015 - KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            f"0015 - KATMA DEGER VERGISI 5.000,00 1.000,00 0,00 1.000,00 {vade_uzak}",
            "TOPLAM 1.000,00 0,00 1.000,00",
        ])

        # 7) Senaryo F: Rehberde VKN eksik mükellefin dosyası (kısa kod TASKEMER)
        build_minimal_text_pdf(watch_dir / "8888888888_KDV_KASIM_THK_TASKEMER.pdf", [
            "TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 8888888888",
            "SOYADI (UNVANI) : TAS KEMER ADI ORTAKLIK",
            "ANA VERGI KODU / ADI : 0015 - KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 11/2026 - 11/2026",
            f"0015 - KATMA DEGER VERGISI 5.000,00 1.000,00 0,00 1.000,00 {vade_uzak}",
            "TOPLAM 1.000,00 0,00 1.000,00",
        ])

        islendi = app.watcher.tara(hemen=True)
        assert islendi == 6, f"6 PDF işlenmeliydi, işlenen: {islendi}"

        by_file = {it["dosya_adi"]: it for it in app.db.items()}

        a = by_file["0050522168_KDV_KASIM_THK_ARSLANUZUN.pdf"]
        assert a["senaryo"] == "ODEME_COKLU", a
        assert a["toplam_metin"] == "15.443,70", a
        assert a["durum"] == "Hazır", a
        assert "GENEL TOPLAM: 15.443,70 TL" in a["mail_metin"]
        assert "0015" in a["mail_metin"] and "1048" in a["mail_metin"]
        assert "ARSLAN UZUN (SMM)" in a["mail_konu"]

        b = by_file["3333333333_KDV_KASIM_THK_PIKSORA.pdf"]
        assert b["senaryo"] == "SADECE_EK", b
        assert b["toplam_metin"] == "443,70", b
        assert "yalnızca damga vergisi / ek satır ödemesi bulunmaktadır" in b["mail_metin"]
        assert "EMEL" in b["ozel_not"] and "EMEL" not in b["mail_metin"], "İç personel notu müşteriye gitmemeli!"

        c = by_file["4444444444_KDV_KASIM_THK_BARISTASKIN.pdf"]
        assert c["senaryo"] == "SIFIR", c
        assert "ödenecek tutar bulunmamaktadır" in c["mail_metin"]

        d = by_file["1234567890_KDV_KASIM_THK_KBRKAPLAMA.pdf"]
        assert d["durum"] == "Kontrol Gerekli" and d["seviye"] == "KRITIK", "Pasif kayıt engellenmeli!"

        e = by_file["2222222222_KDV_KASIM_THK_MONTAG.pdf"]
        assert e["durum"] == "Kontrol Gerekli", "VKN çakışması Kontrol Gerekli olmalı!"

        f = by_file["8888888888_KDV_KASIM_THK_TASKEMER.pdf"]
        assert f["durum"] == "Kontrol Gerekli", "VKN eksik kısa kod eşleşmesi Kontrol Gerekli olmalı!"

        # Excel dışa aktarma + Excel'den onay içe alma testi
        app.excel.dongu()
        assert kuyruk_path.exists() and gecmis_path.exists()

        import openpyxl
        wb = openpyxl.load_workbook(kuyruk_path)
        ws = wb["Onay_Kuyrugu"]
        hdr = [cell.value for cell in ws[1]]
        col_id = hdr.index("ID") + 1
        col_onay = hdr.index("Onay") + 1
        for r in range(2, ws.max_row + 1):
            if ws.cell(r, col_id).value in (a["id"], b["id"], d["id"]):
                ws.cell(r, col_onay).value = "EVET"  # Pasif 'd' kaydına da EVET yazıldı ama zorla=0 -> gönderilmemeli!
        time.sleep(0.02)
        wb.save(kuyruk_path)
        wb.close()

        alindi = app.excel.ice_al()
        assert alindi == 3, f"Excel'den 3 onay okunmalıydı: {alindi}"
        assert app.db.item(a["id"])["onay"] == "EVET"

        # TEST MODU gönderimi: pasif 'd' kaydı zorla onayı olmadığı için atlanmalı; a ve b TEST_MAIL'e gitmeli
        res = app.mailer.onaylananlari_gonder()
        assert res["ok"], res
        assert len(res["atlanan"]) == 1 and res["atlanan"][0]["id"] == d["id"], res
        while app.mailer.durum["calisiyor"]:
            time.sleep(0.1)
        assert app.mailer.durum["gonderilen"] == 2, app.mailer.durum
        assert len(sent_messages) == 2

        # Gönderilen mesajda PDF eki ve TEST başlığı doğrulaması
        _, rcpts, raw = sent_messages[0]
        assert rcpts == ["kontrol@ofistest.com"], rcpts
        parsed_msg = email.message_from_bytes(raw)
        assert parsed_msg["Subject"].startswith("[TEST] ")
        pdf_attachments = [p.get_filename() for p in parsed_msg.walk() if p.get_content_type() == "application/pdf"]
        assert pdf_attachments == ["0050522168_KDV_KASIM_THK_ARSLANUZUN.pdf"], pdf_attachments

        # CANLI MOD gönderimi + Mükerrer koruması + Vade Hatırlatma üretimi
        app.db.ayar_yaz("TEST_MODU", "0")
        res_live = app.mailer.onaylananlari_gonder([a["id"]])
        assert res_live["ok"], res_live
        while app.mailer.durum["calisiyor"]:
            time.sleep(0.1)
        assert app.db.item(a["id"])["durum"] == "Gönderildi"
        _, live_rcpts, _ = sent_messages[-1]
        assert live_rcpts == ["arslan@ornek.com", "muhasebe@ornek.com", "finans@ornek.com"], live_rcpts

        # Vadesi 2 gün sonra olan 'a' kaydı artık Gönderildi -> hatirlatmalari_olustur yeni HATIRLATMA satırı açmalı
        yeni_hat = app.processor.hatirlatmalari_olustur()
        assert yeni_hat == 1, yeni_hat
        hat_kayit = app.db.one("SELECT * FROM items WHERE tur='HATIRLATMA' AND parent_id=?", (a["id"],))
        assert hat_kayit and "Vade Hatırlatma:" in hat_kayit["mail_konu"]

        # Mükerrer testi: aynı VKN+Konu+Dönem+Tutar ile yeni dosya gelirse MÜKERRER uyarısı almalı
        yeniden = app.processor.degerlendir(
            json_to_parse(a["parse_json"]), a["ek_yol"], "farkli_sha", tur="TAHAKKUK", item_id=999999
        )
        assert yeniden["durum"] == "Kontrol Gerekli"
        assert any("MÜKERRER" in u["mesaj"] for u in json.loads(yeniden["uyarilar_json"]))

        # HTTP Handler & PIN güvenlik testi (soket açmadan bellek içi HTTP isteği)
        server.Handler.app = app
        server.Handler.secret = b"testsecret"

        def mock_get(path: str, client_ip: str = "127.0.0.1", cookie: str = "") -> tuple[int, bytes]:
            req = f"GET {path} HTTP/1.1\r\nHost: localhost\r\n" + (f"Cookie: {cookie}\r\n" if cookie else "") + "\r\n"
            rfile = io.BytesIO(req.encode("utf-8"))
            wfile = io.BytesIO()

            class DummyHandler(server.Handler):
                def __init__(self):
                    self.rfile = rfile
                    self.wfile = wfile
                    self.client_address = (client_ip, 50000)
                    self.request_version = "HTTP/1.1"
                    self.raw_requestline = self.rfile.readline()
                    self.parse_request()
                    self.do_GET()

            DummyHandler()
            raw_resp = wfile.getvalue()
            head, body = raw_resp.split(b"\r\n\r\n", 1)
            status = int(head.splitlines()[0].split()[1])
            return status, body

        code, body = mock_get("/api/state", "127.0.0.1")
        assert code == 200
        st = json.loads(body.decode("utf-8"))
        assert st["sayilar"]["rehber"] == 10
        assert st["sayilar"]["vade"] >= 1

        # Ağdan (telefondan) PIN olmadan erişim 401 dönmeli
        code_lan, _ = mock_get("/api/state", "192.168.1.55")
        assert code_lan == 401, code_lan

        code_mf, mf_body = mock_get("/manifest.webmanifest", "192.168.1.55")
        assert code_mf == 200 and json.loads(mf_body.decode("utf-8"))["display"] == "standalone"

        # 11) Uygulama içi Müşteri Rehberi mail/VKN kaydetme testi (Excel metin '@' korunumu)
        guncel_m = app.rehber.guncelle_satir(4, {"vkn": "0099887766", "ana_mail": "yeni_mice@ornek.com", "cc": "yonetim@ornek.com"})
        assert guncel_m.vkn == "0099887766" and guncel_m.ana_mail == "yeni_mice@ornek.com"
        assert app.rehber.ozet()["vkn_eksik"] == 3

        # 12) Gmail tarzı dinamik şablon + çoklu mükellefe eksiz hatırlatma oluşturma ve gönderme testi
        from orion import composer
        from orion.pdf_parser import parse_text_for_test
        sb_evrak = composer.sablon_doldur("EVRAK_FATURA", "ARSLAN UZUN (SMM)", donem="ARALIK 2026")
        assert "Evrak ve Fatura Talebi" in sb_evrak["konu"]
        p_hs = parse_text_for_test("1234567890_MUH_KASIM_THK_TEST.pdf", "0003 - STOPAJ 1.000,00 1.000,00 0,00 1.000,00 26/12/2026\nTOPLAM 1.000,00\n")
        assert p_hs.vade == "2026-12-28", f"Cumartesi vade Pazartesi olmali: {p_hs.vade}"
        p_pz = parse_text_for_test("1234567890_MUH_KASIM_THK_TEST.pdf", "0003 - STOPAJ 1.000,00 1.000,00 0,00 1.000,00 27/12/2026\nTOPLAM 1.000,00\n")
        assert p_pz.vade == "2026-12-28", f"Pazar vade Pazartesi olmali: {p_pz.vade}"
        p_sgk1 = parse_text_for_test("1234567890_SGK_KASIM_THK_TEST.pdf", "T.C. SOSYAL GUVENLIK KURUMU\nUNVANI : TEST A.S.\nAIT OLDUGU YIL / AY : 2026/11\nODENECEK NET TUTAR : 5.000,00\n")
        assert p_sgk1.vade == "2026-12-31", f"Kasim SGK vade 31.12 olmali: {p_sgk1.vade}"
        p_sgk2 = parse_text_for_test("1234567890_SGK_ARALIK_THK_TEST.pdf", "T.C. SOSYAL GUVENLIK KURUMU\nUNVANI : TEST A.S.\nAIT OLDUGU YIL / AY : 2026/12\nODENECEK NET TUTAR : 5.000,00\n")
        assert p_sgk2.vade == "2027-02-01", f"Aralik SGK (31.01 Pazar) -> 01.02 Pazartesi olmali: {p_sgk2.vade}"
        sb_muh = composer.sablon_doldur("MUHTASAR_SGK", "PİKSORA TASARIM", donem="KASIM 2026", tutar="8.500,00", vade="2026-12-26")
        assert "Muhtasar ve SGK Prim" in sb_muh["konu"] and "8.500,00 TL" in sb_muh["metin"]

        manuel_ids = app.processor.manuel_olustur({
            "satirlar": [2, 4],  # ARSLAN UZUN + MİCE DERNEĞİ
            "sablon_kod": "EVRAK_FATURA",
            "donem": "ARALIK 2026",
            "hemen_onayla": True,
        })
        assert len(manuel_ids) == 2
        res_m = app.mailer.onaylananlari_gonder(manuel_ids)
        assert res_m["ok"], res_m
        while app.mailer.durum["calisiyor"]:
            time.sleep(0.1)
        assert app.db.item(manuel_ids[0])["durum"] == "Gönderildi"

        # 13) Aylık klasör + VKN klasör adı okuma + BYN atlayıp yalnızca THK fişini ekleme testi
        ekim_klasor = watch_dir / "EKİM" / "0050522168_KDV_EKİM_THK_ARSLANUZUN"
        ekim_klasor.mkdir(parents=True, exist_ok=True)
        # Klasör içinde genel adlı THK fişi (dosya adında VKN yok -> klasör adındaki VKN'den okunmalı!)
        build_minimal_text_pdf(ekim_klasor / "tahakkuk.pdf", [
            "T.C. HAZINE VE MALIYE BAKANLIGI - TAHAKKUK FISI",
            "VERGI KIMLIK NUMARASI : 0050522168",
            "SOYADI (UNVANI) : UZUN",
            "ADI : ARSLAN",
            "ANA VERGI KODU / ADI : 0015 - GERCEK USULDE KATMA DEGER VERGISI",
            "VERGILENDIRME DONEMI : 10/2026 - 10/2026",
            f"0015 - KATMA DEGER VERGISI 80.000,00 16.000,00 0,00 16.000,00 {vade_uzak}",
            "TOPLAM 16.000,00 0,00 16.000,00",
        ])
        # Aynı klasördeki BYN (Beyanname) PDF'i kuyruğa alınmamalı (yalnızca THK işlenmeli)
        build_minimal_text_pdf(ekim_klasor / "0050522168_KDV_EKİM_BYN_ARSLANUZUN.pdf", [
            "KATMA DEGER VERGISI BEYANNAMESI",
            "VERGI KIMLIK NUMARASI : 0050522168",
            "BU BELGE BEYANNAMEDIR TAHAKKUK DEGILDIR",
        ])

        islendi_klasor = app.watcher.tara(hemen=True)
        assert islendi_klasor == 1, f"BYN atlanıp yalnızca 1 THK işlenmeliydi, işlenen: {islendi_klasor}"
        ekim_it = app.db.one("SELECT * FROM items WHERE dosya_adi=?", ("0050522168_KDV_EKİM_THK_ARSLANUZUN.pdf",))
        assert ekim_it is not None, "Klasör adından anlamlı THK ek adı oluşturulmalı!"
        assert ekim_it["vkn"] == "0050522168" and ekim_it["ana_mail"] == "arslan@ornek.com"
        assert ekim_it["toplam_metin"] == "16.000,00" and ekim_it["durum"] == "Hazır", ekim_it
        ekim_parse = json.loads(ekim_it["parse_json"])
        assert ekim_parse["dosya"]["klasor_vkn"] == "0050522168"
        assert "EKİM/0050522168_KDV_EKİM_THK_ARSLANUZUN" in ekim_parse["dosya"]["klasor_adi"]

        # 14) Herkese Toplu 'Son Gün Çağrısı' testi (THK fişi olana tutar+PDF ekli, diğer aktiflere genel çağrı)
        sg_res = app.processor.son_gun_cagrisi_olustur({
            "vergi_turu": "KDV",
            "donem": "EKİM 2026",
            "kapsam": "herkes",
            "hemen_onayla": True,
        })
        assert sg_res["ok"], sg_res
        # Rehberde 10 kayıt var, 1'i Pasif (KBR KAPLAMA) -> 9 aktif mükellefin tamamına oluşturulmalı
        assert len(sg_res["ids"]) == 9, sg_res
        assert sg_res["thk_ekli"] == 1 and sg_res["genel"] == 8, sg_res

        onceki_gonderilen = len(sent_messages)
        res_sg_send = app.mailer.onaylananlari_gonder(sg_res["ids"])
        assert res_sg_send["ok"], res_sg_send
        while app.mailer.durum["calisiyor"]:
            time.sleep(0.1)
        # Bozuk CC olan DEKO YAPI (KRITIK seviye) zorla onayı olmadığı için atlanır, kalan 8 aktif mükellefe gider
        assert len(sent_messages) - onceki_gonderilen == 8, app.mailer.durum
        # ARSLAN UZUN'a giden Son Gün Çağrısında THK PDF fişi ekte olmalı!
        from email.policy import default as email_default_policy
        arslan_sg_msgs = [
            email.message_from_bytes(raw, policy=email_default_policy)
            for _, rcpts, raw in sent_messages[onceki_gonderilen:]
            if "arslan@ornek.com" in rcpts
        ]
        assert len(arslan_sg_msgs) == 1
        assert "SON GÜN ÇAĞRISI" in arslan_sg_msgs[0]["Subject"]
        sg_pdfs = [p.get_filename() for p in arslan_sg_msgs[0].walk() if p.get_content_type() == "application/pdf"]
        assert sg_pdfs == ["0050522168_KDV_EKİM_THK_ARSLANUZUN.pdf"], sg_pdfs

        # 15) SGK klasör paketi testi (Tahakkuk + Hizmet + Bordro tek mailde çoklu ek ve tam açıklama)
        sgk_musteri_dir = watch_dir / "ARALIK" / "SGK" / "arslan"
        sgk_musteri_dir.mkdir(parents=True, exist_ok=True)
        build_minimal_text_pdf(sgk_musteri_dir / "tahakkukfis.pdf", [
            "T.C. SOSYAL GUVENLIK KURUMU BASKANLIGI",
            "TAHAKKUK FISI (5510) ASIL",
            "Unvani : ARSLAN UZUN",
            "AIT OLDUGU YIL / AY : 2026/12",
            "1 KISA VADELI SIGORTA KOLLARI PRIMI 30.000,00 2,25 675,00",
            "KISI SAYISI: 1",
            "GUN SAYISI: 30",
            "TOPLAM PRIM 10.725,00",
            "NET PRIM TUTARI 10.125,00",
            "ISSIZLIK TUTARI 900,00",
            "ODENECEK NET TUTAR 11.025,00",
        ])
        build_minimal_text_pdf(sgk_musteri_dir / "hizmetfis.pdf", [
            "T.C. CALISMA ve SOSYAL GUVENLIK BAKANLIGI",
            "SIGORTALI HIZMET LISTESI",
            "05510Kanun : Mahiyet ASIL",
            "1 11111111111 TEST CALISAN 30.000,00 0,00 30 00 0 0 00 00 4311.05",
        ])
        import openpyxl as _ox
        wb_b = _ox.Workbook()
        ws_b = wb_b.active
        ws_b.append(["Kurum Adı", "ARSLAN UZUN"])
        ws_b.append(["Vergi Numarası", "0050522168"])
        ws_b.append(["Ay / Yıl", "ARALIK / 2026"])
        ws_b.append(["Adı Soyadı", "T.Gün", "Top.Kazanç", "SSK İşçi", "İşs.P.İşçi", "Gel.Ver.", "Damga V", "Öz.Kesinti", "N.Ödenen"])
        ws_b.append(["TEST CALISAN", 30, 30000.0, 4200.0, 300.0, 0.0, 0.0, 0.0, 25500.0])
        ws_b.append(["Toplamlar:", 30, 30000.0, 4200.0, 300.0, 0.0, 0.0, 0.0, 25500.0])
        wb_b.save(sgk_musteri_dir / "bordro_test.xlsx")

        app.watcher.tara(hemen=True)
        sgk_it = app.db.one("SELECT * FROM items WHERE konu='SGK' AND donem='ARALIK 2026' AND durum NOT IN ('Gönderildi','Reddedildi')")
        assert sgk_it is not None, "SGK paketi oluşmalı"
        assert sgk_it["vkn"] == "0050522168" and sgk_it["toplam_metin"] == "11.025,00"
        assert sgk_it["vade"] == "2027-02-01", sgk_it["vade"]
        assert "25.500,00 TL" in sgk_it["mail_metin"] and "TEST CALISAN" not in sgk_it["mail_metin"]
        assert "11.025,00 TL" in sgk_it["mail_html"] and "bordro_test.xlsx" in sgk_it["mail_html"]

        app.processor.onay_ver(sgk_it["id"], "EVET", kaynak="test")
        onceki_sgk = len(sent_messages)
        res_sgk = app.mailer.onaylananlari_gonder([sgk_it["id"]])
        assert res_sgk["ok"], res_sgk
        while app.mailer.durum["calisiyor"]:
            time.sleep(0.1)
        assert len(sent_messages) - onceki_sgk == 1
        sgk_msg = email.message_from_bytes(sent_messages[-1][2], policy=email_default_policy)
        ek_adlar = sorted(p.get_filename() for p in sgk_msg.walk() if p.get_filename())
        assert ek_adlar == ["bordro_test.xlsx", "hizmetfis.pdf", "tahakkukfis.pdf"], ek_adlar

        # 16) KAROK MAKİNA istisnası: SGK maili yalnızca kadir.yure@karoc.com.tr'ye (CC'siz), KDV maili CC ile gider
        karok_m = app.rehber.musteri_ekle({
            "vkn": "5241340463",
            "firma": "KAROK MAKİNA",
            "kisa_kod": "KAROKMAKINA",
            "ana_mail": "kadir.yure@karoc.com.tr",
            "cc": "finans@karoc.com.tr",
            "durum": "Aktif",
        })
        p_karok_kdv = parse_text_for_test("5241340463_KDV_ARALIK_THK_KAROK.pdf", "TOPLAM 1.000,00\nVADESI : 28/12/2026\n")
        d_karok_kdv = app.processor.degerlendir(p_karok_kdv, str(sgk_musteri_dir / "tahakkukfis.pdf"), "sha_k_kdv")
        assert d_karok_kdv["ana_mail"] == "kadir.yure@karoc.com.tr" and d_karok_kdv["cc"] == "finans@karoc.com.tr", d_karok_kdv

        p_karok_sgk = parse_text_for_test("5241340463_SGK_ARALIK_THK_KAROK.pdf", "T.C. SOSYAL GUVENLIK KURUMU\nUNVANI : KAROK MAKINA\nAIT OLDUGU YIL / AY : 2026/12\nODENECEK NET TUTAR : 4.500,00\n")
        d_karok_sgk = app.processor.degerlendir(p_karok_sgk, str(sgk_musteri_dir / "tahakkukfis.pdf"), "sha_k_sgk")
        assert d_karok_sgk["ana_mail"] == "kadir.yure@karoc.com.tr" and d_karok_sgk["cc"] == "", d_karok_sgk

        karok_dir = watch_dir / "ARALIK" / "SGK" / "karok"
        karok_dir.mkdir(parents=True, exist_ok=True)
        build_minimal_text_pdf(karok_dir / "tahakkukfis.pdf", [
            "T.C. SOSYAL GUVENLIK KURUMU BASKANLIGI",
            "TAHAKKUK FISI (5510) ASIL",
            "Unvani : KAROK MAKINA",
            "AIT OLDUGU YIL / AY : 2026/12",
            "ODENECEK NET TUTAR : 4.500,00",
        ])
        karok_sgk_id = app.processor.sgk_paketi_isle(karok_dir)
        karok_sgk_it = app.db.item(karok_sgk_id)
        assert karok_sgk_it["ana_mail"] == "kadir.yure@karoc.com.tr" and karok_sgk_it["cc"] == "", karok_sgk_it
        assert karok_m.satir

        app.excel.dongu()
        print("TÜM UÇTAN UCA TESTLER BAŞARIYLA GEÇTİ (16/16).")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def json_to_parse(raw: str):
    from orion.pdf_parser import ParseSonuc
    return ParseSonuc.from_dict(json.loads(raw))


if __name__ == "__main__":
    run_tests()
