"""
SQLite veri katmanı (kurulumsuz, ücretsiz)
==========================================
Masaüstü ve telefondan gelen onay işlemleri tek bir kilit altında, WAL modunda
saklanır -> çakışmasız ve hızlı. Excel dosyaları (onay_kuyrugu / gonderim_gecmisi)
bu veritabanından üretilir ve Onay sütunu Excel'den geri okunur (excel_sync.py).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .utils import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tur             TEXT NOT NULL DEFAULT 'TAHAKKUK',   -- TAHAKKUK | HATIRLATMA
    parent_id       INTEGER,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    dosya_adi       TEXT,
    kaynak_yol      TEXT,
    ek_yol          TEXT,
    sha256          TEXT,
    parse_json      TEXT,
    vkn             TEXT,
    firma_adi       TEXT,
    pdf_unvan       TEXT,
    konu            TEXT,
    ana_vergi       TEXT,
    donem           TEXT,
    kalem_ozet      TEXT,
    toplam          REAL,
    toplam_metin    TEXT,
    vade            TEXT,
    senaryo         TEXT,
    ana_mail        TEXT,
    cc              TEXT,
    ozel_not        TEXT,
    uyarilar_json   TEXT,
    seviye          TEXT,          -- OK | BILGI | KRITIK | ENGEL
    durum           TEXT,          -- Hazır | Kontrol Gerekli | Engelli | Gönderildi | Test Gönderildi | Hata | Reddedildi
    mail_konu       TEXT,
    mail_metin      TEXT,
    mail_html       TEXT,
    onay            TEXT NOT NULL DEFAULT 'BEKLE',  -- EVET | HAYIR | BEKLE
    zorla           INTEGER NOT NULL DEFAULT 0,     -- kritik uyarıya rağmen onay
    onay_zamani     TEXT,
    onay_kaynak     TEXT,
    gonderim_zamani TEXT,
    hata            TEXT,
    dup_key         TEXT,
    musteri_satir   INTEGER
);
CREATE INDEX IF NOT EXISTS ix_items_sha ON items(sha256);
CREATE INDEX IF NOT EXISTS ix_items_dup ON items(dup_key);

CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    zaman       TEXT NOT NULL,
    item_id     INTEGER,
    tur         TEXT,
    vkn         TEXT,
    musteri     TEXT,
    konu        TEXT,
    donem       TEXT,
    tutar       TEXT,
    ana_alici   TEXT,
    cc          TEXT,
    dosya       TEXT,
    ek          TEXT,
    durum       TEXT,     -- Gönderildi | Hata | Test Gönderimi
    hata        TEXT,
    mail_konu   TEXT,
    message_id  TEXT,
    dup_key     TEXT,
    sha256      TEXT
);
CREATE INDEX IF NOT EXISTS ix_hist_dup ON history(dup_key);
CREATE INDEX IF NOT EXISTS ix_hist_sha ON history(sha256);

CREATE TABLE IF NOT EXISTS files (
    path        TEXT PRIMARY KEY,
    size        INTEGER,
    mtime       REAL,
    sha256      TEXT,
    processed_at TEXT,
    item_id     INTEGER,
    sonuc       TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


class DB:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        self.version = 0  # her değişiklikte artar -> Excel senkronu / UI yenileme
        self._listeners: list = []

    # ---------------- genel ----------------
    def on_change(self, fn) -> None:
        self._listeners.append(fn)

    def _changed(self) -> None:
        self.version += 1
        for fn in self._listeners:
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass

    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        r = self.q(sql, args)
        return r[0] if r else None

    def x(self, sql: str, args: tuple = (), notify: bool = True) -> int:
        with self._lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
        if notify:
            self._changed()
        return cur.lastrowid

    # ---------------- items ----------------
    def item_ekle(self, data: dict[str, Any]) -> int:
        data = dict(data)
        data.setdefault("created_at", now_iso())
        data["updated_at"] = now_iso()
        cols = ",".join(data)
        qs = ",".join("?" for _ in data)
        return self.x(f"INSERT INTO items ({cols}) VALUES ({qs})", tuple(data.values()))

    def item_guncelle(self, item_id: int, data: dict[str, Any], notify: bool = True) -> None:
        if not data:
            return
        data = dict(data)
        data["updated_at"] = now_iso()
        sets = ",".join(f"{k}=?" for k in data)
        self.x(f"UPDATE items SET {sets} WHERE id=?", (*data.values(), item_id), notify=notify)

    def item(self, item_id: int) -> dict | None:
        r = self.one("SELECT * FROM items WHERE id=?", (item_id,))
        if r:
            r["uyarilar"] = json.loads(r.get("uyarilar_json") or "[]")
        return r

    def items(self, where: str = "1=1", args: tuple = (), order: str = "id DESC") -> list[dict]:
        rows = self.q(f"SELECT * FROM items WHERE {where} ORDER BY {order}", args)
        for r in rows:
            r["uyarilar"] = json.loads(r.get("uyarilar_json") or "[]")
        return rows

    # ---------------- history ----------------
    def gecmis_ekle(self, data: dict[str, Any]) -> int:
        data = dict(data)
        data.setdefault("zaman", now_iso())
        cols = ",".join(data)
        qs = ",".join("?" for _ in data)
        return self.x(f"INSERT INTO history ({cols}) VALUES ({qs})", tuple(data.values()))

    def daha_once_gonderildi(self, dup_key: str, sha: str) -> dict | None:
        """Canlı gönderilmiş (test hariç) aynı dosya veya aynı VKN+Konu+Dönem+Tutar."""
        return self.one(
            "SELECT * FROM history WHERE durum='Gönderildi' AND (dup_key=? OR (sha256=? AND sha256<>'')) "
            "ORDER BY id DESC LIMIT 1", (dup_key, sha or ""))

    def bugun_gonderilen(self) -> int:
        r = self.one("SELECT COUNT(*) c FROM history WHERE durum IN ('Gönderildi','Test Gönderimi') "
                     "AND substr(zaman,1,10)=date('now','localtime')")
        return r["c"] if r else 0

    # ---------------- settings ----------------
    def ayar(self, key: str, default: str | None = None) -> str | None:
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def ayar_yaz(self, key: str, value: str) -> None:
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, value))

    def ayar_yaz_sessiz(self, key: str, value: str) -> None:
        """Değişiklik bildirimi tetiklemeden (Excel senkron döngüsüne girmeden) ayar yazar."""
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, value), notify=False)
