"""Ortak yardımcılar: Türkçe karakter sadeleştirme, para/tarih ayrıştırma, mail doğrulama."""
from __future__ import annotations

import calendar
import re
import hashlib
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Türkçe -> ASCII (karakter karakter, uzunluk korunur => indeksler orijinal metinle hizalı kalır)
_TR_MAP = str.maketrans({
    "İ": "I", "ı": "I", "i": "I", "Ş": "S", "ş": "S", "Ğ": "G", "ğ": "G",
    "Ü": "U", "ü": "U", "Ö": "O", "ö": "O", "Ç": "C", "ç": "C",
    "Â": "A", "â": "A", "Î": "I", "î": "I", "Û": "U", "û": "U",
})

AYLAR = ["OCAK", "SUBAT", "MART", "NISAN", "MAYIS", "HAZIRAN",
         "TEMMUZ", "AGUSTOS", "EYLUL", "EKIM", "KASIM", "ARALIK"]
AYLAR_TR = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN",
            "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]


def fold(text: str | None) -> str:
    """Türkçe karakterleri sadeleştirip BÜYÜK harfe çevirir. Uzunluk değişmez."""
    if not text:
        return ""
    t = text.translate(_TR_MAP)
    return "".join(c.upper() if len(c.upper()) == 1 else c for c in t)


def alnum(text: str | None) -> str:
    """Sadece harf+rakam (sadeleştirilmiş, büyük harf)."""
    return re.sub(r"[^A-Z0-9]", "", fold(text))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------- Para ----------------
MONEY_RE = r"\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2}"


def parse_money(s: str | None) -> Decimal | None:
    """'1.234,56' -> Decimal('1234.56')"""
    if s is None:
        return None
    s = str(s).strip().replace("TL", "").replace(" ", "")
    if not s:
        return None
    try:
        return Decimal(s.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def fmt_money(d: Decimal | float | str | None) -> str:
    """Decimal('1234.5') -> '1.234,50'"""
    if d is None or d == "":
        return ""
    d = Decimal(str(d)).quantize(Decimal("0.01"))
    s = f"{d:,.2f}"  # 1,234.50
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------- Tarih ----------------
DATE_RE = r"\d{2}[./-]\d{2}[./-]\d{4}"


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    m = re.search(r"(\d{2})[./-](\d{2})[./-](\d{4})", s)
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def fmt_date(d: date | str | None) -> str:
    if not d:
        return ""
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return d
    return d.strftime("%d.%m.%Y")


def ilk_is_gunu(d: date | None) -> date | None:
    """Tarih hafta sonuna (Cumartesi/Pazar) denk geliyorsa sonraki ilk iş gününe (Pazartesi) alır."""
    if d is None:
        return None
    if d.weekday() == 5:
        return d + timedelta(days=2)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def sgk_vade_hesapla(donem_yil: int | None, donem_ay: int | None) -> date | None:
    """SGK primi ait olduğu ayı takip eden ayın son günü ödenir; hafta sonuna gelirse ilk iş gününe uzar."""
    if not donem_yil or not donem_ay or not (1 <= donem_ay <= 12):
        return None
    y = donem_yil + (1 if donem_ay == 12 else 0)
    m = 1 if donem_ay == 12 else donem_ay + 1
    son_gun = calendar.monthrange(y, m)[1]
    return ilk_is_gunu(date(y, m, son_gun))


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ay_adi(no: int) -> str:
    return AYLAR_TR[no - 1] if 1 <= no <= 12 else str(no)


def ay_no(name: str) -> int | None:
    f = fold(name)
    for i, a in enumerate(AYLAR, 1):
        if f.startswith(a):
            return i
    return None


# ---------------- Mail ----------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


def is_valid_email(s: str | None) -> bool:
    return bool(s) and bool(EMAIL_RE.match(s.strip())) and " " not in s.strip()


def split_emails(s: str | None) -> tuple[list[str], list[str]]:
    """CC alanını ',' veya ';' ile böler. (geçerliler, bozuklar) döner."""
    valid, bad = [], []
    if not s:
        return valid, bad
    for part in re.split(r"[;,]", str(s)):
        p = part.strip()
        if not p:
            continue
        (valid if is_valid_email(p) else bad).append(p)
    return valid, bad


def normalize_vkn(raw) -> tuple[str, bool]:
    """
    Rehberden/metinden gelen VKN/TCKN'yi metne çevirir.
    (değer, sayı_olarak_saklanmis_mi) döner. Baştaki sıfırlar ASLA silinmez.
    Excel hücresi sayı ise (baştaki sıfır kaybolmuş olabilir) 10 haneye tamamlanır ve işaretlenir.
    """
    if raw is None:
        return "", False
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        s = str(int(raw))
        return (s.zfill(10) if len(s) < 10 else s), True
    s = re.sub(r"\s", "", str(raw)).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s, False
