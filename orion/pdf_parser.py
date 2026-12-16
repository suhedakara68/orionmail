"""
Tahakkuk fişi / klasör ve dosya adı ayrıştırıcı
==============================================
- Klasör ve/veya dosya adı:
    tahakkuk/EKİM/2222222222_KDV_EKİM_THK_ARSLANUZUN/tahakkuk.pdf
    tahakkuk/2222222222_KDV_EKİM_THK_ARSLANUZUN/1.pdf
    tahakkuk/2222222222/EKİM/KDV_THK.pdf
    tahakkuk/2222222222_KDV_EKİM_THK_ARSLANUZUN.pdf
  formatlarındaki hem üst klasör adlarından (ay klasörleri + VKN'li klasörler)
  hem de PDF dosya adından VKN_KONU_DONEM_THK_KISAAD alanlarını okur.
- PDF metni (metin tabanlı, OCR yok): pdfplumber, yoksa PyMuPDF (fitz).

GİB tahakkuk fişi alanları: VERGİ KİMLİK NUMARASI, SOYADI (ÜNVANI), ADI,
ANA VERGİ KODU/ADI, VERGİLENDİRME DÖNEMİ ve TÜRÜ | MATRAH | TAHAKKUK EDEN |
MAHSUP EDİLEN | ÖDENECEK OLAN | VADESİ tablosu + TOPLAM.

NOT: Regex kalıpları, metin Türkçe karakterden bağımsız (fold) hale getirilerek
uygulanır. Gerçek PDF'lerle doğrulamak için:
    python -m orion.pdf_parser "C:\\yol\\2222222222_KDV_EKIM_THK_ARSLANUZUN\\tahakkuk.pdf"
komutu ham metni ve ayrıştırma sonucunu ekrana basar.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from .utils import (
    fold, parse_money, parse_date, ilk_is_gunu, sgk_vade_hesapla,
    MONEY_RE, DATE_RE, ay_no, ay_adi, fmt_money,
)

# ----------------------------------------------------------------------------
# Bilinen vergi kodları (GİB vergi kodu listesi). Etiket PDF'te yazan addan
# alınır; bu sözlük yalnızca PDF'te ad yoksa ve "tür" sınıflandırması için kullanılır.
# Kodlar ofisin kendi fişleriyle doğrulanmalıdır.
# ----------------------------------------------------------------------------
VERGI_KODLARI = {
    "0015": ("KDV", "Katma Değer Vergisi"),
    "4017": ("KDV2", "KDV Tevkifatı (KDV2)"),
    "1047": ("DAMGA", "Damga Vergisi"),
    "1048": ("DAMGA", "5035 Sayılı Kanuna Göre Damga Vergisi"),
    "0003": ("MUH", "Gelir Vergisi Stopajı"),
    "0011": ("MUH", "Kurumlar Vergisi Stopajı"),
    "0001": ("GELIR", "Yıllık Gelir Vergisi"),
    "0010": ("KURUMLAR", "Kurumlar Vergisi"),
    "0032": ("GECICI", "Gelir Geçici Vergi"),
    "0033": ("GECICI", "Kurumlar Geçici Vergi"),
    "0059": ("TURIZM", "Konaklama Vergisi"),
    "0068": ("TURIZM", "Turizm Payı (%95)"),
    "1014": ("TURIZM", "Turizm Payı Bütçe Geliri (%5)"),
    "4071": ("TURIZM", "Turizm Payı"),
    "9095": ("GEKAP", "Geri Kazanım Katılım Payı (GEKAP)"),
}

# Dosya adındaki KONU -> PDF ana vergi kodu beklentisi (çapraz doğrulama)
KONU_BEKLENEN_KOD = {
    "KDV": {"0015"},
    "KDV1": {"0015"},
    "KDV2": {"4017"},
    "DAMGA": {"1047", "1048"},
}

KONU_ETIKET = {
    "KDV": "KDV", "KDV1": "KDV", "KDV2": "KDV2 (Tevkifat)", "MUH": "Muhtasar",
    "SGK": "SGK", "DAMGA": "Damga Vergisi", "GECICI": "Geçici Vergi",
    "KURUMLAR": "Kurumlar Vergisi", "GELIR": "Gelir Vergisi",
    "TURIZM": "Turizm Payı / Konaklama", "GEKAP": "GEKAP (Geri Kazanım Katılım Payı)",
}

BELGE_ETIKET = {"BYN": "Beyanname", "TAH": "Tahakkuk Fişi", "THK": "Tahakkuk Fişi",
                "BLD": "Bildirim", "HZM": "Hizmet Listesi", "DEK": "Dekont / Makbuz"}


@dataclass
class Kalem:
    kod: str
    ad: str
    tur: str               # KDV / KDV2 / DAMGA / MUH / DIGER
    matrah: str = ""       # metin olarak '1.234,56' -> JSON'a güvenli
    tahakkuk: str = ""
    mahsup: str = ""
    odenecek: str = "0,00"
    vade: str = ""         # ISO yyyy-mm-dd

    @property
    def odenecek_d(self) -> Decimal:
        return parse_money(self.odenecek) or Decimal("0")


@dataclass
class DosyaAdi:
    standart: bool = False
    vkn: str = ""
    klasor_vkn: str = ""
    dosya_vkn: str = ""
    klasor_adi: str = ""
    konu: str = ""
    donem: str = ""        # ARALIK, KASIM... (sadeleştirilmiş)
    donem_ay: int | None = None
    donem_yil: int | None = None
    belge_turu: str = ""
    dosya_belge_turu: str = ""
    kisa_ad: str = ""
    hatalar: list[str] = field(default_factory=list)


@dataclass
class ParseSonuc:
    dosya_adi: str = ""
    dosya: DosyaAdi = field(default_factory=DosyaAdi)
    metin_okundu: bool = False
    metin_uzunluk: int = 0
    pdf_vkn: str = ""
    pdf_vkn_kesin: bool = False       # etiket yanından mı okundu?
    soyadi_unvan: str = ""
    adi: str = ""
    ana_vergi_kodu: str = ""
    ana_vergi_adi: str = ""
    donem_ham: str = ""
    donem_yil: int | None = None
    donem_ay_bas: int | None = None
    donem_ay_bit: int | None = None
    kalemler: list[Kalem] = field(default_factory=list)
    toplam_pdf: str = ""              # TOPLAM satırından okunan
    toplam: str = ""                  # kullanılan toplam (kalem toplamı / TOPLAM)
    vade: str = ""                    # ISO - ilgili (en erken ödenecek) vade
    hatalar: list[str] = field(default_factory=list)

    # ---- türetilmiş ----
    @property
    def pdf_unvan(self) -> str:
        return " ".join(x for x in [self.adi, self.soyadi_unvan] if x).strip()

    @property
    def vkn(self) -> str:
        return self.dosya.vkn or self.pdf_vkn

    @property
    def konu(self) -> str:
        if self.dosya.konu:
            return self.dosya.konu
        if self.ana_vergi_kodu in VERGI_KODLARI:
            return VERGI_KODLARI[self.ana_vergi_kodu][0]
        return ""

    @property
    def donem_metni(self) -> str:
        """İnsan okunur dönem: 'KASIM 2026', 'EKİM-ARALIK 2026', 'ARALIK'"""
        if self.donem_ay_bas and self.donem_yil:
            if self.donem_ay_bit and self.donem_ay_bit != self.donem_ay_bas:
                return f"{ay_adi(self.donem_ay_bas)}-{ay_adi(self.donem_ay_bit)} {self.donem_yil}"
            return f"{ay_adi(self.donem_ay_bas)} {self.donem_yil}"
        if self.dosya.donem_ay:
            yil = self.donem_yil or self.dosya.donem_yil
            return f"{ay_adi(self.dosya.donem_ay)} {yil}" if yil else ay_adi(self.dosya.donem_ay)
        if self.donem_yil:
            return str(self.donem_yil)
        return self.dosya.donem or self.donem_ham

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(pdf_unvan=self.pdf_unvan, vkn=self.vkn, konu=self.konu, donem_metni=self.donem_metni)
        return d

    @staticmethod
    def from_dict(d: dict) -> "ParseSonuc":
        d = dict(d)
        for k in ("pdf_unvan", "vkn", "konu", "donem_metni"):
            d.pop(k, None)
        dosya = DosyaAdi(**d.pop("dosya", {}))
        kalemler = [Kalem(**k) for k in d.pop("kalemler", [])]
        return ParseSonuc(dosya=dosya, kalemler=kalemler, **d)


# ============================================================================
# 1) KLASÖR VE DOSYA ADI AYRIŞTIRICI
# ============================================================================
_SISTEM_KLASORLERI = {
    "TAHAKKUK", "TAHAKKUKLAR", "GELEN", "PDF", "PDFLER", "ARSIV", "VERI",
    "ORIONMAIL", "DESKTOP", "MASAUSTU", "ONEDRIVE", "USERS", "DOCUMENTS",
    "BELGELER", "TEMP", "TMP",
}

_GENEL_PDF_ADLARI = {
    "THK", "TAH", "TAHAKKUK", "TAHAKKUKFISI", "FISI", "FIS", "BELGE",
    "EVRAK", "DOCUMENT", "SCAN", "CIKTI", "RAPOR",
}


def _belge_turu_bul(folded: str) -> str:
    toks = [t for t in re.split(r"[^A-Z0-9]+", folded) if t]
    if any(t in ("THK", "TAH", "TAHAKKUK", "TAHAKKUKU", "TAHAKKUKFIS", "TAHAKKUKFISI") for t in toks):
        return "THK"
    if any(t in ("BYN", "BEYANNAME", "BEYANNAMESI") for t in toks):
        return "BYN"
    if any(t in ("HZM", "HIZMET", "HIZMETFIS", "HIZMETLISTESI", "PUSULA", "PUSULASI", "BORDRO") for t in toks):
        return "HZM"
    if any(t in ("BLD", "BILDIRIM", "BILDIRIMI") for t in toks):
        return "BLD"
    if any(t in ("DEKONT", "DEKONTU", "MAKBUZ", "MAKBUZU", "EKSTRE", "EKSTRESI") for t in toks):
        return "DEK"
    return ""


def _konu_bul(folded: str) -> str:
    for k, norm in (
        ("KDV2", "KDV2"), ("KDV1", "KDV"), ("KDV", "KDV"),
        ("MUHSGK", "MUH"), ("SGK", "SGK"), ("MUHTASAR", "MUH"), ("MUH", "MUH"),
        ("DAMGA", "DAMGA"), ("GECICI", "GECICI"),
        ("KURUMLAR", "KURUMLAR"), ("GELIR", "GELIR"),
        ("TURIZM", "TURIZM"), ("KONAKLAMA", "TURIZM"), ("GEKAP", "GEKAP"),
    ):
        if re.search(rf"(?<![A-Z0-9]){k}(?![A-Z0-9])", folded):
            return norm
    return ""


def parse_dosya_adi(filename: str) -> DosyaAdi:
    """Hem tekil PDF dosya adını hem de tekil klasör adını ayrıştırır."""
    fname = str(filename).strip()
    stem = fname[:-4] if fname.lower().endswith(".pdf") else fname
    stem = re.sub(r"\s*\(\d+\)\s*$", "", stem).strip()
    stem = re.sub(r"\.pdf(?=[_.\s-])", "", stem, flags=re.I)
    parts = [p for p in re.split(r"[_]+", stem) if p]
    r = DosyaAdi()
    f_all = fold(stem)

    y_m = re.search(r"(?<!\d)(20\d{2})(?!\d)", stem)
    if y_m:
        r.donem_yil = int(y_m.group(1))

    if len(parts) >= 5 and re.fullmatch(r"\d{5,16}", parts[0]):
        r.standart = True
        r.vkn = parts[0]
        r.dosya_vkn = r.vkn
        if len(r.vkn) not in (10, 11):
            r.hatalar.append(f"Dosya adındaki VKN/TCKN {len(r.vkn)} haneli (10 veya 11 olmalı)")
        r.konu = fold(parts[1])
        r.donem = fold(parts[2])
        r.donem_ay = ay_no(parts[2])
        if r.donem_ay is None:
            r.hatalar.append(f"Dönem ay adı tanınmadı: {parts[2]}")
        bt = fold(parts[3])
        r.belge_turu = {"TAHAKKUK": "THK", "BEYANNAME": "BYN"}.get(bt, bt)
        r.dosya_belge_turu = r.belge_turu
        r.kisa_ad = fold("".join(parts[4:]))
        return r

    # 4 parçalı VKN_KONU_DONEM_KISAAD formatı (ör. 1234567890_KDV_KASIM_YILDIZTEKSTIL.pdf)
    if len(parts) == 4 and re.fullmatch(r"\d{5,16}", parts[0]) and _konu_bul(fold(parts[1])) and ay_no(parts[2]):
        r.standart = True
        r.vkn = parts[0]
        r.dosya_vkn = r.vkn
        if len(r.vkn) not in (10, 11):
            r.hatalar.append(f"Dosya adındaki VKN/TCKN {len(r.vkn)} haneli (10 veya 11 olmalı)")
        r.konu = _konu_bul(fold(parts[1])) or fold(parts[1])
        r.donem = fold(parts[2])
        r.donem_ay = ay_no(parts[2])
        r.belge_turu = "THK"
        r.kisa_ad = fold(parts[3])
        return r

    r.hatalar.append("Dosya adı standart formatta değil (VKN_KONU_DONEM_THK_KISAAD)")
    # Standart dışı: ad içinde 10/11 haneli VKN/TCKN (veya başta uzun rakam grubu) ara
    m = re.search(r"(?<!\d)(\d{10,11})(?!\d)", stem)
    if m:
        r.vkn = m.group(1)
    elif parts and re.fullmatch(r"\d{6,16}", parts[0]) and len(parts) >= 2:
        r.vkn = parts[0]
    r.dosya_vkn = r.vkn

    r.konu = _konu_bul(f_all)
    r.belge_turu = _belge_turu_bul(f_all)
    r.dosya_belge_turu = r.belge_turu

    for tok in re.split(r"[^A-Z]+", f_all):
        if tok and ay_no(tok) and len(tok) >= 4:
            r.donem, r.donem_ay = tok, ay_no(tok)
            break

    # VKN'li veya VKN'siz klasör/dosya adından kısa adı çıkar
    atla = {
        r.konu, r.donem, r.belge_turu, "KDV", "KDV1", "KDV2", "MUH", "MUHSGK", "MUHTASAR",
        "SGK", "DAMGA", "GECICI", "KURUMLAR", "GELIR", "TURIZM", "KONAKLAMA", "GEKAP",
        "VERGI", "VERGISI", "PAYI", "TEVKIFAT", "TEVKIFATI",
        "THK", "TAH", "TAHAKKUK", "TAHAKKUKU", "BYN", "BEYANNAME", "BEYANNAMESI",
        "BLD", "HZM", "HIZMET", "HIZMETFIS", "PUSULA", "PUSULASI", "UCRET", "HESAP",
        "FISI", "FIS", "AYLIK", "XML", "PDF",
    }
    kalan = [
        t for t in re.split(r"[^A-Z0-9]+", f_all)
        if t and not t.isdigit() and t not in atla and not (len(t) >= 4 and ay_no(t))
    ]
    if kalan and not (len(kalan) == 1 and kalan[0] in _GENEL_PDF_ADLARI):
        r.kisa_ad = "".join(kalan)
    return r


def _ust_klasor_parcalari(path: Path, watch_dir: Path | None = None) -> list[str]:
    """PDF dosyasının watch_dir altındaki üst klasör adlarını (dıştan içe) döner."""
    p_res = path.resolve()
    if watch_dir is not None:
        try:
            rel = p_res.relative_to(Path(watch_dir).resolve())
            return list(rel.parts[:-1])
        except ValueError:
            pass
    # watch_dir verilmemişse veya dışındaysa (CLI test vb.): en fazla 2 anlamlı üst klasöre bak
    out: list[str] = []
    cur = p_res.parent
    for _ in range(2):
        name = cur.name
        if not name or cur == cur.parent:
            break
        fn = fold(name)
        if fn in _SISTEM_KLASORLERI or name.lower().startswith("orionmail_test_"):
            break
        out.append(name)
        cur = cur.parent
    out.reverse()
    return out


def parse_yol(path: Path, watch_dir: Path | None = None) -> DosyaAdi:
    """
    Hem PDF'in bulunduğu üst klasörleri (ör. 'EKİM/2222222222_KDV_EKİM_THK_ARSLANUZUN/')
    hem de PDF dosya adını birlikte ayrıştırır. Klasör adındaki VKN önceliklidir.
    """
    path = Path(path)
    df = parse_dosya_adi(path.name)
    klasorler = _ust_klasor_parcalari(path, watch_dir)
    if not klasorler:
        return df

    # İçten dışa doğru (PDF'e en yakın klasörden ay/yıl ana klasörüne doğru) incele
    kp_list = [(seg, parse_dosya_adi(seg)) for seg in reversed(klasorler)]

    klasor_vkn = next((kp.vkn for _, kp in kp_list if kp.vkn), "")
    dosya_vkn = df.vkn
    vkn = klasor_vkn or dosya_vkn

    konu = df.konu or next((kp.konu for _, kp in kp_list if kp.konu and (kp.standart or not kp.kisa_ad)), "")
    donem_ay = df.donem_ay or next((kp.donem_ay for _, kp in kp_list if kp.donem_ay and (kp.standart or not kp.kisa_ad)), None)
    donem = df.donem if df.donem_ay else (next((kp.donem for _, kp in kp_list if kp.donem and kp.donem_ay and (kp.standart or not kp.kisa_ad)), "") or df.donem)
    donem_yil = df.donem_yil or next((kp.donem_yil for _, kp in kp_list if kp.donem_yil), None)
    belge_turu = df.belge_turu or next((kp.belge_turu for _, kp in kp_list if kp.belge_turu), "")
    kisa_ad = df.kisa_ad if df.standart else (next((kp.kisa_ad for _, kp in kp_list if kp.kisa_ad), "") or df.kisa_ad)

    standart = df.standart or any(kp.standart for _, kp in kp_list) or bool(klasor_vkn)
    hatalar: list[str] = []
    if not standart:
        hatalar.append("Klasör ve dosya adı standart formatta değil (VKN_KONU_DONEM_THK_KISAAD)")
    if vkn and len(vkn) not in (10, 11):
        kaynak_etiket = "Klasör" if klasor_vkn else "Dosya"
        hatalar.append(f"{kaynak_etiket} adındaki VKN/TCKN {len(vkn)} haneli (10 veya 11 olmalı)")
    if klasor_vkn and dosya_vkn and klasor_vkn != dosya_vkn and klasor_vkn.zfill(10) != dosya_vkn.zfill(10):
        hatalar.append(f"Klasör VKN ({klasor_vkn}) ile dosya adı VKN ({dosya_vkn}) uyuşmuyor")

    # Standart klasör/dosyada dönem ay adı tanınmadıysa uyar
    for _, kp in kp_list:
        if kp.standart and kp.donem_ay is None and donem_ay is None:
            hatalar.append(f"Klasördeki dönem ay adı tanınmadı: {kp.donem}")
            break
    if df.standart and df.donem_ay is None and donem_ay is None:
        hatalar.append(f"Dönem ay adı tanınmadı: {df.donem}")

    return DosyaAdi(
        standart=standart,
        vkn=vkn,
        klasor_vkn=klasor_vkn,
        dosya_vkn=dosya_vkn,
        klasor_adi="/".join(klasorler),
        konu=konu,
        donem=donem,
        donem_ay=donem_ay,
        donem_yil=donem_yil,
        belge_turu=belge_turu,
        dosya_belge_turu=df.dosya_belge_turu,
        kisa_ad=kisa_ad,
        hatalar=hatalar,
    )


def gorunen_ek_adi(path: Path, d: DosyaAdi) -> str:
    """
    Müşteriye gidecek PDF ekinin adını belirler.
    Klasör adı '0050522168_KDV_EKİM_THK_ARSLANUZUN' olup içindeki PDF 'tahakkuk.pdf' veya '1.pdf'
    gibi genel bir ad taşıyorsa, ekin adını anlamlı klasör/VKN adıyla oluşturur.
    """
    path = Path(path)
    if d.dosya_vkn or not d.klasor_adi:
        return path.name
    stem_clean = re.sub(r"[^A-Z0-9]", "", fold(path.stem))
    en_ic_klasor = Path(d.klasor_adi).name
    # PDF adı '1.pdf', 'tahakkuk.pdf', 'thk.pdf' gibi genel bir adsa ve en iç klasörde VKN varsa
    if (stem_clean.isdigit() or stem_clean in _GENEL_PDF_ADLARI) and d.klasor_vkn and d.klasor_vkn in en_ic_klasor:
        return f"{en_ic_klasor}.pdf"
    if d.klasor_vkn and d.klasor_vkn not in path.name:
        parcalar = [x for x in (d.klasor_vkn, d.konu, d.donem, "THK", d.kisa_ad) if x]
        if len(parcalar) >= 3 and (stem_clean.isdigit() or stem_clean in _GENEL_PDF_ADLARI):
            return "_".join(parcalar) + ".pdf"
        return f"{d.klasor_vkn}_{path.name}"
    return path.name


def tahakkuk_disi_mi(d: DosyaAdi, pdf_text: str = "") -> tuple[bool, str]:
    """
    Klasörde THK (Tahakkuk Fişi) yanında BYN (Beyanname), HZM (SGK Hizmet Listesi),
    Ücret Pusulası veya Dekont/Makbuz PDF'leri de varsa, tahakkuk olmayan belgeleri tespit eder.
    """
    f = fold(pdf_text)
    icinde_tahakkuk_var = bool(
        re.search(r"TAHAKKUK\s*FISI|ODENECEK\s*OLAN|MAHSUP\s*EDILEN|ODENECEK\s*NET\s*TUTAR", f)
    )
    if re.search(r"SIGORTALI\s+HIZMET\s+LISTESI|UCRET\s+HESAP\s+PUSULASI", f) and not icinde_tahakkuk_var:
        return True, "Hizmet Listesi / Ücret Pusulası atlandı – maillere yalnızca THK (Tahakkuk Fişi) eklenir"
    ilk_satirlar = "\n".join(f.splitlines()[:5])
    if re.search(r"BEYANNAMESI\b", ilk_satirlar) and not icinde_tahakkuk_var:
        return True, "Beyanname atlandı – maillere yalnızca THK (Tahakkuk Fişi) eklenir"
    if re.search(r"\b(?:DEKONT|DEKONTU|HAVALE|EFT\s+ISLEMI)\b", f) and not icinde_tahakkuk_var:
        return True, "Dekont / Makbuz atlandı – maillere yalnızca THK (Tahakkuk Fişi) eklenir"
    # 1) Dosyanın kendi adında açıkça BYN / HZM / BLD / DEK yazıyorsa ve metni tahakkuk fişi değilse atla
    if d.dosya_belge_turu in ("BYN", "HZM", "BLD", "DEK") and not icinde_tahakkuk_var:
        etiket = BELGE_ETIKET.get(d.dosya_belge_turu, d.dosya_belge_turu)
        return True, f"{etiket} ({d.dosya_belge_turu}) atlandı – maillere yalnızca THK (Tahakkuk Fişi) eklenir"
    # 2) Klasör adında BYN/HZM/BLD/DEK yazıyorsa, dosya adında THK yoksa ve metni tahakkuk fişi değilse atla
    if d.belge_turu in ("BYN", "HZM", "BLD", "DEK") and d.dosya_belge_turu != "THK" and not icinde_tahakkuk_var:
        etiket = BELGE_ETIKET.get(d.belge_turu, d.belge_turu)
        return True, f"{etiket} klasörü atlandı – maillere yalnızca THK (Tahakkuk Fişi) eklenir"
    return False, ""


# ============================================================================
# 2) PDF METNİ (+ Görsel/Taranmış PDF için Windows Yerleşik OCR)
# ============================================================================
_WIN_OCR_PS1 = r"""
param([string]$ImgPath)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime] | Out-Null

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

