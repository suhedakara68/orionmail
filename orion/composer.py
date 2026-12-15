"""
Mail taslağı oluşturucu
=======================
Senaryolar:
  ODEME_TEK        : Tek kalemde ödeme var
  ODEME_COKLU      : Birden fazla kalemde ödeme var (KDV + 5035/damga vb.) -> genel toplam + döküm
  SADECE_EK        : Ana vergide (KDV vb.) ödeme 0,00; yalnızca damga/ek satırda ödeme var
  SIFIR            : Toplam ödenecek 0,00 (tam mahsup / istisna) -> bilgilendirme
  BILINMIYOR       : Tutar okunamadı (Kontrol Gerekli)
Hatırlatma (HATIRLATMA) için ayrı metin üretilir.

Rehberdeki "Özel Hitap / Kısa Not" alanı MÜŞTERİYE GİDEN MAİLE EKLENMEZ
(ör. "DİKKAT: KDV GİTMİYOR" gibi iç notlar içerebildiği için); yalnızca onay ekranında gösterilir.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from .config import settings, RESOURCE_DIR
from .pdf_parser import ParseSonuc, KONU_ETIKET, BELGE_ETIKET
from .utils import parse_money, fmt_money, fmt_date


def senaryo_belirle(p: ParseSonuc) -> str:
    if not p.kalemler and not p.toplam:
        return "BILINMIYOR"
    toplam = parse_money(p.toplam) or Decimal("0")
    if toplam == 0:
        return "SIFIR"
    odemeli = [k for k in p.kalemler if k.odenecek_d > 0]
    ana_kod = p.ana_vergi_kodu or (p.kalemler[0].kod if p.kalemler else "")
    ana_kalemler = [k for k in p.kalemler if k.kod == ana_kod]
    ana_odenecek = sum((k.odenecek_d for k in ana_kalemler), Decimal("0"))
    if ana_kalemler and ana_odenecek == 0 and odemeli:
        return "SADECE_EK"
    if len(odemeli) > 1:
        return "ODEME_COKLU"
    return "ODEME_TEK"


SENARYO_ETIKET = {
    "ODEME_TEK": "Ödeme var",
    "ODEME_COKLU": "Çoklu kalem (KDV + ek satır)",
    "SADECE_EK": "Yalnızca damga / ek satır",
    "SIFIR": "Sıfır / Mahsup / İstisna",
    "BILINMIYOR": "Tutar okunamadı",
}


def _konu_etiket(p: ParseSonuc) -> str:
    k = p.konu
    if k in KONU_ETIKET:
        return KONU_ETIKET[k]
    if p.ana_vergi_adi:
        return p.ana_vergi_adi.title()
    return k or "Vergi"


def _ana_vergi_kisa(p: ParseSonuc) -> str:
    """'KDV' gibi kısa ad (senaryo cümleleri için)."""
    k = p.konu
    if k in ("KDV", "KDV1"):
        return "KDV"
    if k == "KDV2":
        return "KDV2 (tevkifat)"
    return _konu_etiket(p)


def _imza() -> str:
    parts = [settings.get("OFIS_IMZA").replace("\\n", "\n").strip()]
    if not parts[0]:
        parts = [settings.get("OFIS_ADI") or ""]
    if settings.get("OFIS_TELEFON"):
        parts.append("Tel: " + settings.get("OFIS_TELEFON"))
    return "\n".join(x for x in parts if x)


def olustur(p: ParseSonuc, firma_adi: str, tur: str = "TAHAKKUK", bugun: date | None = None) -> dict:
    """Mail konusu, düz metin ve HTML gövde üretir."""
    senaryo = senaryo_belirle(p)
    konu_et = _konu_etiket(p)
    ana_kisa = _ana_vergi_kisa(p)
    donem = p.donem_metni
    toplam = p.toplam or "—"
    vade = fmt_date(p.vade) if p.vade else ""
    belge = BELGE_ETIKET.get(p.dosya.belge_turu, "Tahakkuk Fişi")
    hitap = f"Değerli İş Ortağımız Sayın {firma_adi}," if firma_adi else "Değerli İş Ortağımız,"
    odemeli = [k for k in p.kalemler if k.odenecek_d > 0]

    # ---------------- Konu ----------------
    bas = f"{firma_adi} – {donem} {konu_et}".strip(" –")
    kalan_gun: int | None = None
    if p.vade and bugun:
        try:
            kalan_gun = (date.fromisoformat(p.vade) - bugun).days
        except ValueError:
            kalan_gun = None
    son_gun_mu = tur == "SON_GUN" or (tur == "HATIRLATMA" and kalan_gun == 0)

    if tur == "SON_GUN":
        subject = f"SON GÜN ÇAĞRISI: {bas} | Ödenecek: {toplam} TL" + (f" – Son Ödeme BUGÜN ({vade})" if vade else " – Son Ödeme BUGÜN")
    elif tur == "HATIRLATMA":
        kalan = ""
        if kalan_gun is not None:
            kalan = "bugün son gün" if kalan_gun == 0 else (f"{kalan_gun} gün kaldı" if kalan_gun > 0 else f"{-kalan_gun} gün geçti")
        subject = f"Vade Hatırlatma: {bas} | {toplam} TL – Son Ödeme {vade}" + (f" ({kalan})" if kalan else "")
    elif senaryo == "SIFIR":
        subject = f"{bas} Tahakkuku | Ödenecek Tutar Yoktur (Bilgilendirme)"
    elif senaryo == "SADECE_EK":
        subject = f"{bas} Tahakkuku | Yalnızca Damga/Ek Satır Ödemesi: {toplam} TL – Son Ödeme {vade}"
    elif senaryo == "BILINMIYOR":
        subject = f"{bas} Tahakkuku"
    else:
        subject = f"{bas} Tahakkuku | Ödenecek: {toplam} TL" + (f" – Son Ödeme {vade}" if vade else "")

    # ---------------- Gövde paragrafları ----------------
    paras: list[str] = []
    if son_gun_mu:
        paras.append(f"{donem} dönemine ait {konu_et} tahakkuk ödemeniz için BUGÜN SON ÖDEME GÜNÜDÜR"
                     + (f" ({vade}). " if vade else ". ")
                     + f"Ödenecek toplam tutar {toplam} TL'dir.")
        paras.append("Tahakkuk fişiniz (THK) ekte bilgilerinize sunulmuş olup, gecikme zammı oluşmaması ve "
                     "varsa indirim/teşvik haklarınızın kaybolmaması adına ödemenizi gün sonuna kadar tamamlamanızı "
                     "önemle rica ederiz. Ödemeyi gerçekleştirdiyseniz bu mesajı dikkate almayınız.")
    elif tur == "HATIRLATMA":
        paras.append(f"{donem} dönemine ait {konu_et} tahakkukunuzun son ödeme tarihi "
                     f"{vade} olup yaklaşmaktadır. Ödenecek toplam tutar {toplam} TL'dir.")
        paras.append("Tahakkuk fişiniz (THK) ekte bilgilerinize sunulmuştur. Ödemeyi henüz gerçekleştirmediyseniz "
                     "vade tarihine kadar yapmanızı rica ederiz. Ödemeyi yaptıysanız bu mesajı dikkate almayınız.")
    elif senaryo == "SIFIR":
        paras.append(f"{donem} dönemine ait {konu_et} {belge.lower()} ekte bilgilerinize sunulmuştur.")
        paras.append("Bu dönem için ödenecek tutar bulunmamaktadır (mahsup / istisna / devreden nedeniyle). "
                     "Bu mesaj bilgilendirme amaçlıdır.")
    elif senaryo == "SADECE_EK":
        ek_adlar = ", ".join(sorted({k.ad for k in odemeli}))
        paras.append(f"{donem} dönemine ait {konu_et} {belge.lower()} ekte bilgilerinize sunulmuştur.")
        paras.append(f"{ana_kisa} ödenecek tutarı bulunmamaktadır; yalnızca damga vergisi / ek satır "
                     f"ödemesi bulunmaktadır ({ek_adlar}). Ödenecek toplam tutar {toplam} TL"
                     + (f", son ödeme tarihi {vade}'dir." if vade else "'dir."))
    elif senaryo == "ODEME_COKLU":
        paras.append(f"{donem} dönemine ait {konu_et} {belge.lower()} ekte bilgilerinize sunulmuştur.")
        paras.append(f"Ödenecek GENEL TOPLAM tutar {toplam} TL"
                     + (f", son ödeme tarihi {vade}'dir." if vade else "'dir.")
                     + " Tutarın kalem bazlı dökümü aşağıdadır:")
    elif senaryo == "BILINMIYOR":
        paras.append(f"{donem} dönemine ait {konu_et} {belge.lower()} ekte bilgilerinize sunulmuştur.")
    else:
        paras.append(f"{donem} dönemine ait {konu_et} {belge.lower()} ekte bilgilerinize sunulmuştur.")
        paras.append(f"Ödenecek tutar {toplam} TL" + (f", son ödeme tarihi {vade}'dir." if vade else "'dir."))

    # Kalem dökümü (ödeme olan her senaryoda gösterilir)
    goster_dokum = senaryo in ("ODEME_COKLU", "SADECE_EK") or (tur in ("HATIRLATMA", "SON_GUN") and len(odemeli) > 1)
    dokum_satirlar = [k for k in p.kalemler] if goster_dokum else []

    kapanis = "Bilgilerinize sunar, iyi çalışmalar dileriz."
    imza = _imza()

    # ---------------- Düz metin ----------------
    lines = [hitap, ""]
    for para in paras:
        lines += [para, ""]
    if dokum_satirlar:
        for k in dokum_satirlar:
            v = f"  (Vade: {fmt_date(k.vade)})" if k.vade else ""
            lines.append(f"  • {k.kod} – {k.ad}: {k.odenecek} TL{v}")
        lines.append(f"  GENEL TOPLAM: {toplam} TL")
        lines.append("")
    lines.append(kapanis)
    if imza:
        lines += ["", imza]
    text = "\n".join(lines)

    # ---------------- HTML ----------------
    e = html.escape
    h = [f"<p style='margin:0 0 12px'>{e(hitap)}</p>"]
    if senaryo != "SIFIR" and (toplam != "—" or vade):
        vurgu_bg = "#fef2f2" if son_gun_mu else "#eff6ff"
        vurgu_bd = "#dc2626" if son_gun_mu else "#1e3a8a"
        vurgu_renk = "#991b1b" if son_gun_mu else "#1e3a8a"
        h.append(
            f'<table cellpadding="0" cellspacing="0" style="width:100%;margin:0 0 16px;'
            f'background:{vurgu_bg};border-left:4px solid {vurgu_bd};border-radius:8px">'
            f'<tr><td style="padding:12px 16px;font-size:13.5px">'
            f'<div style="font-weight:700;color:{vurgu_renk};margin-bottom:6px">'
            f'{"🔴 SON ÖDEME GÜNÜ ÖZETİ" if son_gun_mu else "📌 ÖDEME VE VADE ÖZETİ"}</div>'
            + (f'<div><b>Ödenecek Tutar:</b> {e(toplam)} TL</div>' if toplam != "—" else "")
            + (f'<div><b>Son Ödeme Tarihi:</b> {e(vade)}</div>' if vade else "")
            + f'<div><b>Belge:</b> {e(belge)} ({e(donem)})</div>'
            + '</td></tr></table>'
        )
    for para in paras:
        h.append(f"<p style='margin:0 0 12px'>{e(para)}</p>")
    if dokum_satirlar:
        h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;width:100%;'
                 'margin:8px 0 16px;font-variant-numeric:tabular-nums">')
        h.append('<tr style="background:#f5f5f7"><th align="left" style="padding:8px 10px;border-bottom:1px solid #d2d2d7">Kalem</th>'
                 '<th align="right" style="padding:8px 10px;border-bottom:1px solid #d2d2d7">Ödenecek</th>'
                 '<th align="right" style="padding:8px 10px;border-bottom:1px solid #d2d2d7">Vade</th></tr>')
        for k in dokum_satirlar:
            h.append(f'<tr><td style="padding:8px 10px;border-bottom:1px solid #e5e5ea">{e(k.kod)} – {e(k.ad)}</td>'
                     f'<td align="right" style="padding:8px 10px;border-bottom:1px solid #e5e5ea">{e(k.odenecek)} TL</td>'
                     f'<td align="right" style="padding:8px 10px;border-bottom:1px solid #e5e5ea">{e(fmt_date(k.vade))}</td></tr>')
        h.append(f'<tr><td style="padding:8px 10px;font-weight:600">GENEL TOPLAM</td>'
                 f'<td align="right" style="padding:8px 10px;font-weight:600">{e(toplam)} TL</td><td></td></tr>')
        h.append("</table>")
    h.append(f"<p style='margin:0 0 12px'>{e(kapanis)}</p>")
    if imza:
        h.append('<p style="color:#6e6e73;margin:0">' + "<br>".join(e(x) for x in imza.split("\n")) + "</p>")

    alt_baslik = "Son Ödeme Hatırlatması" if tur in ("HATIRLATMA", "SON_GUN") else "Tahakkuk & Ödeme Bilgilendirmesi"
    return {"senaryo": senaryo, "konu": subject, "metin": text, "html": _kurumsal_cerceve("".join(h), alt_baslik)}


def _kurumsal_cerceve(ic_html: str, alt_baslik: str = "Müşteri Bilgilendirme") -> str:
    """Tüm giden mailleri Orion Denetim Mali Müşavirlik antetli kurumsal HTML çerçevesine sarar."""
    e = html.escape
    ofis = settings.get("OFIS_ADI") or "Orion Denetim Mali Müşavirlik"
    tel = settings.get("OFIS_TELEFON") or "(216) 450 40 40"
    mail = settings.get("MAIL_FROM") or settings.get("SMTP_USER") or "info@oriondenetim.com.tr"
    return (
        '<div style="background:#f3f4f6;padding:20px 12px;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Helvetica,Arial,sans-serif">'
        '<table cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;margin:0 auto;background:#ffffff;'
        'border-radius:12px;overflow:hidden;border:1px solid #e5e7eb">'
        '<tr><td style="background:#1e3a8a;padding:18px 24px;color:#ffffff">'
        '<table cellpadding="0" cellspacing="0" style="width:100%"><tr>'
        '<td style="width:42px;vertical-align:middle">'
        '<div style="width:36px;height:36px;border-radius:8px;background:#ffffff;color:#1e3a8a;'
        'font-weight:800;font-size:18px;line-height:36px;text-align:center">M</div>'
        '</td>'
        '<td style="padding-left:12px;vertical-align:middle">'
        f'<div style="font-size:16px;font-weight:700;letter-spacing:.2px">{e(ofis)}</div>'
        f'<div style="font-size:12px;color:#bfdbfe;margin-top:2px">{e(alt_baslik)}</div>'
        '</td></tr></table></td></tr>'
        '<tr><td style="padding:24px;font-size:14px;line-height:1.62;color:#1d1d1f">'
        f'{ic_html}'
        '</td></tr>'
        '<tr><td style="background:#f8fafc;padding:16px 24px;border-top:1px solid #e5e7eb;font-size:12px;color:#64748b;line-height:1.5">'
        f'<b style="color:#1e3a8a">{e(ofis)}</b><br>'
        'K.Bakkalköy Tevfik Fikret Cd. No.42/9 Ataşehir – İSTANBUL<br>'
        f'Tel: {e(tel)} &nbsp;|&nbsp; E-posta: <a href="mailto:{e(mail)}" style="color:#1e3a8a;text-decoration:none">{e(mail)}</a>'
        '</td></tr></table></div>'
    )


def metinden_html(text: str) -> str:
    """Kullanıcının elle düzenlediği veya şablondan seçtiği düz metni kurumsal HTML maile dönüştürür."""
    e = html.escape
    blocks = [b.strip("\r") for b in (text or "").split("\n\n")]
    out = []
    for b in blocks:
        if not b.strip():
            continue
        lines = b.split("\n")
        if any(ln.lstrip().startswith("•") for ln in lines) or any(k in b for k in ("Ödenecek Tutar:", "Son Ödeme Tarihi", "29 Ocak 2027", "Son Başvuru")):
            out.append(
                '<div style="background:#eff6ff;border-left:4px solid #1e3a8a;border-radius:8px;'
                'padding:12px 16px;margin:0 0 14px;color:#1e293b">'
                + "<br>".join(e(line) for line in lines)
                + "</div>"
            )
        else:
            out.append("<p style='margin:0 0 12px'>" + "<br>".join(e(line) for line in lines) + "</p>")
    return _kurumsal_cerceve("".join(out), "Müşteri Bilgilendirme & Sirküler")


# ============================================================================
# Gmail Tarzı Hazır Hatırlatma / Bilgilendirme Şablonları
# ============================================================================
SABLONLAR = [
    {
        "kod": "SON_GUN_CAGRISI",
        "etiket": "🔴 Son Gün Vergi / Prim Ödeme Çağrısı (Herkese Toplu)",
        "konu_kisa": "SON GÜN",
        "konu": "SON GÜN ÇAĞRISI: {firma} – {donem} {vergi_baslik} Ödemeleri Bugün Son Gündür",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait {vergi_metin} tahakkuk ödemeleriniz için BUGÜN SON ÖDEME GÜNÜDÜR.\n\n"
            "{tutar_vade_satiri}"
            "Gecikme zammı oluşmaması ve SGK teşvik/indirim haklarınızın kaybolmaması adına ödemelerinizi "
            "bugün gün sonuna kadar İnteraktif Vergi Dairesi veya anlaşmalı bankalar üzerinden tamamlamanızı önemle hatırlatırız.\n\n"
            "Ödemenizi gerçekleştirdiyseniz bu hatırlatmayı dikkate almayınız.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "KDV_TAHAKKUK",
        "etiket": "KDV Tahakkuk & Ödeme Bilgilendirmesi",
        "konu_kisa": "KDV",
        "konu": "{firma} – {donem} KDV Tahakkuk ve Ödeme Bilgilendirmesi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait Katma Değer Vergisi (KDV) tahakkuk bilgileriniz hazırlanmıştır.\n\n"
            "{tutar_vade_satiri}"
            "Ödemenizi son ödeme tarihine kadar İnteraktif Vergi Dairesi veya anlaşmalı bankalar üzerinden gerçekleştirmenizi rica ederiz.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "KDV2_TAHAKKUK",
        "etiket": "KDV2 (Tevkifat) Tahakkuk Hatırlatması",
        "konu_kisa": "KDV2",
        "konu": "{firma} – {donem} KDV2 (Tevkifat) Tahakkuk Bilgilendirmesi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait 2 No.lu KDV (Tevkifat) tahakkukunuz oluşturulmuştur.\n\n"
            "{tutar_vade_satiri}"
            "Sorumlu sıfatıyla beyan edilen KDV2 ödemenizi vade tarihine kadar yapmanızı önemle hatırlatırız.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "DAMGA_VERGISI",
        "etiket": "Damga Vergisi / 5035 Ödeme Hatırlatması",
        "konu_kisa": "DAMGA",
        "konu": "{firma} – {donem} Damga Vergisi Ödeme Bilgilendirmesi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait beyanname Damga Vergisi (5035) tahakkukunuz aşağıda bilgilerinize sunulmuştur.\n\n"
            "{tutar_vade_satiri}"
            "İlgili dönem için ana vergi ödemesi bulunmayıp yalnızca damga vergisi ödemesi yer almaktadır.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "MUHTASAR_SGK",
        "etiket": "Muhtasar ve Prim Hizmet (MUHSGK) Hatırlatması",
        "konu_kisa": "MUH/SGK",
        "konu": "{firma} – {donem} Muhtasar ve SGK Prim Ödeme Bilgilendirmesi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait Muhtasar ve Prim Hizmet Beyannamesi tahakkuklarınız hazırlanmıştır.\n\n"
            "{tutar_vade_satiri}"
            "SGK prim teşvik ve indirimlerinizin yanmaması adına ödemelerinizi vade tarihini geçirmeden yapmanızı rica ederiz.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "GECICI_VERGI",
        "etiket": "Geçici Vergi Tahakkuk & Vade Hatırlatması",
        "konu_kisa": "GEÇİCİ",
        "konu": "{firma} – {donem} Geçici Vergi Tahakkuk Bilgilendirmesi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait Geçici Vergi tahakkukunuz hazırlanmıştır.\n\n"
            "{tutar_vade_satiri}"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "VADE_3_GUN",
        "etiket": "Son Ödeme (Vade) Yaklaşıyor Hatırlatması",
        "konu_kisa": "VADE",
        "konu": "Vade Hatırlatma: {firma} – {donem} Vergi/Prim Son Ödeme Uyarısı",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait tahakkuk ödemenizin son ödeme tarihi yaklaşmaktadır.\n\n"
            "{tutar_vade_satiri}"
            "Gecikme zammı oluşmaması adına ödemenizi vade tarihine kadar tamamlamanızı rica ederiz. "
            "Ödemenizi gerçekleştirdiyseniz bu hatırlatmayı dikkate almayınız.\n\n"
            "İyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "EVRAK_FATURA",
        "etiket": "Aylık Evrak / Fatura Talep Maili",
        "konu_kisa": "EVRAK",
        "konu": "{firma} – {donem} Ayı Evrak ve Fatura Talebi",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait beyannamelerinizin sağlıklı ve süresinde hazırlanabilmesi için;\n"
            "  • Alış / gider faturaları ve fişlerinizi\n"
            "en geç ayın 20'sine kadar ofisimize iletmenizi rica ederiz.\n\n"
            "Beyanname süreçlerimizde aksama yaşanmaması adına, ayın 20'sine kadar evrakları tarafımıza "
            "ulaşmayan mükelleflerimizin beyannamelerinin boş olarak gönderileceğini hatırlatır, "
            "anlayışınız için teşekkür ederiz.\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "BA_BS_MUTABAKAT",
        "etiket": "Cari Hesap / Mutabakat Hatırlatması",
        "konu_kisa": "MUTABAKAT",
        "konu": "{firma} – {donem} Dönemi Cari / Fatura Mutabakat Kontrolü",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemi kayıtlarımızın kontrolü kapsamında alış/satış faturalarınızda eksik belge kalmaması adına "
            "cari mutabakatlarınızı gözden geçirmenizi ve henüz tarafımıza ulaşmayan belgeleri iletmenizi rica ederiz.\n\n"
            "İyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "SIFIR_BILGI",
        "etiket": "Ödeme Çıkmadı / Sıfır Tahakkuk Bilgilendirmesi",
        "konu_kisa": "BİLGİ",
        "konu": "{firma} – {donem} Beyanname Bilgilendirmesi (Ödenecek Tutar Yoktur)",
        "metin": (
            "Sayın {firma},\n\n"
            "{donem} dönemine ait beyannameniz onaylanmış olup devreden/mahsup/istisna nedeniyle bu dönem "
            "ödenecek tutar bulunmamaktadır. Bu e-posta bilgilendirme amaçlıdır.\n\n"
            "İyi çalışmalar dileriz.{imza_blok}"
        ),
    },
    {
        "kod": "SIRKULER_2026_096",
        "etiket": "Sirküler 2026/096 – Vergi Borçlarında %18 Faizle Tecil ve Taksitlendirme",
        "konu_kisa": "SİRKÜLER 2026/096",
        "varsayilan_ek": "ekler/Sirkuler_2026-096_tecil-taksit.pdf",
        "konu": "Bilgilendirme: Vergi Borçlarında %18 Faizle Taksitlendirme İmkânı (Sirküler 2026/096)",
        "metin": (
            "Sayın Müşterimiz,\n\n"
            "03.12.2026 tarihli Resmî Gazete'de yayımlanan Tebliğ ile vadesi 30.11.2026 (dahil) itibarıyla dolmuş "
            "vergi borçlarının yıllık %18 faizle 36, 48, 60 veya 72 aya kadar taksitlendirilmesine imkân tanınmıştır. "
            "(10 milyon TL'ye kadar olan borçlarda teminat aranmamaktadır.)\n\n"
            "Düzenlemeden yararlanmak istemeniz halinde, başvuruların zamanında ve eksiksiz tamamlanabilmesi için en geç "
            "29 Ocak 2027 tarihine kadar büromuza bilgi vermenizi rica ederiz.\n\n"
            "Detaylı açıklamaların yer aldığı 2026/096 sayılı sirkülerimiz PDF olarak ektedir. "
            "Size özel değerlendirme ve her türlü sorunuz için ekibimizle her zaman iletişime geçebilirsiniz.\n\n"
            "Saygılarımızla,\n"
            "Orion Denetim Mali Müşavirlik\n"
            "(216) 450 40 40 | info@oriondenetim.com.tr"
        ),
    },
    {
        "kod": "SERBEST",
        "etiket": "Serbest / Özel Duyuru Maili",
        "konu_kisa": "DUYURU",
        "konu": "{firma} – Bilgilendirme",
        "metin": (
            "Sayın {firma},\n\n"
            "\n\n"
            "Bilgilerinize sunar, iyi çalışmalar dileriz.{imza_blok}"
        ),
    },
]


_VERGI_ADLARI = {
    "KDV": ("KDV", "Katma Değer Vergisi (KDV)"),
    "KDV1": ("KDV", "Katma Değer Vergisi (KDV)"),
    "KDV2": ("KDV2 (Tevkifat)", "2 No.lu KDV (Tevkifat)"),
    "MUH": ("Muhtasar ve SGK", "Muhtasar ve Prim Hizmet (SGK)"),
    "MUHSGK": ("Muhtasar ve SGK", "Muhtasar ve Prim Hizmet (SGK)"),
    "SGK": ("SGK Prim", "SGK Prim"),
    "DAMGA": ("Damga Vergisi", "Damga Vergisi"),
    "GECICI": ("Geçici Vergi", "Geçici Vergi"),
    "KURUMLAR": ("Kurumlar Vergisi", "Kurumlar Vergisi"),
    "GELIR": ("Gelir Vergisi", "Yıllık Gelir Vergisi"),
    "TURIZM": ("Turizm Payı", "Turizm Payı / Konaklama Vergisi"),
    "GEKAP": ("GEKAP", "Geri Kazanım Katılım Payı (GEKAP)"),
}


def _ozel_sablon_yolu() -> Path:
    return settings.path("DATA_DIR") / "ozel_sablonlar.json"


def tum_sablonlar() -> list[dict]:
    """Yerleşik şablonları ve kullanıcının arayüzden eklediği özel şablonları birleştirir."""
    p = _ozel_sablon_yolu()
    ozeller: list[dict] = []
    if p.exists():
        try:
            ozeller = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            ozeller = []
    by_kod = {s["kod"]: dict(s) for s in SABLONLAR}
    sonuc = [dict(s) for s in SABLONLAR]
    for s in ozeller:
        kod = str(s.get("kod") or "").strip()
        if not kod:
            continue
        if kod in by_kod:
            for item in sonuc:
                if item["kod"] == kod:
                    item.update(s)
        else:
            sonuc.append(s)
    return sonuc


def sablon_kaydet(kod: str, etiket: str, konu: str, metin: str, konu_kisa: str = "DUYURU") -> dict:
    """Yeni bir özel şablon kaydeder veya mevcut şablonu günceller."""
    etiket = (etiket or "").strip()
    konu = (konu or "").strip()
    metin = (metin or "").strip()
    if not etiket or not konu or not metin:
        raise ValueError("Şablon adı, konu ve metin alanları zorunludur.")
    if not kod:
        slug = re.sub(r"[^A-Z0-9]+", "_", etiket.upper()).strip("_")[:24] or "OZEL"
        kod = f"OZEL_{slug}_{int(date.today().strftime('%m%d'))}"
    p = _ozel_sablon_yolu()
    p.parent.mkdir(parents=True, exist_ok=True)
    ozeller: list[dict] = []
    if p.exists():
        try:
            ozeller = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            ozeller = []
    yeni = {
        "kod": kod,
        "etiket": etiket,
        "konu_kisa": (konu_kisa or "DUYURU").strip()[:20],
        "konu": konu,
        "metin": metin,
        "ozel": True,
    }
    ozeller = [x for x in ozeller if x.get("kod") != kod] + [yeni]
    p.write_text(json.dumps(ozeller, ensure_ascii=False, indent=2), encoding="utf-8")
    return yeni


def sablon_sil(kod: str) -> bool:
    p = _ozel_sablon_yolu()
    if not p.exists():
        return False
    try:
        ozeller = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return False
    yeni = [x for x in ozeller if x.get("kod") != kod]
    if len(yeni) == len(ozeller):
        return False
    p.write_text(json.dumps(yeni, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def sablon_doldur(sablon_kod: str, firma_adi: str, donem: str = "", tutar: str = "", vade: str = "",
                  vergi_adi: str = "", ek_var: bool = False) -> dict:
    """Seçilen hatırlatma türüne göre mail konusunu, düz metnini ve HTML'ini otomatik üretir."""
    liste = tum_sablonlar()
    sb = next((s for s in liste if s["kod"] == sablon_kod), liste[0])
    firma = (firma_adi or "Mükellefimiz").strip()
    donem_txt = (donem or f"{date.today().strftime('%m/%Y')}").strip()
    vade_fmt = fmt_date(vade) if vade else ""
    v_key = (vergi_adi or "").strip().upper()
    vergi_baslik, vergi_metin = _VERGI_ADLARI.get(v_key, (vergi_adi.strip() or "Vergi / Prim",
                                                          vergi_adi.strip() or "vergi ve prim"))

    satirlar = []
    if tutar:
        satirlar.append(f"  • Ödenecek Tutar: {tutar} TL")
    if vade_fmt:
        etiket = "Son Ödeme Tarihi (BUGÜN)" if sb["kod"] == "SON_GUN_CAGRISI" else "Son Ödeme Tarihi (Vadesi)"
        satirlar.append(f"  • {etiket}: {vade_fmt}")
    if ek_var:
        satirlar.append("  • Tahakkuk Fişi (THK): Ekte sunulmuştur")
    tutar_vade_satiri = ("\n".join(satirlar) + "\n\n") if satirlar else ""

    imza = _imza()
    imza_blok = f"\n\n{imza}" if imza else ""

    degiskenler = {
        "{firma}": firma,
        "{donem}": donem_txt,
        "{tutar_vade_satiri}": tutar_vade_satiri,
        "{imza_blok}": imza_blok,
        "{vergi_baslik}": vergi_baslik,
        "{vergi_metin}": vergi_metin,
    }
    konu = sb["konu"]
    metin = sb["metin"]
    for k, v in degiskenler.items():
        konu = konu.replace(k, v)
        metin = metin.replace(k, v)

    if tutar and "{tutar}" not in sb["konu"] and sb["kod"] not in ("EVRAK_FATURA", "BA_BS_MUTABAKAT", "SIFIR_BILGI", "SERBEST", "SIRKULER_2026_096") and not sb.get("ozel"):
        konu += f" | {tutar} TL" + (f" – Son Ödeme {vade_fmt}" if vade_fmt else "")
    varsayilan_ek_rel = sb.get("varsayilan_ek") or ""
    varsayilan_ek_path = (RESOURCE_DIR / varsayilan_ek_rel) if varsayilan_ek_rel else None
    if varsayilan_ek_path and not varsayilan_ek_path.exists():
        varsayilan_ek_path = None

    return {
        "sablon_kod": sb["kod"],
        "konu_kisa": v_key if (sb["kod"] == "SON_GUN_CAGRISI" and v_key) else sb["konu_kisa"],
        "konu": konu,
        "metin": metin,
        "html": metinden_html(metin),
        "varsayilan_ek": str(varsayilan_ek_path) if varsayilan_ek_path else "",
        "varsayilan_ek_adi": varsayilan_ek_path.name if varsayilan_ek_path else "",
    }
