"""
SGK Klasör Paketi Ayrıştırıcı ve Detaylı Bilgilendirme Üreticisi
==================================================================
Bir mükellefin SGK dönem klasöründeki tüm belgeleri (Tahakkuk Fişi, Sigortalı
Hizmet Listesi, Ücret Hesap Pusulası, Ücret/Maaş Bordrosu .xlsx/.xls) birlikte
okur; tüm dosyaları ek olarak bağlar ve mail açıklamasında eksiksiz döküm üretir.
"""
from __future__ import annotations

import hashlib
import html
import re
from decimal import Decimal
from pathlib import Path

from . import composer
from .pdf_parser import MONEY_RE, parse_pdf, pdf_metni
from .utils import ay_adi, ay_no, fmt_date, fmt_money, fold, parse_money, sgk_vade_hesapla

SGK_UZANTILAR = {".pdf", ".xlsx", ".xls"}

TUR_ETIKET = {
    "THK": "SGK Tahakkuk Fişi",
    "HZM": "Sigortalı Hizmet Listesi",
    "PUSULA": "Ücret Hesap Pusulası",
    "BORDRO": "Ücret / Maaş Bordrosu",
    "DIGER": "SGK Ek Belgesi",
}


def sgk_klasoru_mu(path: Path) -> Path | None:
    """
    Dosya `.../SGK/<Müşteri Klasörü>/<dosya>` yapısındaysa müşteri SGK klasörünü döner.
    Düz `.../SGK/<dosya>` yapısında (alt klasör yoksa) farklı müşterileri karıştırmamak için None döner.
    """
    p = Path(path)
    parent = p.parent
    grand = parent.parent if parent else None
    if grand and fold(grand.name) == "SGK":
        return parent
    return None


def sgk_dosya_turu(path: Path, metin: str | None = None) -> str:
    """SGK klasöründeki bir dosyayı THK / HZM / PUSULA / BORDRO / DIGER olarak sınıflandırır."""
    suf = path.suffix.lower()
    if suf in (".xlsx", ".xls"):
        return "BORDRO"
    f = fold(path.stem)
    if any(k in f for k in ("PUSULA", "UCRET_HESAP", "HESAP_PUSULA")):
        return "PUSULA"
    if any(k in f for k in ("HIZMET", "HZM")):
        return "HZM"
    if "BORDRO" in f:
        return "BORDRO"
    if any(k in f for k in ("TAHAKKUK", "THK")):
        return "THK"
    if metin is None and suf == ".pdf":
        try:
            metin = pdf_metni(path, ocr=False)
        except Exception:  # noqa: BLE001
            metin = ""
    fm = fold(metin or "")
    if "TAHAKKUK FISI" in fm:
        return "THK"
    if "SIGORTALI HIZMET LISTESI" in fm:
        return "HZM"
    if "UCRET HESAP PUSULASI" in fm or "STATEMENT OF FEE ACCOUNT" in fm:
        return "PUSULA"
    return "DIGER"


def _to_dec(val) -> Decimal:
    if val is None or val == "" or str(val).strip() in ("-", "—"):
        return Decimal("0")
    if isinstance(val, (int, float)):
        return Decimal(str(round(float(val), 2)))
    d = parse_money(str(val))
    return d if d is not None else Decimal("0")


