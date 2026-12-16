"""
İşlem hattı: PDF -> ayrıştır -> rehber eşleştir -> uyarılar -> mail taslağı -> onay kuyruğu
=========================================================================================
Uyarı seviyeleri:
  ENGEL  : Hiçbir koşulda gönderilemez (alıcı yok / ana mail geçersiz / PDF eki yok)
  KRITIK : "Kontrol Gerekli" – yalnızca kullanıcı 'Uyarıya Rağmen Onayla' derse gönderilir
  BILGI  : Gösterilir, gönderimi engellemez (EMEL notu, KDV2 işareti vb.)
"""
from __future__ import annotations

import json
import logging
import shutil
import threading
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from . import composer
from .config import settings
from .db import DB, ekler_listesi
from .pdf_parser import (
    DosyaAdi, Kalem, ParseSonuc, parse_pdf, parse_yol, pdf_metni, tahakkuk_disi_mi, KONU_BEKLENEN_KOD, _sonlandir,
)
from .rehber import Rehber, Musteri, unvan_benzerligi, kisa_kod_uyumu
from .sgk_paket import sgk_klasoru_mu, sgk_mail_taslagi, sgk_paket_analiz
from .utils import sha256_file, parse_money, fmt_money, now_iso, fold

log = logging.getLogger("orion.processor")

SON_DURUMLAR = ("Gönderildi", "Reddedildi")


def _u(seviye: str, mesaj: str) -> dict:
    return {"seviye": seviye, "mesaj": mesaj}


def _karok_sgk_istisnasi_mi(m: Musteri | None, vkn: str, firma: str, konu: str) -> bool:
    """KAROK MAKİNA (VKN 5241340463) için SGK maillerinde CC adresleri çıkarılır; diğer maillerde CC korunur."""
    if fold(konu or "").strip() != "SGK":
        return False
    v = ((m.vkn if m and m.vkn else "") or vkn or "").strip()
    fn = fold((m.firma if m else "") or firma or "")
    return v == "5241340463" or "KAROK" in fn