$lang = New-Object Windows.Globalization.Language("tr-TR")
if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($lang)) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
} else {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$stream.Dispose()

$words = @()
foreach ($line in $result.Lines) {
    foreach ($w in $line.Words) {
        $r = $w.BoundingRect
        $words += [pscustomobject]@{
            Text = $w.Text
            X = $r.X
            Y = $r.Y + ($r.Height / 2.0)
            H = $r.Height
        }
    }
}
$sorted = $words | Sort-Object Y, X
$rows = New-Object System.Collections.ArrayList
foreach ($w in $sorted) {
    $placed = $false
    for ($i = $rows.Count - 1; $i -ge [Math]::Max(0, $rows.Count - 4); $i--) {
        $row = $rows[$i]
        $tol = [Math]::Max(10.0, [Math]::Min($row.AvgH, $w.H) * 0.55)
        if ([Math]::Abs($w.Y - $row.AvgY) -le $tol) {
            $n = $row.Items.Count
            $row.AvgY = (($row.AvgY * $n) + $w.Y) / ($n + 1)
            $row.AvgH = (($row.AvgH * $n) + $w.H) / ($n + 1)
            [void]$row.Items.Add($w)
            $placed = $true
            break
        }
    }
    if (-not $placed) {
        $list = New-Object System.Collections.ArrayList
        [void]$list.Add($w)
        [void]$rows.Add([pscustomobject]@{ AvgY = $w.Y; AvgH = $w.H; Items = $list })
    }
}
foreach ($row in ($rows | Sort-Object AvgY)) {
    $lineText = (($row.Items | Sort-Object X) | ForEach-Object { $_.Text }) -join ' '
    Write-Output $lineText
}
"""


def _windows_ocr_pdf(path: Path) -> str:
    """Metin katmanı olmayan (görsel/print-to-image) PDF'leri pypdfium2 + Windows.Media.Ocr ile okur."""
    if sys.platform != "win32":
        return ""
    try:
        import subprocess
        import tempfile
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        sayfa_sayisi = min(len(doc), 2)
        if sayfa_sayisi == 0:
            return ""
        cikti: list[str] = []
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        with tempfile.TemporaryDirectory() as td:
            ps_path = Path(td) / "win_ocr.ps1"
            ps_path.write_text(_WIN_OCR_PS1, encoding="utf-8-sig")
            for idx in range(sayfa_sayisi):
                img_path = Path(td) / f"p_{idx}.png"
                doc[idx].render(scale=3.0).to_pil().save(str(img_path))
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_path), str(img_path)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=25, creationflags=no_win,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    cikti.append(proc.stdout.strip())
        return "\n".join(cikti)
    except Exception:  # noqa: BLE001
        return ""