def _parse_thk_detay(path: Path, metin: str, watch_dir: Path | None) -> dict:
    p = parse_pdf(path, watch_dir=watch_dir, metin=metin)
    f = fold(metin)
    sicil = ""
    m = re.search(r"(\d{20,}-\d{2}/\d{3})", metin)
    if m:
        sicil = m.group(1)
    sgm = ""
    m = re.search(r"SGM\s*\(?kod-ad\)?\s*:?\s*([^\n]+)", metin, re.I)
    if m:
        sgm = m.group(1).strip()
    kanun = ""
    m = re.search(r"(\([0-9]+\)\s*(?:ASIL|EK|IPTAL))", f)
    if m:
        kanun = m.group(1).strip()
    if "SOSYAL GUVENLIK DESTEK PRIMI" in f and "SGDP" not in kanun:
        kanun = f"{kanun} SGDP (Emekli)".strip()

    def _num_after(pat: str) -> Decimal:
        mm = re.search(pat, f, re.M)
        return _to_dec(mm.group(1)) if mm else Decimal("0")

    kisi = 0
    m = re.search(r"KISI\s*SAYISI\s*:?\s*(\d+)", f)
    if m:
        kisi = int(m.group(1))
    gun = 0
    m = re.search(r"GUN\s*SAYISI\s*:?\s*(\d+)", f)
    if m:
        gun = int(m.group(1))

    spek = Decimal("0")
    m = re.search(rf"^\s*1\s+KISA\s+VADELI[^\n]*?({MONEY_RE})\s+\d+,\d{{2}}\s+{MONEY_RE}", f, re.M)
    if m:
        spek = _to_dec(m.group(1))

    indirimler: list[str] = []
    for im in re.finditer(rf"(\d{{5}})\s+SAYILI\s+KANUNDAN\s+DOGAN\s+PRIM\s+INDIRIMI(?:\s*(%\d+))?\s*({MONEY_RE})", f):
        oran = f" ({im.group(2)})" if im.group(2) else ""
        indirimler.append(f"{im.group(1)}{oran}: {fmt_money(_to_dec(im.group(3)))} TL")

    odenecek = parse_money(p.toplam) or Decimal("0")
    toplam_prim = Decimal("0")
    net_prim = Decimal("0")
    issizlik = Decimal("0")
    tp_m = re.search(rf"TOPLAM\s+PRIM\s*:?\s*({MONEY_RE})", f)
    if tp_m:
        toplam_prim = _to_dec(tp_m.group(1))
    np_m = re.search(rf"NET\s+PRIM\s+TUTARI\s*:?\s*({MONEY_RE})", f)
    if np_m:
        net_prim = _to_dec(np_m.group(1))
    is_m = re.search(rf"ISSIZLIK\s+TUTARI\s*:?\s*({MONEY_RE})", f)
    if is_m:
        issizlik = _to_dec(is_m.group(1))
    if net_prim == 0 and odenecek >= issizlik:
        net_prim = odenecek - issizlik

    return {
        "dosya_adi": path.name,
        "parse": p,
        "unvan": p.pdf_unvan,
        "sicil_no": sicil,
        "sgm": sgm,
        "kanun": kanun or "SGK Tahakkuk",
        "kisi_sayisi": kisi,
        "gun_sayisi": gun,
        "spek": spek,
        "toplam_prim": toplam_prim,
        "net_prim": net_prim,
        "issizlik": issizlik,
        "odenecek": odenecek,
        "indirimler": indirimler,
        "donem_yil": p.donem_yil or p.dosya.donem_yil,
        "donem_ay": p.donem_ay_bit or p.donem_ay_bas or p.dosya.donem_ay,
        "vade": p.vade,
    }


def _parse_hzm_detay(path: Path, metin: str) -> dict:
    f = fold(metin)
    kanun = ""
    m = re.search(r"(?:Kanun\s*:?\s*([0-9]{5}(?:\s*-\s*[0-9]{5})?)|([0-9]{5}(?:\s*-\s*[0-9]{5})?)\s*Kanun)", metin, re.I)
    if m:
        kanun = (m.group(1) or m.group(2) or "").strip()
    mahiyet = ""
    m = re.search(r"Mahiyet\s*:?\s*(ASIL|EK|IPTAL)", f)
    if m:
        mahiyet = m.group(1)

    personeller: list[dict] = []
    # Örn: "1 60415458520 ŞUHEDA KARA 33.030,00 0,00 30 00 0 ..."
    satir_re = re.compile(
        rf"^\s*(\d+)\s+\d{{10,11}}\s+(.+?)\s+({MONEY_RE})\s+({MONEY_RE})\s+(\d+)\s+\d+\s+(\d+)",
        re.M,
    )
    for sm in satir_re.finditer(metin):
        ad = re.sub(r"\s+", " ", sm.group(2)).strip()
        ucret = _to_dec(sm.group(3))
        ikramiye = _to_dec(sm.group(4))
        gun = int(sm.group(5))
        eksik = int(sm.group(6))
        personeller.append({
            "ad_soyad": ad,
            "ucret": ucret,
            "ikramiye": ikramiye,
            "gun": gun,
            "eksik_gun": eksik,
        })

    return {
        "dosya_adi": path.name,
        "kanun": kanun,
        "mahiyet": mahiyet,
        "sigortali_sayisi": len(personeller),
        "toplam_gun": sum(x["gun"] for x in personeller),
        "toplam_ucret": sum((x["ucret"] for x in personeller), Decimal("0")),
        "toplam_ikramiye": sum((x["ikramiye"] for x in personeller), Decimal("0")),
        "personeller": personeller,
    }


