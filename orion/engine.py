"""
Uygulama çekirdeği: bileşenleri bir araya getirir ve arka plan döngülerini çalıştırır.
"""
from __future__ import annotations

import logging
import logging.handlers
import socket
import threading
import time
from datetime import date

from .config import settings
from .db import DB
from .excel_sync import ExcelSync
from .mailer import Mailer
from .processor import Processor
from .rehber import Rehber
from .watcher import Watcher

log = logging.getLogger("orion")


def logging_kur() -> None:
    log_dir = settings.path("DATA_DIR") / "log"
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        fh = logging.handlers.RotatingFileHandler(log_dir / "orionmail.log", maxBytes=2_000_000,
                                                  backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        if getattr(__import__("sys"), "stderr", None) is not None:
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            root.addHandler(sh)


def lan_ip() -> str:
    """Bu bilgisayarın yerel ağ (Wi-Fi) IP adresi. Dışarıya paket gönderilmez."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        s.close()


class App:
    def __init__(self) -> None:
        data_dir = settings.path("DATA_DIR")
        data_dir.mkdir(parents=True, exist_ok=True)
        self.db = DB(data_dir / "orionmail.sqlite3")
        self.rehber = Rehber(settings.path("REHBER_XLSX"), settings.get("REHBER_SHEET"))
        self.processor = Processor(self.db, self.rehber)
        self.mailer = Mailer(self.db)
        self.excel = ExcelSync(self.db, self.processor)
        self.watcher = Watcher(self.db, self.processor)
        self._stop = threading.Event()
        self._son_hatirlatma_gunu: date | None = None

    def baslat(self) -> None:
        self.rehber.yukle_gerekirse()
        threading.Thread(target=self.watcher.calistir, daemon=True, name="watcher").start()
        threading.Thread(target=self._bakim_dongusu, daemon=True, name="bakim").start()

    def _ayar_tazele(self) -> bool:
        """Çalışma sırasında .env değiştiyse ayarları ve rehber/izleme yollarını canlı günceller."""
        eski_rehber = (self.rehber.path, self.rehber.sheet)
        settings.reload()
        yeni_rehber = (settings.path("REHBER_XLSX"), settings.get("REHBER_SHEET"))
        self.watcher.dir = settings.path("WATCH_DIR")
        self.watcher.recursive = settings.bool("WATCH_RECURSIVE")
        if yeni_rehber != eski_rehber:
            self.rehber.path, self.rehber.sheet = yeni_rehber
            self.rehber.mtime = None
            return True
        return False

    def _bakim_dongusu(self) -> None:
        """Rehber değişikliği, Excel senkronu ve günlük vade hatırlatma kontrolü."""
        sayac = 0
        while not self._stop.is_set():
            try:
                self._ayar_tazele()
                if self.rehber.yukle_gerekirse():
                    n = self.processor.yeniden_degerlendir()
                    log.info("Rehber değişti; %d kayıt yeniden değerlendirildi", n)
                # Vade hatırlatma: her saat başı ve gün değişiminde kontrol
                if sayac % 1200 == 0 or self._son_hatirlatma_gunu != date.today():
                    self._son_hatirlatma_gunu = date.today()
                    self.processor.hatirlatmalari_olustur()
                self.excel.dongu()
            except Exception:  # noqa: BLE001
                log.exception("Bakım döngüsü hatası")
            sayac += 1
            self._stop.wait(3)

    def yenile(self) -> dict:
        self._ayar_tazele()
        self.rehber.yukle()
        n = self.processor.yeniden_degerlendir()
        h = self.processor.hatirlatmalari_olustur()
        self.excel.dongu()
        return {"ok": True, "mesaj": f"Rehber yeniden yüklendi, {n} kayıt güncellendi, {h} yeni hatırlatma"}

    def durdur(self) -> None:
        self._stop.set()
        self.watcher.durdur()
