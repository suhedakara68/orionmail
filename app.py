"""
OrionMail – Windows masaüstü başlatıcı
=====================================
    python app.py            -> sunucu + klasör izleme + masaüstü penceresi
    python app.py --pencere-yok   -> sadece arka plan (telefon/tarayıcı ile kullanım)

Masaüstü penceresi:
  1) pywebview kuruluysa yerel (native) pencere,
  2) değilse Microsoft Edge "uygulama modu" (adres çubuğu olmayan ayrı pencere),
  3) o da yoksa varsayılan tarayıcı.
"""
from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from orion.config import settings, BASE_DIR
from orion.engine import App, logging_kur, lan_ip
from orion import server

log = logging.getLogger("orion.app")


def _edge_yolu() -> str | None:
    adaylar = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        shutil.which("msedge") or "",
    ]
    return next((p for p in adaylar if p and Path(p).exists()), None)


def pencere_ac(url: str) -> bool:
    """Pencereyi açar. pywebview ile açıldıysa (bloklayan) True döner."""
    try:
        import webview  # type: ignore
        webview.create_window("OrionMail – Tahakkuk Onay", url, width=1440, height=900, min_size=(1000, 640))
        webview.start()
        return True
    except ImportError:
        pass
    edge = _edge_yolu()
    if edge:
        profil = settings.path("DATA_DIR") / "edge_profil"
        subprocess.Popen([edge, f"--app={url}", "--window-size=1440,900",
                          f"--user-data-dir={profil}", "--no-first-run"])
    else:
        webbrowser.open(url)
    return False


def _port_acik_mi(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.6):
            return True
    except OSError:
        return False


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    port = settings.int("PORT", 8765)
    scheme = "https" if settings.get("SSL_CERT") else "http"
    yerel_url = f"{scheme}://127.0.0.1:{port}"
    if _port_acik_mi(port):
        if sys.stdout is not None:
            print(f"OrionMail zaten çalışıyor ({yerel_url}) – mevcut pencere açılıyor...")
        if "--pencere-yok" not in sys.argv:
            pencere_ac(yerel_url)
        return

    logging_kur()
    app = App()
    app.rehber.yukle_gerekirse()
    httpd = server.calistir(app)
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    # Ağır klasör tarama ve senkron işlemleri pencere açılışını bloklamadan arka planda başlar
    app.baslat()

    if sys.stdout is not None:
        print("=" * 64)
        print("  OrionMail çalışıyor")
        print(f"  Masaüstü : {yerel_url}")
        if getattr(app, "dinlenen_host", "") != "127.0.0.1":
            print(f"  Ağ / Web : {scheme}://{lan_ip()}:{port}")
        print(f"  İzlenen klasör : {app.watcher.dir}")
        print(f"  TEST MODU      : {'AÇIK' if app.mailer.test_modu() else 'KAPALI (CANLI)'}")
        if settings.smtp_eksikler:
            print(f"  UYARI: SMTP ayarları eksik -> {', '.join(settings.smtp_eksikler)}")
        print("=" * 64)

    blocking = False
    if settings.bool("PENCERE_AC") and "--pencere-yok" not in sys.argv:
        blocking = pencere_ac(yerel_url)
    try:
        if not blocking:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        log.info("Kapatılıyor...")
        app.durdur()
        httpd.shutdown()


if __name__ == "__main__":
    main()
