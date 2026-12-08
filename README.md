# OrionMail – Mali Müşavirlik Onaylı Tahakkuk, KDV, Damga Vergisi ve Vade Hatırlatma Otomasyonu

151 mükelleflik rehber yapısı (`Musteri_Rehberi_Birlesik_VKN.xlsx`) esas alınarak tasarlanmış; **klasör izleme**, **metin tabanlı PDF ayrıştırma**, **onay kuyruğu (`onay_kuyrugu.xlsx` + SQLite)**, **Apple/macOS tarzı masaüstü + telefon PWA arayüzü** ve **`info@` üzerinden hız limitli (rate-limited) mail gönderim** sistemidir.

---

## 1. Hızlı Kurulum ve Çalıştırma

1. **Müşteri Rehberini Yerleştirin:** `Musteri_Rehberi_Birlesik_VKN.xlsx` dosyasını proje kök klasörüne (`orionmail\`) koyun (`Musteri_Rehberi` sekmesi otomatik okunur; VKN'lerdeki baştaki sıfırlar korunur).
2. **Ortam Ayarlarını Yapılandırın:** `.env.example` dosyasını `.env` adıyla kopyalayın ve ofisinize ait SMTP (`info@`), `TEST_MAIL` ve `APP_PIN` bilgilerini doldurun.
3. **Uygulamayı Başlatın:**
   - Çift tıklama ile: `baslat.bat`
   - Komut satırından: `python app.py`
   - Ay ve mükellef klasörlerinizi (örn. `tahakkuk\EKİM\2222222222_KDV_EKİM_THK_ARSLANUZUN\`) `tahakkuk\` altına bıraktığınız anda sistem klasör adındaki VKN'yi okur, klasördeki **THK (Tahakkuk Fişi)** PDF'inden tutar ve vadeyi çıkarır ve PDF ekiyle birlikte kuyruğa hazırlar (`BYN` beyanname dosyalarını otomatik atlar).

---

## 2. Mimari ve Dosya Yapısı

| Dosya / Klasör | Görev |
|---|---|
| `app.py` / `baslat.bat` | Windows masaüstü başlatıcısı (pywebview veya Microsoft Edge uygulama penceresi + yerel sunucu) |
| `orion/config.py` | `.env` okuyucu ve varsayılan yapılandırma (SMTP bilgileri uydurulmaz; eksikse uyarır) |
| `orion/pdf_parser.py` | Standart/standart dışı dosya adı ve GİB tahakkuk PDF metni ayrıştırıcı (`pdfplumber` / `PyMuPDF`) |
| `orion/rehber.py` | `Musteri_Rehberi_Birlesik_VKN.xlsx` okuyucu, VKN `@` metin koruma, Pasif/KDV2/SMM/EMEL kuralları |
| `orion/composer.py` | Senaryoya duyarlı konu + düz metin + HTML mail taslağı üretici |
| `orion/processor.py` | Çapraz doğrulama, mükerrer kontrolü, 3 gün kala vade hatırlatma ve onay motoru |
| `orion/db.py` | Kurulumsuz yerel SQLite (`WAL` modu) veri katmanı |
| `orion/excel_sync.py` | `onay_kuyrugu.xlsx` çift yönlü onay senkronu ve `gonderim_gecmisi.xlsx` raporlayıcı |
| `orion/mailer.py` | `info@` SMTP gönderim motoru, `TEST_MODU`, hız limiti (`SEND_INTERVAL_SECONDS`) ve hata yakalama |
| `orion/watcher.py` | Kilitlenme korumalı anlık PDF klasör izleyicisi |
| `orion/server.py` & `web/` | Apple HIG arayüzü, `manifest.webmanifest`, `sw.js` ve PIN korumalı yerel Wi-Fi PWA sunucusu |
| `guvenlik_duvari_izin.ps1` | Windows Güvenlik Duvarı'nda yalnızca Özel/Ofis Wi-Fi ağı için TCP port izni |
| `tests/test_end_to_end.py` | Tüm vergi, rehber, Excel ve SMTP senaryolarını doğrulayan otomatik test paketi |

---

## 3. Uygulanan Özel İş ve Vergi Kuralları

- **KDV + 5035 / Damga Vergisi Birlikte:** Mailde hem **GENEL TOPLAM** hem de kalem bazlı tablo (`0015`, `1048` vb. + vade) açıkça gösterilir.
- **Yalnızca Damga / Ek Vergi Çıktığında:** Ana vergide ödenecek `0,00` olup ek kalemde ödeme varsa metin otomatik olarak *"KDV ödenecek tutarı bulunmamaktadır; yalnızca damga vergisi / ek satır ödemesi bulunmaktadır"* şeklinde kurulur.
- **Sıfır Tutar / Tam Mahsup / İstisna (`0,00 TL`):** Konu ve gövde *"Ödenecek tutar bulunmamaktadır (bilgilendirme amaçlıdır)"* kalıbına döner.
- **Vade Hatırlatma (3 Gün Kala) & Herkese Son Gün Çağrısı:** Fişteki en erken ödenecek `VADESİ` okunur; vadesine ≤ 3 gün kalan kayıtlar için `HATIRLATMA`, vade günü (`0` gün) geldiğinde ise `SON_GUN` taslağı **THK PDF ekiyle** otomatik açılır. Ayrıca üst çubuktaki **Son Gün Çağrısı** butonuyla tüm aktif mükelleflere tek tıkla toplu *"Bugün Son Ödeme Günüdür"* çağrısı hazırlanabilir (okunmuş THK fişi olan mükelleflere tutar ve THK PDF eki otomatik eklenir).
- **Rehberdeki Bilinen Kayıt Korumaları:**
  - **VKN Boş Kayıtlar** (*MİCE ENDÜSTRİSİ DERNEĞİ, TAŞ KEMER ADİ ORTAKLIK, FATİH TÜRKMEN, L'ATELİER*): `VKN Eksik / Kontrol Gerekli` olarak işaretlenir, asla boş VKN üzerinden yanlış eşleşmez.
  - **Pasif Kayıt** (*Sıra 42 – KBR KAPLAMA*): Otomatik gönderim engellenir (`Kontrol Gerekli`).
  - **(SMM) Ünvanları ve KDV2 İşaretleri:** `(SMM)` unvanda korunur; `(KDV2)` / `(araç kira kdv2)` gibi iç parantez notları müşteriye giden hitaptan temizlenir ve onay ekranında bilgi uyarısı olarak gösterilir.
  - **Personel Notları (`EMEL / EMEL HANIM`):** Onay ekranında ve `onay_kuyrugu.xlsx` içinde görünür, **müşteriye giden maile eklenmez**.

---

## 4. Telefondan (Aynı Wi-Fi) PWA Olarak Kullanım

1. `.env` dosyasında `APP_PIN=2580` gibi bir PIN belirleyin (PIN boş bırakılırsa KVKK güvenliği gereği sunucu yalnızca `127.0.0.1` masaüstünden açılır).
2. Yönetici PowerShell'de bir kez çalıştırın:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\guvenlik_duvari_izin.ps1
   ```
3. Uygulama başladığında konsolda ve sol alt köşede yazan yerel adresi (örn. `http://192.168.1.42:8765`) ofis Wi-Fi'sine bağlı telefonunuzun tarayıcısında açın, PIN girin ve **Paylaş → Ana Ekrana Ekle** (iOS Safari) veya **Uygulamayı Yükle / Ana ekrana ekle** (Android Chrome) seçin.

---

## 5. Gerçek PDF ile Regex Doğrulama Aracı

Gerçek GİB tahakkuk PDF'iniz geldiğinde metin yapısını ve ayrıştırılan tüm alanları tek komutla doğrulayabilirsiniz:

```powershell
python -m orion.pdf_parser "C:\yol\EKİM\2222222222_KDV_EKİM_THK_ARSLANUZUN\tahakkuk.pdf"
```

---

## 6. Mail Teslimat Güvenliği ve KVKK Hatırlatmaları

- **Hız Limiti:** 151 mükelleflik toplu gönderimde spam filtresine takılmamak için `SEND_INTERVAL_SECONDS=3` (dakikada ~20 mail) varsayılan olarak aktiftir.
- **SPF / DKIM / DMARC:** `info@` alan adınızın DNS kayıtlarında gönderim yaptığınız sağlayıcıya (Google Workspace / Microsoft 365 / Kurumsal Hosting) ait **SPF**, **DKIM** ve **DMARC** kayıtlarının tanımlı olduğundan emin olun.
- **KVKK ve Yerel Saklama:** Tahakkuk PDF'leri, VKN'ler ve tutarlar hiçbir dış bulut servisine yüklenmez; tamamı ofis bilgisayarınızdaki `veri/` klasöründe yerel olarak tutulur. Proje klasörü OneDrive altında çalışıyorsa kurum içi erişim izinlerini ve disk şifrelemesini (BitLocker) kontrol etmeniz önerilir.