def pdf_metni(path: Path, ocr: bool = True) -> str:
    """Metin tabanlı PDF'ten metin çıkarır; metin boşsa opsiyonel olarak Windows OCR dener."""
    errors = []
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        if text.strip():
            return text
    except Exception as e:  # noqa: BLE001
        errors.append(f"pdfplumber: {e}")
    try:
        import fitz  # PyMuPDF
        with fitz.open(str(path)) as doc:
            text = "\n".join(page.get_text() for page in doc)
        if text.strip():
            return text
    except ImportError:
        pass
    except Exception as e:  # noqa: BLE001
        errors.append(f"pymupdf: {e}")
    if ocr:
        ocr_text = _windows_ocr_pdf(path)
        if ocr_text.strip():
            return ocr_text
    if errors:
        raise RuntimeError("; ".join(errors))
    return ""


# Etiket kalıpları (fold edilmiş metin üzerinde)
_VKN_LABEL = re.compile(
    r"(?:VERGI\s*KI[MN]LIK(?:\s*(?:NUMARASI|NO))?|T\.?\s*C\.?\s*KI[MN]LIK(?:\s*(?:NUMARASI|NO))?|VKN\s*(?:/\s*TCKN)?|TCKN)"
    r"[^\d\n]{0,40}\n?[^\d\n]{0,10}(\d{10,11})(?!\d)")
