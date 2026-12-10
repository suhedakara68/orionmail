"""
OrionMail - Ayarlar
===================
Tüm ayarlar proje kökündeki `.env` dosyasından okunur (harici kütüphane gerekmez).
`.env` yoksa `.env.example` içindeki varsayılanlar ve aşağıdaki DEFAULTS kullanılır.

ÖNEMLİ: SMTP sunucu / port / kullanıcı / şifre bilgileri UYDURULMAZ.
Bu değerler boş bırakılırsa sistem çalışır, kuyruk oluşturur, fakat gönderim
yapmaz ve arayüzde "SMTP ayarları eksik" uyarısı gösterir.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _resolve_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates = (exe_dir, Path.cwd(), exe_dir / "orionmail", exe_dir.parent)
        for candidate in candidates:
            if (candidate / ".env").exists():
                return candidate
        for candidate in candidates:
            if (candidate / "tahakkuk").exists():
                return candidate
        return exe_dir
    return Path(__file__).resolve().parent.parent


BASE_DIR = _resolve_base_dir()
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))

DEFAULTS: dict[str, str] = {
    # --- Klasör / dosya yolları ---
    "WATCH_DIR": str(BASE_DIR / "tahakkuk"),              # İzlenecek ana tahakkuk klasörü
    "WATCH_RECURSIVE": "True",                            # Ay ve müşteri VKN alt klasörleri de taransın
    "SADECE_TAHAKKUK": "True",                            # BYN/HZM vb. belgeleri atla, yalnızca THK (Tahakkuk Fişi) işle
    "WATCH_INTERVAL_SECONDS": "2",                        # Klasör tarama sıklığı
    "DATA_DIR": str(BASE_DIR / "veri"),                   # SQLite, log, arşiv
    "REHBER_XLSX": str(BASE_DIR / "Musteri_Rehberi_Birlesik_VKN.xlsx"),
    "REHBER_SHEET": "Musteri_Rehberi",
    "ONAY_KUYRUGU_XLSX": str(BASE_DIR / "onay_kuyrugu.xlsx"),
    "GONDERIM_GECMISI_XLSX": str(BASE_DIR / "gonderim_gecmisi.xlsx"),
    "ARSIVE_KOPYALA": "True",   # PDF'in bir kopyası veri/arsiv altına alınır, ek olarak o kopya gönderilir

    # --- SMTP (info@ hesabı) — DOĞRULANMASI GEREKEN DEĞERLER ---
    "SMTP_HOST": "",            # örn. smtp.gmail.com / smtp.office365.com / mail.alanadiniz.com
    "SMTP_PORT": "",            # 587 (STARTTLS) veya 465 (SSL)
    "SMTP_SECURITY": "starttls",  # starttls | ssl | none
    "SMTP_USER": "",            # info@alanadiniz.com
    "SMTP_PASSWORD": "",        # Uygulama şifresi (Google/M365) veya hosting mail şifresi
    "MAIL_FROM": "",            # Boşsa SMTP_USER kullanılır
    "MAIL_FROM_NAME": "",       # örn. "XYZ Mali Müşavirlik"
    "MAIL_REPLY_TO": "",
    "MAIL_BCC_OFIS": "",        # Gönderilen her mailin gizli kopyası (opsiyonel)

    # --- Gönderim güvenliği ---
    "SEND_INTERVAL_SECONDS": "3",   # İki mail arası bekleme
    "DAILY_LIMIT": "400",           # Günlük azami gönderim (sağlayıcı limitinin altında tutun)
    "SMTP_TIMEOUT": "30",

    # --- Test modu ---
    "TEST_MODU": "True",
    "TEST_MAIL": "",

    # --- İş kuralları ---
    "HATIRLATMA_GUN": "3",
    "UNVAN_ESIK": "0.5",            # Unvan benzerlik eşiği (0-1)

    # --- Mail içeriği ---
    "OFIS_ADI": "",
    "OFIS_IMZA": "",                # Çok satır için \n kullanın
    "OFIS_TELEFON": "",

    # --- Sunucu / mobil erişim ---
    "HOST": "0.0.0.0",              # 0.0.0.0 = aynı Wi-Fi'deki cihazlar erişebilir
    "PORT": "8765",
    "APP_PIN": "",                  # Yönetici PIN'i (onay & gönderim). Localhost PIN istemez.
    "IZLEME_PIN": "",               # Sadece İzleme (salt okunur) personel PIN'i – mail gönderemez.
    "SSL_CERT": "",                 # Opsiyonel HTTPS sertifikası (PWA tam kurulum için)
    "SSL_KEY": "",
    "PENCERE_AC": "True",           # Başlatınca masaüstü penceresi açılsın mı?
}


def _parse_env_file(path: Path) -> dict[str, str]:
    """Basit .env ayrıştırıcı: KEY=VALUE, # yorum, tırnaklı değerler."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        else:
            # satır sonu yorumlarını temizle ( değer # yorum )
            if " #" in val:
                val = val.split(" #", 1)[0].rstrip()
        out[key] = val
    return out