class Processor:
    def __init__(self, db: DB, rehber: Rehber) -> None:
        self.db = db
        self.rehber = rehber
        self._lock = threading.RLock()

    # ==================================================================
    # Dosya alma
    # ==================================================================
    def dosya_isle(self, path: Path) -> int | None:
        """Yeni PDF veya SGK paket dosyasını işler, kuyruğa ekler."""
        path = Path(path)
        with self._lock:
            sgk_klasor = sgk_klasoru_mu(path)
            if sgk_klasor is not None:
                return self.sgk_paketi_isle(sgk_klasor)
            try:
                sha = sha256_file(path)
            except (PermissionError, OSError) as e:
                log.warning("Dosya okunamadı (kilitli olabilir): %s – %s", path, e)
                return None
            mevcut = self.db.one("SELECT id FROM items WHERE sha256=? AND tur='TAHAKKUK'", (sha,))
            st = path.stat()
            if mevcut:
                log.info("Aynı içerikli dosya zaten kuyrukta (#%s): %s", mevcut["id"], path.name)
                self._dosya_kaydet(path, st, sha, mevcut["id"], "Mükerrer dosya – mevcut kayıt")
                return mevcut["id"]
            gonderilmis = self.db.one(
                "SELECT id, musteri, zaman FROM history WHERE durum IN ('Gönderildi','WhatsApp Gönderildi') AND sha256=? AND sha256<>''",
                (sha,),
            )
            if gonderilmis:
                log.info("Daha önce gönderilmiş tahakkuk atlandı (%s): %s", gonderilmis["zaman"], path.name)
                self._dosya_kaydet(path, st, sha, None, f"Daha önce gönderildi ({gonderilmis['zaman'][:10]}) – tekrar atılmaz")
                return None

            watch_dirs = settings.watch_dirs()
            watch_dir = next((d for d in watch_dirs if d.resolve() in path.resolve().parents), watch_dirs[0])
            if settings.bool("SADECE_TAHAKKUK"):
                yol_bilgi = parse_yol(path, watch_dir=watch_dir)
                try:
                    ham = pdf_metni(path, ocr=(yol_bilgi.dosya_belge_turu not in ("BYN", "HZM", "BLD", "DEK")))
                except Exception:  # noqa: BLE001
                    ham = ""
                atla, neden = tahakkuk_disi_mi(yol_bilgi, ham)
                if atla:
                    log.info("Tahakkuk dışı belge atlandı (%s): %s", neden, path)
                    self._dosya_kaydet(path, st, sha, None, neden)
                    return None
                p = parse_pdf(path, watch_dir=watch_dir, metin=ham if ham else None)
            else:
                p = parse_pdf(path, watch_dir=watch_dir)
            ek_yol = self._arsivle(path, sha, p.dosya_adi)
            item = {
                "tur": "TAHAKKUK",
                "dosya_adi": p.dosya_adi,
                "kaynak_yol": str(path),
                "ek_yol": str(ek_yol),
                "sha256": sha,
                "parse_json": json.dumps(p.to_dict(), ensure_ascii=False),
                "onay": "BEKLE",
            }
            item.update(self.degerlendir(p, ek_yol=str(ek_yol), sha=sha))
            onceki_dup = self.db.daha_once_gonderildi(item.get("dup_key") or "", sha)
            if onceki_dup:
                log.info("Mükerrer tahakkuk daha önce gönderildiği için kuyruğa alınmadı (%s): %s",
                         onceki_dup["zaman"], p.dosya_adi)
                self._dosya_kaydet(
                    path, st, sha, None,
                    f"Daha önce gönderildi ({onceki_dup['zaman'][:10]} – {onceki_dup['ana_alici']}) – tekrar atılmaz",
                )
                return None
            item_id = self.db.item_ekle(item)
            self._dosya_kaydet(path, st, sha, item_id, item["durum"])
            log.info("Kuyruğa eklendi #%s %s -> %s (%s)", item_id, p.dosya_adi, item["durum"], item["senaryo"])
            return item_id

    def sgk_paketi_isle(
        self,
        klasor: Path,
        ek_tamamlama: bool = False,
        mevcut_item_id: int | None = None,
        zorunlu_yeni: bool = False,
    ) -> int | None:
        """Bir müşteri SGK klasöründeki tüm belgeleri tek pakette işler (Tahakkuk + Hizmet + Pusula + Bordro)."""
        klasor = Path(klasor)
        with self._lock:
            watch_dirs = settings.watch_dirs()
            watch_dir = next((d for d in watch_dirs if d.resolve() in klasor.resolve().parents), watch_dirs[0])
            paket = sgk_paket_analiz(klasor, watch_dir=watch_dir)
            dosyalar = paket["dosyalar"]
            if not dosyalar:
                return None

            def _tum_dosyalari_kaydet(item_id: int | None, sonuc: str) -> None:
                for d in dosyalar:
                    try:
                        st = d["yol"].stat()
                        self._dosya_kaydet(d["yol"], st, d["sha256"], item_id, sonuc)
                    except OSError:
                        pass

            if not paket["tahakkuklar"]:
                _tum_dosyalari_kaydet(None, "SGK Tahakkuk Fişi bekleniyor")
                return None

            paket_sha = paket["paket_sha256"]
            if not mevcut_item_id and not zorunlu_yeni:
                ayni_sha = self.db.one("SELECT id FROM items WHERE sha256=? AND tur='TAHAKKUK'", (paket_sha,))
                if ayni_sha:
                    _tum_dosyalari_kaydet(ayni_sha["id"], "Mükerrer SGK paketi – mevcut kayıt")
                    return ayni_sha["id"]
                gonderilmis = self.db.one(
                    "SELECT id, zaman FROM history WHERE durum IN ('Gönderildi','WhatsApp Gönderildi') "
                    "AND sha256=? AND sha256<>''",
                    (paket_sha,),
                )
                if gonderilmis:
                    _tum_dosyalari_kaydet(None, f"Daha önce gönderildi ({gonderilmis['zaman'][:10]}) – tekrar atılmaz")
                    return None

            # Rehber eşleştirme
            vkn = paket.get("vkn") or ""
            m: Musteri | None = None
            u: list[dict] = []
            adaylar = self.rehber.bul_vkn(vkn) if vkn else []
            if len(adaylar) > 1:
                u.append(_u("KRITIK", f"VKN rehberde birden fazla kayıtla eşleşti ({len(adaylar)})"))
            if adaylar:
                m = adaylar[0]
            else:
                kk = (
                    self.rehber.bul_klasor(paket["klasor_adi"])
                    or self.rehber.bul_kisa_kod(paket["klasor_adi"])
                    or (self.rehber.bul_unvan(paket["unvan"], paket["klasor_adi"], esik=0.55) if paket.get("unvan") else [])
                )
                if kk:
                    m = kk[0]
                    unvan_ok = bool(paket.get("unvan")) and unvan_benzerligi(m.firma, paket["unvan"]) >= settings.float("UNVAN_ESIK", 0.5)
                    tckn_ve_isim_ok = bool(vkn) and len(vkn) == 11 and len(m.vkn) == 10 and unvan_ok
                    if tckn_ve_isim_ok:
                        u.append(_u("BILGI", f"TCKN ({vkn}) – isim/unvan üzerinden rehberdeki VKN ({m.vkn}) ile eşleşti"))
                    elif unvan_ok:
                        u.append(_u("BILGI", f"SGK paketi klasör/ünvan ({m.firma}) ile eşleşti"))
                    else:
                        u.append(_u("KRITIK", f"Yalnızca klasör/ünvan benzerliği ile eşleşti ({m.firma}); kontrol edin"))
                else:
                    if self.rehber.hata:
                        u.append(_u("ENGEL", self.rehber.hata))
                    u.append(_u("ENGEL", f"SGK klasöründeki müşteri ({paket['unvan'] or paket['klasor_adi']}) rehberde bulunamadı"))

            if m:
                for w in m.uyarilar:
                    if w.startswith("Pasif"):
                        u.append(_u("KRITIK", f"PASİF mükellef – gönderim engelli. Not: {m.not_ or '-'}"))
                    elif w.startswith("Ana mail"):
                        u.append(_u("ENGEL", w))
                    elif w.startswith("Bozuk CC"):
                        u.append(_u("KRITIK", w + " (bozuk adresler gönderime eklenmez)"))
                    elif not w.startswith("VKN Eksik"):
                        u.append(_u("BILGI", w))
                if m.emel_notu:
                    u.append(_u("BILGI", f"Personel notu: {m.not_ or m.firma}"))
                if m.not_ and "DIKKAT" in fold(m.not_) and m.aktif:
                    u.append(_u("KRITIK", f"Rehber notu: {m.not_}"))

            if not paket.get("vade"):
                u.append(_u("KRITIK", "SGK son ödeme tarihi (vade) hesaplanamadı"))

            # Tüm belgeleri arşivle ve ek listesi oluştur
            ekler_list = []
            for d in dosyalar:
                arsiv = self._arsivle(d["yol"], d["sha256"], d["ad"])
                ekler_list.append({"yol": str(arsiv), "ad": d["ad"], "tur": d["tur"]})

            vkn_etkin = (m.vkn if m and m.vkn else "") or vkn
            donem = paket.get("donem") or "SGK"
            prefix = "SGK_TAMAMLAMA" if ek_tamamlama else "TAHAKKUK"
            dup_key = f"{prefix}|{vkn_etkin}|SGK|{donem}|{paket['toplam_sgk_metin']}"

            hedef_id = mevcut_item_id
            if hedef_id is None and not zorunlu_yeni:
                # Aynı klasör veya VKN+dönem için henüz gönderilmemiş bekleyen SGK kaydı varsa güncelle
                bekleyen = self.db.one(
                    "SELECT id FROM items WHERE tur='TAHAKKUK' AND konu='SGK' "
                    "AND durum NOT IN ('Gönderildi','Reddedildi') "
                    "AND (kaynak_yol=? OR (vkn<>'' AND vkn=? AND donem=?)) ORDER BY id DESC LIMIT 1",
                    (str(klasor), vkn_etkin, donem),
                )
                if bekleyen:
                    hedef_id = bekleyen["id"]

            if not ek_tamamlama and not zorunlu_yeni:
                onceki = self.db.daha_once_gonderildi(dup_key, paket_sha)
                if onceki and onceki.get("item_id") != hedef_id:
                    if hedef_id is not None:
                        u.append(_u("KRITIK", f"MÜKERRER: Bu SGK paketi {onceki['zaman'][:16].replace('T', ' ')} tarihinde gönderilmiş"))
                    else:
                        _tum_dosyalari_kaydet(None, f"Daha önce gönderildi ({onceki['zaman'][:10]} – {onceki['ana_alici']}) – tekrar atılmaz")
                        return None

            karok_sgk = _karok_sgk_istisnasi_mi(m, vkn_etkin, m.firma if m else paket.get("unvan", ""), "SGK")
            if karok_sgk and m and m.cc:
                u.append(_u("BILGI", "İstisna: KAROK MAKİNA SGK maili yalnızca ana alıcıya (kadir.yure@karoc.com.tr) gider; CC çıkarıldı."))

            seviyeler = {x["seviye"] for x in u}
            seviye = "ENGEL" if "ENGEL" in seviyeler else "KRITIK" if "KRITIK" in seviyeler else \
                "BILGI" if "BILGI" in seviyeler else "OK"
            durum = {"ENGEL": "Engelli", "KRITIK": "Kontrol Gerekli"}.get(seviye, "Hazır")

            firma_adi = m.mail_firma_adi if m else (paket["unvan"] or paket["klasor_adi"])
            mail = sgk_mail_taslagi(paket, firma_adi, ek_tamamlama=ek_tamamlama)

            ilk_thk = paket["tahakkuklar"][0]
            ek_sayi = len(ekler_list) - 1
            dosya_gorunen = f"{ilk_thk['dosya_adi']} (+{ek_sayi} ek belge)" if ek_sayi > 0 else ilk_thk["dosya_adi"]

            kalem_dicts = [
                {
                    "kod": "SGK",
                    "ad": f"{t['kanun']} ({t['dosya_adi']})",
                    "tur": "SGK",
                    "matrah": fmt_money(t["spek"]),
                    "tahakkuk": fmt_money(t["toplam_prim"]),
                    "mahsup": "",
                    "odenecek": fmt_money(t["odenecek"]),
                    "vade": paket["vade"],
                }
                for t in paket["tahakkuklar"]
            ]
            parse_ozet = {
                "sgk_paket": True,
                "ek_tamamlama": ek_tamamlama,
                "dosya": {"klasor_adi": paket["klasor_adi"], "klasor_vkn": "", "dosya_vkn": "", "vkn": vkn_etkin, "konu": "SGK"},
                "kalemler": kalem_dicts,
                "pdf_unvan": paket.get("unvan") or "",
                "pdf_vkn": vkn,
                "donem_ham": donem,
                "toplam_pdf": paket["toplam_sgk_metin"],
            }
            kalem_ozet = " | ".join(
                f"{t['kanun']}: {fmt_money(t['odenecek'])} TL" for t in paket["tahakkuklar"]
            )
            item_data = {
                "tur": "TAHAKKUK",
                "dosya_adi": dosya_gorunen,
                "kaynak_yol": str(klasor),
                "ek_yol": ekler_list[0]["yol"],
                "ekler_json": json.dumps(ekler_list, ensure_ascii=False),
                "sha256": paket_sha,
                "parse_json": json.dumps(parse_ozet, ensure_ascii=False),
                "vkn": vkn_etkin,
                "firma_adi": m.firma if m else "",
                "pdf_unvan": paket.get("unvan") or "",
                "konu": "SGK",
                "ana_vergi": f"SGK ({len(paket['tahakkuklar'])} Tahakkuk, {len(ekler_list)} Belge)",
                "donem": donem,
                "kalem_ozet": kalem_ozet,
                "toplam": float(paket["toplam_sgk"]),
                "toplam_metin": paket["toplam_sgk_metin"],
                "vade": paket["vade"],
                "senaryo": mail["senaryo"],
                "ana_mail": m.ana_mail if m else "",
                "cc": "" if karok_sgk else (", ".join(m.cc) if m else ""),
                "ozel_not": m.not_ if m else "",
                "uyarilar_json": json.dumps(u, ensure_ascii=False),
                "seviye": seviye,
                "durum": durum,
                "mail_konu": mail["konu"],
                "mail_metin": mail["metin"],
                "mail_html": mail["html"],
                "dup_key": dup_key,
                "musteri_satir": m.satir if m else None,
            }

            if hedef_id is not None:
                self.db.item_guncelle(hedef_id, item_data)
                _tum_dosyalari_kaydet(hedef_id, durum)
                log.info("SGK paketi güncellendi #%s %s (%s belge) -> %s", hedef_id, paket["klasor_adi"], len(ekler_list), durum)
                return hedef_id

            item_data["onay"] = "BEKLE"
            new_id = self.db.item_ekle(item_data)
            _tum_dosyalari_kaydet(new_id, durum)
            log.info("SGK paketi kuyruğa eklendi #%s %s (%s belge) -> %s", new_id, paket["klasor_adi"], len(ekler_list), durum)
            return new_id

    def _dosya_kaydet(self, path: Path, st, sha: str, item_id: int | None, sonuc: str) -> None:
        self.db.x("INSERT OR REPLACE INTO files(path,size,mtime,sha256,processed_at,item_id,sonuc) "
                  "VALUES(?,?,?,?,?,?,?)",
                  (str(path), st.st_size, st.st_mtime, sha, now_iso(), item_id, sonuc), notify=False)

    def _arsivle(self, path: Path, sha: str, ek_adi: str | None = None) -> Path:
        """THK PDF'ini veri/arsiv/YYYY-MM altına kopyalar (kaynak silinse bile ek kaybolmaz)."""
        if not settings.bool("ARSIVE_KOPYALA"):
            return path
        hedef_dir = settings.path("DATA_DIR") / "arsiv" / datetime.now().strftime("%Y-%m")
        hedef_dir.mkdir(parents=True, exist_ok=True)
        ad = Path(ek_adi).name if ek_adi else path.name
        hedef = hedef_dir / f"{sha[:8]}_{ad}"
        if not hedef.exists():
            shutil.copy2(path, hedef)
        return hedef

    # ==================================================================
    # Değerlendirme (rehber eşleştirme + uyarılar + mail taslağı)
    # ==================================================================
    def degerlendir(self, p: ParseSonuc, ek_yol: str, sha: str, tur: str = "TAHAKKUK",
                    item_id: int | None = None) -> dict:
        u: list[dict] = []

        # ---- Ayrıştırma hataları ----
        for h in p.dosya.hatalar:
            u.append(_u("BILGI" if "standart formatta" in h else "KRITIK", h))
        for h in p.hatalar:
            sev = "BILGI" if "(bilgi)" in h else "KRITIK"
            u.append(_u(sev, h.replace(" (bilgi)", "")))

        # ---- VKN çapraz doğrulama (klasör adı VKN öncelikli) ----
        vkn_klasor = p.dosya.klasor_vkn
        vkn_dosya = p.dosya.dosya_vkn or p.dosya.vkn
        vkn_pdf = p.pdf_vkn

        if vkn_klasor and vkn_pdf and vkn_klasor != vkn_pdf and vkn_klasor.zfill(10) != vkn_pdf.zfill(10):
            u.append(_u("KRITIK", f"VKN çakışması: klasör adı {vkn_klasor} ≠ PDF {vkn_pdf}"))
        elif not vkn_klasor and vkn_dosya and vkn_pdf and vkn_dosya != vkn_pdf and vkn_dosya.zfill(10) != vkn_pdf.zfill(10):
            u.append(_u("KRITIK", f"VKN çakışması: dosya adı {vkn_dosya} ≠ PDF {vkn_pdf}"))

        if vkn_klasor:
            vkn = vkn_klasor
        else:
            vkn = vkn_pdf if (vkn_pdf and p.pdf_vkn_kesin) else (vkn_dosya or vkn_pdf)
        if not vkn and p.konu != "SGK":
            u.append(_u("KRITIK", "VKN/TCKN bulunamadı (klasör adı, dosya adı ve PDF)"))

        # ---- Rehber eşleştirme ----
        m: Musteri | None = None
        adaylar = self.rehber.bul_vkn(vkn) if vkn else []
        if not adaylar and vkn_pdf and vkn_pdf != vkn:
            adaylar = self.rehber.bul_vkn(vkn_pdf)
        if not adaylar and vkn_dosya and vkn_dosya != vkn:
            adaylar = self.rehber.bul_vkn(vkn_dosya)
        if len(adaylar) > 1:
            u.append(_u("KRITIK", f"VKN rehberde birden fazla kayıtla eşleşti ({len(adaylar)})"))
        if adaylar:
            m = adaylar[0]
        else:
            if self.rehber.hata:
                u.append(_u("ENGEL", self.rehber.hata))
            if vkn:
                u.append(_u("ENGEL", f"VKN {vkn} rehberde bulunamadı"))
            kk = self.rehber.bul_klasor(p.dosya.klasor_adi) or self.rehber.bul_kisa_kod(p.dosya.kisa_ad)
            if not kk and p.pdf_unvan:
                kk = self.rehber.bul_unvan(p.pdf_unvan, p.dosya.kisa_ad, esik=0.62 if p.konu == "SGK" else 0.72)
            if kk:
                m = kk[0]
                unvan_ok = (
                    bool(p.pdf_unvan)
                    and unvan_benzerligi(m.firma, p.pdf_unvan) >= settings.float("UNVAN_ESIK", 0.5)
                )
                sgk_ok = p.konu == "SGK" and unvan_ok
                tckn_ve_isim_ok = bool(vkn) and len(vkn) == 11 and len(m.vkn) == 10 and unvan_ok
                if sgk_ok:
                    u.append(_u("BILGI", f"SGK fişi kısa kod/isim ({m.kisa_kod}) ve PDF unvanı ile eşleşti"))
                elif tckn_ve_isim_ok:
                    u.append(_u("BILGI", f"TCKN ({vkn}) – isim/unvan üzerinden rehberdeki VKN ({m.vkn}) ile eşleşti"))
                else:
                    if not vkn and p.konu == "SGK":
                        u.append(_u("KRITIK", "VKN/TCKN bulunamadı (klasör adı, dosya adı ve PDF)"))
                    u.append(_u("KRITIK", f"Yalnızca kısa kod ile eşleşti ({m.kisa_kod}); VKN doğrulanamadı"
                                          + (" – rehberde VKN eksik" if not m.vkn else "")))
                # alıcı bilgisi var -> ENGEL'i KRITIK'e indir
                u = [x for x in u if not (x["seviye"] == "ENGEL" and "rehberde bulunamadı" in x["mesaj"])]
            elif not vkn and p.konu == "SGK":
                u.append(_u("ENGEL", f"SGK fişindeki müşteri ({p.pdf_unvan or p.dosya.kisa_ad or '-'}) rehberde bulunamadı"))

        if m:
            klasor_m = self.rehber.bul_klasor(p.dosya.klasor_adi)
            if klasor_m and all(km.satir != m.satir for km in klasor_m):
                u.append(_u("KRITIK", f"PDF farklı müşteri klasöründe: '{klasor_m[0].firma}' ≠ '{m.firma}'"))
            for w in m.uyarilar:
                if w.startswith("Pasif"):
                    u.append(_u("KRITIK", f"PASİF mükellef – gönderim engelli. Not: {m.not_ or '-'}"))
                elif w.startswith("Ana mail"):
                    u.append(_u("ENGEL", w))
                elif w.startswith("Bozuk CC"):
                    u.append(_u("KRITIK", w + " (bozuk adresler gönderime eklenmez)"))
                elif w.startswith("VKN Eksik"):
                    pass  # kısa kod eşleşmesinde zaten belirtildi
                else:
                    u.append(_u("BILGI", w))
            # Unvan / kısa kod uyumu
            if p.dosya.kisa_ad and m.kisa_kod and not kisa_kod_uyumu(m.kisa_kod, p.dosya.kisa_ad):
                sev = "KRITIK" if (not adaylar or p.dosya.standart) else "BILGI"
                u.append(_u(sev, f"Dosya kısa adı ({p.dosya.kisa_ad}) rehber kısa kodu ({m.kisa_kod}) ile uyuşmuyor"))
            if p.pdf_unvan:
                oran = unvan_benzerligi(m.firma, p.pdf_unvan)
                if oran < settings.float("UNVAN_ESIK", 0.5):
                    u.append(_u("KRITIK", f"Unvan uyuşmazlığı: PDF '{p.pdf_unvan}' ↔ rehber '{m.firma}' (%{oran*100:.0f})"))
            # KDV2 ayrımı
            if m.kdv2_isaretli and p.konu in ("KDV", "KDV1") and p.ana_vergi_kodu != "4017":
                u.append(_u("BILGI", "Mükellef rehberde KDV2 işaretli – bu dosya KDV1 (0015). KDV2 beyanını ayrıca kontrol edin."))
            if p.konu == "KDV2" and not m.kdv2_isaretli:
                u.append(_u("BILGI", "KDV2 dosyası – mükellef rehberde KDV2 işaretli değil"))
            if m.emel_notu:
                u.append(_u("BILGI", f"Personel notu: {m.not_ or m.firma}"))
            if m.not_ and "DIKKAT" in fold(m.not_) and m.aktif:
                u.append(_u("KRITIK", f"Rehber notu: {m.not_}"))

        # ---- Konu ↔ ana vergi kodu ----
        bek = KONU_BEKLENEN_KOD.get(p.dosya.konu)
        if bek and p.ana_vergi_kodu and p.ana_vergi_kodu not in bek:
            u.append(_u("KRITIK", f"Dosya konusu {p.dosya.konu} ama PDF ana vergi kodu {p.ana_vergi_kodu}"))

        # ---- Dönem ↔ dosya adı ----
        if p.dosya.donem_ay and p.donem_ay_bas:
            bit = p.donem_ay_bit or p.donem_ay_bas
            if not (p.donem_ay_bas <= p.dosya.donem_ay <= bit):
                u.append(_u("KRITIK", f"Dönem uyuşmazlığı: dosya adı {p.dosya.donem} ↔ PDF {p.donem_ham}"))

        # ---- Tutar ----
        toplam_d = parse_money(p.toplam)
        if toplam_d is None:
            u.append(_u("KRITIK", "Ödenecek tutar okunamadı"))
        if toplam_d and toplam_d > 0 and not p.vade:
            if p.konu == "SGK":
                u.append(_u("BILGI", "SGK tahakkuk fişinde vade tarihi yer almaz (genelde takip eden ay son günüdür)"))
            else:
                u.append(_u("KRITIK", "Son ödeme tarihi (VADESİ) okunamadı"))

        # ---- PDF eki ----
        if not ek_yol or not Path(ek_yol).exists():
            u.append(_u("ENGEL", "PDF eki bulunamadı"))

        # ---- Mükerrer ----
        konu = p.konu or ""
        donem = p.donem_metni
        vkn_etkin = vkn or (m.vkn if m else "")
        dup_key = f"{tur}|{vkn_etkin}|{konu}|{donem}|{p.toplam}"
        onceki = self.db.daha_once_gonderildi(dup_key, sha if tur == "TAHAKKUK" else "")
        if onceki and onceki.get("item_id") != item_id:
            u.append(_u("KRITIK", f"MÜKERRER: Bu tahakkuk {onceki['zaman'][:16].replace('T', ' ')} tarihinde "
                                  f"{onceki['ana_alici']} adresine gönderilmiş"))
        else:
            ayni = self.db.one("SELECT id FROM items WHERE dup_key=? AND durum NOT IN ('Reddedildi') "
                               "AND id<>? LIMIT 1", (dup_key, item_id or -1))
            if ayni:
                u.append(_u("KRITIK", f"Kuyrukta aynı VKN+Konu+Dönem+Tutar ile başka kayıt var (#{ayni['id']})"))

        karok_sgk = _karok_sgk_istisnasi_mi(m, vkn_etkin, m.firma if m else p.pdf_unvan, konu)
        if karok_sgk and m and m.cc:
            u.append(_u("BILGI", "İstisna: KAROK MAKİNA SGK maili yalnızca ana alıcıya (kadir.yure@karoc.com.tr) gider; CC çıkarıldı."))

        # ---- Seviye / durum ----
        seviyeler = {x["seviye"] for x in u}
        seviye = "ENGEL" if "ENGEL" in seviyeler else "KRITIK" if "KRITIK" in seviyeler else \
            "BILGI" if "BILGI" in seviyeler else "OK"
        durum = {"ENGEL": "Engelli", "KRITIK": "Kontrol Gerekli"}.get(seviye, "Hazır")

        firma_adi = m.mail_firma_adi if m else (p.pdf_unvan or p.dosya.kisa_ad)
        mail = composer.olustur(p, firma_adi, tur=tur, bugun=date.today())

        kalem_ozet = " | ".join(f"{k.kod} {k.tur}: {k.odenecek}" + (f" ({k.vade})" if k.vade else "")
                                for k in p.kalemler)
        return {
            "vkn": vkn_etkin,
            "firma_adi": m.firma if m else "",
            "pdf_unvan": p.pdf_unvan,
            "konu": konu,
            "ana_vergi": (f"{p.ana_vergi_kodu} - {p.ana_vergi_adi}".strip(" -") if p.ana_vergi_kodu else ""),
            "donem": donem,
            "kalem_ozet": kalem_ozet,
            "toplam": float(toplam_d) if toplam_d is not None else None,
            "toplam_metin": p.toplam,
            "vade": p.vade,
            "senaryo": mail["senaryo"],
            "ana_mail": m.ana_mail if m else "",
            "cc": "" if karok_sgk else (", ".join(m.cc) if m else ""),
            "ozel_not": m.not_ if m else "",
            "uyarilar_json": json.dumps(u, ensure_ascii=False),
            "seviye": seviye,
            "durum": durum,
            "mail_konu": mail["konu"],
            "mail_metin": mail["metin"],
            "mail_html": mail["html"],
            "dup_key": dup_key,
            "musteri_satir": m.satir if m else None,
        }

    # ==================================================================
    def yeniden_degerlendir(self, sadece_id: int | None = None) -> int:
        """Rehber değişince / Yenile'de gönderilmemiş kayıtları yeniden değerlendirir (Onay korunur)."""
        n = 0
        with self._lock:
            where = "durum NOT IN ('Gönderildi','Reddedildi')"
            args: tuple = ()
            if sadece_id:
                where += " AND id=?"
                args = (sadece_id,)
            for it in self.db.items(where, args):
                try:
                    pj = json.loads(it["parse_json"]) if it.get("parse_json") else {}
                    if pj.get("sgk_paket") and it.get("kaynak_yol") and Path(it["kaynak_yol"]).is_dir():
                        self.sgk_paketi_isle(
                            Path(it["kaynak_yol"]),
                            ek_tamamlama=bool(pj.get("ek_tamamlama")),
                            mevcut_item_id=it["id"],
                            zorunlu_yeni=True,
                        )
                        n += 1
                        continue
                    if it.get("tur") == "MANUEL" or not it.get("parse_json"):
                        data = self._degerlendir_manuel(it)
                    else:
                        if it.get("parse_json"):
                            p = ParseSonuc.from_dict(pj)
                            _sonlandir(p)
                        elif it.get("tur") == "TAHAKKUK" and it.get("kaynak_yol") and Path(it["kaynak_yol"]).exists():
                            p = parse_pdf(Path(it["kaynak_yol"]), watch_dir=settings.path("WATCH_DIR"))
                        else:
                            p = ParseSonuc.from_dict({})
                        data = self.degerlendir(p, it["ek_yol"], it["sha256"], tur=it["tur"], item_id=it["id"])
                        data["parse_json"] = json.dumps(p.to_dict(), ensure_ascii=False)
                    if it["durum"] in ("Hata", "Test Gönderildi") and data["durum"] == "Hazır":
                        data["durum"] = it["durum"]
                    self.db.item_guncelle(it["id"], data, notify=False)
                    n += 1
                except Exception:  # noqa: BLE001
                    log.exception("Yeniden değerlendirme hatası #%s", it["id"])
        self.db._changed()
        return n

    # ==================================================================
    # Vade hatırlatma (3 gün kala) & Son Gün Çağrısı
    # ==================================================================
    def hatirlatmalari_olustur(self, bugun: date | None = None) -> int:
        """
        Gönderilmiş, ödemeli tahakkuklar için:
        - Vadesi BUGÜN (kalan == 0) ise 'SON_GUN' türünde (ekte THK fişiyle) taslak açar.
        - Vadesine 1..HATIRLATMA_GUN (3) gün kalmışsa 'HATIRLATMA' türünde (ekte THK fişiyle) taslak açar.
        Henüz gönderilmemiş tahakkuklar ise Vade Hatırlatma listesinde doğrudan öne çıkarılır.
        """
        bugun = bugun or date.today()
        gun = settings.int("HATIRLATMA_GUN", 3)
        n = 0
        with self._lock:
            for it in self.db.items("tur='TAHAKKUK' AND durum='Gönderildi' AND toplam>0 AND vade<>''"):
                try:
                    vade = date.fromisoformat(it["vade"])
                except (TypeError, ValueError):
                    continue
                kalan = (vade - bugun).days
                if not (0 <= kalan <= gun):
                    continue
                hedef_tur = "SON_GUN" if kalan == 0 else "HATIRLATMA"
                if self.db.one("SELECT id FROM items WHERE tur=? AND parent_id=?", (hedef_tur, it["id"])):
                    continue
                p = ParseSonuc.from_dict(json.loads(it["parse_json"]))
                data = {
                    "tur": hedef_tur, "parent_id": it["id"], "dosya_adi": it["dosya_adi"],
                    "kaynak_yol": it["kaynak_yol"], "ek_yol": it["ek_yol"], "sha256": it["sha256"],
                    "parse_json": it["parse_json"], "onay": "BEKLE",
                }
                data.update(self.degerlendir(p, it["ek_yol"], it["sha256"], tur=hedef_tur))
                self.db.item_ekle(data)
                n += 1
                log.info("%s oluşturuldu: #%s (%s gün kaldı)", hedef_tur, it["id"], kalan)
        return n

    def son_gun_cagrisi_olustur(self, payload: dict, kaynak: str = "masaüstü", bugun: date | None = None) -> dict:
        """
        Vergi hatırlatmalarında TÜM aktif mükelleflere (veya yalnızca ödemeli THK fişi olanlara)
        toplu 'SON GÜN ÇAĞRISI' taslağı üretir.
        - Mükellefin ilgili dönem/konuda okunmuş ödemeli bir THK (Tahakkuk Fişi) kaydı varsa
          tutar ve vade bilgisiyle birlikte THK PDF fişini maile otomatik ek yapar.
        - Yoksa (kapsam='herkes' iken) mükellefin kendi ünvanıyla genel Son Gün Çağrısı hazırlar.
        """
        from .utils import ay_adi, ay_no

        bugun = bugun or date.today()
        vergi_turu = fold(str(payload.get("vergi_turu") or "").strip())
        donem_girilen = str(payload.get("donem") or "").strip()
        if donem_girilen:
            donem_txt = donem_girilen
        else:
            onceki_ay = 12 if bugun.month == 1 else bugun.month - 1
            onceki_yil = bugun.year - 1 if bugun.month == 1 else bugun.year
            donem_txt = f"{ay_adi(onceki_ay)} {onceki_yil}"
        vade_str = str(payload.get("vade") or "").strip() or bugun.isoformat()
        kapsam = str(payload.get("kapsam") or "herkes").strip().lower()
        hemen_onayla = bool(payload.get("hemen_onayla", True))

        hedef_ay = next((ay_no(t) for t in fold(donem_txt).split() if len(t) >= 4 and ay_no(t)), None)

        with self._lock:
            # İlgili dönem/vergi türü için okunmuş ödemeli THK kayıtlarını eşleştir
            thk_by_vkn: dict[str, dict] = {}
            thk_by_satir: dict[int, dict] = {}
            for t in self.db.items("tur='TAHAKKUK' AND durum<>'Reddedildi' AND toplam>0", order="id DESC"):
                if vergi_turu and fold(t.get("konu") or "") != vergi_turu:
                    continue
                if donem_girilen:
                    t_donem_f = fold(t.get("donem") or "")
                    t_ay = next((ay_no(tok) for tok in t_donem_f.split() if len(tok) >= 4 and ay_no(tok)), None)
                    if hedef_ay and t_ay:
                        if hedef_ay != t_ay:
                            continue
                    elif fold(donem_girilen) not in t_donem_f and t_donem_f not in fold(donem_girilen):
                        continue
                if t.get("vkn") and t["vkn"] not in thk_by_vkn:
                    thk_by_vkn[t["vkn"]] = t
                if t.get("musteri_satir") and t["musteri_satir"] not in thk_by_satir:
                    thk_by_satir[int(t["musteri_satir"])] = t

            olusan_ids: list[int] = []
            thk_ekli = 0
            genel = 0
            atlanan_mevcut = 0

            for m in self.rehber.musteriler:
                if not m.aktif:
                    continue
                thk = (thk_by_vkn.get(m.vkn) if m.vkn else None) or thk_by_satir.get(m.satir)
                if kapsam == "odemeli" and not thk:
                    continue

                konu_kod = (thk["konu"] if thk else (vergi_turu or "SON GÜN"))
                donem_kayit = (thk["donem"] if thk else donem_txt)

                # Aynı müşteri + konu + dönem için aktif bir SON_GUN taslağı zaten kuyruktaysa mükerrer açma
                mevcut = self.db.one(
                    "SELECT id FROM items WHERE tur='SON_GUN' AND durum NOT IN ('Gönderildi','Reddedildi') "
                    "AND konu=? AND donem=? AND ((vkn=? AND vkn<>'') OR musteri_satir=?)",
                    (konu_kod, donem_kayit, m.vkn or "", m.satir),
                )
                if mevcut:
                    atlanan_mevcut += 1
                    continue

                if thk and thk.get("ek_yol") and Path(thk["ek_yol"]).exists() and thk.get("parse_json"):
                    p = ParseSonuc.from_dict(json.loads(thk["parse_json"]))
                    kayit = {
                        "tur": "SON_GUN",
                        "parent_id": thk["id"],
                        "dosya_adi": thk["dosya_adi"],
                        "kaynak_yol": thk["kaynak_yol"],
                        "ek_yol": thk["ek_yol"],
                        "sha256": thk["sha256"],
                        "parse_json": thk["parse_json"],
                        "onay": "BEKLE",
                    }
                    kayit.update(self.degerlendir(p, thk["ek_yol"], thk["sha256"], tur="SON_GUN"))
                    if hemen_onayla and kayit["seviye"] in ("OK", "BILGI"):
                        kayit["onay"] = "EVET"
                        kayit["onay_zamani"] = now_iso()
                        kayit["onay_kaynak"] = kaynak
                    olusan_ids.append(self.db.item_ekle(kayit))
                    thk_ekli += 1
                else:
                    sb = composer.sablon_doldur(
                        "SON_GUN_CAGRISI",
                        m.mail_firma_adi,
                        donem=donem_txt,
                        vade=vade_str,
                        vergi_adi=vergi_turu,
                    )
                    kayit = {
                        "tur": "SON_GUN",
                        "dosya_adi": "(Ek Yok – Son Gün Vergi Çağrısı)",
                        "kaynak_yol": "",
                        "ek_yol": "",
                        "sha256": "",
                        "parse_json": "",
                        "vkn": m.vkn,
                        "firma_adi": m.firma,
                        "pdf_unvan": "",
                        "konu": sb["konu_kisa"],
                        "ana_vergi": sb["konu_kisa"],
                        "donem": donem_txt,
                        "kalem_ozet": f"Son Gün Çağrısı ({donem_txt})",
                        "toplam": 0.0,
                        "toplam_metin": "",
                        "vade": vade_str,
                        "senaryo": "ODEME_TEK",
                        "ana_mail": m.ana_mail,
                        "cc": ", ".join(m.cc),
                        "ozel_not": m.not_,
                        "mail_konu": sb["konu"],
                        "mail_metin": sb["metin"],
                        "mail_html": sb["html"],
                        "onay": "BEKLE",
                        "dup_key": f"SON_GUN|{m.vkn or m.satir}|{sb['konu_kisa']}|{donem_txt}|{vade_str}",
                        "musteri_satir": m.satir,
                    }
                    kayit.update(self._degerlendir_manuel(kayit))
                    if hemen_onayla and kayit["seviye"] in ("OK", "BILGI"):
                        kayit["onay"] = "EVET"
                        kayit["onay_zamani"] = now_iso()
                        kayit["onay_kaynak"] = kaynak
                    olusan_ids.append(self.db.item_ekle(kayit))
                    genel += 1

        parcalar = []
        if thk_ekli:
            parcalar.append(f"{thk_ekli} THK fişi ekli")
        if genel:
            parcalar.append(f"{genel} genel duyuru")
        detay = f" ({', '.join(parcalar)})" if parcalar else ""
        if atlanan_mevcut:
            detay += f" · {atlanan_mevcut} mükellefte zaten bekleyen çağrı vardı"
        return {
            "ok": True,
            "ids": olusan_ids,
            "thk_ekli": thk_ekli,
            "genel": genel,
            "atlanan_mevcut": atlanan_mevcut,
            "mesaj": f"{len(olusan_ids)} mükellef için Son Gün Çağrısı hazırlandı{detay}",
        }

    # ==================================================================
    # Onay işlemleri
    # ==================================================================
    def onay_ver(self, item_id: int, onay: str, zorla: bool = False, kaynak: str = "masaüstü") -> dict:
        onay = onay.upper()
        if onay not in ("EVET", "HAYIR", "BEKLE"):
            raise ValueError("Onay EVET / HAYIR / BEKLE olmalı")
        it = self.db.item(item_id)
        if not it:
            raise KeyError(item_id)
        if it["durum"] == "Gönderildi":
            raise ValueError("Gönderilmiş kayıt değiştirilemez")
        data = {"onay": onay, "zorla": 1 if (zorla and onay == "EVET") else 0,
                "onay_zamani": now_iso(), "onay_kaynak": kaynak}
        if onay == "HAYIR":
            data["durum"] = "Reddedildi"
        elif it["durum"] == "Reddedildi":
            self.db.item_guncelle(item_id, data, notify=False)
            self.yeniden_degerlendir(item_id)
            return self.db.item(item_id)
        self.db.item_guncelle(item_id, data)
        log.info("Onay #%s = %s%s (%s)", item_id, onay, " [ZORLA]" if data["zorla"] else "", kaynak)
        return self.db.item(item_id)

    # ==================================================================
    # Gmail tarzı manuel hatırlatma / taslak oluşturma & düzenleme
    # ==================================================================
    def _degerlendir_manuel(self, it: dict) -> dict:
        """MANUEL taslakta rehberden güncel mail/CC/uyarıları tazeler, kullanıcının yazdığı metni korur."""
        from .utils import is_valid_email, split_emails
        satir = it.get("musteri_satir")
        m = next((x for x in self.rehber.musteriler if x.satir == satir), None) if satir else None
        if not m and it.get("vkn"):
            aday = self.rehber.bul_vkn(it["vkn"])
            m = aday[0] if aday else None

        ana_mail = (m.ana_mail if (m and m.ana_mail) else (it.get("ana_mail") or "")).strip()
        cc_raw = (m.cc_ham if (m and m.cc_ham) else (it.get("cc") or "")).strip()
        cc_list, cc_bad = split_emails(cc_raw)

        u: list[dict] = []
        if m and not m.aktif:
            u.append(_u("KRITIK", f"PASİF mükellef – gönderim engelli. Not: {m.not_ or '-'}"))
        if not ana_mail:
            u.append(_u("ENGEL", "Ana mail boş (Müşteri Rehberi'nden veya alıcı kutusundan girin)"))
        elif not is_valid_email(ana_mail):
            u.append(_u("ENGEL", f"Ana mail geçersiz: {ana_mail}"))
        if cc_bad:
            u.append(_u("KRITIK", "Bozuk CC: " + ", ".join(cc_bad)))
        if m and m.emel_notu:
            u.append(_u("BILGI", f"Personel notu: {m.not_}"))

        karok_sgk = _karok_sgk_istisnasi_mi(m, m.vkn if m else it.get("vkn", ""), m.firma if m else it.get("firma_adi", ""), it.get("konu") or "")
        if karok_sgk and cc_list:
            cc_list = []
            u.append(_u("BILGI", "İstisna: KAROK MAKİNA SGK maili yalnızca ana alıcıya gider; CC çıkarıldı."))

        seviyeler = {x["seviye"] for x in u}
        seviye = "ENGEL" if "ENGEL" in seviyeler else "KRITIK" if "KRITIK" in seviyeler else "BILGI" if "BILGI" in seviyeler else "OK"
        durum = {"ENGEL": "Engelli", "KRITIK": "Kontrol Gerekli"}.get(seviye, "Hazır")
        return {
            "firma_adi": m.firma if m else it.get("firma_adi", ""),
            "vkn": m.vkn if (m and m.vkn) else it.get("vkn", ""),
            "ana_mail": ana_mail,
            "cc": ", ".join(cc_list),
            "ozel_not": m.not_ if m else it.get("ozel_not", ""),
            "uyarilar_json": json.dumps(u, ensure_ascii=False),
            "seviye": seviye,
            "durum": durum,
        }

    def manuel_olustur(self, payload: dict, kaynak: str = "masaüstü") -> list[int]:
        """
        Gmail tarzı 'Yeni Mail / Hatırlatma Oluştur' penceresinden bir veya birden fazla
        mükellef için seçilen şablonda (veya özel metinle) taslak satırı oluşturur.
        """
        from .utils import is_valid_email, split_emails
        satirlar = payload.get("satirlar") or []
        sablon_kod = str(payload.get("sablon_kod") or "KDV_TAHAKKUK")
        donem = str(payload.get("donem") or "").strip()
        tutar_str = str(payload.get("tutar") or "").strip()
        vade_str = str(payload.get("vade") or "").strip()     # yyyy-mm-dd
        ozel_konu = str(payload.get("konu") or "").strip()
        ozel_metin = str(payload.get("metin") or "").strip()
        manuel_alici = str(payload.get("ana_mail") or "").strip()
        manuel_cc = str(payload.get("cc") or "").strip()
        ek_dosya_adi = str(payload.get("ek_adi") or "").strip()
        ek_b64 = payload.get("ek_base64") or ""
        hemen_onayla = bool(payload.get("hemen_onayla", False))

        ek_yol_str = ""
        sha = ""
        if ek_b64 and ek_dosya_adi:
            import base64
            raw = base64.b64decode(ek_b64.split(",")[-1])
            hedef_dir = settings.path("DATA_DIR") / "arsiv" / datetime.now().strftime("%Y-%m")
            hedef_dir.mkdir(parents=True, exist_ok=True)
            safe_name = Path(ek_dosya_adi).name
            ek_path = hedef_dir / f"manuel_{int(datetime.now().timestamp())}_{safe_name}"
            ek_path.write_bytes(raw)
            ek_yol_str = str(ek_path)
            sha = sha256_file(ek_path)
        else:
            sb_meta = composer.sablon_doldur(sablon_kod, "Mükellefimiz")
            if sb_meta.get("varsayilan_ek"):
                kaynak_ek = Path(sb_meta["varsayilan_ek"])
                if kaynak_ek.exists():
                    hedef_dir = settings.path("DATA_DIR") / "arsiv" / datetime.now().strftime("%Y-%m")
                    hedef_dir.mkdir(parents=True, exist_ok=True)
                    ek_path = hedef_dir / f"manuel_{int(datetime.now().timestamp())}_{kaynak_ek.name}"
                    ek_path.write_bytes(kaynak_ek.read_bytes())
                    ek_yol_str = str(ek_path)
                    sha = sha256_file(ek_path)

        toplam_d = parse_money(tutar_str) if tutar_str else None
        toplam_fmt = fmt_money(toplam_d) if toplam_d is not None else tutar_str

        hedefler: list[Musteri | None] = []
        for s in satirlar:
            m = next((x for x in self.rehber.musteriler if x.satir == int(s)), None)
            if m:
                hedefler.append(m)
        if not hedefler:
            hedefler = [None]

        olusan_ids: list[int] = []
        coklu = len(hedefler) > 1
        with self._lock:
            for m in hedefler:
                firma_hitap = m.mail_firma_adi if m else (str(payload.get("firma_adi") or "Mükellefimiz").strip())
                sb = composer.sablon_doldur(sablon_kod, firma_hitap, donem=donem, tutar=toplam_fmt, vade=vade_str)
                # Tek mükellef seçiliyse kullanıcının kutuda düzenlediği konu/metni birebir kullan;
                # çoklu mükellef seçiliyse her mükellefin kendi ünvanıyla şablonu kişiselleştir (veya {firma} yer tutucusunu değiştir)
                if not coklu and ozel_konu:
                    son_konu = ozel_konu
                elif coklu and ozel_konu and "{firma}" in ozel_konu:
                    son_konu = ozel_konu.replace("{firma}", firma_hitap)
                else:
                    son_konu = sb["konu"]

                if not coklu and ozel_metin:
                    son_metin = ozel_metin
                elif coklu and ozel_metin and "{firma}" in ozel_metin:
                    son_metin = ozel_metin.replace("{firma}", firma_hitap)
                else:
                    son_metin = sb["metin"]

                ana = (manuel_alici if (not coklu and manuel_alici) else (m.ana_mail if m else manuel_alici)).strip()
                cc_kaynak = manuel_cc if (not coklu and manuel_cc) else (m.cc_ham if m else manuel_cc)
                cc_list, _ = split_emails(cc_kaynak)

                kayit = {
                    "tur": "MANUEL",
                    "dosya_adi": Path(ek_yol_str).name if ek_yol_str else "(Ek Yok – Bilgilendirme/Hatırlatma)",
                    "kaynak_yol": ek_yol_str,
                    "ek_yol": ek_yol_str,
                    "sha256": sha,
                    "parse_json": "",
                    "vkn": m.vkn if m else "",
                    "firma_adi": m.firma if m else firma_hitap,
                    "pdf_unvan": "",
                    "konu": sb["konu_kisa"],
                    "ana_vergi": sb["konu_kisa"],
                    "donem": donem or date.today().strftime("%m/%Y"),
                    "kalem_ozet": f"{sb['konu_kisa']}: {toplam_fmt}" if toplam_fmt else sb["konu_kisa"],
                    "toplam": float(toplam_d) if toplam_d is not None else 0.0,
                    "toplam_metin": toplam_fmt or "0,00",
                    "vade": vade_str,
                    "senaryo": "SIFIR" if not toplam_fmt or toplam_d == 0 else "ODEME_TEK",
                    "ana_mail": ana,
                    "cc": ", ".join(cc_list),
                    "ozel_not": m.not_ if m else "",
                    "mail_konu": son_konu,
                    "mail_metin": son_metin,
                    "mail_html": composer.metinden_html(son_metin),
                    "onay": "BEKLE",
                    "dup_key": f"MANUEL|{(m.vkn or f'S{m.satir}') if m else ''}|{ana}|{sb['konu_kisa']}|{donem}|{toplam_fmt}|{now_iso()}",
                    "musteri_satir": m.satir if m else None,
                }
                kayit.update(self._degerlendir_manuel(kayit))
                if hemen_onayla and kayit["seviye"] in ("OK", "BILGI"):
                    kayit["onay"] = "EVET"
                    kayit["onay_zamani"] = now_iso()
                    kayit["onay_kaynak"] = kaynak
                item_id = self.db.item_ekle(kayit)
                olusan_ids.append(item_id)
        return olusan_ids

    def taslak_duzenle(self, item_id: int, veri: dict) -> dict:
        """Seçili taslağın alıcı, CC, konu ve metin alanlarını Gmail gibi doğrudan günceller."""
        from .utils import is_valid_email, split_emails
        it = self.db.item(item_id)
        if not it:
            raise KeyError(item_id)
        if it["durum"] == "Gönderildi":
            raise ValueError("Gönderilmiş mail düzenlenemez")
        upd: dict = {}
        if "ana_mail" in veri:
            upd["ana_mail"] = str(veri["ana_mail"] or "").strip()
        if "cc" in veri:
            cc_l, _ = split_emails(str(veri["cc"] or ""))
            upd["cc"] = ", ".join(cc_l)
        if "mail_konu" in veri:
            upd["mail_konu"] = str(veri["mail_konu"] or "").strip()
        if "mail_metin" in veri:
            metin = str(veri["mail_metin"] or "")
            upd["mail_metin"] = metin
            upd["mail_html"] = composer.metinden_html(metin)
        self.db.item_guncelle(item_id, upd, notify=False)

        # Alıcı değiştiyse uyarı/durum bilgisini tazele (düzenlenen metni ezmeden!)
        guncel = self.db.item(item_id)
        ana = guncel["ana_mail"]
        mevcut_u = [u for u in guncel["uyarilar"] if not u["mesaj"].startswith("Ana mail")]
        if not ana:
            mevcut_u.insert(0, _u("ENGEL", "Ana mail boş"))
        elif not is_valid_email(ana):
            mevcut_u.insert(0, _u("ENGEL", f"Ana mail geçersiz: {ana}"))
        seviyeler = {x["seviye"] for x in mevcut_u}
        seviye = "ENGEL" if "ENGEL" in seviyeler else "KRITIK" if "KRITIK" in seviyeler else "BILGI" if "BILGI" in seviyeler else "OK"
        durum = {"ENGEL": "Engelli", "KRITIK": "Kontrol Gerekli"}.get(seviye, "Hazır")
        self.db.item_guncelle(item_id, {"uyarilar_json": json.dumps(mevcut_u, ensure_ascii=False),
                                       "seviye": seviye, "durum": durum})
        return self.db.item(item_id)


def gonderilebilir_mi(it: dict, test_modu: bool) -> tuple[bool, str]:
    """Kuyruk satırının gönderim kurallarına uygunluğu."""
    if it["onay"] != "EVET":
        return False, "Onay EVET değil"
    if it["durum"] in SON_DURUMLAR:
        return False, f"Durum: {it['durum']}"
    if it["seviye"] == "ENGEL":
        return False, "Engelleyici uyarı var"
    if it["seviye"] == "KRITIK" and not it["zorla"]:
        return False, "Kontrol gerekli – 'Uyarıya Rağmen Onayla' verilmedi"
    ek_zorunlu = it.get("tur") == "TAHAKKUK" or bool(it.get("parent_id"))
    ekler = ekler_listesi(it)
    if ek_zorunlu:
        if not ekler or any(not Path(e["yol"]).exists() for e in ekler):
            return False, "Ek belge (THK / SGK) bulunamadı"
    elif any(not Path(e["yol"]).exists() for e in ekler):
        return False, "Eklenen dosya bulunamadı"
    return True, ""


def vade_kalan(it: dict, bugun: date | None = None) -> int | None:
    try:
        return (date.fromisoformat(it["vade"]) - (bugun or date.today())).days
    except (TypeError, ValueError):
        return None