_UNVAN_LABEL = re.compile(r"(?:ADI\s*SOYADI\s*/\s*UNVANI|SOYADI\s*\(?\s*UNVANI\s*\)?|^[ \t]*UNVANI)\s*:?[ \t]*(.*)", re.M)
# "ADI" etiketi satır başında aranır (ADI SOYADI, SOYADI, "KODU / ADI", "DAİRESİ ADI" ile karışmasın)
_ADI_LABEL = re.compile(r"^[ \t]*ADI(?!\s*SOYADI)\s*:?[ \t]+(.*)", re.M)
_ANA_VERGI = re.compile(r"(?:ANA\s*VERGI\s*(?:KODU)?\s*(?:/\s*ADI)?|VERGI\s*TURU)\s*:?\s*(\d{4})\s*[-–]?\s*([^\n]*)")
_DONEM = re.compile(r"(?:VERGILENDI[A-Z]{2,6}(?:\s*DONE[A-Z]{1,4})?|AIT\s*OLDUGU\s*YIL\s*/\s*AY|^[ \t]*DONEM)\s*:?[ \t]*([^\n]*)", re.M)
_KALEM = re.compile(
    rf"^[ \t]*(\d{{4}})(?:[ \t]*[-–][ \t]*|[ \t]+)([^\n]*?)((?:[ \t]+(?:{MONEY_RE}|-))*[ \t]*(?:{MONEY_RE}))"
    rf"(?:[ \t]+({DATE_RE}))?[ \t]*$", re.M)
