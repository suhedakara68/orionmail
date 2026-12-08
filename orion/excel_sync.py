"""
Excel senkronizasyonu
=====================
- onay_kuyrugu.xlsx   : SQLite -> Excel (otomatik), Excel 'Onay' / 'Uyarıya Rağmen' sütunları -> SQLite
- gonderim_gecmisi.xlsx: SQLite -> Excel (geçmiş yalnızca eklenir; Excel'den geri okunmaz)

Çakışma kuralı: Excel'den yalnızca, son dışa aktarımdan bu yana Excel'de DEĞİŞTİRİLMİŞ
Onay hücreleri içe alınır. Böylece telefondan verilen yeni bir onay, eski bir Excel
kopyası tarafından ezilmez. Excel dosyası açıkken (kilitliyken) yazma ertelenir.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

from .config import settings
from .db import DB
from .pdf_parser import ParseSonuc
from .processor import Processor
from .utils import fmt_date

log = logging.getLogger("orion.excel")

KUYRUK_KOLONLAR = [
    ("ID", "id", 6), ("Tür", "tur", 12), ("Eklenme", "created_at", 17), ("Dosya Adı", "dosya_adi", 38),
    ("VKN/TCKN", "vkn", 13), ("Rehberdeki Firma Adı", "firma_adi", 30), ("PDF Ünvan", "pdf_unvan", 28),
    ("Konu / Ana Vergi", "_konu", 26), ("Dönem", "donem", 14), ("Kalem Detayı", "_kalem", 48),
    ("Toplam Tutar (TL)", "toplam", 15), ("Son Ödeme (VADESİ)", "_vade", 13), ("Ana Mail", "ana_mail", 28),
    ("CC Mailleri", "cc", 30), ("Özel Not", "ozel_not", 26), ("Uyarılar", "_uyari", 50),
    ("Durum", "durum", 15), ("Senaryo", "senaryo", 14), ("Mail Konusu", "mail_konu", 50),
    ("Mail Metni", "mail_metin", 60), ("PDF Ek Dosya Yolu", "ek_yol", 50),
    ("Onay", "onay", 9), ("Uyarıya Rağmen Onay", "_zorla", 12),
]
GECMIS_KOLONLAR = [
    ("Zaman", "zaman", 19), ("Kuyruk ID", "item_id", 9), ("Tür", "tur", 12), ("VKN/TCKN", "vkn", 13),
    ("Müşteri", "musteri", 30), ("Konu", "konu", 10), ("Dönem", "donem", 14), ("Tutar (TL)", "tutar", 14),
    ("Ana Alıcı", "ana_alici", 28), ("CC", "cc", 34), ("Dosya Adı", "dosya", 38), ("Ek", "ek", 40),
    ("Durum", "durum", 15), ("Hata", "hata", 40), ("Mail Konusu", "mail_konu", 50), ("Message-ID", "message_id", 30),
]


class ExcelSync:
    def __init__(self, db: DB, processor: Processor) -> None:
        self.db = db
        self.processor = processor
        self.kuyruk_path = settings.path("ONAY_KUYRUGU_XLSX")
        self.gecmis_path = settings.path("GONDERIM_GECMISI_XLSX")
        self._son_yazilan_mtime: float | None = None
        self._son_onaylar: dict[int, tuple[str, int]] = {}
        self._yazilan_versiyon = -1
        self.durum = ""
        self._lock = threading.Lock()
        snap = db.ayar("excel_onay_snapshot")
        if snap:
            self._son_onaylar = {int(k): tuple(v) for k, v in json.loads(snap).items()}
        mt = db.ayar("excel_kuyruk_mtime")
        self._son_yazilan_mtime = float(mt) if mt else None

    # ------------------------------------------------------------------
    def dongu(self) -> None:
        """Her birkaç saniyede: Excel'deki değişiklikleri içe al, DB değiştiyse dışa aktar."""
        with self._lock:
            try:
                self.ice_al()
            except Exception as e:  # noqa: BLE001
                log.warning("Excel içe alma hatası: %s", e)
            if self.db.version != self._yazilan_versiyon:
                v = self.db.version
                ok1 = self._yaz_kuyruk()
                ok2 = self._yaz_gecmis()
                if ok1 and ok2:
                    self._yazilan_versiyon = v
                    self.durum = ""

    # ------------------------------------------------------------------
    def ice_al(self) -> int:
        p = self.kuyruk_path
        if not p.exists():
            return 0
        mt = p.stat().st_mtime
        if self._son_yazilan_mtime is not None and abs(mt - self._son_yazilan_mtime) < 0.001:
            return 0
        import openpyxl
        try:
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        except PermissionError:
            return 0
        ws = wb["Onay_Kuyrugu"] if "Onay_Kuyrugu" in wb.sheetnames else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not rows:
            return 0
        hdr = [str(c or "").strip() for c in rows[0]]
        try:
            i_id, i_onay = hdr.index("ID"), hdr.index("Onay")
        except ValueError:
            log.warning("onay_kuyrugu.xlsx başlıkları değişmiş; içe alma atlandı")
            return 0
        i_z = hdr.index("Uyarıya Rağmen Onay") if "Uyarıya Rağmen Onay" in hdr else None
        n = 0
        for r in rows[1:]:
            try:
                item_id = int(r[i_id])
            except (TypeError, ValueError):
                continue
            onay = str(r[i_onay] or "BEKLE").strip().upper()
            if onay not in ("EVET", "HAYIR", "BEKLE"):
                continue
            zorla = 1 if i_z is not None and str(r[i_z] or "").strip().upper() in ("EVET", "1", "X") else 0
            onceki = self._son_onaylar.get(item_id)
            if onceki is not None and onceki == (onay, zorla):
                continue  # Excel'de bu satır değiştirilmemiş
            it = self.db.item(item_id)
            if not it or it["durum"] == "Gönderildi":
                continue
            if (it["onay"], it["zorla"]) != (onay, zorla):
                try:
                    self.processor.onay_ver(item_id, onay, bool(zorla), kaynak="excel")
                    n += 1
                except Exception as e:  # noqa: BLE001
                    log.warning("Excel onayı uygulanamadı #%s: %s", item_id, e)
        self._son_yazilan_mtime = mt
        if n:
            log.info("Excel'den %d onay değişikliği içe alındı", n)
        return n

    # ------------------------------------------------------------------
    @staticmethod
    def _stil(ws, kolonlar, header_fill="1D1D1F"):
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        for j, (_, _, w) in enumerate(kolonlar, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
            c = ws.cell(row=1, column=j)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=header_fill)
            c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        ws.row_dimensions[1].height = 30

    def _kaydet(self, wb, path: Path) -> bool:
        """Geçici dosyaya yazıp atomik olarak değiştirir. Excel'de açıksa False."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(path.parent))
        os.close(fd)
        try:
            wb.save(tmp)
            os.replace(tmp, path)
            return True
        except PermissionError:
            self.durum = f"{path.name} Excel'de açık – kapatıldığında senkronize edilecek"
            return False
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _yaz_kuyruk(self) -> bool:
        import openpyxl
        from openpyxl.styles import PatternFill, Alignment
        from openpyxl.worksheet.datavalidation import DataValidation
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Onay_Kuyrugu"
        ws.append([k[0] for k in KUYRUK_KOLONLAR])
        renk = {"Hazır": "E8F5E9", "Kontrol Gerekli": "FFF4E5", "Engelli": "FDECEA", "Hata": "FDECEA",
                "Gönderildi": "E8F0FE", "Test Gönderildi": "F3E8FD", "Reddedildi": "EEEEEE"}
        items = self.db.items(order="id ASC")
        snapshot = {}
        for it in items:
            row = []
            for _, key, _w in KUYRUK_KOLONLAR:
                if key == "_konu":
                    v = " / ".join(x for x in [it["konu"], it["ana_vergi"]] if x)
                elif key == "_kalem":
                    v = (it["kalem_ozet"] or "").replace(" | ", "\n")
                elif key == "_vade":
                    v = fmt_date(it["vade"])
                elif key == "_uyari":
                    v = "\n".join(f"[{u['seviye']}] {u['mesaj']}" for u in it["uyarilar"])
                elif key == "_zorla":
                    v = "EVET" if it["zorla"] else ""
                else:
                    v = it.get(key)
                row.append(v)
            ws.append(row)
            snapshot[it["id"]] = (it["onay"], int(it["zorla"]))
            r = ws.max_row
            fill = renk.get(it["durum"])
            if fill:
                ws.cell(row=r, column=17).fill = PatternFill("solid", fgColor=fill)
            ws.cell(row=r, column=5).number_format = "@"          # VKN metin
            ws.cell(row=r, column=11).number_format = "#,##0.00"
            for col in (10, 16, 20):
                ws.cell(row=r, column=col).alignment = Alignment(wrap_text=True, vertical="top")
        self._stil(ws, KUYRUK_KOLONLAR, "007AFF")
        dv = DataValidation(type="list", formula1='"EVET,HAYIR,BEKLE"', allow_blank=False)
        dv2 = DataValidation(type="list", formula1='"EVET,"', allow_blank=True)
        ws.add_data_validation(dv)
        ws.add_data_validation(dv2)
        n = max(2, ws.max_row)
        dv.add(f"V2:V{n + 500}")
        dv2.add(f"W2:W{n + 500}")

        # Açıklama sekmesi
        info = wb.create_sheet("Aciklama")
        for line in [
            "Bu dosya OrionMail tarafından otomatik üretilir.",
            "Yalnızca 'Onay' (EVET / HAYIR / BEKLE) ve 'Uyarıya Rağmen Onay' (EVET) sütunlarını değiştirin.",
            "Kaydedip kapattığınızda değişiklikler uygulamaya otomatik aktarılır.",
            "Durum 'Kontrol Gerekli' olan satırlar ancak 'Uyarıya Rağmen Onay = EVET' ile gönderilir.",
            "Durum 'Engelli' satırlar (mail yok / geçersiz / PDF eki yok) hiçbir koşulda gönderilmez.",
            "Dosya Excel'de açıkken uygulama yazamaz; kapatınca senkronize olur.",
        ]:
            info.append([line])
        info.column_dimensions["A"].width = 110

        if self._kaydet(wb, self.kuyruk_path):
            self._son_yazilan_mtime = self.kuyruk_path.stat().st_mtime
            self._son_onaylar = snapshot
            self.db.ayar_yaz_sessiz("excel_kuyruk_mtime", str(self._son_yazilan_mtime))
            self.db.ayar_yaz_sessiz("excel_onay_snapshot", json.dumps(snapshot))
            return True
        return False

    def _yaz_gecmis(self) -> bool:
        import openpyxl
        from openpyxl.styles import PatternFill
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Gonderim_Gecmisi"
        ws.append([k[0] for k in GECMIS_KOLONLAR])
        renk = {"Gönderildi": "E8F5E9", "Hata": "FDECEA", "Test Gönderimi": "F3E8FD"}
        for h in self.db.q("SELECT * FROM history ORDER BY id ASC"):
            ws.append([h.get(k) for _, k, _ in GECMIS_KOLONLAR])
            r = ws.max_row
            ws.cell(row=r, column=4).number_format = "@"
            if renk.get(h["durum"]):
                ws.cell(row=r, column=13).fill = PatternFill("solid", fgColor=renk[h["durum"]])
        self._stil(ws, GECMIS_KOLONLAR, "34C759")
        return self._kaydet(wb, self.gecmis_path)
