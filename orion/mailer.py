"""
Mail gönderim motoru (info@ hesabı)
==================================
- SMTP: STARTTLS (587) / SSL (465) / düz (önerilmez)
- Rate limit: SEND_INTERVAL_SECONDS (varsayılan 3 sn) + DAILY_LIMIT
- Her mail try/except ile gönderilir; hata loglanır, kuyruk satırı 'Hata' olur, toplu gönderim durmaz.
- TEST_MODU: gerçek alıcı + CC yerine TEST_MAIL'e gider; konu/metinde orijinal alıcılar yazılır,
  PDF eki korunur. Geçmişe 'Test Gönderimi' olarak yazılır (mükerrer kontrolünü etkilemez).

Sağlayıcı notları (doğrulanmalı):
- Google Workspace : smtp.gmail.com:587 STARTTLS, 2FA + Uygulama Şifresi. Günlük limit ~2.000.
- Microsoft 365    : smtp.office365.com:587 STARTTLS, mailbox için 'Authenticated SMTP' açık olmalı.
                     Limit 10.000 alıcı/gün, 30 mesaj/dk.
- Hosting/cPanel   : mail.alanadiniz.com:465 SSL veya 587; saatlik limit (ör. 100-500/saat) olabilir.
"""
from __future__ import annotations

import logging
import mimetypes
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate
from pathlib import Path

from .config import settings
from .db import DB, ekler_listesi
from .processor import gonderilebilir_mi
from .utils import now_iso, is_valid_email, split_emails

log = logging.getLogger("orion.mailer")


class SMTPAyarHatasi(Exception):
    pass