_TOPLAM = re.compile(rf"^[ \t]*(?:GENEL[ \t]+)?TOPLAM\b([^\n]*)$", re.M)
_SGK_NET = re.compile(rf"^[ \t]*ODENECEK\s+NET\s+TUTAR\s*:?[ \t]*({MONEY_RE})", re.M)

# Ünvan/ad/dönem/vergi değerinden sonra aynı satıra karışabilecek başka etiketler
_LABEL_KESICI = re.compile(
    r"\s(?:ADI|ADRES(?:I)?|VERGI\s*DAIRESI|VERGILENDIRME|ANA\s*VERGI|TAHAKKUK|BEYANNAME|DONEM|ONAY|"
    r"VERGI\s*KI[MN]LIK|T\.?C\.?\s*KI[MN]LIK|TARIH|VADE(?:SI)?|FIS\s*NO)\b.*$")


def _orijinal(orig: str, folded_match: re.Match, group: int) -> str:
    """fold edilmiş eşleşmenin orijinal (Türkçe karakterli) metindeki karşılığı."""
    s, e = folded_match.span(group)
    return orig[s:e]


def _temiz_deger(orig: str, folded: str) -> str:
    m = _LABEL_KESICI.search(folded)
    val = orig[: m.start()] if m else orig
    val = re.sub(r"\s*20\d{6}[A-Z0-9]{6,}.*$", "", val, flags=re.I)
    val = re.sub(r"(?:\s+[I1l|ı]{1,4}){3,}\s*$", "", val)
    return val.strip(" :\t-")