def _parse_pusula_detay(path: Path, metin: str) -> dict:
    f_all = fold(metin)
    vkn = ""
    m = re.search(r"(?:VERGI\s+DAIRESI\s+NO|TAX\s+NUMBER)\s*:?\s*(\d{10,11})", f_all)
    if m:
        vkn = m.group(1)
    donem = ""
    m = re.search(r"(?:DONEM|PERIOD)\s*:?\s*(\d{1,2}/\d{4})", f_all)
    if m:
        donem = m.group(1)

    personeller: list[dict] = []
    # Türkçe ("ÜCRET HESAP PUSULASI") veya İngilizce ("STATEMENT OF FEE ACCOUNT") sayfalar
    bloklar = re.split(r"(?:ÜCRET HESAP PUSULASI|STATEMENT OF FEE ACCOUNT)", metin, flags=re.I)
    for blok in bloklar:
        bf = fold(blok)
        if "AD SOYAD" not in bf and "NAME SURNAME" not in bf:
            continue
        ad_m = re.search(r"(?:Ad\s*Soyad|Name\s*Surname)\s*:?\s*([^\n]+)", blok, re.I)
        if not ad_m:
            continue
        ad = re.split(r"\s+(?:Bordro\s*Tür|Payroll\s*Type)\b", ad_m.group(1), flags=re.I)[0].strip()
        gun_m = re.search(r"(?:GUN\s+SAYISI|NUMBER\s+OF\s+DAYS)\s+(\d+)", bf)
        if not gun_m:
            gun_m = re.search(r"(?:SSK\s+GUN|SSK\s+DAY)\s*\n?\s*(\d+)", bf)
        gun = int(gun_m.group(1)) if gun_m else 0
        kaz_m = re.search(rf"(?:KAZANC\s+TOPLAM|INCOME\s+TOTAL)\s*:?\s*({MONEY_RE})", bf)
        kes_m = re.search(rf"(?:KESINTILER\s+TOPLAMI|YASAL\s+KESINTI\s+TOPLAMI|LEGAL\s+DEDUCTION\s+TOTAL)\s*:?\s*({MONEY_RE})", bf)
        net_m = re.search(rf"(?:NET\s+ODENEN|NET\s+PAID)\s*:?\s*({MONEY_RE})", bf)
        kaz = _to_dec(kaz_m.group(1)) if kaz_m else Decimal("0")
        kes = _to_dec(kes_m.group(1)) if kes_m else Decimal("0")
        net = _to_dec(net_m.group(1)) if net_m else Decimal("0")
        personeller.append({"ad_soyad": ad, "gun": gun, "kazanc": kaz, "kesinti": kes, "net": net})

    return {
        "dosya_adi": path.name,
        "vkn": vkn,
        "donem": donem,
        "personel_sayisi": len(personeller),
        "toplam_kazanc": sum((x["kazanc"] for x in personeller), Decimal("0")),
        "toplam_kesinti": sum((x["kesinti"] for x in personeller), Decimal("0")),
        "toplam_net": sum((x["net"] for x in personeller), Decimal("0")),
        "personeller": personeller,
    }


def _oku_tablo_satirlari(path: Path) -> list[list]:
    suf = path.suffix.lower()
    if suf == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(str(path), data_only=True)
        ws = wb[wb.sheetnames[0]]
        return [[ws.cell(r, c).value for c in range(1, ws.max_column + 1)] for r in range(1, ws.max_row + 1)]
    if suf == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(path))
        ws = wb.sheet_by_index(0)
        return [[ws.cell_value(r, c) for c in range(ws.ncols)] for r in range(ws.nrows)]
    return []