class Mailer:
    def __init__(self, db: DB) -> None:
        self.db = db
        self._lock = threading.Lock()
        self.durum = {"calisiyor": False, "toplam": 0, "gonderilen": 0, "hata": 0, "atlanan": 0,
                      "kalan_saniye": 0, "mesaj": "", "baslangic": None, "bitis": None, "son_hatalar": []}

    # ---------------- ayarlar ----------------
    def test_modu(self) -> bool:
        v = self.db.ayar("TEST_MODU")
        return settings.bool("TEST_MODU") if v is None else v == "1"

    def gonderen(self) -> str:
        addr = settings.get("MAIL_FROM") or settings.get("SMTP_USER")
        name = settings.get("MAIL_FROM_NAME") or settings.get("OFIS_ADI")
        return formataddr((name, addr)) if name else addr

    def _baglan(self) -> smtplib.SMTP:
        eksik = settings.smtp_eksikler
        if eksik:
            raise SMTPAyarHatasi("SMTP ayarları eksik: " + ", ".join(eksik) + " (.env dosyasını doldurun)")
        host, port = settings.get("SMTP_HOST"), settings.int("SMTP_PORT", 587)
        sec = settings.get("SMTP_SECURITY", "starttls").lower()
        timeout = settings.int("SMTP_TIMEOUT", 30)
        ctx = ssl.create_default_context()
        if sec == "ssl":
            s = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ctx)
        else:
            s = smtplib.SMTP(host, port, timeout=timeout)
            s.ehlo()
            if sec == "starttls":
                s.starttls(context=ctx)
                s.ehlo()
        try:
            s.login(settings.get("SMTP_USER"), settings.get("SMTP_PASSWORD"))
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected) as e:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass
            if "gmail" in (host or "").lower():
                raise SMTPAyarHatasi(
                    "Google / Gmail SMTP girişi reddedildi (normal hesap şifresi kabul edilmez). "
                    "Google hesabınızda 2 Adımlı Doğrulama'yı açıp 16 haneli 'Uygulama Şifresi' oluşturun "
                    "ve sağ üstteki 'Mail Ayarı' butonundan girin."
                ) from e
            raise SMTPAyarHatasi(f"SMTP kullanıcı adı veya şifre reddedildi: {e}") from e
        return s

    # ---------------- mesaj ----------------
    def mesaj_olustur(self, it: dict, test: bool) -> tuple[EmailMessage, list[str], str, str]:
        """(mesaj, zarf_alicilari, ana_alici, cc_metni)"""
        ana = (it.get("ana_mail") or "").strip()
        cc_list, _ = split_emails(it.get("cc") or "")
        konu, metin, html = it["mail_konu"], it["mail_metin"], it["mail_html"]

        msg = EmailMessage()
        msg["From"] = self.gonderen()
        msg["Date"] = formatdate(localtime=True)
        domain = (settings.get("MAIL_FROM") or settings.get("SMTP_USER") or "localhost").split("@")[-1]
        msg["Message-ID"] = make_msgid(domain=domain)
        if settings.get("MAIL_REPLY_TO"):
            msg["Reply-To"] = settings.get("MAIL_REPLY_TO")

        if test:
            test_mail = settings.get("TEST_MAIL")
            if not is_valid_email(test_mail):
                raise SMTPAyarHatasi("TEST_MODU açık ama TEST_MAIL tanımlı/geçerli değil (.env)")
            orj = f"Orijinal Alıcı: {ana or '-'} | CC: {', '.join(cc_list) or '-'}"
            msg["To"] = test_mail
            msg["Subject"] = f"[TEST] {konu}"
            metin = f"*** TEST GÖNDERİMİ ***\n{orj}\n{'-' * 60}\n\n{metin}"
            html = (f'<div style="background:#fff4e5;border:1px solid #ff9f0a;border-radius:10px;'
                    f'padding:10px 14px;margin-bottom:16px;font-family:-apple-system,Segoe UI,Arial;font-size:13px">'
                    f'<b>TEST GÖNDERİMİ</b><br>{orj}</div>' + html)
            alicilar = [test_mail]
        else:
            if not is_valid_email(ana):
                raise ValueError(f"Ana mail geçersiz: {ana!r}")
            msg["To"] = ana
            if cc_list:
                msg["Cc"] = ", ".join(cc_list)
            msg["Subject"] = konu
            alicilar = [ana] + cc_list
            bcc = settings.get("MAIL_BCC_OFIS")
            if is_valid_email(bcc):
                alicilar.append(bcc)   # BCC başlığa yazılmaz, sadece zarfa eklenir

        msg.set_content(metin)
        msg.add_alternative(html, subtype="html")

        ekler = ekler_listesi(it)
        if ekler:
            for e_item in ekler:
                ek = Path(e_item["yol"])
                if ek.exists():
                    ek_adi = e_item.get("ad") or ek.name
                    ctype = mimetypes.guess_type(ek_adi)[0] or mimetypes.guess_type(ek.name)[0] or "application/octet-stream"
                    maintype, subtype = ctype.split("/", 1)
                    msg.add_attachment(ek.read_bytes(), maintype=maintype, subtype=subtype, filename=ek_adi)
                else:
                    raise FileNotFoundError(f"Ek dosya bulunamadı: {ek}")
        elif it.get("tur") == "TAHAKKUK" or it.get("parent_id"):
            raise FileNotFoundError("THK (Tahakkuk Fişi) PDF eki tanımlı değil")
        return msg, alicilar, ana, ", ".join(cc_list)

    # ---------------- tekil gönderim ----------------
    def _gonder_tek(self, smtp: smtplib.SMTP, it: dict, test: bool, durum_etiket: str | None = None) -> None:
        msg, alicilar, ana, cc = self.mesaj_olustur(it, test)
        etiket = durum_etiket or ("Test Gönderimi" if test else "Gönderildi")
        kayit = {
            "zaman": now_iso(), "item_id": it["id"], "tur": it["tur"], "vkn": it["vkn"],
            "musteri": it["firma_adi"] or it["pdf_unvan"], "konu": it["konu"], "donem": it["donem"],
            "tutar": it["toplam_metin"], "ana_alici": settings.get("TEST_MAIL") if test else ana,
            "cc": ("(test) orijinal: " + ana + (" | " + cc if cc else "")) if test else cc,
            "dosya": it["dosya_adi"], "ek": it["ek_yol"], "ekler_json": it.get("ekler_json") or "",
            "durum": etiket, "hata": "",
            "mail_konu": msg["Subject"],
            "mail_metin": it.get("mail_metin") or "",
            "mail_html": it.get("mail_html") or "",
            "message_id": msg["Message-ID"],
            "dup_key": it["dup_key"], "sha256": it["sha256"] if it["tur"] == "TAHAKKUK" else "",
        }
        smtp.send_message(msg, to_addrs=alicilar)
        kayit["zaman"] = now_iso()
        self.db.gecmis_ekle(kayit)

    def _hata_kaydet(self, it: dict, test: bool, err: str) -> None:
        self.db.gecmis_ekle({
            "zaman": now_iso(), "item_id": it["id"], "tur": it["tur"], "vkn": it["vkn"],
            "musteri": it["firma_adi"] or it["pdf_unvan"], "konu": it["konu"], "donem": it["donem"],
            "tutar": it["toplam_metin"], "ana_alici": it["ana_mail"], "cc": it["cc"],
            "dosya": it["dosya_adi"], "ek": it["ek_yol"], "ekler_json": it.get("ekler_json") or "",
            "durum": "Hata", "hata": err[:500],
            "mail_konu": it["mail_konu"], "message_id": "", "dup_key": it["dup_key"], "sha256": "",
        })

    # ---------------- toplu gönderim ----------------
    def onaylananlari_gonder(self, ids: list[int] | None = None) -> dict:
        """Arka planda başlatır; ilerleme self.durum üzerinden izlenir."""
        if self.durum["calisiyor"]:
            return {"ok": False, "mesaj": "Gönderim zaten devam ediyor"}
        test = self.test_modu()
        where = "onay='EVET' AND durum NOT IN ('Gönderildi','Reddedildi')"
        adaylar = self.db.items(where, order="id ASC")
        if ids:
            adaylar = [a for a in adaylar if a["id"] in set(ids)]
        uygun, atlanan = [], []
        for it in adaylar:
            ok, neden = gonderilebilir_mi(it, test)
            # Son anda mükerrer kontrolü (canlı modda)
            if ok and not test and not it["zorla"]:
                if self.db.daha_once_gonderildi(it["dup_key"], it["sha256"] if it["tur"] == "TAHAKKUK" else ""):
                    ok, neden = False, "Mükerrer gönderim engellendi"
            (uygun if ok else atlanan).append((it, neden))
        if not uygun:
            return {"ok": False, "mesaj": "Gönderilebilir onaylı kayıt yok",
                    "atlanan": [{"id": i["id"], "neden": n} for i, n in atlanan]}
        if not test and settings.smtp_eksikler:
            return {"ok": False, "mesaj": "SMTP ayarları eksik: " + ", ".join(settings.smtp_eksikler)}
        if test and settings.smtp_eksikler:
            return {"ok": False, "mesaj": "SMTP ayarları eksik (test gönderimi için de gerekli): "
                                          + ", ".join(settings.smtp_eksikler)}
        limit = settings.int("DAILY_LIMIT", 400) - self.db.bugun_gonderilen()
        if limit <= 0:
            return {"ok": False, "mesaj": "Günlük gönderim limiti doldu (DAILY_LIMIT)"}
        uygun = [u[0] for u in uygun][:limit]
        self.durum.update(calisiyor=True, toplam=len(uygun), gonderilen=0, hata=0,
                          atlanan=len(atlanan), kalan_saniye=int(len(uygun) * 3.5),
                          mesaj="Başlatıldı", baslangic=now_iso(), bitis=None,
                          son_hatalar=[], test=test)
        threading.Thread(target=self._calis, args=(uygun, test), daemon=True, name="mailer").start()
        return {"ok": True, "mesaj": f"{len(uygun)} mail gönderime alındı" + (" (TEST MODU)" if test else ""),
                "atlanan": [{"id": i["id"], "neden": n} for i, n in atlanan]}

    def hatalilari_tekrar_gonder(self) -> dict:
        """Durumu 'Hata' olan kayıtları tekrar onaylı gönderim sırasına alır."""
        if self.durum["calisiyor"]:
            return {"ok": False, "mesaj": "Gönderim zaten devam ediyor"}
        hatalilar = self.db.items("durum='Hata'", order="id ASC")
        if not hatalilar:
            return {"ok": False, "mesaj": "Tekrar gönderilecek hatalı kayıt yok"}
        ids = []
        for it in hatalilar:
            self.db.item_guncelle(it["id"], {"durum": "Hazır", "onay": "EVET", "hata": ""})
            ids.append(it["id"])
        return self.onaylananlari_gonder(ids)

    def _calis(self, items: list[dict], test: bool) -> None:
        aralik = max(0.5, settings.float("SEND_INTERVAL_SECONDS", 3))
        smtp = None
        try:
            for i, it in enumerate(items):
                self.durum["kalan_saniye"] = max(0, int((len(items) - i) * (aralik + 0.6)))
                if i > 0:
                    time.sleep(aralik)
                self.durum["mesaj"] = f"Gönderiliyor: {it['firma_adi'] or it['dosya_adi']}"
                for deneme in (1, 2):   # bağlantı koptuysa 1 kez yeniden bağlan
                    try:
                        if smtp is None:
                            smtp = self._baglan()
                        self._gonder_tek(smtp, it, test)
                        self.db.item_guncelle(it["id"], {
                            "durum": "Test Gönderildi" if test else "Gönderildi",
                            "gonderim_zamani": now_iso(), "hata": ""})
                        self.durum["gonderilen"] += 1
                        log.info("%s #%s -> %s", "TEST" if test else "GÖNDERİLDİ", it["id"], it["ana_mail"])
                        break
                    except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError) as e:
                        smtp = None
                        if deneme == 2:
                            raise e
                        time.sleep(3)
                    except Exception as e:  # noqa: BLE001 - tek mail hatası tüm gönderimi durdurmaz
                        if isinstance(e, SMTPAyarHatasi):
                            raise
                        err = f"{type(e).__name__}: {e}"
                        log.error("Gönderim hatası #%s: %s", it["id"], err)
                        self.db.item_guncelle(it["id"], {"durum": "Hata", "hata": err})
                        self._hata_kaydet(it, test, err)
                        self.durum["hata"] += 1
                        self.durum["son_hatalar"].append({"id": it["id"], "hata": err})
                        break
        except Exception as e:  # noqa: BLE001 - bağlantı / kimlik doğrulama hatası
            err = f"{type(e).__name__}: {e}"
            log.error("Gönderim durduruldu: %s", err)
            self.durum["mesaj"] = "Durduruldu: " + err
            self.durum["son_hatalar"].append({"id": None, "hata": err})
        finally:
            if smtp is not None:
                try:
                    smtp.quit()
                except Exception:  # noqa: BLE001
                    pass
            self.durum["calisiyor"] = False
            self.durum["kalan_saniye"] = 0
            self.durum["bitis"] = now_iso()
            if not self.durum["mesaj"].startswith("Durduruldu"):
                self.durum["mesaj"] = (f"Tamamlandı: {self.durum['gonderilen']} gönderildi, "
                                       f"{self.durum['hata']} hata, {self.durum['atlanan']} atlandı")

    # ---------------- test maili ----------------
    def test_maili(self, item_id: int | None = None) -> dict:
        """Seçili taslağı (veya basit bağlantı testini) TEST_MAIL adresine gönderir."""
        test_mail = settings.get("TEST_MAIL")
        if not is_valid_email(test_mail):
            return {"ok": False, "mesaj": "TEST_MAIL tanımlı değil (.env)"}
        try:
            smtp = self._baglan()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "mesaj": f"SMTP bağlantı hatası: {e}"}
        try:
            if item_id:
                it = self.db.item(item_id)
                if not it:
                    return {"ok": False, "mesaj": "Kayıt bulunamadı"}
                ek_zorunlu = it.get("tur") == "TAHAKKUK" or bool(it.get("parent_id"))
                if ek_zorunlu and (not it.get("ek_yol") or not Path(it["ek_yol"]).exists()):
                    return {"ok": False, "mesaj": "THK (Tahakkuk Fişi) PDF eki bulunamadı"}
                if it.get("ek_yol") and not Path(it["ek_yol"]).exists():
                    return {"ok": False, "mesaj": "PDF eki bulunamadı"}
                self._gonder_tek(smtp, it, test=True)
                return {"ok": True, "mesaj": f"Taslak #{item_id} test adresine gönderildi: {test_mail}"}
            msg = EmailMessage()
            msg["From"], msg["To"] = self.gonderen(), test_mail
            msg["Subject"] = "OrionMail – SMTP bağlantı testi"
            msg["Date"] = formatdate(localtime=True)
            msg.set_content("Bu bir bağlantı testidir. SMTP ayarlarınız çalışıyor.")
            smtp.send_message(msg)
            return {"ok": True, "mesaj": f"Bağlantı testi gönderildi: {test_mail}"}
        except Exception as e:  # noqa: BLE001
            log.error("Test maili hatası: %s", e)
            return {"ok": False, "mesaj": f"Hata: {e}"}
        finally:
            try:
                smtp.quit()
            except Exception:  # noqa: BLE001
                pass