def parse_metin(text: str, sonuc: ParseSonuc) -> None:
    f = fold(text)
    assert len(f) == len(text)

    if re.search(r"SOSYAL\s+GUVENLIK\s+KURUMU|SIGORTA\s+PRIMLERI\s+GENEL", f):
        if not sonuc.dosya.konu or sonuc.dosya.konu == "MUH":
            sonuc.dosya.konu = "SGK"

    # --- VKN ---
    m = _VKN_LABEL.search(f)
    if m:
        sonuc.pdf_vkn, sonuc.pdf_vkn_kesin = m.group(1), True
    else:
        # Etiket yoksa: metinde tek bir 10/11 haneli sayı varsa onu al (kesin değil)
        adaylar = set(re.findall(r"(?<![\d.,/])(\d{10,11})(?![\d.,/])", f))
        if len(adaylar) == 1:
            sonuc.pdf_vkn = adaylar.pop()
            sonuc.hatalar.append("VKN etiket yanında bulunamadı; metindeki tek 10/11 haneli sayı kullanıldı")

    # --- Ünvan / Adı ---
    m = _UNVAN_LABEL.search(f)
    if m:
        sonuc.soyadi_unvan = _temiz_deger(_orijinal(text, m, 1), m.group(1))
        if not sonuc.soyadi_unvan:  # değer alt satırda olabilir
            nxt = text[m.end():].lstrip("\n").split("\n", 1)[0]
            if nxt and not re.match(r"\s*ADI\b", fold(nxt)):
                sonuc.soyadi_unvan = _temiz_deger(nxt, fold(nxt))
        else:
            # Çok satırlı ünvan devamını (ör. HİZMETLERİ TİCARET ANONİM ŞİRKETİ) ekle
            kalan_satir = text[m.end():].lstrip("\r\n").split("\n", 1)[0]
            kf = fold(kalan_satir).strip()
            if kf and not re.match(r"^(?:ADI|VERGI|ANA\s*VERGI|SGM|SICIL|KABUL|ADRESI)\b", kf) and not re.search(r"\d{8,}", kf):
                ek = _temiz_deger(kalan_satir, fold(kalan_satir))
                if ek:
                    sonuc.soyadi_unvan = f"{sonuc.soyadi_unvan} {ek}".strip()
    for m in _ADI_LABEL.finditer(f):
        val = _temiz_deger(_orijinal(text, m, 1), m.group(1))
        if val and not re.search(r"\d{4}", val):
            sonuc.adi = val
            break

    # --- Ana vergi ---
    m = _ANA_VERGI.search(f)
    if m:
        sonuc.ana_vergi_kodu = m.group(1)
        sonuc.ana_vergi_adi = _temiz_deger(_orijinal(text, m, 2), m.group(2))

    # --- Dönem ---
    m = _DONEM.search(f)
    if m:
        sonuc.donem_ham = _temiz_deger(_orijinal(text, m, 1), m.group(1))
        donem_f = _temiz_deger(m.group(1), m.group(1))
        aylar_ym = re.findall(r"(?<![\d/.-])(20\d{2})\s*/\s*(\d{1,2})(?![\d/.-])", donem_f)
        aylar_my = re.findall(r"(?<![\d/.-])(\d{1,2})\s*/\s*(20\d{2})(?![\d/.-])", donem_f)
        if aylar_ym:
            sonuc.donem_yil, sonuc.donem_ay_bas = int(aylar_ym[0][0]), int(aylar_ym[0][1])
            sonuc.donem_ay_bit = int(aylar_ym[-1][1])
        elif aylar_my:
            sonuc.donem_ay_bas, sonuc.donem_yil = int(aylar_my[0][0]), int(aylar_my[0][1])
            sonuc.donem_ay_bit = int(aylar_my[-1][0])
        else:
            y = re.search(r"(20\d{2})", donem_f)
            if y:
                sonuc.donem_yil = int(y.group(1))
            ay = next((ay_no(t) for t in re.split(r"[^A-Z]+", donem_f) if len(t) >= 4 and ay_no(t)), None)
            if ay:
                sonuc.donem_ay_bas = sonuc.donem_ay_bit = ay

    # --- Kalemler ---
    gorulen = set()
    for m in _KALEM.finditer(f):
        kod = m.group(1)
        ad_orj = _orijinal(text, m, 2).strip(" -:\t")
        ad_f = m.group(2)
        # dönem/başlık satırları kalem değildir
        if "VERGILENDIRME" in ad_f or "TOPLAM" in ad_f:
            continue
        paralar = re.findall(MONEY_RE, m.group(3))
        vade = ilk_is_gunu(parse_date(m.group(4))) if m.group(4) else None
        # Sütun eşlemesi: sağdan sola -> ödenecek, mahsup, tahakkuk, matrah
        matrah = tahakkuk = mahsup = ""
        odenecek = paralar[-1]
        if len(paralar) >= 4:
            matrah, tahakkuk, mahsup = paralar[-4], paralar[-3], paralar[-2]
        elif len(paralar) == 3:
            tahakkuk, mahsup = paralar[-3], paralar[-2]
        elif len(paralar) == 2:
            tahakkuk = paralar[-2]
        tur_bilgi = VERGI_KODLARI.get(kod)
        tur = tur_bilgi[0] if tur_bilgi else "DIGER"
        if "DAMGA" in ad_f or "5035" in ad_f:
            tur = "DAMGA"
        ad = ad_orj or (tur_bilgi[1] if tur_bilgi else f"Vergi Kodu {kod}")
        key = (kod, odenecek, vade)
        if key in gorulen:
            continue
        gorulen.add(key)
        sonuc.kalemler.append(Kalem(kod=kod, ad=ad, tur=tur, matrah=matrah, tahakkuk=tahakkuk,
                                    mahsup=mahsup, odenecek=odenecek,
                                    vade=vade.isoformat() if vade else ""))

    # --- TOPLAM ---
    for m in _TOPLAM.finditer(f):
        paralar = re.findall(MONEY_RE, m.group(1))
        if paralar:
            sonuc.toplam_pdf = paralar[-1]   # en sağdaki = ödenecek toplam
    sgk_m = _SGK_NET.search(f)
    if sgk_m:
        sonuc.toplam_pdf = sgk_m.group(1)

    # --- Vade (tek başına "VADESİ" veya "VADE:" etiketi + tarih) ---
    if not any(k.vade for k in sonuc.kalemler):
        m = re.search(rf"VADE(?:SI)?\s*:?\s*({DATE_RE})", f)
        if m:
            v = ilk_is_gunu(parse_date(m.group(1)))
            if v:
                for k in sonuc.kalemler:
                    k.vade = v.isoformat()
                if not sonuc.kalemler:
                    sonuc.vade = v.isoformat()


