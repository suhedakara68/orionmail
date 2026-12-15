"""
Müşteri rehberi okuyucu
=======================
Kaynak: Musteri_Rehberi_Birlesik_VKN.xlsx -> 'Musteri_Rehberi' sekmesi.
Sütunlar başlık adına göre bulunur (sıra değişse bile çalışır):
  Sıra | Vergi No / T.C. No | Müşteri / Firma Adı | Kısa Kod (Dosya Adı) | Ana Mail Adresi |
  CC Mail Adresleri | Özel Hitap / Kısa Not | Durum | Kontrol

Kurallar:
- VKN metin olarak okunur; baştaki sıfırlar korunur. Hücre sayı olarak saklanmışsa uyarı verilir.
- VKN boş kayıtlar "VKN Eksik / Kontrol Gerekli" işaretlenir ve ASLA VKN ile eşleşmez.
- Durum = Pasif kayıtlar için gönderim engellenir (kritik uyarı).
- Bozuk ana mail / CC adresleri işaretlenir.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field, asdict
from difflib import SequenceMatcher
from pathlib import Path

from .utils import fold, alnum, normalize_vkn, is_valid_email, split_emails

log = logging.getLogger("orion.rehber")

# Başlık eşleme: iç alan adı -> fold edilmiş başlıkta aranacak anahtar parçalar
_HEADER_KEYS = {
    "sira": ["SIRA"],
    "vkn": ["VERGI NO", "T.C", "TCKN", "VKN"],
    "firma": ["MUSTERI", "FIRMA"],
    "kisa_kod": ["KISA KOD"],
    "ana_mail": ["ANA MAIL", "ANA E-POSTA", "ANA EPOSTA"],
    "cc": ["CC"],
    "not_": ["HITAP", "NOT"],
    "telefon": ["TELEFON", "WHATSAPP", "CEP", "TEL"],
    "durum": ["DURUM"],
    "kontrol": ["KONTROL"],
}

# Unvan karşılaştırmasında anlamsız sayılan ekler
_STOP = {"LTD", "STI", "SIRKETI", "AS", "A", "S", "SAN", "TIC", "VE", "LIMITED", "ANONIM",
         "SANAYI", "TICARET", "INS", "INSAAT", "TUR", "TURIZM", "DIS", "IC", "PAZ", "PAZARLAMA",
         "SMM", "KDV", "KDV2", "ARAC", "KIRA", "IHR", "ITH", "ORTAKLIGI", "ADI", "ORTAKLIK"}


@dataclass
class Musteri:
    satir: int                # Excel satır numarası
    sira: str
    vkn: str
    firma: str
    kisa_kod: str
    ana_mail: str
    cc_ham: str
    not_: str
    durum: str
    telefon: str = ""
    cc: list[str] = field(default_factory=list)
    cc_bozuk: list[str] = field(default_factory=list)
    vkn_sayi_saklanmis: bool = False
    uyarilar: list[str] = field(default_factory=list)

    @property
    def aktif(self) -> bool:
        return fold(self.durum).strip() != "PASIF"

    @property
    def kdv2_isaretli(self) -> bool:
        f = fold(self.firma + " " + self.not_)
        return bool(re.search(r"KDV\s*2", f))

    @property
    def emel_notu(self) -> bool:
        return "EMEL" in fold(self.not_ + " " + self.firma)

    @property
    def mail_firma_adi(self) -> str:
        """Mailde kullanılacak ad: (KDV2), (araç kira kdv2) gibi iç notlar temizlenir; (SMM) korunur."""
        def repl(m: re.Match) -> str:
            ic = fold(m.group(1))
            return "" if re.search(r"KDV|ARAC|KIRA|DIKKAT|EMEL", ic) else m.group(0)
        return re.sub(r"\s+", " ", re.sub(r"\(([^)]*)\)", repl, self.firma)).strip()

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(aktif=self.aktif, kdv2_isaretli=self.kdv2_isaretli, emel_notu=self.emel_notu,
                 mail_firma_adi=self.mail_firma_adi)
        return d


class Rehber:
    """Excel rehberini bellekte tutar; dosya değişince otomatik yeniden yükler."""

    def __init__(self, path: Path, sheet: str) -> None:
        self.path = Path(path)
        self.sheet = sheet
        self.musteriler: list[Musteri] = []
        self.by_vkn: dict[str, list[Musteri]] = {}
        self.mtime: float | None = None
        self.hata: str = ""
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    def yukle_gerekirse(self) -> bool:
        """Dosya değişmişse yeniden yükler. Değişiklik olduysa True."""
        try:
            mt = self.path.stat().st_mtime
        except FileNotFoundError:
            if self.mtime is not None or not self.hata:
                self.hata = f"Rehber dosyası bulunamadı: {self.path}"
                self.musteriler, self.by_vkn, self.mtime = [], {}, None
                log.warning(self.hata)
                return True
            return False
        if mt == self.mtime:
            return False
        self.yukle()
        return True

    def yukle(self) -> None:
        import openpyxl
        with self._lock:
            try:
                wb = openpyxl.load_workbook(self.path, data_only=True, read_only=True)
            except PermissionError:
                self.hata = "Rehber dosyası başka bir program tarafından kilitli; tekrar denenecek"
                log.warning(self.hata)
                return
            except Exception as e:  # noqa: BLE001
                self.hata = f"Rehber okunamadı: {e}"
                log.exception(self.hata)
                return
            ws = wb[self.sheet] if self.sheet in wb.sheetnames else wb.worksheets[0]
            if self.sheet not in wb.sheetnames:
                log.warning("'%s' sekmesi yok, ilk sekme kullanılıyor: %s", self.sheet, ws.title)
            rows = list(ws.iter_rows(values_only=True))
            wb.close()

            # Başlık satırını bul (en az 3 dolu sütunu olan ve hem 'VERGI NO'/'VKN' hem 'MUSTERI'/'FIRMA' barındıran satır)
            hdr_idx, colmap = None, {}
            for i, row in enumerate(rows[:20]):
                folded = [fold(str(c or "")).strip() for c in row]
                non_empty = sum(1 for c in folded if c)
                if non_empty >= 3 and any("VERGI NO" in c or "VKN" in c for c in folded) and any("MUSTERI" in c or "FIRMA" in c for c in folded):
                    hdr_idx = i
                    for key, needles in _HEADER_KEYS.items():
                        for j, c in enumerate(folded):
                            if j in colmap.values():
                                continue
                            if any(n in c for n in needles):
                                # "CC" anahtarı 'ANA MAIL' ile çakışmasın
                                if key == "cc" and "ANA" in c:
                                    continue
                                colmap[key] = j
                                break
                    break
            if hdr_idx is None or "vkn" not in colmap or "firma" not in colmap:
                self.hata = "Rehberde başlık satırı (Vergi No / Müşteri Adı) bulunamadı"
                log.error(self.hata)
                return

            def cell(row, key):
                j = colmap.get(key)
                return row[j] if j is not None and j < len(row) else None

            musteriler: list[Musteri] = []
            for i, row in enumerate(rows[hdr_idx + 1:], start=hdr_idx + 2):
                firma = str(cell(row, "firma") or "").strip()
                vkn_raw = cell(row, "vkn")
                if not firma and not vkn_raw:
                    continue
                vkn, sayi = normalize_vkn(vkn_raw)
                sira = cell(row, "sira")
                sira_str = (
                    str(int(sira)) if isinstance(sira, (int, float))
                    else (str(sira).strip() if sira else str(len(musteriler) + 1))
                )
                m = Musteri(
                    satir=i,
                    sira=sira_str,
                    vkn=vkn, firma=firma,
                    kisa_kod=fold(str(cell(row, "kisa_kod") or "").strip()),
                    ana_mail=str(cell(row, "ana_mail") or "").strip(),
                    cc_ham=str(cell(row, "cc") or "").strip(),
                    not_=str(cell(row, "not_") or "").strip(),
                    telefon=str(cell(row, "telefon") or "").strip(),
                    durum=str(cell(row, "durum") or "Aktif").strip() or "Aktif",
                    vkn_sayi_saklanmis=sayi,
                )
                m.cc, m.cc_bozuk = split_emails(m.cc_ham)
                self._dogrula(m)
                musteriler.append(m)

            by_vkn: dict[str, list[Musteri]] = {}
            for m in musteriler:
                if m.vkn:
                    by_vkn.setdefault(m.vkn, []).append(m)
            for vkn, lst in by_vkn.items():
                if len(lst) > 1:
                    for m in lst:
                        m.uyarilar.append(f"Aynı VKN rehberde {len(lst)} kez var")

            self._colmap = dict(colmap)
            self.musteriler, self.by_vkn = musteriler, by_vkn
            self.mtime = self.path.stat().st_mtime
            self.hata = ""
            log.info("Rehber yüklendi: %d kayıt (%d VKN'li)", len(musteriler), len(by_vkn))

    def guncelle_satir(self, satir: int, veri: dict) -> Musteri:
        """
        Uygulama içinden (Müşteri Rehberi sekmesinden) mükellef bilgilerini günceller
        ve doğrudan Musteri_Rehberi_Birlesik_VKN.xlsx dosyasına metin ('@') formatını
        koruyarak kaydeder.
        """
        import os
        import tempfile
        import openpyxl

        with self._lock:
            hedef = next((m for m in self.musteriler if m.satir == satir), None)
            if not hedef:
                raise KeyError(f"Rehber satırı bulunamadı: {satir}")
            try:
                wb = openpyxl.load_workbook(self.path)
            except PermissionError as e:
                raise ValueError("Rehber Excel dosyası şu an açık! Kapatıp tekrar kaydedin.") from e

            ws = wb[self.sheet] if self.sheet in wb.sheetnames else wb.worksheets[0]
            cmap = getattr(self, "_colmap", {})

            def yaz(alan: str, val: str, metin_format: bool = False) -> None:
                if alan not in cmap:
                    return
                c = ws.cell(row=satir, column=cmap[alan] + 1)
                c.value = val if val != "" else None
                if metin_format:
                    c.number_format = "@"

            if "vkn" in veri:
                vkn_str = re.sub(r"\s", "", str(veri["vkn"] or "")).strip()
                yaz("vkn", vkn_str, metin_format=True)
            if "firma" in veri and str(veri["firma"]).strip():
                yaz("firma", str(veri["firma"]).strip())
            if "ana_mail" in veri:
                yaz("ana_mail", str(veri["ana_mail"] or "").strip())
            if "cc" in veri:
                yaz("cc", str(veri["cc"] or "").strip())
            if "not_" in veri:
                yaz("not_", str(veri["not_"] or "").strip())
            if "telefon" in veri:
                yaz("telefon", re.sub(r"\s+", "", str(veri["telefon"] or "")).strip(), metin_format=True)
            if "durum" in veri and str(veri["durum"]).strip():
                yaz("durum", str(veri["durum"]).strip())

            fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(self.path.parent))
            os.close(fd)
            try:
                wb.save(tmp)
                wb.close()
                os.replace(tmp, self.path)
            except PermissionError as e:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise ValueError("Rehber Excel dosyası başka bir programda açık; kapatıp tekrar deneyin.") from e

            self.yukle()
            yeni = next((m for m in self.musteriler if m.satir == satir), hedef)
            return yeni

    def musteri_ekle(self, veri: dict) -> Musteri:
        """Uygulama içinden yeni müşteri kaydı oluşturup Excel rehberinin sonuna ekler."""
        import os
        import tempfile
        import openpyxl

        firma = str(veri.get("firma") or "").strip()
        if not firma:
            raise ValueError("Müşteri / Firma adı zorunludur.")

        with self._lock:
            try:
                wb = openpyxl.load_workbook(self.path)
            except PermissionError as e:
                raise ValueError("Rehber Excel dosyası şu an açık! Kapatıp tekrar ekleyin.") from e

            ws = wb[self.sheet] if self.sheet in wb.sheetnames else wb.worksheets[0]
            cmap = getattr(self, "_colmap", {})
            yeni_satir = max((m.satir for m in self.musteriler), default=1) + 1

            def yaz(alan: str, val: str, metin_format: bool = False) -> None:
                if alan not in cmap:
                    return
                c = ws.cell(row=yeni_satir, column=cmap[alan] + 1)
                c.value = val if val != "" else None
                if metin_format:
                    c.number_format = "@"

            vkn_str = re.sub(r"\s", "", str(veri.get("vkn") or "")).strip()
            kisa_kod = fold(str(veri.get("kisa_kod") or "")).strip() or alnum(fold(firma))
            ana_mail = str(veri.get("ana_mail") or "").strip()
            cc_str = str(veri.get("cc") or "").strip()
            not_str = str(veri.get("not_") or "").strip()
            durum_str = str(veri.get("durum") or "Aktif").strip() or "Aktif"
            sira_str = str(len(self.musteriler) + 1)
            kontrol_str = "✅ Hazır" if (vkn_str and is_valid_email(ana_mail)) else "⚠️ Kontrol"

            yaz("sira", sira_str, metin_format=True)
            yaz("vkn", vkn_str, metin_format=True)
            yaz("firma", firma)
            yaz("kisa_kod", kisa_kod)
            yaz("ana_mail", ana_mail)
            yaz("cc", cc_str)
            yaz("not_", not_str)
            yaz("telefon", re.sub(r"\s+", "", str(veri.get("telefon") or "")).strip(), metin_format=True)
            yaz("durum", durum_str)
            yaz("kontrol", kontrol_str)

            fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(self.path.parent))
            os.close(fd)
            try:
                wb.save(tmp)
                wb.close()
                os.replace(tmp, self.path)
            except PermissionError as e:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise ValueError("Rehber Excel dosyası başka bir programda açık; kapatıp tekrar deneyin.") from e

            self.yukle()
            eklenen = next((m for m in self.musteriler if m.satir == yeni_satir), self.musteriler[-1])
            return eklenen

    def musteri_sil(self, satir: int) -> str:
        """Seçilen müşteriyi Excel rehberinden siler ve rehberi yeniler."""
        import os
        import tempfile
        import openpyxl

        with self._lock:
            hedef = next((m for m in self.musteriler if m.satir == satir), None)
            if not hedef:
                raise KeyError(f"Rehber satırı bulunamadı: {satir}")
            firma_ad = hedef.firma
            try:
                wb = openpyxl.load_workbook(self.path)
            except PermissionError as e:
                raise ValueError("Rehber Excel dosyası şu an açık! Kapatıp tekrar deneyin.") from e

            ws = wb[self.sheet] if self.sheet in wb.sheetnames else wb.worksheets[0]
            ws.delete_rows(satir, 1)

            fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(self.path.parent))
            os.close(fd)
            try:
                wb.save(tmp)
                wb.close()
                os.replace(tmp, self.path)
            except PermissionError as e:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise ValueError("Rehber Excel dosyası başka bir programda açık; kapatıp tekrar deneyin.") from e

            self.yukle()
            return firma_ad

    def excel_ice_aktar(self, raw_bytes: bytes) -> dict:
        """Yüklenen .xlsx rehber dosyasını doğrular, eskisini yedekler ve aktif rehber olarak yükler."""
        import os
        import shutil
        import tempfile
        import openpyxl
        from datetime import datetime

        if not raw_bytes:
            raise ValueError("Boş dosya yüklendi.")
        fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(self.path.parent))
        os.close(fd)
        try:
            Path(tmp).write_bytes(raw_bytes)
            wb = openpyxl.load_workbook(tmp, data_only=True, read_only=True)
            ws = wb[self.sheet] if self.sheet in wb.sheetnames else wb.worksheets[0]
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
            baslik_var = any(
                any("VERGI NO" in fold(str(c or "")) or "VKN" in fold(str(c or "")) for c in row)
                and any("MUSTERI" in fold(str(c or "")) or "FIRMA" in fold(str(c or "")) for c in row)
                for row in rows[:20]
            )
            if not baslik_var:
                raise ValueError("Excel dosyasında 'Vergi No / VKN' ve 'Müşteri / Firma' başlıkları bulunamadı.")
            if self.path.exists():
                yedek_dir = self.path.parent / "veri" / "arsiv"
                yedek_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.path, yedek_dir / f"rehber_yedek_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
            os.replace(tmp, self.path)
        except Exception:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        self.yukle()
        return self.ozet()

    @staticmethod
    def _dogrula(m: Musteri) -> None:
        if not m.vkn:
            m.uyarilar.append("VKN Eksik / Kontrol Gerekli")
        elif not re.fullmatch(r"\d{10,11}", m.vkn):
            m.uyarilar.append(f"VKN/TCKN formatı hatalı ({m.vkn})")
        if m.vkn_sayi_saklanmis:
            m.uyarilar.append("VKN Excel'de sayı olarak saklanmış (metin '@' olmalı; baştaki 0 kaybolmuş olabilir)")
        if not m.aktif:
            m.uyarilar.append("Pasif kayıt – gönderim engelli")
        if not m.ana_mail:
            m.uyarilar.append("Ana mail boş")
        elif not is_valid_email(m.ana_mail):
            m.uyarilar.append(f"Ana mail geçersiz: {m.ana_mail}")
        if m.cc_bozuk:
            m.uyarilar.append("Bozuk CC: " + ", ".join(m.cc_bozuk))

    # ------------------------------------------------------------------
    def bul_vkn(self, vkn: str) -> list[Musteri]:
        if not vkn:
            return []
        with self._lock:
            r = self.by_vkn.get(vkn)
            if r:
                return r
            # 9 haneli gibi sıfırı düşmüş dosya adı VKN'leri için yedek kontrol
            if vkn.isdigit() and len(vkn) < 10:
                return self.by_vkn.get(vkn.zfill(10), [])
            return []

    def bul_kisa_kod(self, kisa: str) -> list[Musteri]:
        if not kisa:
            return []
        k = alnum(kisa)
        with self._lock:
            return [m for m in self.musteriler if m.kisa_kod and alnum(m.kisa_kod) == k]

    def bul_klasor(self, klasor_yolu: str) -> list[Musteri]:
        """Klasör yolundaki parçalardan (içten dışa) firma adıyla birebir eşleşen kaydı bulur."""
        if not klasor_yolu:
            return []
        parcalar = [p.strip() for p in re.split(r"[/\\]+", klasor_yolu) if p.strip()]
        with self._lock:
            for seg in reversed(parcalar):
                sk = alnum(seg)
                if not sk:
                    continue
                hit = [m for m in self.musteriler if alnum(m.firma) == sk]
                if hit:
                    return hit
        return []

    def bul_unvan(self, pdf_unvan: str, kisa_ad: str = "", esik: float = 0.62) -> list[Musteri]:
        """VKN'siz SGK fişlerinde PDF unvanı (+ opsiyonel kısa kod) ile en yüksek tekil eşleşmeyi bulur."""
        if not pdf_unvan:
            return []
        with self._lock:
            skorlar: list[tuple[float, Musteri]] = []
            for m in self.musteriler:
                s = unvan_benzerligi(m.firma, pdf_unvan)
                if kisa_ad and kisa_kod_uyumu(m.kisa_kod, kisa_ad):
                    s = min(1.0, s + 0.15)
                if s >= esik:
                    skorlar.append((s, m))
            if not skorlar:
                return []
            skorlar.sort(key=lambda x: x[0], reverse=True)
            en_iyi = skorlar[0][0]
            if len(skorlar) > 1 and (en_iyi - skorlar[1][0]) < 0.10:
                return []
            return [skorlar[0][1]]

    def ozet(self) -> dict:
        with self._lock:
            return {
                "toplam": len(self.musteriler),
                "vkn_eksik": sum(1 for m in self.musteriler if not m.vkn),
                "pasif": sum(1 for m in self.musteriler if not m.aktif),
                "uyarili": sum(1 for m in self.musteriler if m.uyarilar),
                "hata": self.hata,
                "dosya": str(self.path),
            }


