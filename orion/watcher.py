"""
Klasör izleyici
===============
Harici kütüphane gerektirmeyen yoklamalı (polling) izleyici. Windows'ta OneDrive / ağ
klasörlerinde de güvenilir çalışır. Dosya kopyalanırken yakalanmaması için boyutu iki
tarama boyunca sabit kalan ve okunabilen dosyalar işlenir.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from .config import settings
from .db import DB
from .processor import Processor
from .sgk_paket import sgk_klasoru_mu

log = logging.getLogger("orion.watcher")


class Watcher:
    def __init__(self, db: DB, processor: Processor) -> None:
        self.db = db
        self.processor = processor
        self.dirs = settings.watch_dirs()
        self.dir = self.dirs[0]
        self.recursive = settings.bool("WATCH_RECURSIVE")
        self.interval = max(1, settings.int("WATCH_INTERVAL_SECONDS", 2))
        self._bekleyen: dict[str, tuple[int, float]] = {}
        self._stop = threading.Event()
        self.son_tarama: str = ""
        self.hata: str = ""

    def _pdfler(self) -> list[Path]:
        self.dirs = settings.watch_dirs()
        self.dir = self.dirs[0]
        out: list[Path] = []
        for d in self.dirs:
            if not d.exists():
                d.mkdir(parents=True, exist_ok=True)
            it = d.rglob("*") if self.recursive else d.glob("*")
            for p in it:
                if not p.is_file() or p.name.startswith("~$"):
                    continue
                suf = p.suffix.lower()
                if suf == ".pdf" or (suf in (".xlsx", ".xls") and sgk_klasoru_mu(p) is not None):
                    out.append(p)
        return out

    def tara(self, hemen: bool = False) -> int:
        """Klasörü tarar; yeni/değişmiş PDF'leri işler. İşlenen dosya sayısını döner."""
        n = 0
        try:
            dosyalar = self._pdfler()
            self.hata = ""
        except OSError as e:
            self.hata = f"Klasör okunamadı: {e}"
            log.error(self.hata)
            return 0
        for p in dosyalar:
            try:
                st = p.stat()
            except OSError:
                continue
            key = str(p)
            kayit = self.db.one("SELECT size, mtime FROM files WHERE path=?", (key,))
            if kayit and kayit["size"] == st.st_size and abs(kayit["mtime"] - st.st_mtime) < 0.001:
                continue  # zaten işlendi
            imza = (st.st_size, st.st_mtime)
            if not hemen and self._bekleyen.get(key) != imza:
                self._bekleyen[key] = imza   # bir sonraki turda boyut aynıysa işlenecek
                continue
            if st.st_size == 0:
                continue
            try:
                with open(p, "rb"):
                    pass
            except (PermissionError, OSError):
                continue  # hâlâ yazılıyor
            self._bekleyen.pop(key, None)
            try:
                if self.processor.dosya_isle(p) is not None:
                    n += 1
            except Exception:  # noqa: BLE001
                log.exception("Dosya işlenemedi: %s", p)
        self.son_tarama = time.strftime("%H:%M:%S")
        return n

    def calistir(self) -> None:
        log.info("Klasör izleniyor: %s", self.dir)
        while not self._stop.is_set():
            self.tara()
            self._stop.wait(self.interval)

    def durdur(self) -> None:
        self._stop.set()