def _sonlandir(s: ParseSonuc) -> None:
    """Toplam ve ilgili vadeyi belirler, ara hesap satırlarını ayıklar ve tutarlılık kontrolü yapar."""
    for k in s.kalemler:
        if k.vade:
            try:
                duz = ilk_is_gunu(date.fromisoformat(k.vade))
                if duz:
                    k.vade = duz.isoformat()
            except ValueError:
                pass
    if s.vade:
        try:
            duz = ilk_is_gunu(date.fromisoformat(s.vade))
            if duz:
                s.vade = duz.isoformat()
        except ValueError:
            pass
    if s.konu == "SGK" and not s.vade:
        yil = s.donem_yil or s.dosya.donem_yil
        ay = s.donem_ay_bit or s.donem_ay_bas or s.dosya.donem_ay
        sv = sgk_vade_hesapla(yil, ay)
        if sv:
            s.vade = sv.isoformat()
    pdf_top = parse_money(s.toplam_pdf)
    # Aynı vergi kodunda hem 'HESAPLANAN KDV / MATRAHI' ara satırı hem de 'ÖDENMESİ GEREKEN' net satırı varsa ara satırı çıkar
    if len(s.kalemler) > 1:
        filtreli = [k for k in s.kalemler if "HESAPLANAN KDV" not in fold(k.ad)]
        if filtreli and len(filtreli) < len(s.kalemler):
            flt_top = sum((k.odenecek_d for k in filtreli), Decimal("0"))
            if pdf_top is None or flt_top == pdf_top:
                s.kalemler = filtreli
    kalem_top = sum((k.odenecek_d for k in s.kalemler), Decimal("0"))
    if s.kalemler:
        s.toplam = fmt_money(kalem_top)
        if pdf_top is not None and pdf_top != kalem_top:
            s.hatalar.append(f"TOPLAM ({s.toplam_pdf}) ile kalem toplamı ({fmt_money(kalem_top)}) farklı")
    elif pdf_top is not None:
        s.toplam = fmt_money(pdf_top)
        if s.konu != "SGK":
            s.hatalar.append("Kalem satırları okunamadı; yalnızca TOPLAM satırı kullanıldı")
    # İlgili vade: ödenecek > 0 olan kalemlerin en erkeni, yoksa herhangi birinin en erkeni
    odemeli = sorted(k.vade for k in s.kalemler if k.vade and k.odenecek_d > 0)
    hepsi = sorted(k.vade for k in s.kalemler if k.vade)
    if odemeli:
        s.vade = odemeli[0]
    elif hepsi:
        s.vade = hepsi[0]
    vadeler = set(odemeli)
    if len(vadeler) > 1:
        s.hatalar.append("Birden fazla vade tarihi var; en erken vade esas alındı (bilgi)")