# ----------------------------------------------------------------------
# Benzerlik yardımcıları
# ----------------------------------------------------------------------
def _tokens(s: str) -> list[str]:
    s = re.sub(r"\([^)]*\)", " ", fold(s).replace("'", ""))
    return [t for t in re.split(r"[^A-Z0-9]+", s) if t and t not in _STOP and len(t) > 1]


def unvan_benzerligi(rehber_adi: str, pdf_unvan: str) -> float:
    """0..1 arası. Rehberdeki anlamlı kelimelerin PDF ünvanında geçme oranı (+ dizi benzerliği)."""
    if not rehber_adi or not pdf_unvan:
        return 1.0
    a, b = _tokens(rehber_adi), _tokens(pdf_unvan)
    sa, sb = alnum(re.sub(r"\([^)]*\)", "", rehber_adi)), alnum(pdf_unvan)
    if sa and sa in sb:
        return 1.0
    if not a:
        return SequenceMatcher(None, sa, sb).ratio()
    hit = 0
    for t in a:
        if t in b or any((len(t) >= 4 and (x.startswith(t) or t.startswith(x)) and len(x) >= 4) for x in b):
            hit += 1
    return max(hit / len(a), SequenceMatcher(None, sa, sb).ratio())


def _temiz_kisa(s: str) -> str:
    k = alnum(s)
    return re.sub(r"^(?:TASFHAL|TASFIYEHALINDE|TH)(?=[A-Z]{3,})", "", k)


def kisa_kod_uyumu(rehber_kod: str, dosya_kisa: str) -> bool:
    if not rehber_kod or not dosya_kisa:
        return True
    a, b = _temiz_kisa(rehber_kod), _temiz_kisa(dosya_kisa)
    return a == b or (bool(a) and bool(b) and (a in b or b in a or SequenceMatcher(None, a, b).ratio() >= 0.75))