def _parse_bordro_detay(path: Path) -> dict:
    satirlar = _oku_tablo_satirlari(path)
    vkn = ""
    unvan = ""
    donem = ""
    hdr_idx: int | None = None
    col_map: dict[str, int] = {}

    for idx, row in enumerate(satirlar):
        joined = " ".join(str(x) for x in row if x not in (None, ""))
        fj = fold(joined)
        if not vkn:
            vm = re.search(r"(?:VERGI\s*NUMARASI|VERGI\s*D\./NO)[^\d]{0,40}(\d{10,11})", fj)
            if vm:
                vkn = vm.group(1)
        if not unvan:
            um = re.search(r"(?:KURUM\s*ADI|ISYERI)\s*:?\s*(.+)", joined, re.I)
            if um and "ADRES" not in fj:
                cand = re.split(r"\s{2,}|Adres", um.group(1), flags=re.I)[0].strip()
                if cand and cand.lower() != "tümü":
                    unvan = cand
        if not donem:
            dm = re.search(r"([A-ZÇĞİÖŞÜ]+)\s*[/ ]\s*(20\d{2})", fj)
            if dm and ay_no(dm.group(1)):
                donem = f"{ay_adi(ay_no(dm.group(1)))} {dm.group(2)}"
        if hdr_idx is None and ("ADI SOYADI" in fj or "ADI  SOYADI" in fj):
            hdr_idx = idx
            for c_idx, cell in enumerate(row):
                fc = fold(str(cell or "")).strip()
                if not fc:
                    continue
                if "ADI SOYADI" in fc:
                    col_map.setdefault("ad", c_idx)
                elif fc in ("T.GUN", "GUN"):
                    col_map.setdefault("gun", c_idx)
                elif fc in ("TOP.KAZANC", "TOPLAM KAZANC"):
                    col_map.setdefault("brut", c_idx)
                elif fc in ("SSK ISCI", "SSK PRIMI"):
                    col_map.setdefault("ssk", c_idx)
                elif fc in ("ISS.P.ISCI", "ISSIZLIK PRIMI"):
                    col_map.setdefault("issizlik", c_idx)
                elif fc in ("KALAN G.VER.", "KALAN GV", "GEL.VER.", "GELIR VERGISI"):
                    # KALAN G.VER. varsa öncelikli tercih edilir
                    if "KALAN" in fc or "gv" not in col_map:
                        col_map["gv"] = c_idx
                elif fc in ("DAMGA V", "DAMGA VERGISI"):
                    col_map.setdefault("dv", c_idx)
                elif fc in ("OZ.KESINTI", "OZEL KESINTI"):
                    col_map.setdefault("ozel", c_idx)
                elif fc in ("N.ODENEN", "NET ISTIHKAK", "NET KAZANC"):
                    if "N.ODENEN" in fc or "ISTIHKAK" in fc or "net" not in col_map:
                        col_map["net"] = c_idx

    personeller: list[dict] = []
    tot_gun = 0
    tot_brut = Decimal("0")
    tot_ssk = Decimal("0")
    tot_iss = Decimal("0")
    tot_gv = Decimal("0")
    tot_dv = Decimal("0")
    tot_ozel = Decimal("0")
    tot_net = Decimal("0")

    if hdr_idx is not None and "ad" in col_map:
        ad_c = col_map["ad"]
        for row in satirlar[hdr_idx + 1:]:
            raw_ad = str(row[ad_c] if ad_c < len(row) else "" or "").strip()
            fad = fold(raw_ad)
            # Tablo sonu toplam/alt satırlarında dur (altında artık satır varsa karışmasın)
            if fad.startswith("TOPLAM") or fad.startswith("LISTELENEN"):
                break
            if not raw_ad or fad.startswith("NORMAL GUN") or fad.startswith("HAFTA TATILI"):
                continue
            # TCKN veya gün değeri olmayan başlık/açıklama satırlarını atla
            brut = _to_dec(row[col_map["brut"]] if "brut" in col_map and col_map["brut"] < len(row) else 0)
            net = _to_dec(row[col_map["net"]] if "net" in col_map and col_map["net"] < len(row) else 0)
            gun_v = _to_dec(row[col_map["gun"]] if "gun" in col_map and col_map["gun"] < len(row) else 0)
            if brut == 0 and net == 0 and gun_v == 0:
                continue
            ssk = _to_dec(row[col_map["ssk"]] if "ssk" in col_map and col_map["ssk"] < len(row) else 0)
            iss = _to_dec(row[col_map["issizlik"]] if "issizlik" in col_map and col_map["issizlik"] < len(row) else 0)
            gv = _to_dec(row[col_map["gv"]] if "gv" in col_map and col_map["gv"] < len(row) else 0)
            dv = _to_dec(row[col_map["dv"]] if "dv" in col_map and col_map["dv"] < len(row) else 0)
            ozel = _to_dec(row[col_map["ozel"]] if "ozel" in col_map and col_map["ozel"] < len(row) else 0)
            tot_gun += int(gun_v)
            tot_brut += brut
            tot_ssk += ssk
            tot_iss += iss
            tot_gv += gv
            tot_dv += dv
            tot_ozel += ozel
            tot_net += net
            personeller.append({
                "ad_soyad": raw_ad,
                "gun": int(gun_v),
                "brut": brut,
                "net": net,
            })

    return {
        "dosya_adi": path.name,
        "vkn": vkn,
        "unvan": unvan,
        "donem": donem,
        "personel_sayisi": len(personeller),
        "toplam_gun": tot_gun,
        "toplam_kazanc": tot_brut,
        "toplam_ssk": tot_ssk,
        "toplam_issizlik": tot_iss,
        "toplam_gv": tot_gv,
        "toplam_dv": tot_dv,
        "toplam_ozel": tot_ozel,
        "toplam_net": tot_net,
        "personeller": personeller,
    }