def parse_pdf(path: Path, watch_dir: Path | None = None, metin: str | None = None) -> ParseSonuc:
    path = Path(path)
    dosya_bilgi = parse_yol(path, watch_dir=watch_dir)
    s = ParseSonuc(dosya_adi=gorunen_ek_adi(path, dosya_bilgi), dosya=dosya_bilgi)
    if metin is not None:
        text = metin
    else:
        try:
            text = pdf_metni(path)
        except Exception as e:  # noqa: BLE001
            s.hatalar.append(f"PDF okunamadı: {e}")
            text = ""
    s.metin_uzunluk = len(text.strip())
    s.metin_okundu = s.metin_uzunluk > 20
    if not s.metin_okundu:
        s.hatalar.append("PDF'ten metin çıkarılamadı (taranmış/görsel PDF olabilir)")
    else:
        parse_metin(text, s)
    _sonlandir(s)
    return s


def parse_text_for_test(filename: str, text: str) -> ParseSonuc:
    """Birim testleri için: metni doğrudan ayrıştırır."""
    s = ParseSonuc(dosya_adi=filename, dosya=parse_dosya_adi(filename))
    s.metin_uzunluk = len(text.strip())
    s.metin_okundu = True
    parse_metin(text, s)
    _sonlandir(s)
    return s


if __name__ == "__main__":
    # Teşhis aracı: python -m orion.pdf_parser dosya.pdf
    if len(sys.argv) < 2:
        print("Kullanım: python -m orion.pdf_parser <dosya.pdf>")
        sys.exit(1)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    p = Path(sys.argv[1])
    print("=" * 30, "HAM METİN", "=" * 30)
    print(pdf_metni(p))
    print("=" * 30, "AYRIŞTIRMA", "=" * 30)
    print(json.dumps(parse_pdf(p).to_dict(), ensure_ascii=False, indent=2))