class Settings:
    def __init__(self) -> None:
        self.reload()

    def reload(self) -> None:
        values = dict(DEFAULTS)
        values.update({k: v for k, v in _parse_env_file(BASE_DIR / ".env").items() if v != ""})
        # Ortam değişkenleri .env'yi ezer
        for k in DEFAULTS:
            if os.environ.get(k):
                values[k] = os.environ[k]
        self._v = values

    # --- yardımcılar ---
    def get(self, key: str, default: str = "") -> str:
        return self._v.get(key, default)

    def bool(self, key: str) -> bool:
        return str(self._v.get(key, "")).strip().lower() in ("1", "true", "evet", "yes", "on")

    def int(self, key: str, default: int = 0) -> int:
        try:
            return int(float(self._v.get(key, default)))
        except (TypeError, ValueError):
            return default

    def float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self._v.get(key, default))
        except (TypeError, ValueError):
            return default

    def path(self, key: str) -> Path:
        p = Path(os.path.expandvars(self._v.get(key, "")))
        return p if p.is_absolute() else (BASE_DIR / p)

    def watch_dirs(self) -> list[Path]:
        """WATCH_DIR içinde ';' ile ayrılmış bir veya birden fazla klasör yolunu döner."""
        raw = self._v.get("WATCH_DIR", "")
        parts = [x.strip() for x in raw.replace("\n", ";").split(";") if x.strip()]
        if not parts:
            return [BASE_DIR / "tahakkuk"]
        out: list[Path] = []
        for item in parts:
            p = Path(os.path.expandvars(item))
            out.append(p if p.is_absolute() else (BASE_DIR / p))
        return out

    @property
    def smtp_eksikler(self) -> list[str]:
        """Gönderim için zorunlu olup boş kalan SMTP ayarları."""
        need = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD"]
        return [k for k in need if not self._v.get(k)]

    def env_yaz(self, guncel: dict[str, str]) -> None:
        """Verilen anahtarları .env dosyasına yazar ve ayarları bellekte yeniler."""
        env_path = BASE_DIR / ".env"
        satirlar = env_path.read_text(encoding="utf-8-sig").splitlines() if env_path.exists() else []
        kalan = dict(guncel)
        yeni_satirlar: list[str] = []
        for raw in satirlar:
            s = raw.strip()
            if s and not s.startswith("#") and "=" in s:
                k = s.split("=", 1)[0].strip()
                if k in kalan:
                    yeni_satirlar.append(f"{k}={kalan.pop(k)}")
                    continue
            yeni_satirlar.append(raw)
        for k, v in kalan.items():
            yeni_satirlar.append(f"{k}={v}")
        env_path.write_text("\n".join(yeni_satirlar) + "\n", encoding="utf-8")
        self.reload()


settings = Settings()