def _sha_dosya(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sgk_paket_analiz(klasor: Path, watch_dir: Path | None = None) -> dict:
    """Bir müşteri SGK klasöründeki tüm belgeleri okur, özetler ve paket parmak izi çıkarır."""
    klasor = Path(klasor)
    dosyalar: list[dict] = []
    tahakkuklar: list[dict] = []
    hizmetler: list[dict] = []
    pusulalar: list[dict] = []
    bordrolar: list[dict] = []

    tum_yollar = sorted(
        (p for p in klasor.iterdir()
         if p.is_file() and not p.name.startswith("~$") and p.suffix.lower() in SGK_UZANTILAR),
        key=lambda x: ({"THK": 0, "HZM": 1, "PUSULA": 2, "BORDRO": 3, "DIGER": 4}[sgk_dosya_turu(x, "")], x.name.lower()),
    )

    for p in tum_yollar:
        sha = _sha_dosya(p)
        metin = ""
        if p.suffix.lower() == ".pdf":
            try:
                metin = pdf_metni(p, ocr=False)
            except Exception:  # noqa: BLE001
                metin = ""
        tur = sgk_dosya_turu(p, metin)
        dosyalar.append({"yol": p, "ad": p.name, "tur": tur, "sha256": sha, "size": p.stat().st_size, "mtime": p.stat().st_mtime})
        if tur == "THK":
            tahakkuklar.append(_parse_thk_detay(p, metin, watch_dir))
        elif tur == "HZM":
            hizmetler.append(_parse_hzm_detay(p, metin))
        elif tur == "PUSULA":
            pusulalar.append(_parse_pusula_detay(p, metin))
        elif tur == "BORDRO":
            bordrolar.append(_parse_bordro_detay(p))

    vkn = next((b["vkn"] for b in bordrolar if b.get("vkn")), "") or next((u["vkn"] for u in pusulalar if u.get("vkn")), "")
    unvan = next((t["unvan"] for t in tahakkuklar if t.get("unvan")), "") or next((b["unvan"] for b in bordrolar if b.get("unvan")), "")
    yil = next((t["donem_yil"] for t in tahakkuklar if t.get("donem_yil")), None)
    ay = next((t["donem_ay"] for t in tahakkuklar if t.get("donem_ay")), None)
    donem = f"{ay_adi(ay)} {yil}" if (ay and yil) else (next((b["donem"] for b in bordrolar if b.get("donem")), "") or "SGK")
    vade_dt = sgk_vade_hesapla(yil, ay)
    vade = vade_dt.isoformat() if vade_dt else next((t["vade"] for t in tahakkuklar if t.get("vade")), "")

    toplam_sgk = sum((t["odenecek"] for t in tahakkuklar), Decimal("0"))
    # Net maaş öncelikle Bordro'dan, yoksa Ücret Hesap Pusulası'ndan alınır
    bordro_net = sum((b["toplam_net"] for b in bordrolar), Decimal("0"))
    pusula_net = sum((u["toplam_net"] for u in pusulalar), Decimal("0"))
    toplam_net_maas = bordro_net if bordrolar else pusula_net

    kisi_sgk = sum(t["kisi_sayisi"] for t in tahakkuklar)
    gun_sgk = sum(t["gun_sayisi"] for t in tahakkuklar)

    h_paket = hashlib.sha256()
    for d in sorted(dosyalar, key=lambda x: x["ad"].lower()):
        h_paket.update(f"{d['ad']}:{d['sha256']}|".encode("utf-8"))

    return {
        "klasor": klasor,
        "klasor_adi": klasor.name,
        "dosyalar": dosyalar,
        "tahakkuklar": tahakkuklar,
        "hizmetler": hizmetler,
        "pusulalar": pusulalar,
        "bordrolar": bordrolar,
        "vkn": vkn,
        "unvan": unvan,
        "donem": donem,
        "donem_yil": yil,
        "donem_ay": ay,
        "vade": vade,
        "toplam_sgk": toplam_sgk,
        "toplam_sgk_metin": fmt_money(toplam_sgk),
        "toplam_net_maas": toplam_net_maas,
        "toplam_net_maas_metin": fmt_money(toplam_net_maas),
        "kisi_sayisi": kisi_sgk,
        "gun_sayisi": gun_sgk,
        "paket_sha256": h_paket.hexdigest(),
    }


def sgk_mail_taslagi(paket: dict, firma_adi: str, ek_tamamlama: bool = False) -> dict:
    """SGK klasöründeki tüm belgeler ve sayısal dökümlerle detaylı mail konusu, metni ve HTML'i üretir."""
    donem = paket.get("donem") or ""
    vade = fmt_date(paket.get("vade") or "")
    sgk_top = paket.get("toplam_sgk_metin") or "0,00"
    maas_top = paket.get("toplam_net_maas_metin") or "0,00"
    has_maas = (paket.get("toplam_net_maas") or Decimal("0")) > 0
    thk_list = paket.get("tahakkuklar") or []
    hzm_list = paket.get("hizmetler") or []
    brd_list = paket.get("bordrolar") or []
    pus_list = paket.get("pusulalar") or []
    dosyalar = paket.get("dosyalar") or []

    hitap = f"Değerli İş Ortağımız Sayın {firma_adi}," if firma_adi else "Değerli İş Ortağımız,"
    if ek_tamamlama:
        konu = f"{firma_adi} – {donem} SGK Ek Belgeler (Hizmet Listesi, Pusula, Bordro) ve Detaylı Bilgilendirme".strip(" –")
        giris = (
            f"{donem} dönemine ait SGK tahakkuk fişi daha önce tarafınıza iletilmişti. "
            f"İlgili döneme ait TÜM SGK belgeleriniz (SGK Tahakkuk Fişi, Sigortalı Hizmet Listesi, "
            f"Ücret Hesap Pusulası ve Maaş Bordrosu) ile tüm kalem ve bordro detayları aşağıda ve ekte eksiksiz olarak bilgilerinize sunulmuştur."
        )
    else:
        konu = (
            f"{firma_adi} – {donem} SGK Tahakkuk, Hizmet Listesi ve Bordro Bilgilendirmesi | "
            f"Ödenecek SGK: {sgk_top} TL" + (f" – Son Ödeme {vade}" if vade else "")
        ).strip(" –")
        giris = (
            f"{donem} dönemine ait SGK tahakkuk fişi, sigortalı hizmet listesi, ücret hesap pusulası "
            f"ve maaş bordrosu belgeleriniz ekte, tüm ödeme ve kesinti detayları ise aşağıda bilgilerinize sunulmuştur."
        )

    # ---------------- Düz metin ----------------
    lines: list[str] = [hitap, "", giris, ""]
    lines.append(f"📌 GENEL ÖZET ({donem})")
    lines.append(f"  • Ödenecek Toplam SGK Primi: {sgk_top} TL ({len(thk_list)} adet tahakkuk fişi)")
    if vade:
        lines.append(f"  • Son Ödeme Tarihi (SGK): {vade}")
    if has_maas:
        lines.append(f"  • Ödenecek Toplam Net Maaş: {maas_top} TL")
    if paket.get("kisi_sayisi"):
        lines.append(f"  • Toplam Sigortalı / Prim Günü: {paket['kisi_sayisi']} kişi / {paket['gun_sayisi']} gün")
    lines.append(f"  • Ekteki Toplam Belge Sayısı: {len(dosyalar)} dosya")
    lines.append("")

    if thk_list:
        lines.append("1) SGK TAHAKKUK FİŞLERİ DETAYI")
        for idx, t in enumerate(thk_list, 1):
            ind = f" | İndirim: {', '.join(t['indirimler'])}" if t["indirimler"] else ""
            lines.append(
                f"  {idx}. {t['kanun']} ({t['dosya_adi']}): "
                f"{t['kisi_sayisi']} kişi, {t['gun_sayisi']} gün | SPEK: {fmt_money(t['spek'])} TL | "
                f"Toplam Prim: {fmt_money(t['toplam_prim'])} TL{ind} | İşsizlik: {fmt_money(t['issizlik'])} TL | "
                f"Ödenecek Net: {fmt_money(t['odenecek'])} TL"
            )
        if len(thk_list) > 1:
            lines.append(f"  TOPLAM ÖDENECEK SGK PRİMİ: {sgk_top} TL" + (f" (Son Ödeme: {vade})" if vade else ""))
        lines.append("")

    tum_hzm_kisiler = [p for h in hzm_list for p in h["personeller"]]
    if hzm_list:
        lines.append("2) SİGORTALI HİZMET LİSTESİ ÖZETİ")
        for h in hzm_list:
            etiket = f"Kanun {h['kanun']} {h['mahiyet']}".strip()
            lines.append(
                f"  • {h['dosya_adi']} ({etiket or 'Hizmet Listesi'}): "
                f"{h['sigortali_sayisi']} sigortalı, {h['toplam_gun']} gün, "
                f"Brüt Ücret: {fmt_money(h['toplam_ucret'])} TL"
                + (f", İkramiye: {fmt_money(h['toplam_ikramiye'])} TL" if h["toplam_ikramiye"] > 0 else "")
            )
        for p in tum_hzm_kisiler[:25]:
            ikr = f" + İkramiye: {fmt_money(p['ikramiye'])} TL" if p["ikramiye"] > 0 else ""
            eks = f" (Eksik gün: {p['eksik_gun']})" if p["eksik_gun"] > 0 else ""
            lines.append(f"    - {p['ad_soyad']}: {p['gun']} gün | Brüt: {fmt_money(p['ucret'])} TL{ikr}{eks}")
        if len(tum_hzm_kisiler) > 25:
            lines.append(f"    ... ve {len(tum_hzm_kisiler) - 25} sigortalı (tam liste ekteki Hizmet Listesi PDF'indedir)")
        lines.append("")

    if brd_list or pus_list:
        lines.append("3) ÜCRET BORDROSU & HESAP PUSULASI ÖZETİ")
        if brd_list:
            for b in brd_list:
                lines.append(
                    f"  • {b['dosya_adi']}: {b['personel_sayisi']} personel, {b['toplam_gun']} gün | "
                    f"Brüt Kazanç: {fmt_money(b['toplam_kazanc'])} TL | SGK İşçi: {fmt_money(b['toplam_ssk'])} TL | "
                    f"İşsizlik İşçi: {fmt_money(b['toplam_issizlik'])} TL | Gelir V.: {fmt_money(b['toplam_gv'])} TL | "
                    f"Damga V.: {fmt_money(b['toplam_dv'])} TL"
                    + (f" | Özel Kesinti: {fmt_money(b['toplam_ozel'])} TL" if b["toplam_ozel"] > 0 else "")
                    + f" | Ödenecek Net Maaş: {fmt_money(b['toplam_net'])} TL"
                )
                for p in b["personeller"][:25]:
                    lines.append(f"    - {p['ad_soyad']}: {p['gun']} gün | Brüt: {fmt_money(p['brut'])} TL | Net: {fmt_money(p['net'])} TL")
                if len(b["personeller"]) > 25:
                    lines.append(f"    ... ve {len(b['personeller']) - 25} personel (tam döküm ekteki Bordro dosyasındadır)")
        else:
            for u in pus_list:
                lines.append(
                    f"  • {u['dosya_adi']}: {u['personel_sayisi']} personel | "
                    f"Kazanç Toplam: {fmt_money(u['toplam_kazanc'])} TL | Kesinti: {fmt_money(u['toplam_kesinti'])} TL | "
                    f"Ödenecek Net Maaş: {fmt_money(u['toplam_net'])} TL"
                )
                for p in u["personeller"][:25]:
                    lines.append(f"    - {p['ad_soyad']}: {p['gun']} gün | Brüt: {fmt_money(p['kazanc'])} TL | Net: {fmt_money(p['net'])} TL")
        lines.append("")

    if dosyalar:
        lines.append("4) EKTE SUNULAN BELGELER")
        for d in dosyalar:
            lines.append(f"  • {d['ad']} ({TUR_ETIKET.get(d['tur'], 'Belge')})")
        lines.append("")

    kapanis = "Bilgilerinize sunar, iyi çalışmalar dileriz."
    imza = composer._imza()
    lines.append(kapanis)
    if imza:
        lines += ["", imza]
    text = "\n".join(lines)

    # ---------------- HTML ----------------
    e = html.escape
    h: list[str] = [f"<p style='margin:0 0 12px'>{e(hitap)}</p>"]
    h.append(
        '<table cellpadding="0" cellspacing="0" style="width:100%;margin:0 0 16px;'
        'background:#eff6ff;border-left:4px solid #1e3a8a;border-radius:8px">'
        '<tr><td style="padding:12px 16px;font-size:13.5px">'
        '<div style="font-weight:700;color:#1e3a8a;margin-bottom:6px">📌 SGK &amp; BORDRO GENEL ÖZETİ</div>'
        f'<div><b>Ödenecek Toplam SGK Primi:</b> {e(sgk_top)} TL ({len(thk_list)} tahakkuk fişi)</div>'
        + (f'<div><b>Son Ödeme Tarihi (SGK):</b> {e(vade)}</div>' if vade else "")
        + (f'<div><b>Ödenecek Toplam Net Maaş:</b> {e(maas_top)} TL</div>' if has_maas else "")
        + (f'<div><b>Sigortalı / Gün:</b> {paket["kisi_sayisi"]} kişi / {paket["gun_sayisi"]} gün</div>' if paket.get("kisi_sayisi") else "")
        + f'<div><b>Dönem &amp; Ekler:</b> {e(donem)} ({len(dosyalar)} belge ektedir)</div>'
        + '</td></tr></table>'
    )
    h.append(f"<p style='margin:0 0 14px'>{e(giris)}</p>")

    if thk_list:
        h.append('<div style="font-weight:700;color:#1e3a8a;margin:10px 0 6px;font-size:13.5px">1. SGK Tahakkuk Fişleri Dökümü</div>')
        h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;width:100%;margin:0 0 14px;font-size:12.5px;font-variant-numeric:tabular-nums">')
        h.append('<tr style="background:#f5f5f7"><th align="left" style="padding:7px 8px;border-bottom:1px solid #d2d2d7">Kanun / Belge</th>'
                 '<th align="right" style="padding:7px 8px;border-bottom:1px solid #d2d2d7">Kişi / Gün</th>'
                 '<th align="right" style="padding:7px 8px;border-bottom:1px solid #d2d2d7">SPEK</th>'
                 '<th align="right" style="padding:7px 8px;border-bottom:1px solid #d2d2d7">İndirim / İşsizlik</th>'
                 '<th align="right" style="padding:7px 8px;border-bottom:1px solid #d2d2d7">Ödenecek Net</th></tr>')
        for t in thk_list:
            ind_txt = ", ".join(t["indirimler"]) if t["indirimler"] else "—"
            h.append(
                f'<tr><td style="padding:7px 8px;border-bottom:1px solid #e5e5ea"><b>{e(t["kanun"])}</b><br><span style="color:#64748b;font-size:11px">{e(t["dosya_adi"])}</span></td>'
                f'<td align="right" style="padding:7px 8px;border-bottom:1px solid #e5e5ea">{t["kisi_sayisi"]} / {t["gun_sayisi"]}</td>'
                f'<td align="right" style="padding:7px 8px;border-bottom:1px solid #e5e5ea">{e(fmt_money(t["spek"]))} TL</td>'
                f'<td align="right" style="padding:7px 8px;border-bottom:1px solid #e5e5ea"><span style="font-size:11px;color:#475569">{e(ind_txt)}</span><br>İşsz: {e(fmt_money(t["issizlik"]))} TL</td>'
                f'<td align="right" style="padding:7px 8px;border-bottom:1px solid #e5e5ea;font-weight:700">{e(fmt_money(t["odenecek"]))} TL</td></tr>'
            )
        if len(thk_list) > 1:
            h.append(
                f'<tr style="background:#eff6ff"><td colspan="4" style="padding:7px 8px;font-weight:700;color:#1e3a8a">TOPLAM ÖDENECEK SGK PRİMİ</td>'
                f'<td align="right" style="padding:7px 8px;font-weight:700;color:#1e3a8a">{e(sgk_top)} TL</td></tr>'
            )
        h.append("</table>")

    if hzm_list:
        h.append('<div style="font-weight:700;color:#1e3a8a;margin:10px 0 6px;font-size:13.5px">2. Sigortalı Hizmet Listesi Özeti</div>')
        h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;width:100%;margin:0 0 14px;font-size:12.5px;font-variant-numeric:tabular-nums">')
        h.append('<tr style="background:#f5f5f7"><th align="left" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Sigortalı Adı Soyadı</th>'
                 '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Gün</th>'
                 '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Brüt Ücret</th>'
                 '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">İkramiye / Eksik</th></tr>')
        for p in tum_hzm_kisiler[:25]:
            det_parts = []
            if p["ikramiye"] > 0:
                det_parts.append(f"İkramiye: {fmt_money(p['ikramiye'])} TL")
            if p["eksik_gun"] > 0:
                det_parts.append(f"Eksik: {p['eksik_gun']} gün")
            h.append(
                f'<tr><td style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{e(p["ad_soyad"])}</td>'
                f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{p["gun"]}</td>'
                f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{e(fmt_money(p["ucret"]))} TL</td>'
                f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{e(", ".join(det_parts) or "—")}</td></tr>'
            )
        if len(tum_hzm_kisiler) > 25:
            h.append(f'<tr><td colspan="4" style="padding:6px 8px;color:#64748b">... ve {len(tum_hzm_kisiler) - 25} sigortalı (tam liste ekteki Hizmet Listesi PDF\'indedir).</td></tr>')
        h.append("</table>")

    if brd_list or pus_list:
        h.append('<div style="font-weight:700;color:#1e3a8a;margin:10px 0 6px;font-size:13.5px">3. Ücret Bordrosu &amp; Hesap Pusulası Özeti</div>')
        kaynak_list = brd_list if brd_list else pus_list
        for b in kaynak_list:
            if brd_list:
                ozet_satir = (
                    f'<b>Brüt:</b> {e(fmt_money(b["toplam_kazanc"]))} TL &nbsp;|&nbsp; '
                    f'<b>SGK+İşsz:</b> {e(fmt_money(b["toplam_ssk"] + b["toplam_issizlik"]))} TL &nbsp;|&nbsp; '
                    f'<b>Gelir+Damga V.:</b> {e(fmt_money(b["toplam_gv"] + b["toplam_dv"]))} TL &nbsp;|&nbsp; '
                    f'<b>Ödenecek Net Maaş:</b> <b style="color:#1e3a8a">{e(fmt_money(b["toplam_net"]))} TL</b>'
                )
            else:
                ozet_satir = (
                    f'<b>Kazanç Toplam:</b> {e(fmt_money(b["toplam_kazanc"]))} TL &nbsp;|&nbsp; '
                    f'<b>Yasal Kesinti:</b> {e(fmt_money(b["toplam_kesinti"]))} TL &nbsp;|&nbsp; '
                    f'<b>Ödenecek Net Maaş:</b> <b style="color:#1e3a8a">{e(fmt_money(b["toplam_net"]))} TL</b>'
                )
            h.append(f'<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:12.5px">{ozet_satir}</div>')
            h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;width:100%;margin:0 0 14px;font-size:12.5px;font-variant-numeric:tabular-nums">')
            h.append('<tr style="background:#f5f5f7"><th align="left" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Personel</th>'
                     '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Gün</th>'
                     '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Brüt Kazanç</th>'
                     '<th align="right" style="padding:6px 8px;border-bottom:1px solid #d2d2d7">Net Ödenen</th></tr>')
            for p in b["personeller"][:25]:
                brut_v = p.get("brut", p.get("kazanc", Decimal("0")))
                h.append(
                    f'<tr><td style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{e(p["ad_soyad"])}</td>'
                    f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{p["gun"]}</td>'
                    f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea">{e(fmt_money(brut_v))} TL</td>'
                    f'<td align="right" style="padding:6px 8px;border-bottom:1px solid #e5e5ea;font-weight:700">{e(fmt_money(p["net"]))} TL</td></tr>'
                )
            if len(b["personeller"]) > 25:
                h.append(f'<tr><td colspan="4" style="padding:6px 8px;color:#64748b">... ve {len(b["personeller"]) - 25} personel (tam bordro ekteki dosyadadır).</td></tr>')
            h.append("</table>")

    if dosyalar:
        h.append('<div style="background:#f8fafc;border-radius:8px;padding:10px 14px;margin:8px 0 14px;font-size:12.5px">')
        h.append('<div style="font-weight:700;color:#1e3a8a;margin-bottom:4px">📎 Ekte Sunulan Belgeler</div>')
        for d in dosyalar:
            h.append(f'<div>• <b>{e(d["ad"])}</b> ({e(TUR_ETIKET.get(d["tur"], "Belge"))})</div>')
        h.append("</div>")

    h.append(f"<p style='margin:0 0 12px'>{e(kapanis)}</p>")
    if imza:
        h.append('<p style="color:#6e6e73;margin:0">' + "<br>".join(e(x) for x in imza.split("\n")) + "</p>")

    return {
        "senaryo": "ODEME_COKLU" if len(thk_list) > 1 else "ODEME_TEK",
        "konu": konu,
        "metin": text,
        "html": composer._kurumsal_cerceve("".join(h), "SGK Tahakkuk, Hizmet & Bordro Bilgilendirmesi"),
    }
