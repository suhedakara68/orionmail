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

import json
import logging
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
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
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if sys.platform == "win32" else 0
        subprocess.Popen(
            [edge, f"--app={url}", "--window-size=1440,900",
             f"--user-data-dir={profil}", "--no-first-run"],
            close_fds=True,
            creationflags=flags,
        )
    else:
        webbrowser.open(url)
    return False


def _sunucu_saglikli_mi(port: int, scheme: str = "http") -> bool:
    """Portta gerçekten canlı ve yanıt veren bir OrionMail HTTP sunucusu var mı kontrol eder."""
    url = f"{scheme}://127.0.0.1:{port}/api/state"
    ctx = ssl._create_unverified_context() if scheme == "https" else None
    try:
        with urllib.request.urlopen(url, timeout=0.5, context=ctx) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return isinstance(data, dict) and ("sayilar" in data or "rol" in data)
    except Exception:
        return False


def _aktif_orion_portu(base_port: int, scheme: str) -> int | None:
    """Çalışan sağlıklı OrionMail portunu bulur (zombi/yanıt vermeyen soketleri atlar)."""
    adaylar: list[int] = []
    port_file = settings.path("DATA_DIR") / "active_port.txt"
    if port_file.exists():
        try:
            p = int(port_file.read_text(encoding="utf-8").strip())
            if 1 <= p <= 65535:
                adaylar.append(p)
        except (OSError, ValueError):
            pass
    if base_port not in adaylar:
        adaylar.append(base_port)
    for p in adaylar:
        if _sunucu_saglikli_mi(p, scheme):
            return p
    return None


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    base_port = settings.int("PORT", 8765)
    scheme = "https" if settings.get("SSL_CERT") else "http"
    canli_port = _aktif_orion_portu(base_port, scheme)
    if canli_port is not None:
        yerel_url = f"{scheme}://127.0.0.1:{canli_port}"
        if sys.stdout is not None:
            print(f"OrionMail zaten çalışıyor ({yerel_url}) – mevcut pencere açılıyor...")
        if "--pencere-yok" not in sys.argv:
            pencere_ac(yerel_url)
        return

    logging_kur()
    app = App()
    app.rehber.yukle_gerekirse()
    httpd = server.calistir(app)
    port = getattr(app, "dinlenen_port", base_port)
    yerel_url = f"{scheme}://127.0.0.1:{port}"
    port_file = settings.path("DATA_DIR") / "active_port.txt"
    try:
        port_file.parent.mkdir(parents=True, exist_ok=True)
        port_file.write_text(str(port), encoding="utf-8")
    except OSError:
        pass
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    for _ in range(30):
        if _sunucu_saglikli_mi(port, scheme):
            break
        time.sleep(0.1)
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
        try:
            if port_file.exists() and port_file.read_text(encoding="utf-8").strip() == str(port):
                port_file.unlink()
        except OSError:
            pass
        app.durdur()
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    main()
