"""
Yerel web sunucusu (masaüstü penceresi + telefon PWA aynı arayüzü kullanır)
=========================================================================
Yalnızca Python standart kütüphanesi (http.server) kullanılır.
- 127.0.0.1 (masaüstü penceresi) PIN istemez.
- Aynı Wi-Fi'deki telefonlar APP_PIN ile giriş yapar (çerez tabanlı oturum).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import mimetypes
import secrets
import socket
import ssl
import subprocess
import sys
from datetime import date
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from . import composer
from .config import settings, BASE_DIR, RESOURCE_DIR
from .db import ekler_listesi
from .engine import App, lan_ip
from .processor import gonderilebilir_mi, vade_kalan
from .utils import fmt_date, fmt_money, now_iso, parse_money, fold

log = logging.getLogger("orion.server")
WEB_DIR = RESOURCE_DIR / "web"

LISTE_ALANLARI = ("id", "tur", "parent_id", "created_at", "dosya_adi", "vkn", "firma_adi", "pdf_unvan",
                  "konu", "donem", "toplam", "toplam_metin", "vade", "senaryo", "ana_mail", "cc",
                  "ozel_not", "seviye", "durum", "onay", "zorla", "gonderim_zamani", "hata")

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx")
mimetypes.add_type("application/vnd.ms-excel", ".xls")


def _ekler_meta(row: dict | None) -> list[dict]:
    return [
        {"idx": i, "ad": e["ad"], "tur": e.get("tur") or "", "mevcut": Path(e["yol"]).exists()}
        for i, e in enumerate(ekler_listesi(row))
    ]


class Handler(BaseHTTPRequestHandler):
    app: App = None            # type: ignore[assignment]
    secret: bytes = b""
    server_version = "OrionMail/1.0"

    # ------------------------------------------------------------ yardımcılar
    def log_message(self, fmt, *args):  # sessiz (sadece hatalar loglanır)
        pass

    def _yerel(self) -> bool:
        if self.headers.get("X-Forwarded-For") or self.headers.get("CF-Connecting-IP") or self.headers.get("X-Real-IP"):
            return False
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _token(self, rol: str = "admin") -> str:
        pin = settings.get("APP_PIN") if rol == "admin" else settings.get("IZLEME_PIN")
        return hmac.new(self.secret, f"{rol}:{pin}".encode(), hashlib.sha256).hexdigest()

    def _user_token(self, username: str, rol: str) -> str:
        sig = hmac.new(self.secret, f"u:{username}:{rol}".encode(), hashlib.sha256).hexdigest()
        return f"u:{username}:{rol}:{sig}"

    def _kullanici(self) -> dict | None:
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        tok = c.get("om_token")
        if tok and tok.value:
            val = tok.value
            if val.startswith("u:"):
                parts = val.split(":")
                if len(parts) == 4:
                    _, uname, rol, sig = parts
                    exp = hmac.new(self.secret, f"u:{uname}:{rol}".encode(), hashlib.sha256).hexdigest()
                    if hmac.compare_digest(sig, exp):
                        u = self.app.db.kullanici_bul(uname)
                        if u:
                            return {"id": u["id"], "username": u["username"], "ad_soyad": u["ad_soyad"], "rol": u["rol"]}
            if settings.get("APP_PIN") and hmac.compare_digest(val, self._token("admin")):
                return {"id": 0, "username": "admin", "ad_soyad": "Orion Yönetici", "rol": "admin"}
            if settings.get("IZLEME_PIN") and hmac.compare_digest(val, self._token("viewer")):
                return {"id": 0, "username": "izleyici", "ad_soyad": "Ofis Personeli (İzleyici)", "rol": "viewer"}
        logged_out = c.get("om_logout") and c["om_logout"].value == "1"
        if self._yerel() and not logged_out:
            return {"id": 0, "username": "admin", "ad_soyad": "Orion Yönetici (Masaüstü)", "rol": "admin"}
        return None

    def _rol(self) -> str:
        u = self._kullanici()
        return u["rol"] if u else ""

    def _yetkili(self) -> bool:
        return self._rol() in ("admin", "viewer")

    def _admin_mi(self) -> bool:
        return self._rol() == "admin"

    def _json(self, data, status: int = 200, extra_headers: dict | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            if isinstance(v, list):
                for vv in v:
                    self.send_header(k, vv)
            else:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def _dosya(self, path: Path, ctype: str | None = None, inline_name: str | None = None,
               download: bool = False) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if path.name == "sw.js":
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Cache-Control", "no-cache")
        elif inline_name:
            from urllib.parse import quote
            disp = "attachment" if download else "inline"
            self.send_header("Content-Disposition", f"{disp}; filename*=UTF-8''{quote(inline_name)}")
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------ yönlendirme
    def do_GET(self):  # noqa: N802
        try:
            self._get()
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001
            log.exception("GET %s", self.path)
            self._json({"ok": False, "mesaj": str(e)}, 500)

    def do_POST(self):  # noqa: N802
        try:
            self._post()
        except (KeyError, ValueError) as e:
            self._json({"ok": False, "mesaj": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            log.exception("POST %s", self.path)
            self._json({"ok": False, "mesaj": str(e)}, 500)

    def _get(self):
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query)
        if not path.startswith("/api/"):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (WEB_DIR / rel).resolve()
            if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
                self.send_error(403)
                return
            return self._dosya(target)
        if path == "/api/auth":
            u_info = self._kullanici()
            rol = u_info["rol"] if u_info else ""
            return self._json({
                "yetkili": rol in ("admin", "viewer"),
                "rol": rol,
                "sadece_izleme": rol == "viewer",
                "kullanici": u_info,
                "pin_gerekli": True,
            })
        if not self._yetkili():
            return self._json({"ok": False, "mesaj": "Giriş gerekli"}, 401)

        a = self.app
        is_admin = self._admin_mi()
        if path == "/api/state":
            return self._json(self._state())
        if path == "/api/history":
            if is_admin:
                rows = a.db.q("SELECT id, zaman, item_id, tur, vkn, musteri, konu, donem, tutar, ana_alici, cc, dosya, ek, durum, hata, mail_konu FROM history ORDER BY id DESC LIMIT 1000")
            else:
                rows = a.db.q("SELECT id, zaman, item_id, tur, vkn, musteri, konu, donem, tutar, ana_alici, cc, dosya, ek, durum, '' AS hata, mail_konu FROM history WHERE durum IN ('Gönderildi','WhatsApp Gönderildi') ORDER BY id DESC LIMIT 1000")
            for r in rows:
                r["ek_var"] = bool(r.get("ek")) and Path(r["ek"]).exists()
            return self._json(rows)
        if path.startswith("/api/history/") and path.endswith("/pdf"):
            hid = int(path.split("/")[3])
            h = a.db.one("SELECT * FROM history WHERE id=?", (hid,))
            if not h or (not is_admin and h.get("durum") not in ("Gönderildi", "WhatsApp Gönderildi")):
                return self.send_error(404)
            ekler = ekler_listesi(h)
            idx = int((qs.get("idx") or ["0"])[0] or 0)
            if idx < 0 or idx >= len(ekler):
                return self.send_error(404)
            ek = Path(ekler[idx]["yol"])
            if not ek.exists():
                return self.send_error(404)
            ad = ekler[idx]["ad"] or ek.name
            is_pdf = ad.lower().endswith(".pdf")
            return self._dosya(ek, mimetypes.guess_type(ad)[0], inline_name=ad, download=not is_pdf)
        if path.startswith("/api/history/") and path != "/api/history/export":
            hid = int(path.split("/")[3])
            h = a.db.one("SELECT * FROM history WHERE id=?", (hid,))
            if not h or (not is_admin and h.get("durum") not in ("Gönderildi", "WhatsApp Gönderildi")):
                return self._json({"ok": False, "mesaj": "Kayıt bulunamadı"}, 404)
            metin = h.get("mail_metin") or ""
            html_body = h.get("mail_html") or ""
            if (not metin or not html_body) and h.get("item_id"):
                it = a.db.one("SELECT mail_metin, mail_html FROM items WHERE id=?", (h["item_id"],))
                if it:
                    metin = metin or (it.get("mail_metin") or "")
                    html_body = html_body or (it.get("mail_html") or "")
            h["mail_metin"] = metin
            h["mail_html"] = html_body
            h["ekler"] = _ekler_meta(h)
            h["ek_var"] = any(e["mevcut"] for e in h["ekler"])
            return self._json(h)
        if path == "/api/history/export":
            import io
            import openpyxl
            sql = ("SELECT zaman, durum, musteri, vkn, konu, donem, tutar, ana_alici, cc, dosya, mail_konu, hata FROM history ORDER BY id DESC"
                   if is_admin else
                   "SELECT zaman, durum, musteri, vkn, konu, donem, tutar, ana_alici, cc, dosya, mail_konu, '' AS hata FROM history WHERE durum IN ('Gönderildi','WhatsApp Gönderildi') ORDER BY id DESC")
            rows = a.db.q(sql)
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Gonderim_Raporu"
            ws.append(["Zaman", "Durum", "Müşteri", "VKN", "Konu", "Dönem", "Tutar", "Ana Alıcı", "CC", "Dosya", "Mail Konusu", "Hata"])
            for r in rows:
                ws.append([r.get("zaman"), r.get("durum"), r.get("musteri"), r.get("vkn"),
                           r.get("konu"), r.get("donem"), r.get("tutar"), r.get("ana_alici"),
                           r.get("cc"), r.get("dosya"), r.get("mail_konu"), r.get("hata")])
            buf = io.BytesIO()
            wb.save(buf)
            data = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", 'attachment; filename="OrionMail_Gonderim_Raporu.xlsx"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        # Aşağıdaki tüm GET uç noktaları yalnızca Yönetici (admin) içindir
        if not is_admin:
            return self._json({"ok": False, "mesaj": "Bu alana yalnızca yönetici erişebilir"}, 403)

        if path == "/api/items":
            return self._json(self._liste(qs.get("view", ["all"])[0]))
        if path.startswith("/api/items/") and path.endswith("/pdf"):
            it = a.db.item(int(path.split("/")[3]))
            if not it:
                return self.send_error(404)
            ekler = ekler_listesi(it)
            idx = int((qs.get("idx") or ["0"])[0] or 0)
            if idx < 0 or idx >= len(ekler):
                return self.send_error(404)
            ek = Path(ekler[idx]["yol"])
            ad = ekler[idx]["ad"] or ek.name
            is_pdf = ad.lower().endswith(".pdf")
            return self._dosya(ek, mimetypes.guess_type(ad)[0], inline_name=ad, download=not is_pdf)
        if path.startswith("/api/items/"):
            it = a.db.item(int(path.split("/")[3]))
            if not it:
                return self._json({"ok": False, "mesaj": "Bulunamadı"}, 404)
            return self._json(self._detay(it))
        if path == "/api/files":
            return self._json(a.db.q(
                "SELECT f.path, f.size, f.sha256, f.processed_at, f.item_id, f.sonuc, "
                "COALESCE(i.firma_adi, h.musteri, '') AS firma_adi, "
                "COALESCE(i.vkn, h.vkn, '') AS vkn, "
                "COALESCE(i.konu, h.konu, '') AS konu, "
                "COALESCE(i.donem, h.donem, '') AS donem, "
                "COALESCE(i.durum, h.durum, '') AS durum, "
                "COALESCE(i.seviye, '') AS seviye "
                "FROM files f "
                "LEFT JOIN items i ON i.id = f.item_id "
                "LEFT JOIN history h ON h.sha256 = f.sha256 AND f.sha256 <> '' "
                "GROUP BY f.path "
                "ORDER BY f.processed_at DESC LIMIT 1000"
            ))
        if path == "/api/summary":
            return self._json(self._ozet_rapor())
        if path == "/api/summary/export":
            return self._ozet_excel()
        if path == "/api/rehber":
            return self._json({"ozet": a.rehber.ozet(), "kayitlar": [m.to_dict() for m in a.rehber.musteriler]})
        if path == "/api/users":
            return self._json({"kullanicilar": a.db.kullanicilar()})
        if path == "/api/templates":
            return self._json({"sablonlar": [{
                "kod": s["kod"], "etiket": s["etiket"], "konu_kisa": s["konu_kisa"],
                "konu": s["konu"], "metin": s["metin"], "ozel": bool(s.get("ozel")),
            } for s in composer.tum_sablonlar()]})
        if path == "/api/send/status":
            return self._json(a.mailer.durum)
        return self._json({"ok": False, "mesaj": "Bilinmeyen adres"}, 404)

    def _post(self):
        path = urlparse(self.path).path
        if path == "/api/login":
            b = self._body()
            uname = str(b.get("username") or "").strip()
            pwd = str(b.get("password") or "")
            pin = str(b.get("pin") or "")
            if uname and pwd:
                u = self.app.db.kullanici_dogrula(uname, pwd)
                if u:
                    tok = self._user_token(u["username"], u["rol"])
                    cookies_hdr = [
                        f"om_token={tok}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax",
                        "om_logout=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax",
                    ]
                    return self._json({"ok": True, "rol": u["rol"], "kullanici": u},
                                      extra_headers={"Set-Cookie": cookies_hdr})
                return self._json({"ok": False, "mesaj": "Kullanıcı adı veya şifre hatalı"}, 403)
            if pin:
                if settings.get("APP_PIN") and hmac.compare_digest(pin, settings.get("APP_PIN")):
                    cookies_hdr = [
                        f"om_token={self._token('admin')}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax",
                        "om_logout=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax",
                    ]
                    return self._json({"ok": True, "rol": "admin"}, extra_headers={"Set-Cookie": cookies_hdr})
                if settings.get("IZLEME_PIN") and hmac.compare_digest(pin, settings.get("IZLEME_PIN")):
                    cookies_hdr = [
                        f"om_token={self._token('viewer')}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax",
                        "om_logout=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax",
                    ]
                    return self._json({"ok": True, "rol": "viewer"}, extra_headers={"Set-Cookie": cookies_hdr})
            return self._json({"ok": False, "mesaj": "Kullanıcı adı veya şifre hatalı"}, 403)
        if path == "/api/logout":
            cookies_hdr = [
                "om_token=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax",
                "om_logout=1; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax",
            ]
            return self._json({"ok": True, "mesaj": "Çıkış yapıldı"}, extra_headers={"Set-Cookie": cookies_hdr})
        if not self._yetkili():
            return self._json({"ok": False, "mesaj": "Giriş gerekli"}, 401)
        if not self._admin_mi():
            return self._json({"ok": False, "mesaj": "Bu işlem için yönetici yetkisi gerekir (Sadece İzleme Modu)"}, 403)

        a = self.app
        b = self._body()
        if path == "/api/users/add":
            u = a.db.kullanici_ekle(
                str(b.get("username") or ""), str(b.get("password") or ""),
                str(b.get("ad_soyad") or ""), str(b.get("rol") or "viewer"),
            )
            return self._json({"ok": True, "mesaj": f"'{u['username']}' kullanıcısı oluşturuldu", "kullanici": u})
        if path == "/api/users/password":
            a.db.kullanici_sifre(int(b.get("id") or 0), str(b.get("password") or ""))
            return self._json({"ok": True, "mesaj": "Şifre güncellendi"})
        if path == "/api/users/delete":
            a.db.kullanici_sil(int(b.get("id") or 0))
            return self._json({"ok": True, "mesaj": "Kullanıcı silindi"})
        kaynak = "masaüstü" if self._yerel() else "mobil"
        if path.startswith("/api/items/") and path.endswith("/onay"):
            it = a.processor.onay_ver(int(path.split("/")[3]), b.get("onay", ""), bool(b.get("zorla")), kaynak)
            return self._json({"ok": True, "item": self._detay(it)})
        if path.startswith("/api/items/") and path.endswith("/edit"):
            it = a.processor.taslak_duzenle(int(path.split("/")[3]), b)
            return self._json({"ok": True, "mesaj": "Taslak güncellendi", "item": self._detay(it)})
        if path.startswith("/api/items/") and path.endswith("/mark-wp"):
            item_id = int(path.split("/")[3])
            it = a.db.item(item_id)
            if not it:
                return self._json({"ok": False, "mesaj": "Kayıt bulunamadı"}, 404)
            z = now_iso()
            a.db.item_guncelle(item_id, {"durum": "Gönderildi", "onay": "EVET", "onay_zamani": z,
                                         "onay_kaynak": f"{kaynak}-wp", "gonderim_zamani": z, "hata": ""})
            det = self._detay(it)
            a.db.gecmis_ekle({
                "zaman": z, "item_id": item_id, "tur": it["tur"], "vkn": it["vkn"],
                "musteri": it["firma_adi"] or it["pdf_unvan"], "konu": it["konu"], "donem": it["donem"],
                "tutar": it["toplam_metin"], "ana_alici": det.get("telefon") or "WhatsApp",
                "cc": "", "dosya": it["dosya_adi"], "ek": it["ek_yol"],
                "durum": "WhatsApp Gönderildi", "hata": "",
                "mail_konu": it["mail_konu"], "message_id": "",
                "dup_key": it["dup_key"], "sha256": it["sha256"] if it["tur"] == "TAHAKKUK" else "",
            })
            return self._json({"ok": True, "mesaj": "WhatsApp gönderimi kaydedildi ve kuyruktan düşüldü",
                               "item": self._detay(a.db.item(item_id))})
        if path.startswith("/api/items/") and path.endswith("/reveal-pdf"):
            item_id = int(path.split("/")[3])
            it = a.db.item(item_id)
            if not it or not it.get("ek_yol") or not Path(it["ek_yol"]).exists():
                return self._json({"ok": False, "mesaj": "PDF dosyası bulunamadı"}, 404)
            subprocess.Popen(["explorer", f"/select,{Path(it['ek_yol']).resolve()}"])
            return self._json({"ok": True, "mesaj": "PDF Windows Gezgini'nde açıldı"})
        if path == "/api/rehber/update":
            m = a.rehber.guncelle_satir(int(b["satir"]), b)
            a.processor.yeniden_degerlendir()
            return self._json({"ok": True, "mesaj": f"{m.firma} güncellendi ve Excel'e kaydedildi",
                               "musteri": m.to_dict(), "ozet": a.rehber.ozet()})
        if path == "/api/rehber/add":
            m = a.rehber.musteri_ekle(b)
            a.processor.yeniden_degerlendir()
            return self._json({"ok": True, "mesaj": f"{m.firma} rehbere eklendi ve Excel'e kaydedildi",
                               "musteri": m.to_dict(), "ozet": a.rehber.ozet()})
        if path == "/api/rehber/delete":
            ad = a.rehber.musteri_sil(int(b["satir"]))
            a.processor.yeniden_degerlendir()
            return self._json({"ok": True, "mesaj": f"{ad} rehberden silindi", "ozet": a.rehber.ozet()})
        if path == "/api/rehber/import":
            import base64
            raw = base64.b64decode(str(b.get("base64") or "").split(",")[-1])
            ozet = a.rehber.excel_ice_aktar(raw)
            a.processor.yeniden_degerlendir()
            return self._json({"ok": True, "mesaj": f"Excel içe aktarıldı ({ozet['toplam']} kayıt)", "ozet": ozet})
        if path == "/api/templates/save":
            sb = composer.sablon_kaydet(
                str(b.get("kod") or ""), str(b.get("etiket") or ""),
                str(b.get("konu") or ""), str(b.get("metin") or ""),
                str(b.get("konu_kisa") or "DUYURU"),
            )
            return self._json({"ok": True, "mesaj": f"'{sb['etiket']}' şablonu kaydedildi", "sablon": sb})
        if path == "/api/templates/delete":
            ok = composer.sablon_sil(str(b.get("kod") or ""))
            return self._json({"ok": ok, "mesaj": "Şablon silindi" if ok else "Yerleşik şablon silinemez"})
        if path == "/api/files/delete":
            if b.get("all"):
                with a.db._lock:
                    a.db.conn.execute("DELETE FROM files")
                    a.db.conn.commit()
                a.db._changed()
                return self._json({"ok": True, "mesaj": "Tüm işlenen dosya kayıtları temizlendi"})
            paths = [str(p) for p in (b.get("paths") or []) if p]
            if paths:
                ph = ",".join("?" for _ in paths)
                with a.db._lock:
                    a.db.conn.execute(f"DELETE FROM files WHERE path IN ({ph})", paths)
                    a.db.conn.commit()
                a.db._changed()
            return self._json({"ok": True, "mesaj": f"{len(paths)} işlenen dosya kaydı silindi"})
        if path == "/api/history/delete":
            if b.get("all"):
                with a.db._lock:
                    a.db.conn.execute("DELETE FROM history")
                    a.db.conn.commit()
                a.db._changed()
                return self._json({"ok": True, "mesaj": "Gönderim geçmişi temizlendi"})
            ids = [int(i) for i in (b.get("ids") or [])]
            if ids:
                ph = ",".join("?" for _ in ids)
                with a.db._lock:
                    a.db.conn.execute(f"DELETE FROM history WHERE id IN ({ph})", ids)
                    a.db.conn.commit()
                a.db._changed()
            return self._json({"ok": True, "mesaj": f"{len(ids)} geçmiş kaydı silindi"})
        if path == "/api/templates/reveal-ek":
            sb = composer.sablon_doldur(str(b.get("sablon_kod") or ""))
            ek = sb.get("varsayilan_ek") or ""
            if not ek or not Path(ek).exists():
                return self._json({"ok": False, "mesaj": "Bu şablona bağlı varsayılan PDF eki yok"}, 404)
            subprocess.Popen(["explorer", f"/select,{Path(ek).resolve()}"])
            return self._json({"ok": True, "mesaj": f"{Path(ek).name} Windows Gezgini'nde açıldı"})
        if path == "/api/templates/preview":
            firma = str(b.get("firma_adi") or "Mükellefimiz")
            satir = b.get("satir")
            if satir:
                found = next((x for x in a.rehber.musteriler if x.satir == int(satir)), None)
                if found:
                    firma = found.mail_firma_adi
            sb = composer.sablon_doldur(
                str(b.get("sablon_kod") or "KDV_TAHAKKUK"),
                firma,
                donem=str(b.get("donem") or ""),
                tutar=str(b.get("tutar") or ""),
                vade=str(b.get("vade") or ""),
            )
            return self._json({"ok": True, **sb})
        if path == "/api/compose":
            ids = a.processor.manuel_olustur(b, kaynak=kaynak)
            return self._json({"ok": True, "ids": ids,
                               "mesaj": f"{len(ids)} adet hatırlatma/mail taslağı kuyruğa eklendi"})
        if path == "/api/son-gun-cagrisi":
            return self._json(a.processor.son_gun_cagrisi_olustur(b, kaynak=kaynak))
        if path == "/api/items/bulk-onay":
            ok, hatalar = 0, []
            for i in b.get("ids", []):
                try:
                    a.processor.onay_ver(int(i), b.get("onay", ""), False, kaynak)
                    ok += 1
                except Exception as e:  # noqa: BLE001
                    hatalar.append(f"#{i}: {e}")
            return self._json({"ok": True, "mesaj": f"{ok} kayıt güncellendi", "hatalar": hatalar})
        if path == "/api/items/bulk-delete":
            ids = [int(i) for i in b.get("ids", [])]
            if ids:
                ph = ",".join("?" for _ in ids)
                with a.db._lock:
                    a.db.conn.execute(f"DELETE FROM items WHERE id IN ({ph})", ids)
                    a.db.conn.commit()
                a.db._changed()
            return self._json({"ok": True, "mesaj": f"{len(ids)} kayıt kuyruktan silindi"})
        if path == "/api/send":
            return self._json(a.mailer.onaylananlari_gonder(b.get("ids") or None))
        if path == "/api/send/retry-failed":
            return self._json(a.mailer.hatalilari_tekrar_gonder())
        if path == "/api/test-mail":
            return self._json(a.mailer.test_maili(b.get("id")))
        if path == "/api/scan":
            n = a.watcher.tara(hemen=True)
            return self._json({"ok": True, "mesaj": f"Klasör tarandı: {n} yeni dosya işlendi"})
        if path == "/api/refresh":
            return self._json(a.yenile())
        if path == "/api/settings":
            if not self._yerel():
                return self._json({"ok": False, "mesaj": "Ayarlar yalnızca masaüstünden değiştirilebilir"}, 403)
            if "test_modu" in b:
                a.db.ayar_yaz("TEST_MODU", "1" if b["test_modu"] else "0")
                log.warning("TEST_MODU = %s (arayüzden)", b["test_modu"])
            env_upd: dict[str, str] = {}
            for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_SECURITY", "SMTP_USER", "MAIL_FROM", "MAIL_FROM_NAME", "TEST_MAIL"):
                if k in b and b[k] is not None:
                    env_upd[k] = str(b[k]).strip()
            if "SMTP_PASSWORD" in b and str(b["SMTP_PASSWORD"]).strip():
                pw = str(b["SMTP_PASSWORD"]).strip()
                host_val = (env_upd.get("SMTP_HOST") or settings.get("SMTP_HOST")).lower()
                if "gmail.com" in host_val:
                    pw = pw.replace(" ", "")  # Google'ın 4x4 boşluklu Uygulama Şifresini otomatik temizle
                env_upd["SMTP_PASSWORD"] = pw
            if env_upd:
                if "SMTP_USER" in env_upd and "MAIL_FROM" not in env_upd:
                    env_upd["MAIL_FROM"] = env_upd["SMTP_USER"]
                settings.env_yaz(env_upd)
                a.db._changed()
            return self._json({"ok": True, "mesaj": "Ayarlar kaydedildi", "state": self._state()})
        return self._json({"ok": False, "mesaj": "Bilinmeyen adres"}, 404)

    # ------------------------------------------------------------ görünümler
    def _state(self) -> dict:
        a = self.app
        db = a.db
        c = lambda sql, args=(): (db.one(sql, args) or {}).get("c", 0)  # noqa: E731
        aktif = "durum NOT IN ('Gönderildi','Reddedildi')"
        vade_n = len(self._liste("vade"))
        addr = settings.get("MAIL_FROM") or settings.get("SMTP_USER")
        from_name = settings.get("MAIL_FROM_NAME") or settings.get("OFIS_ADI")
        gonderen_gorunen = f"{from_name} <{addr}>" if (from_name and addr) else (addr or a.mailer.gonderen())
        u_info = self._kullanici()
        rol = u_info["rol"] if u_info else ""
        is_viewer = rol == "viewer"
        if is_viewer:
            return {
                "version": db.version,
                "test_modu": False,
                "smtp_eksik": [],
                "gonderen": gonderen_gorunen,
                "son_tarama": a.watcher.son_tarama,
                "yerel": self._yerel(),
                "rol": "viewer",
                "sadece_izleme": True,
                "kullanici": u_info,
                "sayilar": {
                    "sent": c("SELECT COUNT(*) c FROM history WHERE durum IN ('Gönderildi','WhatsApp Gönderildi')"),
                },
            }
        return {
            "version": db.version,
            "test_modu": a.mailer.test_modu(),
            "test_mail": settings.get("TEST_MAIL"),
            "smtp_eksik": settings.smtp_eksikler,
            "smtp_bilgi": {
                "host": settings.get("SMTP_HOST"),
                "port": settings.get("SMTP_PORT"),
                "security": settings.get("SMTP_SECURITY"),
                "user": settings.get("SMTP_USER"),
                "from_name": settings.get("MAIL_FROM_NAME"),
                "sifre_var": bool(settings.get("SMTP_PASSWORD")),
            },
            "gonderen": gonderen_gorunen,
            "watch_dir": str(a.watcher.dir),
            "son_tarama": a.watcher.son_tarama,
            "watch_hata": a.watcher.hata,
            "excel_durum": a.excel.durum,
            "rehber": a.rehber.ozet(),
            "lan_url": f"{'https' if settings.get('SSL_CERT') else 'http'}://{lan_ip()}:{getattr(a, 'dinlenen_port', None) or settings.get('PORT')}",
            "pin_var": True,
            "lan_acik": getattr(a, "dinlenen_host", "") not in ("127.0.0.1", "localhost"),
            "yerel": self._yerel(),
            "rol": rol,
            "sadece_izleme": False,
            "kullanici": u_info,
            "watch_dirs": [str(d) for d in a.watcher.dirs],
            "gonderim": a.mailer.durum,
            "bugun_gonderilen": db.bugun_gonderilen(),
            "gunluk_limit": settings.int("DAILY_LIMIT", 400),
            "hatirlatma_gun": settings.int("HATIRLATMA_GUN", 3),
            "sayilar": {
                "all": c(f"SELECT COUNT(*) c FROM items WHERE {aktif}"),
                "pending": c(f"SELECT COUNT(*) c FROM items WHERE onay='BEKLE' AND {aktif}"),
                "approved": sum(1 for it in db.items(f"onay='EVET' AND {aktif}") if gonderilebilir_mi(it, a.mailer.test_modu())[0]),
                "errors": c(f"SELECT COUNT(*) c FROM items WHERE durum='Hata' AND {aktif}"),
                "vade": vade_n,
                "warnings": c(f"SELECT COUNT(*) c FROM items WHERE seviye IN ('KRITIK','ENGEL') AND {aktif}"),
                "unmatched": c(f"SELECT COUNT(*) c FROM items WHERE tur='TAHAKKUK' AND seviye IN ('KRITIK','ENGEL') AND {aktif}"),
                "processed": c("SELECT COUNT(*) c FROM files"),
                "zero": c("SELECT COUNT(*) c FROM items WHERE senaryo='SIFIR' AND tur='TAHAKKUK'"),
                "sent": c("SELECT COUNT(*) c FROM history"),
                "rehber": len(a.rehber.musteriler),
            },
        }

    def _ozet(self, it: dict) -> dict:
        d = {k: it.get(k) for k in LISTE_ALANLARI}
        d["uyarilar"] = it["uyarilar"]
        d["vade_kalan"] = vade_kalan(it)
        d["vade_fmt"] = fmt_date(it["vade"])
        ok, neden = gonderilebilir_mi(it, self.app.mailer.test_modu())
        d["gonderilebilir"], d["gonderim_engeli"] = ok, neden
        d["ek_sayisi"] = len(ekler_listesi(it))
        return d

    def _liste(self, view: str) -> list[dict]:
        db = self.app.db
        aktif = "durum NOT IN ('Gönderildi','Reddedildi')"
        gun = settings.int("HATIRLATMA_GUN", 3)
        if view == "pending":
            rows = db.items(f"onay='BEKLE' AND {aktif}")
        elif view == "warnings":
            rows = db.items(f"seviye IN ('KRITIK','ENGEL') AND {aktif}")
        elif view == "unmatched":
            rows = db.items(f"tur='TAHAKKUK' AND seviye IN ('KRITIK','ENGEL') AND {aktif}")
        elif view == "zero":
            rows = db.items("senaryo='SIFIR' AND tur='TAHAKKUK'")
        elif view == "vade":
            rows = []
            for it in db.items(
                f"{aktif} AND (tur IN ('HATIRLATMA','SON_GUN') OR (vade<>'' AND vade IS NOT NULL AND toplam>0))",
                order="CASE WHEN tur='SON_GUN' THEN 0 ELSE 1 END, vade ASC, id DESC",
            ):
                if it["tur"] in ("HATIRLATMA", "SON_GUN"):
                    rows.append(it)
                    continue
                k = vade_kalan(it)
                if k is not None and k <= gun:
                    rows.append(it)
        else:
            rows = db.items(aktif)
        return [self._ozet(r) for r in rows]

    def _detay(self, it: dict) -> dict:
        d = self._ozet(it)
        p = json.loads(it.get("parse_json") or "{}")
        tel = ""
        satir = it.get("musteri_satir")
        if satir:
            m = next((x for x in self.app.rehber.musteriler if x.satir == satir), None)
            if m:
                tel = m.telefon
        d.update({
            "telefon": tel,
            "ana_vergi": it["ana_vergi"], "kalemler": p.get("kalemler", []), "toplam_pdf": p.get("toplam_pdf"),
            "donem_ham": p.get("donem_ham"), "dosya_parca": p.get("dosya", {}), "pdf_vkn": p.get("pdf_vkn"),
            "mail_konu": it["mail_konu"], "mail_metin": it["mail_metin"], "mail_html": it["mail_html"],
            "ek_yol": it["ek_yol"], "kaynak_yol": it["kaynak_yol"],
            "ekler": _ekler_meta(it),
            "ek_var": any(e["mevcut"] for e in _ekler_meta(it)),
            "musteri_satir": it.get("musteri_satir"),
            "onay_zamani": it["onay_zamani"], "onay_kaynak": it["onay_kaynak"],
            "gecmis": self.app.db.q("SELECT zaman,durum,ana_alici,hata FROM history WHERE item_id=? ORDER BY id DESC",
                                    (it["id"],)),
        })
        return d

    def _ozet_rapor(self) -> dict:
        from collections import Counter
        from decimal import Decimal
        a = self.app
        kuyruk = a.db.q(
            "SELECT id, created_at, dosya_adi, vkn, firma_adi, pdf_unvan, konu, donem, "
            "toplam_metin, vade, ana_mail, cc, seviye, durum, onay, uyarilar_json, hata "
            "FROM items WHERE tur='TAHAKKUK' AND durum NOT IN ('Gönderildi','Reddedildi') "
            "ORDER BY id DESC"
        )
        gonderilen = a.db.q(
            "SELECT id, zaman, item_id, vkn, musteri, konu, donem, tutar, ana_alici, cc, dosya, durum, sha256 "
            "FROM history WHERE tur='TAHAKKUK' AND durum IN ('Gönderildi','WhatsApp Gönderildi') "
            "ORDER BY id DESC LIMIT 1000"
        )

        # Aktif dönemi belirle (kuyruktaki en sık dönem; yoksa gönderilenlerdeki en son dönem)
        donem_say = Counter(
            (r.get("donem") or "").strip().upper()
            for r in kuyruk if (r.get("donem") or "").strip()
        )
        if not donem_say:
            donem_say = Counter(
                (r.get("donem") or "").strip().upper()
                for r in gonderilen[:50] if (r.get("donem") or "").strip()
            )
        aktif_donem = donem_say.most_common(1)[0][0] if donem_say else ""
        aktif_ay = aktif_donem.split()[0] if aktif_donem else ""

        kayitlar: list[dict] = []
        konu_map: dict[str, dict] = {}

        def _konu_slot(k: str) -> dict:
            kk = (k or "DİĞER").upper()
            if kk not in konu_map:
                konu_map[kk] = {
                    "konu": kk,
                    "gonderilen": 0, "gonderilen_tutar": Decimal("0"),
                    "bekleyen": 0, "bekleyen_tutar": Decimal("0"),
                    "eksik": 0, "toplam_tutar": Decimal("0"),
                }
            return konu_map[kk]

        gond_top = Decimal("0")
        bekl_top = Decimal("0")
        eksik_sayi = 0
        gelen_vkn: set[str] = set()
        gelen_firma: set[str] = set()

        for r in kuyruk:
            uy = json.loads(r.get("uyarilar_json") or "[]")
            eksik_msj = [u["mesaj"] for u in uy if u.get("seviye") in ("ENGEL", "KRITIK")]
            if r.get("hata"):
                eksik_msj.append(r["hata"])
            eksik_mi = (r.get("seviye") in ("ENGEL", "KRITIK")) or (r.get("durum") in ("Engelli", "Kontrol Gerekli", "Hata"))
            if eksik_mi:
                eksik_sayi += 1
            t_d = parse_money(r.get("toplam_metin") or "") or Decimal("0")
            bekl_top += t_d
            slot = _konu_slot(r.get("konu") or "")
            slot["bekleyen"] += 1
            slot["bekleyen_tutar"] += t_d
            slot["toplam_tutar"] += t_d
            if eksik_mi:
                slot["eksik"] += 1

            vkn = (r.get("vkn") or "").strip()
            firma = (r.get("firma_adi") or r.get("pdf_unvan") or r.get("dosya_adi") or "").strip()
            if vkn:
                gelen_vkn.add(vkn)
            if r.get("firma_adi"):
                gelen_firma.add(fold(r["firma_adi"]))

            durum_et = "Onaylı – Gönderim Bekliyor" if (r.get("onay") == "EVET" and not eksik_mi) else (r.get("durum") or "Bekliyor")
            kayitlar.append({
                "kategori": "eksik" if eksik_mi else "bekliyor",
                "item_id": r["id"],
                "firma": firma,
                "vkn": vkn,
                "konu": r.get("konu") or "—",
                "donem": r.get("donem") or "—",
                "tutar": float(t_d),
                "tutar_metin": r.get("toplam_metin") or "0,00",
                "vade": fmt_date(r.get("vade") or ""),
                "alici": r.get("ana_mail") or "",
                "cc": r.get("cc") or "",
                "durum": durum_et,
                "zaman": (r.get("created_at") or "").replace("T", " ")[:16],
                "dosya": r.get("dosya_adi") or "",
                "eksik_detay": " · ".join(eksik_msj) if eksik_msj else ("Onay bekleniyor" if r.get("onay") != "EVET" else "Gönderime hazır"),
            })

        for r in gonderilen:
            t_d = parse_money(r.get("tutar") or "") or Decimal("0")
            gond_top += t_d
            slot = _konu_slot(r.get("konu") or "")
            slot["gonderilen"] += 1
            slot["gonderilen_tutar"] += t_d
            slot["toplam_tutar"] += t_d

            r_donem = (r.get("donem") or "").strip().upper()
            ayni_donem = (not aktif_ay) or (aktif_ay in r_donem)
            vkn = (r.get("vkn") or "").strip()
            firma = (r.get("musteri") or "").strip()
            if ayni_donem:
                if vkn:
                    gelen_vkn.add(vkn)
                if firma:
                    gelen_firma.add(fold(firma))

            kayitlar.append({
                "kategori": "gonderildi",
                "item_id": r.get("item_id"),
                "firma": firma or "—",
                "vkn": vkn,
                "konu": r.get("konu") or "—",
                "donem": r.get("donem") or "—",
                "tutar": float(t_d),
                "tutar_metin": r.get("tutar") or "0,00",
                "vade": "—",
                "alici": r.get("ana_alici") or "",
                "cc": r.get("cc") or "",
                "durum": r.get("durum") or "Gönderildi",
                "zaman": (r.get("zaman") or "").replace("T", " ")[:16],
                "dosya": r.get("dosya") or "",
                "eksik_detay": "Gönderildi – tekrar gönderilmez",
            })

        # Aktif müşterilerden bu dönem henüz hiçbir tahakkuk belgesi gelmeyenler
        aktif_musteriler = [m for m in a.rehber.musteriler if m.aktif]
        gelmeyen = []
        for m in aktif_musteriler:
            v_ok = bool(m.vkn and m.vkn in gelen_vkn)
            f_ok = bool(m.firma and fold(m.firma) in gelen_firma)
            if not (v_ok or f_ok):
                eksikler = [w for w in m.uyarilar if not w.startswith("Pasif")]
                gelmeyen.append({
                    "satir": m.satir,
                    "firma": m.firma,
                    "vkn": m.vkn or "—",
                    "ana_mail": m.ana_mail or "",
                    "cc": ", ".join(m.cc),
                    "eksik_detay": " · ".join(eksikler) if eksikler else "Henüz klasöre tahakkuk PDF'i düşmedi",
                })

        konu_ozet = []
        for k in sorted(konu_map.keys()):
            s = konu_map[k]
            konu_ozet.append({
                "konu": s["konu"],
                "gonderilen": s["gonderilen"],
                "gonderilen_tutar": fmt_money(s["gonderilen_tutar"]),
                "bekleyen": s["bekleyen"],
                "bekleyen_tutar": fmt_money(s["bekleyen_tutar"]),
                "eksik": s["eksik"],
                "toplam_tutar": fmt_money(s["toplam_tutar"]),
            })

        return {
            "ozet": {
                "aktif_donem": aktif_donem or "Genel",
                "gonderilen_sayi": len(gonderilen),
                "gonderilen_toplam_metin": fmt_money(gond_top),
                "bekleyen_sayi": len(kuyruk),
                "bekleyen_toplam_metin": fmt_money(bekl_top),
                "genel_toplam_metin": fmt_money(gond_top + bekl_top),
                "eksik_sayi": eksik_sayi,
                "gelmeyen_musteri_sayi": len(gelmeyen),
                "toplam_aktif_musteri": len(aktif_musteriler),
                "son_tarama": a.watcher.son_tarama,
                "watch_dir": settings.get("WATCH_DIR", ""),
            },
            "konu_ozet": konu_ozet,
            "kayitlar": kayitlar,
            "gelmeyen_musteriler": gelmeyen,
        }

    def _ozet_excel(self) -> None:
        import io
        import openpyxl
        rapor = self._ozet_rapor()
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Tahakkuk_Takip"
        ws.append(["Durum", "Şirket / Müşteri", "VKN", "Vergi Türü", "Dönem", "Tutar (TL)", "Vade", "Alıcı Mail", "CC", "Zaman", "Eksik / Açıklama", "Dosya"])
        for r in rapor["kayitlar"]:
            ws.append([
                r["durum"], r["firma"], r["vkn"], r["konu"], r["donem"], r["tutar_metin"],
                r["vade"], r["alici"], r["cc"], r["zaman"], r["eksik_detay"], r["dosya"],
            ])
        ws2 = wb.create_sheet("Belgesi_Gelmeyenler")
        ws2.append(["Şirket / Müşteri", "VKN", "Ana Mail", "CC", "Durum / Eksik"])
        for m in rapor["gelmeyen_musteriler"]:
            ws2.append([m["firma"], m["vkn"], m["ana_mail"], m["cc"], m["eksik_detay"]])
        buf = io.BytesIO()
        wb.save(buf)
        data = buf.getvalue()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.send_header("Content-Disposition", 'attachment; filename="OrionMail_Ozet_Takip_Raporu.xlsx"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class _OrionHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        super().server_bind()


def calistir(app: App) -> ThreadingHTTPServer:
    Handler.app = app
    sec = app.db.ayar("secret")
    if not sec:
        sec = secrets.token_hex(32)
        app.db.ayar_yaz_sessiz("secret", sec)
    Handler.secret = sec.encode()
    host, base_port = settings.get("HOST", "0.0.0.0"), settings.int("PORT", 8765)
    if host not in ("127.0.0.1", "localhost") and not settings.get("APP_PIN"):
        # KVKK: PIN tanımlanmadan mali veriler yerel ağa açılmaz
        log.warning("APP_PIN tanımlı değil -> sunucu yalnızca bu bilgisayardan erişilebilir (127.0.0.1). "
                    "Telefondan erişim için .env içinde APP_PIN belirleyin.")
        host = "127.0.0.1"
    app.dinlenen_host = host
    httpd: ThreadingHTTPServer | None = None
    son_hata: OSError | None = None
    for cand_port in range(base_port, base_port + 25):
        try:
            httpd = _OrionHTTPServer((host, cand_port), Handler)
            app.dinlenen_port = cand_port
            if cand_port != base_port:
                log.warning("Varsayılan port %s kullanılamadığı için %s portundan açıldı.", base_port, cand_port)
            break
        except OSError as exc:
            son_hata = exc
            log.warning("Port %s bağlanamadı (%s), sonraki port deneniyor...", cand_port, exc)
    if httpd is None:
        raise son_hata or OSError(f"{base_port}..{base_port + 24} aralığında boş port bulunamadı")
    httpd.daemon_threads = True
    cert, key = settings.get("SSL_CERT"), settings.get("SSL_KEY")
    if cert and key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(settings.path("SSL_CERT"), settings.path("SSL_KEY"))
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    return httpd
