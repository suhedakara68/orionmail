/* =====================================================================
   OrionMail – Masaüstü & Mobil PWA İstemcisi (Vanilla JS)
   ===================================================================== */
(() => {
  "use strict";

  const ICONS = {
    tray: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 13h4l2 3h4l2-3h4"/><path d="M5.5 5h13L21 13v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>',
    calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
    warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 2.5 20h19L12 3z"/><path d="M12 10v4.5M12 17.5h.01"/></svg>',
    zero: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="m7 17 10-10"/></svg>',
    paperplane: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="m21 3-9.5 18-2.5-7.5L1.5 11z"/><path d="m21 3-12 10.5"/></svg>',
    person: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 20c1.5-4 5-6 8-6s6.5 2 8 6"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6.5A2.5 2.5 0 0 1 5.5 4H9l2 2.5h7.5A2.5 2.5 0 0 1 21 9v8.5A2.5 2.5 0 0 1 18.5 20h-13A2.5 2.5 0 0 1 3 17.5z"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11A8 8 0 0 0 5.3 7M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.7 4M20 20v-4h-4"/></svg>',
    flask: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3h6M10 3v6l-5.5 8.8A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-3.2L14 9V3"/><path d="M8 14h8"/></svg>',
    doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M7 3h7l5 5v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M14 3v5h5M9 13h6M9 17h4"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
    xmark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6 18 18M18 6 6 18"/></svg>',
    pause: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M9 6v12M15 6v12"/></svg>',
    info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>',
    ellipsis: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>',
    "chevron-left": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5-7 7 7 7"/></svg>',
    pencil: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
    paperclip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="m21.4 11.1-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/></svg>',
    mail: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>',
    bell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10.3 20a2 2 0 0 0 3.4 0"/></svg>',
    chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
    lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2.5"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>',
  };

  const TITLES = {
    all: "Tümü / Kuyruk",
    pending: "Onay Bekleyenler",
    vade: "Vade Hatırlatma (3 Gün)",
    warnings: "Uyarılar & Eksikler",
    unmatched: "Eşleşmeyenler (VKN / Mail)",
    processed: "İşlenen Dosyalar",
    zero: "Sıfır / İstisna",
    summary: "Canlı Özet Rapor & Takip",
    sent: "Gönderilmiş Mailler",
    rehber: "Müşteriler & Mailler",
  };

  const SENARYO_TR = {
    ODEME_TEK: "Ödeme Var",
    ODEME_COKLU: "Çoklu Kalem (KDV + Damga/5035)",
    SADECE_EK: "Yalnızca Damga / Ek Satır",
    SIFIR: "0,00 TL · Bilgilendirme",
    BILINMIYOR: "Tutar Okunamadı",
  };

  const S = {
    view: "pending",
    seg: "",
    q: "",
    month: "",
    day: "",
    date: "",
    items: [],
    historyRows: [],
    fileRows: [],
    summaryData: null,
    selectedId: null,
    detail: null,
    checked: new Set(),
    state: null,
    lastVersion: -1,
    mailPreviewMode: "html",
    editingDraft: false,
    customers: [],
    templates: [],
    composeSelected: [],   // seçilen mükellef objeleri
    composeFileObj: null,  // { name, base64 }
    summaryTab: "all",     // all | gonderildi | bekliyor | eksik | gelmeyen
    summaryKonu: "",       // "" | KDV | KDV2 | MUH | SGK ...
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const icon = (name) => `<i data-icon="${name}">${ICONS[name] || ""}</i>`;

  function paintIcons(root = document) {
    $$("i[data-icon]", root).forEach((el) => {
      const k = el.getAttribute("data-icon");
      if (ICONS[k] && !el.firstChild) el.innerHTML = ICONS[k];
    });
  }

  let toastTimer = null;
  function toast(msg, isErr = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.toggle("err", !!isErr);
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3400);
  }

  async function api(path, opts = {}) {
    const init = { headers: { "Content-Type": "application/json" }, ...opts };
    if (init.body && typeof init.body !== "string") init.body = JSON.stringify(init.body);
    const res = await fetch(path, init);
    if (res.status === 401) {
      showLogin();
      throw new Error("PIN gerekli");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok && data.mesaj) throw new Error(data.mesaj);
    return data;
  }

  /* ---------------- Kullanıcı Adı & Şifre Girişi ---------------- */
  function showLogin() {
    $("#login").classList.remove("hidden");
    paintIcons($("#login"));
    setTimeout(() => $("#loginUser")?.focus(), 80);
  }

  $("#loginEye")?.addEventListener("click", () => {
    const inp = $("#loginPass");
    if (!inp) return;
    inp.type = inp.type === "password" ? "text" : "password";
  });

  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#loginErr").textContent = "";
    const btn = $("#loginSubmit");
    if (btn) btn.disabled = true;
    try {
      const username = ($("#loginUser")?.value || "").trim();
      const password = $("#loginPass")?.value || "";
      const r = await api("/api/login", { method: "POST", body: { username, password } });
      if (r.ok) {
        $("#login").classList.add("hidden");
        if ($("#loginPass")) $("#loginPass").value = "";
        if (r.rol === "viewer") {
          S.view = "sent";
        } else {
          await ensureCatalogLoaded();
        }
        await fullReload();
      } else {
        $("#loginErr").textContent = r.mesaj || "Kullanıcı adı veya şifre hatalı";
      }
    } catch (err) {
      $("#loginErr").textContent = err.message;
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  $("#btnLogout")?.addEventListener("click", async () => {
    try {
      await api("/api/logout", { method: "POST", body: {} });
    } catch {}
    showLogin();
  });

  $("#btnUsers")?.addEventListener("click", openUsersDialog);

  async function openUsersDialog() {
    try {
      const res = await api("/api/users");
      const list = res.kullanicilar || [];
      const rowsHtml = list.map((u) => `
        <tr>
          <td><b>${esc(u.username)}</b><div class="small muted">${esc(u.ad_soyad || "")}</div></td>
          <td><span class="tag ${u.rol === "admin" ? "blue" : "green"}">${u.rol === "admin" ? "Yönetici" : "İzleyici (Salt Okunur)"}</span></td>
          <td class="num" style="white-space:nowrap">
            <button class="btn small capsule" data-u-pwd="${u.id}" data-u-name="${esc(u.username)}">Şifre</button>
            <button class="btn small danger-soft" data-u-del="${u.id}" data-u-name="${esc(u.username)}">Sil</button>
          </td>
        </tr>`).join("");
      openSheet("Kullanıcılar & İzleyici Hesapları", `
        <p class="small muted" style="margin:0 0 10px">İzleyici hesapları yalnızca <b>Gönderilmiş Mailler</b> sekmesini ve mail ayrıntılarını salt okunur görebilir; gönderim veya düzenleme yapamaz.</p>
        <div class="table-card" style="margin-bottom:14px;max-height:220px;overflow:auto">
          <table class="t">
            <thead><tr><th>Kullanıcı</th><th>Yetki</th><th class="num">İşlem</th></tr></thead>
            <tbody>${rowsHtml || `<tr><td colspan="3" class="muted">Kullanıcı yok.</td></tr>`}</tbody>
          </table>
        </div>
        <div style="border-top:1px solid var(--sep);padding-top:12px">
          <b style="font-size:13px">Yeni Kullanıcı Ekle</b>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px">
            <input id="nuUser" class="in" placeholder="Kullanıcı adı (ör. ahmet)" style="padding:8px 10px;border-radius:10px;border:1px solid var(--sep);background:var(--fill-2);color:var(--text)">
            <input id="nuName" class="in" placeholder="Ad Soyad (ör. Ahmet Yılmaz)" style="padding:8px 10px;border-radius:10px;border:1px solid var(--sep);background:var(--fill-2);color:var(--text)">
            <input id="nuPass" type="password" class="in" placeholder="Şifre (en az 4 karakter)" style="padding:8px 10px;border-radius:10px;border:1px solid var(--sep);background:var(--fill-2);color:var(--text)">
            <select id="nuRole" style="padding:8px 10px;border-radius:10px;border:1px solid var(--sep);background:var(--fill-2);color:var(--text)">
              <option value="viewer">İzleyici (Sadece Giden Mailler)</option>
              <option value="admin">Yönetici (Tam Yetki)</option>
            </select>
          </div>
        </div>
      `, [
        { label: "Kapat", cls: "capsule" },
        {
          label: "Kullanıcı Ekle", cls: "primary",
          onClick: async () => {
            try {
              const r = await api("/api/users/add", {
                method: "POST",
                body: {
                  username: $("#nuUser")?.value || "",
                  ad_soyad: $("#nuName")?.value || "",
                  password: $("#nuPass")?.value || "",
                  rol: $("#nuRole")?.value || "viewer",
                },
              });
              toast(r.mesaj, !r.ok);
              if (r.ok) openUsersDialog();
            } catch (e) { toast(e.message, true); }
          },
        },
      ]);
      $$("[data-u-del]", $("#sheetBody")).forEach((b) => {
        b.addEventListener("click", async () => {
          const id = Number(b.getAttribute("data-u-del"));
          try {
            const r = await api("/api/users/delete", { method: "POST", body: { id } });
            toast(r.mesaj, !r.ok);
            openUsersDialog();
          } catch (e) { toast(e.message, true); }
        });
      });
      $$("[data-u-pwd]", $("#sheetBody")).forEach((b) => {
        b.addEventListener("click", () => {
          const id = Number(b.getAttribute("data-u-pwd"));
          const un = b.getAttribute("data-u-name");
          openSheet(`Şifre Değiştir – ${un}`, `
            <input id="chgPwdInp" type="password" placeholder="Yeni şifre (en az 4 karakter)" style="width:100%;padding:10px 12px;border-radius:10px;border:1px solid var(--sep);background:var(--fill-2);color:var(--text)">
          `, [
            { label: "Vazgeç", cls: "capsule", onClick: () => openUsersDialog() },
            {
              label: "Kaydet", cls: "primary",
              onClick: async () => {
                try {
                  const r = await api("/api/users/password", { method: "POST", body: { id, password: $("#chgPwdInp")?.value || "" } });
                  toast(r.mesaj, !r.ok);
                  openUsersDialog();
                } catch (e) { toast(e.message, true); }
              },
            },
          ]);
        });
      });
    } catch (e) { toast(e.message, true); }
  }

  /* ---------------- Üst Durum & Bantlar ---------------- */
  function renderState(st) {
    S.state = st;
    const counts = st.sayilar || {};
    $$("[data-count]").forEach((el) => {
      const k = el.getAttribute("data-count");
      const n = counts[k] ?? 0;
      el.textContent = n ? String(n) : "";
      if (n === 0) el.setAttribute("data-zero", "1");
      else el.removeAttribute("data-zero");
    });
    const appCnt = counts.approved || 0;
    $("#approvedCount").textContent = appCnt ? String(appCnt) : "";
    $("#btnSend").disabled = appCnt === 0 || !!(st.gonderim && st.gonderim.calisiyor);

    const mb = $("#modeBadge");
    if (st.test_modu) {
      mb.className = "mode-badge test";
      mb.textContent = `TEST MODU · ${st.test_mail || "TEST_MAIL tanımsız"}`;
      mb.title = st.yerel ? "Canlı moda geçmek için tıklayın" : "Yalnızca masaüstünden değiştirilebilir";
    } else {
      mb.className = "mode-badge live";
      mb.textContent = `CANLI GÖNDERİM · ${st.gonderen || "info@"}`;
      mb.title = st.yerel ? "Test moduna dönmek için tıklayın" : "";
    }

    $("#footInfo").innerHTML =
      `Son tarama: <span class="num">${esc(st.son_tarama || "—")}</span> · Bugün: <span class="num">${st.bugun_gonderilen || 0}/${st.gunluk_limit || 400}</span><br>` +
      (st.lan_acik
        ? `Mobil PWA: <span class="num">${esc(st.lan_url)}</span>`
        : `Mobil PWA kapalı (<code>APP_PIN</code> belirleyin)`);

    // Kullanıcı bilgisi çipi
    const uc = $("#userChip");
    if (uc && st.kullanici) {
      uc.classList.remove("hidden");
      $("#userChipName").textContent = st.kullanici.ad_soyad || st.kullanici.username || "";
      $("#userChipRole").textContent = st.sadece_izleme ? "İzleyici · Salt Okunur" : "Yönetici · Tam Yetki";
    }

    // Uyarı / İlerleme bantları
    document.body.classList.toggle("viewer-mode", !!st.sadece_izleme);
    if (st.sadece_izleme && S.view !== "sent") {
      S.view = "sent";
    }
    const b = [];
    if (st.sadece_izleme) {
      b.push(`<div class="banner blue">${icon("info")}<span><b>👁️ Sadece İzleme Modu:</b> Tüm kayıtları, PDF'leri ve gönderim durumlarını inceleyebilirsiniz. Mail gönderme ve düzenleme yetkisi yalnızca yöneticidedir.</span></div>`);
    }
    if (st.gonderim && st.gonderim.calisiyor) {
      const g = st.gonderim;
      const done = (g.gonderilen || 0) + (g.hata || 0);
      const pct = g.toplam ? Math.round((done / g.toplam) * 100) : 0;
      const sn = g.kalan_saniye || 0;
      const sure = sn >= 60 ? `~${Math.ceil(sn / 60)} dk` : `${sn} sn`;
      b.push(`<div class="banner blue">${icon("paperplane")}<span><b>${esc(g.mesaj)}</b> — ${done} / ${g.toplam} gönderildi${sn > 0 ? ` · Tahmini kalan süre: ${sure}` : ""}</span><div class="progress"><div style="width:${pct}%"></div></div></div>`);
    }
    if ((counts.errors || 0) > 0 && !(st.gonderim && st.gonderim.calisiyor)) {
      b.push(`<div class="banner red">${icon("warn")}<span><b>${counts.errors} adet mail gönderilirken hata oluştu.</b></span><button class="btn small primary" id="bannerRetryBtn" style="margin-left:auto">Hatalıları Tekrar Gönder</button></div>`);
    }
    if (st.smtp_eksik && st.smtp_eksik.length) {
      const btn = st.yerel ? `<button class="btn small primary" id="bannerSmtpBtn" style="margin-left:auto">Şifreyi Buradan Gir</button>` : "";
      b.push(`<div class="banner orange">${icon("warn")}<span><b>Gönderen mail ayarı eksik:</b> <code>${esc(st.smtp_eksik.join(", "))}</code></span>${btn}</div>`);
    }
    if (st.test_modu) {
      b.push(`<div class="banner orange">${icon("flask")}<span><b>Test Modu Açık:</b> Gönderimler gerçek mükellef/CC yerine <code>${esc(st.test_mail || "TEST_MAIL (tanımsız!)")}</code> adresine yönlendirilir.</span></div>`);
    }
    if (st.rehber && st.rehber.hata) {
      b.push(`<div class="banner red">${icon("warn")}<span><b>Rehber Uyarısı:</b> ${esc(st.rehber.hata)}</span></div>`);
    }
    if (st.excel_durum) {
      b.push(`<div class="banner orange">${icon("info")}<span>${esc(st.excel_durum)}</span></div>`);
    }
    $("#banners").innerHTML = b.join("");
    paintIcons($("#banners"));
    $("#bannerSmtpBtn")?.addEventListener("click", openSmtpDialog);
    $("#bannerRetryBtn")?.addEventListener("click", async () => {
      const r = await api("/api/send/retry-failed", { method: "POST" });
      toast(r.mesaj, !r.ok);
      await reloadView(false);
    });
  }

  /* ---------------- Etiketler ---------------- */
  function durumTag(it) {
    const d = it.durum;
    const map = {
      "Hazır": "green",
      "Kontrol Gerekli": "orange",
      "Engelli": "red",
      "Hata": "red",
      "Gönderildi": "blue",
      "Test Gönderildi": "purple",
      "Reddedildi": "",
    };
    return `<span class="tag ${map[d] || ""}">${esc(d)}</span>`;
  }

  function onayTag(it) {
    if (it.onay === "EVET") return `<span class="tag green">Onay: EVET${it.zorla ? " (Zorla)" : ""}</span>`;
    if (it.onay === "HAYIR") return `<span class="tag red">Reddedildi</span>`;
    return `<span class="tag">Bekliyor</span>`;
  }

  function vadeTag(it) {
    if (!it.vade_fmt) return "";
    const k = it.vade_kalan;
    if (k === null || k === undefined) return `<span class="tag">Vade ${esc(it.vade_fmt)}</span>`;
    if (k < 0) return `<span class="tag red">Vade ${esc(it.vade_fmt)} (${-k}g geçti)</span>`;
    if (k === 0) return `<span class="tag red">Vade BUGÜN (${esc(it.vade_fmt)})</span>`;
    if (k <= 3) return `<span class="tag orange">Vade ${esc(it.vade_fmt)} (${k}g kaldı)</span>`;
    return `<span class="tag">Vade ${esc(it.vade_fmt)}</span>`;
  }

  /* ---------------- Ortak Ay / Gün / Tarih Filtre Yardımcıları ---------------- */
  const AY_SIRASI = { OCAK: 1, ŞUBAT: 2, SUBAT: 2, MART: 3, NİSAN: 4, NISAN: 4, MAYIS: 5, HAZİRAN: 6, HAZIRAN: 6, TEMMUZ: 7, AĞUSTOS: 8, AGUSTOS: 8, EYLÜL: 9, EYLUL: 9, EKİM: 10, EKIM: 10, KASIM: 11, ARALIK: 12 };

  function localIsoDate(offsetDays = 0) {
    const d = new Date();
    d.setDate(d.getDate() + offsetDays);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function toIsoDate(raw) {
    const s = String(raw || "").trim();
    if (!s) return "";
    let m = s.match(/^(\d{4}-\d{2}-\d{2})/);
    if (m) return m[1];
    m = s.match(/^(\d{2})\.(\d{2})\.(\d{4})/);
    if (m) return `${m[3]}-${m[2]}-${m[1]}`;
    return "";
  }

  function monthSortScore(lbl) {
    const u = String(lbl || "").trim().toLocaleUpperCase("tr");
    const ym = u.match(/(20\d{2})/);
    const y = ym ? Number(ym[1]) : 0;
    const tok = u.split(/\s+/)[0] || "";
    const ay = AY_SIRASI[tok] || 0;
    return y * 100 + ay;
  }

  function refreshMonthOptions(records, getMonth) {
    const sel = $("#filterMonth");
    if (!sel) return;
    const set = new Set();
    (records || []).forEach((r) => {
      const m = String(getMonth(r) || "").trim().toLocaleUpperCase("tr");
      if (m && m !== "—") set.add(m);
    });
    if (S.month) set.add(S.month);
    const opts = Array.from(set).sort((a, b) => monthSortScore(b) - monthSortScore(a) || a.localeCompare(b, "tr"));
    sel.innerHTML = `<option value="">📅 Tüm Aylar</option>` +
      opts.map((m) => `<option value="${esc(m)}">📅 ${esc(m)}</option>`).join("");
    sel.value = S.month || "";
  }

  function matchPeriodAndDate(donem, dateCandidates) {
    if (S.month) {
      const d = String(donem || "").trim().toLocaleUpperCase("tr");
      if (d !== S.month && !d.includes(S.month)) return false;
    }
    if (S.date || S.day) {
      const isos = (dateCandidates || []).map(toIsoDate).filter(Boolean);
      if (!isos.length) return false;
      if (S.date) return isos.includes(S.date);
      const today = localIsoDate(0);
      if (S.day === "today") return isos.includes(today);
      if (S.day === "yesterday") return isos.includes(localIsoDate(-1));
      if (S.day === "week") {
        const minD = localIsoDate(-6);
        return isos.some((x) => x >= minD && x <= today);
      }
    }
    return true;
  }

  function syncFilterBarUi() {
    $("#searchClearBtn")?.classList.toggle("hidden", !S.q);
    $("#filterDateControls")?.classList.toggle("hidden", S.view === "rehber");
    const hasFilter = !!(S.q || S.month || S.day || S.date);
    $("#btnClearFilters")?.classList.toggle("hidden", !hasFilter);
    $$("#dayPills button").forEach((b) => b.classList.toggle("active", (b.getAttribute("data-day") || "") === (S.date ? "__none__" : S.day)));
  }

  /* ---------------- Liste ---------------- */
  function filteredItems() {
    const q = S.q.trim().toLocaleLowerCase("tr");
    return S.items.filter((it) => {
      if (S.seg) {
        if (S.seg === "Gönderildi") {
          if (!["Gönderildi", "Test Gönderildi"].includes(it.durum)) return false;
        } else if (it.durum !== S.seg) return false;
      }
      if (!matchPeriodAndDate(it.donem, [it.created_at, it.gonderim_zamani, it.vade])) return false;
      if (!q) return true;
      const hay = `${it.vkn || ""} ${it.firma_adi || ""} ${it.pdf_unvan || ""} ${it.dosya_adi || ""} ${it.konu || ""} ${it.donem || ""} ${it.ana_mail || ""} ${it.toplam_metin || ""} ${it.ozel_not || ""}`.toLocaleLowerCase("tr");
      return hay.includes(q);
    });
  }

  function renderList() {
    const list = $("#list");
    const rows = filteredItems();
    updateBulkBar();
    if (!rows.length) {
      list.innerHTML = `<div class="empty">Bu görünümde kayıt bulunmuyor.</div>`;
      return;
    }
    list.innerHTML = rows.map((it) => {
      const sel = it.id === S.selectedId ? "selected" : "";
      const chk = S.checked.has(it.id) ? "on" : "";
      const ad = it.firma_adi || it.pdf_unvan || it.dosya_adi;
      const zero = it.senaryo === "SIFIR" ? "zero" : "";
      const tutar = it.toplam_metin ? `${esc(it.toplam_metin)} TL` : (it.tur === "SON_GUN" ? "Son Gün" : "—");
      const turBadge = it.tur === "SON_GUN"
        ? `<span class="tag red">Son Gün Çağrısı</span>`
        : it.tur === "HATIRLATMA"
          ? `<span class="tag orange">Hatırlatma</span>`
          : it.tur === "MANUEL"
            ? `<span class="tag blue">Özel / Hatırlatma</span>`
            : "";
      const konuDonem = [it.konu, it.donem].filter(Boolean).join(" · ");
      const mailBilgi = it.ana_mail ? `<span class="muted">&lt;${esc(it.ana_mail)}&gt;</span>` : `<span class="tag red">Mail Yok</span>`;
      const notBadge = it.ozel_not ? `<span class="tag purple" title="${esc(it.ozel_not)}">Not</span>` : "";
      return `
        <div class="row ${sel}" data-id="${it.id}">
          <div class="check ${chk}" data-check="${it.id}" title="Çoklu seçim"></div>
          <div class="title">${esc(ad)}</div>
          <div class="amount ${zero}">${tutar}</div>
          <div class="sub">
            ${mailBilgi}
            ${turBadge}
            ${konuDonem ? `<span>${esc(konuDonem)}</span>` : ""}
            ${durumTag(it)}
            ${onayTag(it)}
            ${vadeTag(it)}
            ${notBadge}
          </div>
        </div>`;
    }).join("");
  }

  function updateBulkBar() {
    const bar = $("#bulkBar");
    const rows = filteredItems();
    const n = S.checked.size;
    bar.classList.toggle("hidden", n === 0);
    $("#bulkInfo").textContent = `${n} kayıt seçildi`;
    const allChk = $("#listSelectAll");
    if (allChk) allChk.checked = rows.length > 0 && rows.every((r) => S.checked.has(r.id));
    const info = $("#listCountInfo");
    if (info) info.textContent = `${rows.length} kayıt`;
  }

  /* ---------------- Detay / Önizleme ---------------- */
  async function selectItem(id, openMobile = true) {
    S.selectedId = id;
    S.editingDraft = false;
    renderList();
    if (!id) {
      $("#detail").className = "detail empty-state";
      $("#detail").innerHTML = `${icon("doc")}<p>Önizlemek için soldan bir tahakkuk seçin.</p>`;
      $("#detail i")?.classList.add("big");
      paintIcons($("#detail"));
      return;
    }
    if (openMobile) $("#content").classList.add("show-detail");
    const d = await api(`/api/items/${id}`);
    S.detail = d;
    renderDetail(d);
  }

  function renderDetail(d) {
    const el = $("#detail");
    el.className = "detail";
    const baslik = d.firma_adi || d.pdf_unvan || d.dosya_adi;
    const gonderilmis = d.durum === "Gönderildi";
    const kritikOnayGerek = d.seviye === "KRITIK";
    const engel = d.seviye === "ENGEL";

    const kalemRows = (d.kalemler || []).map((k) => `
      <tr>
        <td><b>${esc(k.kod)}</b> – ${esc(k.ad)}</td>
        <td class="num">${esc(k.matrah || "—")}</td>
        <td class="num">${esc(k.tahakkuk || "—")}</td>
        <td class="num">${esc(k.mahsup || "—")}</td>
        <td class="num"><b>${esc(k.odenecek)} TL</b></td>
        <td class="num">${esc(k.vade ? k.vade.split("-").reverse().join(".") : "—")}</td>
      </tr>`).join("");

    const uyarilar = (d.uyarilar || []).map((u) => {
      const ic = u.seviye === "ENGEL" ? "xmark" : u.seviye === "KRITIK" ? "warn" : "info";
      return `<li class="${esc(u.seviye)}">${icon(ic)}<div><b>${esc(u.seviye)}:</b> ${esc(u.mesaj)}</div></li>`;
    }).join("");

    const ccChips = (d.cc ? d.cc.split(",") : []).map((x) => x.trim()).filter(Boolean)
      .map((c) => `<span class="chip">CC: ${esc(c)}</span>`).join("");

    el.innerHTML = `
      <div class="detail-head">
        <div>
          <h1>${esc(baslik)}</h1>
          <div class="meta">
            <span class="num">VKN/TCKN: <b>${esc(d.vkn || "—")}</b></span>
            <span>·</span>
            <span>${esc(d.ana_vergi || d.konu || "—")}</span>
            <span>·</span>
            <span>Dönem: <b>${esc(d.donem || "—")}</b></span>
            ${durumTag(d)} ${onayTag(d)} ${vadeTag(d)}
          </div>
        </div>
        <div class="total">
          <span class="muted small">${esc(SENARYO_TR[d.senaryo] || d.senaryo)}</span>
          <b>${d.toplam_metin ? esc(d.toplam_metin) + " TL" : "—"}</b>
        </div>
      </div>

      <div class="actions">
        ${!gonderilmis && !engel ? (
          kritikOnayGerek
            ? `<button class="btn warn-soft" data-act="onay-zorla">${icon("warn")}<span>Uyarıya Rağmen Onayla</span></button>`
            : `<button class="btn primary" data-act="onay-evet">${icon("check")}<span>Onayla (EVET)</span></button>`
        ) : ""}
        ${!gonderilmis ? `<button class="btn capsule" data-act="onay-bekle">${icon("pause")}<span>Beklet</span></button>` : ""}
        ${!gonderilmis ? `<button class="btn danger-soft" data-act="onay-hayir">${icon("xmark")}<span>Reddet</span></button>` : ""}
        <button class="btn capsule" data-act="test-tek">${icon("flask")}<span>Bu Taslağı Test Et</span></button>
        ${!gonderilmis && !engel && d.onay !== "EVET" && !kritikOnayGerek ? `<button class="btn success" data-act="onay-ve-gonder">${icon("paperplane")}<span>Onayla ve Gönder</span></button>` : ""}
        ${d.gonderilebilir ? `<button class="btn success" data-act="gonder-tek">${icon("paperplane")}<span>Şimdi Gönder</span></button>` : ""}
        ${!gonderilmis && (d.telefon || !d.ana_mail || !d.ana_mail.includes("@")) ? `
          <button class="btn capsule" style="border-color:#22c55e;color:#15803d" data-act="wp-open">💬 WhatsApp Web'de Aç${d.telefon ? ` (${esc(d.telefon)})` : ""}</button>
          ${d.ek_var ? `<button class="btn capsule" data-act="wp-reveal">📂 PDF'i Klasörde Göster</button>` : ""}
          <button class="btn capsule" data-act="wp-done">✅ WhatsApp'tan Gönderildi</button>
        ` : ""}
      </div>

      <div class="cards">
        ${(d.uyarilar && d.uyarilar.length) || d.ozel_not ? `
        <div class="card wide">
          <h4>Kontrol &amp; Rehber Notları</h4>
          ${d.ozel_not ? `<div class="note">Özel Not (müşteriye gitmez): ${esc(d.ozel_not)}</div>` : ""}
          ${uyarilar ? `<ul class="warnlist">${uyarilar}</ul>` : ""}
        </div>` : ""}

        <div class="card">
          <h4>Mükellef &amp; Alıcılar</h4>
          <div class="chips">
            ${d.ana_mail ? `<span class="chip main">Alıcı: ${esc(d.ana_mail)}</span>` : `<span class="chip bad">Ana mail tanımsız</span>`}
            ${ccChips}
          </div>
          <div class="kv">
            <div>Rehber Ünvanı</div><div>${esc(d.firma_adi || "—")}</div>
            <div>PDF Ünvanı</div><div>${esc(d.pdf_unvan || "—")}</div>
            <div>Klasör VKN / Dosya / PDF</div><div class="num">${esc((d.dosya_parca && d.dosya_parca.klasor_vkn) || "—")} / ${esc((d.dosya_parca && (d.dosya_parca.dosya_vkn || d.dosya_parca.vkn)) || "—")} / ${esc(d.pdf_vkn || "—")}</div>
            ${d.dosya_parca && d.dosya_parca.klasor_adi ? `<div>Okunan Klasör</div><div><code>${esc(d.dosya_parca.klasor_adi)}</code></div>` : ""}
            <div>Son Ödeme (VADESİ)</div><div class="num">${esc(d.vade_fmt || "—")}</div>
          </div>
        </div>

        <div class="card">
          <h4>
            <span>${d.tur === "MANUEL" ? "Ek Dosya Bilgisi" : (d.ekler && d.ekler.length > 1 ? `Ek Dosyalar (${d.ekler.length} Belge)` : "Ek Dosya Bilgisi (THK Fişi)")}</span>
            <span class="sp"></span>
          </h4>
          ${(d.ekler && d.ekler.length > 1)
            ? d.ekler.map((ek) => {
                const isXls = /\.xlsx?$/i.test(ek.ad || "");
                const iconTxt = ek.tur || (isXls ? "XLS" : "PDF");
                return `<div class="pdf-row" style="margin-bottom:6px">
                  <div class="pdf-icon">${esc(iconTxt)}</div>
                  <div style="flex:1;min-width:0">
                    <div class="name">${esc(ek.ad)}</div>
                    <div class="muted small">${ek.mevcut ? "Mail ekine otomatik bağlandı" : "Dosya bulunamadı!"}</div>
                  </div>
                  ${ek.mevcut ? `<a class="btn capsule small" href="/api/items/${d.id}/pdf?idx=${ek.idx}" target="_blank" rel="noopener">${isXls ? "İndir" : "Aç"}</a>` : ""}
                </div>`;
              }).join("")
            : `<div class="pdf-row">
                <div class="pdf-icon">${d.ek_var ? (d.tur === "MANUEL" ? "PDF" : "THK") : "—"}</div>
                <div style="flex:1;min-width:0">
                  <div class="name">${esc(d.dosya_adi)}</div>
                  <div class="muted small">${d.ek_var ? (d.tur === "MANUEL" ? "Ek dosya mail ekine bağlandı" : "THK (Tahakkuk Fişi) mail ekine otomatik bağlandı") : (d.tur === "MANUEL" || d.tur === "SON_GUN" ? "Eksiz hatırlatma / bilgilendirme" : "THK EK DOSYASI BULUNAMADI!")}</div>
                </div>
                ${d.ek_var ? `<a class="btn capsule small" href="/api/items/${d.id}/pdf" target="_blank" rel="noopener">${d.tur === "MANUEL" ? "Eki Aç" : "THK Aç"}</a>` : ""}
              </div>`}
          <div class="kv">
            <div>Onay Kaynağı</div><div>${esc(d.onay_kaynak || "—")} ${d.onay_zamani ? "(" + esc(d.onay_zamani.replace("T", " ")) + ")" : ""}</div>
            <div>Gönderim Durumu</div><div>${esc(d.gonderim_engeli || (d.gonderim_zamani ? "Gönderildi: " + d.gonderim_zamani.replace("T", " ") : "Gönderime uygun"))}</div>
          </div>
        </div>

        ${kalemRows ? `
        <div class="card wide">
          <h4>Tahakkuk Kalem Dökümü (KDV / 5035 / Damga / Mahsup)</h4>
          <table class="t">
            <thead><tr><th>Vergi Türü / Kodu</th><th class="num">Matrah</th><th class="num">Tahakkuk</th><th class="num">Mahsup</th><th class="num">Ödenecek</th><th class="num">Vadesi</th></tr></thead>
            <tbody>
              ${kalemRows}
              <tr class="total"><td colspan="4">GENEL TOPLAM</td><td class="num">${esc(d.toplam_metin || "0,00")} TL</td><td class="num">${esc(d.vade_fmt || "")}</td></tr>
            </tbody>
          </table>
        </div>` : ""}

        <div class="card wide">
          <h4>
            <span>Hazırlanan Mail Taslağı</span>
            <span class="sp"></span>
            ${!gonderilmis ? `
              <select class="inline-input" style="width:auto;padding:4px 8px;font-size:12px" id="quickTplSelect" title="Hatırlatma türünü değiştirince konu ve metin otomatik uyarlanır">
                <option value="">⚡ Hatırlatma Türünü Değiştir...</option>
                ${(S.templates || []).map((t) => `<option value="${esc(t.kod)}">${esc(t.etiket)}</option>`).join("")}
              </select>
              <button class="btn small ${S.editingDraft ? "primary" : "capsule"}" data-act="toggle-edit">${icon("pencil")}<span>${S.editingDraft ? "Düzenlemeyi Kapat" : "Metni / Alıcıyı Düzenle"}</span></button>
            ` : ""}
            ${!S.editingDraft ? `<button class="btn small capsule" data-act="toggle-preview">${S.mailPreviewMode === "html" ? "Düz Metin" : "HTML Önizleme"}</button>` : ""}
          </h4>
          ${S.editingDraft ? `
            <div class="draft-edit-box">
              <div class="c-row two-col">
                <div><label>Alıcı Mail (To)</label><input class="inline-input" id="editTo" type="email" value="${esc(d.ana_mail || "")}" placeholder="ornek@firma.com"></div>
                <div><label>CC Mailler (virgülle)</label><input class="inline-input" id="editCc" type="text" value="${esc(d.cc || "")}" placeholder="muhasebe@firma.com"></div>
              </div>
              <div class="c-row">
                <label>Mail Konusu</label>
                <input class="inline-input" id="editSubj" type="text" value="${esc(d.mail_konu || "")}">
              </div>
              <div class="c-row">
                <label>Mail İçeriği</label>
                <textarea id="editBody">${esc(d.mail_metin || "")}</textarea>
              </div>
              <div style="display:flex;gap:8px;justify-content:flex-end">
                ${d.musteri_satir ? `<button class="btn small capsule" data-act="save-draft-and-rehber" title="Alıcı/CC mailini Excel Müşteri Rehberi'ne de kalıcı kaydeder">Kaydet + Rehbere de İşle</button>` : ""}
                <button class="btn small primary" data-act="save-draft">${icon("check")}<span>Taslağı Kaydet</span></button>
              </div>
            </div>
          ` : `
            <div class="mail-subject">Konu: ${esc(d.mail_konu || "")}</div>
            ${S.mailPreviewMode === "html"
              ? `<iframe class="mail-frame" id="mailFrame" sandbox=""></iframe>`
              : `<pre class="mail-text">${esc(d.mail_metin || "")}</pre>`}
          `}
        </div>
      </div>
    `;
    paintIcons(el);
    const frame = $("#mailFrame", el);
    if (frame) frame.srcdoc = d.mail_html || "";

    const qSel = $("#quickTplSelect", el);
    if (qSel) {
      qSel.addEventListener("change", async () => {
        const kod = qSel.value;
        if (!kod) return;
        try {
          const sb = await api("/api/templates/preview", {
            method: "POST",
            body: {
              sablon_kod: kod,
              satir: d.musteri_satir,
              firma_adi: d.firma_adi || d.pdf_unvan,
              donem: d.donem,
              tutar: d.toplam && d.toplam > 0 ? d.toplam_metin : "",
              vade: d.vade || "",
            },
          });
          const r = await api(`/api/items/${d.id}/edit`, {
            method: "POST",
            body: { mail_konu: sb.konu, mail_metin: sb.metin },
          });
          S.detail = r.item;
          toast("Hatırlatma içeriği şablona göre güncellendi");
          await reloadView(false);
          renderDetail(r.item);
        } catch (err) {
          toast(err.message, true);
        }
      });
    }

    el.querySelectorAll("[data-act]").forEach((btn) => {
      btn.addEventListener("click", () => handleDetailAction(btn.getAttribute("data-act"), d));
    });
  }

  async function handleDetailAction(act, d) {
    try {
      if (act === "toggle-preview") {
        S.mailPreviewMode = S.mailPreviewMode === "html" ? "text" : "html";
        renderDetail(d);
        return;
      }
      if (act === "toggle-edit") {
        S.editingDraft = !S.editingDraft;
        renderDetail(d);
        return;
      }
      if (act === "save-draft" || act === "save-draft-and-rehber") {
        const ana_mail = $("#editTo")?.value || "";
        const cc = $("#editCc")?.value || "";
        const mail_konu = $("#editSubj")?.value || "";
        const mail_metin = $("#editBody")?.value || "";
        if (act === "save-draft-and-rehber" && d.musteri_satir) {
          await api("/api/rehber/update", {
            method: "POST",
            body: { satir: d.musteri_satir, ana_mail, cc },
          });
        }
        const r = await api(`/api/items/${d.id}/edit`, {
          method: "POST",
          body: { ana_mail, cc, mail_konu, mail_metin },
        });
        S.editingDraft = false;
        S.detail = r.item;
        toast(act === "save-draft-and-rehber" ? "Taslak ve Müşteri Rehberi (Excel) kaydedildi" : "Taslak güncellendi");
        await reloadView(false);
        renderDetail(r.item);
        return;
      }
      if (act === "onay-evet") {
        const r = await api(`/api/items/${d.id}/onay`, { method: "POST", body: { onay: "EVET", zorla: false } });
        toast("Onaylandı (EVET)");
        S.detail = r.item;
        await reloadView(false);
        renderDetail(r.item);
      } else if (act === "onay-zorla") {
        openSheet(
          "Uyarıya Rağmen Onayla",
          `<p>Bu kayıtta <b>Kontrol Gerekli</b> uyarısı bulunuyor:</p><ul>${(d.uyarilar || []).map((u) => `<li>${esc(u.mesaj)}</li>`).join("")}</ul><p>Kontrol ettiyseniz yine de onaylamak istiyor musunuz?</p>`,
          [
            { label: "Vazgeç", cls: "capsule" },
            {
              label: "Evet, Onayla", cls: "primary", onClick: async () => {
                const r = await api(`/api/items/${d.id}/onay`, { method: "POST", body: { onay: "EVET", zorla: true } });
                toast("Uyarıya rağmen onaylandı");
                S.detail = r.item;
                await reloadView(false);
                renderDetail(r.item);
              }
            },
          ]
        );
      } else if (act === "onay-bekle") {
        const r = await api(`/api/items/${d.id}/onay`, { method: "POST", body: { onay: "BEKLE" } });
        toast("Beklemeye alındı");
        S.detail = r.item;
        await reloadView(false);
        renderDetail(r.item);
      } else if (act === "onay-hayir") {
        const r = await api(`/api/items/${d.id}/onay`, { method: "POST", body: { onay: "HAYIR" } });
        toast("Reddedildi");
        S.detail = r.item;
        await reloadView(false);
        renderDetail(r.item);
      } else if (act === "test-tek") {
        const r = await api("/api/test-mail", { method: "POST", body: { id: d.id } });
        toast(r.mesaj, !r.ok);
        await reloadState();
      } else if (act === "gonder-tek") {
        const r = await api("/api/send", { method: "POST", body: { ids: [d.id] } });
        toast(r.mesaj, !r.ok);
        await reloadView(false);
      } else if (act === "onay-ve-gonder") {
        await api(`/api/items/${d.id}/onay`, { method: "POST", body: { onay: "EVET", zorla: false } });
        const r = await api("/api/send", { method: "POST", body: { ids: [d.id] } });
        toast(r.mesaj, !r.ok);
        await reloadView(false);
      } else if (act === "wp-open") {
        const rawDigits = String(d.telefon || "").replace(/\D/g, "");
        const intl = rawDigits.startsWith("90") ? rawDigits : (rawDigits.startsWith("0") ? "9" + rawDigits : (rawDigits ? "90" + rawDigits : ""));
        try { await navigator.clipboard.writeText(d.mail_metin || ""); } catch {}
        if (intl) {
          window.open(`https://wa.me/${intl}?text=${encodeURIComponent(d.mail_metin || "")}`, "_blank", "noopener");
          toast("WhatsApp sohbeti açıldı ve mesaj panoya kopyalandı");
        } else {
          window.open("https://web.whatsapp.com", "_blank", "noopener");
          toast("Telefon no kayıtlı değil; mesaj kopyalandı ve WhatsApp Web açıldı");
        }
      } else if (act === "wp-reveal") {
        const r = await api(`/api/items/${d.id}/reveal-pdf`, { method: "POST", body: {} });
        toast(r.mesaj, !r.ok);
      } else if (act === "wp-done") {
        const r = await api(`/api/items/${d.id}/mark-wp`, { method: "POST", body: {} });
        toast(r.mesaj, !r.ok);
        await reloadView(false);
      }
    } catch (err) {
      toast(err.message, true);
    }
  }

  /* ---------------- Tablo Görünümleri (Geçmiş & Rehber) ---------------- */
  async function renderHistory(fetchData = true) {
    if (fetchData || !S.historyRows.length) {
      S.historyRows = await api("/api/history");
    }
    const rows = S.historyRows;
    refreshMonthOptions(rows, (r) => r.donem);
    syncFilterBarUi();
    const q = S.q.trim().toLocaleLowerCase("tr");
    const flt = rows.filter((r) => {
      if (!matchPeriodAndDate(r.donem, [r.zaman])) return false;
      if (!q) return true;
      return `${r.vkn} ${r.musteri} ${r.konu} ${r.donem} ${r.ana_alici} ${r.cc || ""} ${r.mail_konu || ""} ${r.tutar || ""} ${r.dosya} ${r.durum}`.toLocaleLowerCase("tr").includes(q);
    });
    $("#tablePane").innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px">
        <div class="stat-row" style="margin-bottom:0">
          <div class="stat"><b>${rows.filter((x) => x.durum === "Gönderildi").length}</b><span>Canlı Gönderilen</span></div>
          <div class="stat"><b>${rows.filter((x) => x.durum === "Test Gönderimi").length}</b><span>Test Gönderimi</span></div>
          <div class="stat"><b>${rows.filter((x) => x.durum === "Hata").length}</b><span>Hatalı</span></div>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          ${rows.some((x) => x.durum === "Hata") ? `<button class="btn small primary" id="btnHistRetry">Hatalıları Tekrar Gönder</button>` : ""}
          <a class="btn small capsule" href="/api/history/export" download="OrionMail_Gonderim_Raporu.xlsx">📊 Excel Raporu İndir</a>
          ${rows.length ? `<button class="btn small danger-soft" id="btnHistClear">Geçmişi Temizle</button>` : ""}
        </div>
      </div>
      <div class="table-card">
        <table class="t">
          <thead><tr><th>Zaman</th><th>Durum</th><th>VKN</th><th>Müşteri</th><th>Konu / Dönem</th><th class="num">Tutar</th><th>Alıcı / CC</th><th>Dosya</th><th class="num">İşlem</th></tr></thead>
          <tbody>
            ${flt.map((r) => `
              <tr data-hist-open="${r.id}" style="cursor:pointer">
                <td class="num">${esc((r.zaman || "").replace("T", " "))}</td>
                <td><span class="tag ${r.durum === "Gönderildi" || r.durum === "WhatsApp Gönderildi" ? "green" : r.durum === "Hata" ? "red" : "purple"}">${esc(r.durum)}</span>${r.hata ? `<div class="small muted">${esc(r.hata)}</div>` : ""}</td>
                <td class="num">${esc(r.vkn)}</td>
                <td><b>${esc(r.musteri)}</b><div class="small muted">${esc(r.mail_konu || "")}</div></td>
                <td>${esc(r.konu)} · ${esc(r.donem)}</td>
                <td class="num">${esc(r.tutar ? r.tutar + " TL" : "—")}</td>
                <td>${esc(r.ana_alici)}${r.cc ? `<div class="small muted">CC: ${esc(r.cc)}</div>` : ""}</td>
                <td class="small">${esc(r.dosya)}</td>
                <td class="num" style="white-space:nowrap">
                  <button class="btn small capsule" data-hist-view="${r.id}">İncele</button>
                  <button class="btn small danger-soft" data-hist-del="${r.id}">Sil</button>
                </td>
              </tr>`).join("") || `<tr><td colspan="9" class="muted">Henüz gönderim kaydı yok.</td></tr>`}
          </tbody>
        </table>
      </div>`;
    $("#btnHistRetry")?.addEventListener("click", async () => {
      const r = await api("/api/send/retry-failed", { method: "POST" });
      toast(r.mesaj, !r.ok);
      await reloadView(false);
    });
    $("#btnHistClear")?.addEventListener("click", () => {
      openSheet("Gönderim Geçmişini Temizle", "<p>Tüm gönderim geçmişi kayıtlarını silmek istiyor musunuz?</p>", [
        { label: "Vazgeç", cls: "capsule" },
        { label: "Evet, Temizle", cls: "danger-soft", onClick: async () => { const r = await api("/api/history/delete", { method: "POST", body: { all: true } }); toast(r.mesaj); await reloadView(false); } },
      ]);
    });
    $$("[data-hist-open]", $("#tablePane")).forEach((tr) => {
      tr.addEventListener("click", (e) => {
        if (e.target.closest("[data-hist-del]")) return;
        openHistoryDetail(Number(tr.getAttribute("data-hist-open")));
      });
    });
    $$("[data-hist-view]", $("#tablePane")).forEach((b) => {
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        openHistoryDetail(Number(b.getAttribute("data-hist-view")));
      });
    });
    $$("[data-hist-del]", $("#tablePane")).forEach((b) => {
      b.addEventListener("click", async (e) => {
        e.stopPropagation();
        const id = Number(b.getAttribute("data-hist-del"));
        const r = await api("/api/history/delete", { method: "POST", body: { ids: [id] } });
        toast(r.mesaj);
        await reloadView(false);
      });
    });
  }

  async function openHistoryDetail(id) {
    try {
      const h = await api(`/api/history/${id}`);
      const bodyHtml = h.mail_html
        ? `<iframe sandbox="" style="width:100%;height:340px;border:1px solid var(--sep);border-radius:12px;background:#fff" srcdoc="${esc(h.mail_html)}"></iframe>`
        : (h.mail_metin
          ? `<pre style="white-space:pre-wrap;font-family:inherit;background:var(--fill-2);padding:14px;border-radius:12px;margin:0;max-height:300px;overflow:auto">${esc(h.mail_metin)}</pre>`
          : `<div class="muted small" style="padding:12px;background:var(--fill-2);border-radius:10px">Bu kayıt eski sürümden kaldığı için mail metni saklanmamış; alıcı, konu, tutar ve PDF bilgileri yukarıdadır.</div>`);
      openSheet(`Gönderilen Mail Detayı – ${h.musteri || "Mükellef"}`, `
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px;font-size:13px">
          <div style="background:var(--fill-2);padding:10px 12px;border-radius:10px">
            <div class="small muted">Alıcı (To)</div>
            <div><b>${esc(h.ana_alici || "—")}</b></div>
            ${h.cc ? `<div class="small muted" style="margin-top:4px">CC: ${esc(h.cc)}</div>` : ""}
          </div>
          <div style="background:var(--fill-2);padding:10px 12px;border-radius:10px">
            <div class="small muted">Gönderim &amp; Tutar</div>
            <div><b>${esc((h.zaman || "").replace("T", " "))}</b> · <span class="tag green">${esc(h.durum)}</span></div>
            <div class="small muted" style="margin-top:4px">${esc(h.konu || "—")} · ${esc(h.donem || "—")} ${h.tutar ? "· <b>" + esc(h.tutar) + " TL</b>" : ""}</div>
          </div>
        </div>
        <div style="margin-bottom:10px;font-size:13px">
          <span class="small muted">Konu:</span> <b>${esc(h.mail_konu || "—")}</b>
        </div>
        ${(h.ekler && h.ekler.length > 1)
          ? `<div style="margin-bottom:12px;display:flex;flex-direction:column;gap:6px">
              ${h.ekler.map((ek) => `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 12px;border-radius:10px;background:var(--fill-2)">
                <span class="small">📎 <span class="tag">${esc(ek.tur || "EK")}</span> <b>${esc(ek.ad)}</b></span>
                ${ek.mevcut ? `<a class="btn small primary" href="/api/history/${h.id}/pdf?idx=${ek.idx}" target="_blank" rel="noopener">${/\.xlsx?$/i.test(ek.ad || "") ? "İndir" : "Aç"}</a>` : `<span class="small muted">Ek arşivi yok</span>`}
              </div>`).join("")}
            </div>`
          : (h.dosya ? `<div style="margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;border-radius:10px;background:var(--fill-2)">
            <span class="small">📎 <b>${esc(h.dosya)}</b></span>
            ${h.ek_var ? `<a class="btn small primary" href="/api/history/${h.id}/pdf" target="_blank" rel="noopener">PDF Önizle / Aç</a>` : `<span class="small muted">Ek arşivi yok</span>`}
          </div>` : "")}
        ${bodyHtml}
      `, [{ label: "Kapat", cls: "primary" }]);
    } catch (e) { toast(e.message, true); }
  }

  async function renderSummary(fetchData = true) {
    if (fetchData || !S.summaryData) {
      S.summaryData = await api("/api/summary");
    }
    const data = S.summaryData;
    const oz = data.ozet || {};
    const kayitlar = data.kayitlar || [];
    const gelmeyen = data.gelmeyen_musteriler || [];
    const konuOzet = data.konu_ozet || [];
    refreshMonthOptions(kayitlar, (r) => r.donem);
    syncFilterBarUi();
    const q = S.q.trim().toLocaleLowerCase("tr");

    const tab = S.summaryTab || "all";
    const konuFlt = S.summaryKonu || "";

    const tabBtn = (id, label, count) =>
      `<button class="btn small ${tab === id ? "primary" : "capsule"}" data-sum-tab="${id}">${label} <b>(${count})</b></button>`;

    const gonderilenSayi = kayitlar.filter((x) => x.kategori === "gonderildi").length;
    const bekleyenSayi = kayitlar.filter((x) => x.kategori === "bekliyor" || x.kategori === "eksik").length;
    const eksikSayi = kayitlar.filter((x) => x.kategori === "eksik").length;

    let bodyHtml = "";
    if (tab === "gelmeyen") {
      const flt = gelmeyen.filter((m) => !q || `${m.firma} ${m.vkn} ${m.ana_mail} ${m.cc} ${m.eksik_detay}`.toLocaleLowerCase("tr").includes(q));
      bodyHtml = `
        <div class="table-card">
          <table class="t">
            <thead><tr><th>Şirket / Müşteri</th><th>VKN</th><th>Ana Mail</th><th>CC</th><th>Durum / Eksik</th></tr></thead>
            <tbody>
              ${flt.map((m) => `
                <tr>
                  <td><b>${esc(m.firma)}</b></td>
                  <td class="num">${esc(m.vkn)}</td>
                  <td>${m.ana_mail ? esc(m.ana_mail) : `<span class="tag red">Mail Eksik</span>`}</td>
                  <td class="small muted">${esc(m.cc || "—")}</td>
                  <td><span class="tag orange">${esc(m.eksik_detay)}</span></td>
                </tr>`).join("") || `<tr><td colspan="5" class="muted">Tüm aktif müşterilerin tahakkuk belgesi gelmiş görünüyor.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else {
      const flt = kayitlar.filter((r) => {
        if (tab === "gonderildi" && r.kategori !== "gonderildi") return false;
        if (tab === "bekliyor" && r.kategori === "gonderildi") return false;
        if (tab === "eksik" && r.kategori !== "eksik") return false;
        if (konuFlt && (r.konu || "").toUpperCase() !== konuFlt) return false;
        if (!matchPeriodAndDate(r.donem, [r.zaman, r.vade])) return false;
        if (!q) return true;
        return `${r.firma} ${r.vkn} ${r.konu} ${r.donem} ${r.alici} ${r.cc} ${r.tutar_metin || ""} ${r.durum} ${r.eksik_detay} ${r.dosya}`.toLocaleLowerCase("tr").includes(q);
      });
      bodyHtml = `
        <div class="table-card">
          <table class="t">
            <thead>
              <tr>
                <th>Durum</th>
                <th>Şirket / Müşteri</th>
                <th>VKN</th>
                <th>Vergi / Dönem</th>
                <th class="num">Tutar (TL)</th>
                <th>Vade</th>
                <th>Alıcı Mail (Nereye Gitti / Gidecek)</th>
                <th>Eksik / Açıklama</th>
                <th class="num">Zaman</th>
              </tr>
            </thead>
            <tbody>
              ${flt.map((r) => {
                const cls = r.kategori === "gonderildi" ? "green" : (r.kategori === "eksik" ? "red" : "blue");
                return `
                <tr ${r.item_id && r.kategori !== "gonderildi" ? `data-sum-open="${r.item_id}" style="cursor:pointer"` : ""}>
                  <td><span class="tag ${cls}">${esc(r.durum)}</span></td>
                  <td><b>${esc(r.firma)}</b><div class="small muted">${esc(r.dosya)}</div></td>
                  <td class="num">${esc(r.vkn || "—")}</td>
                  <td><b>${esc(r.konu)}</b> · ${esc(r.donem)}</td>
                  <td class="num"><b>${esc(r.tutar_metin)} TL</b></td>
                  <td class="num">${esc(r.vade || "—")}</td>
                  <td>${r.alici ? esc(r.alici) : `<span class="tag red">Mail Yok</span>`}${r.cc ? `<div class="small muted">CC: ${esc(r.cc)}</div>` : ""}</td>
                  <td class="small ${r.kategori === "eksik" ? "err" : "muted"}">${esc(r.eksik_detay)}</td>
                  <td class="num small muted">${esc(r.zaman)}</td>
                </tr>`;
              }).join("") || `<tr><td colspan="9" class="muted">Bu filtrede kayıt bulunamadı.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    }

    $("#tablePane").innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px">
        <div class="small muted">
          <b>🟢 Canlı Takip Aktif</b> · Dönem: <b>${esc(oz.aktif_donem || "Genel")}</b>
          ${oz.son_tarama ? ` · Son Tarama: <b>${esc(oz.son_tarama)}</b>` : ""}
          ${oz.watch_dir ? ` · Klasör: <code>${esc(oz.watch_dir)}</code>` : ""}
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          <a class="btn small primary" href="/api/summary/export" download="OrionMail_Ozet_Takip_Raporu.xlsx">📊 Özet Raporu Excel İndir</a>
        </div>
      </div>

      <div class="stat-row" style="margin-bottom:14px">
        <div class="stat"><b>${oz.gonderilen_sayi || 0}</b><span>Gönderilen (${esc(oz.gonderilen_toplam_metin || "0,00")} TL)</span></div>
        <div class="stat"><b>${oz.bekleyen_sayi || 0}</b><span>Gitmeyen / Kuyrukta (${esc(oz.bekleyen_toplam_metin || "0,00")} TL)</span></div>
        <div class="stat"><b style="color:var(--red)">${oz.eksik_sayi || 0}</b><span>Eksik / Eşleşmeyen Fiş</span></div>
        <div class="stat"><b style="color:var(--orange)">${oz.gelmeyen_musteri_sayi || 0} / ${oz.toplam_aktif_musteri || 0}</b><span>Belgesi Gelmeyen Müşteri</span></div>
        <div class="stat"><b>${esc(oz.genel_toplam_metin || "0,00")} TL</b><span>Genel Toplam Tahakkuk</span></div>
      </div>

      ${konuOzet.length ? `
        <div class="table-card" style="margin-bottom:14px">
          <table class="t">
            <thead>
              <tr>
                <th>Vergi Türü</th>
                <th class="num">Gönderilen</th>
                <th class="num">Gönderilen Tutar</th>
                <th class="num">Gitmeyen / Kuyrukta</th>
                <th class="num">Bekleyen Tutar</th>
                <th class="num">Eksik / Sorunlu</th>
                <th class="num">Toplam Tutar</th>
              </tr>
            </thead>
            <tbody>
              ${konuOzet.map((k) => `
                <tr data-sum-konu="${esc(k.konu)}" style="cursor:pointer;${konuFlt === k.konu ? "background:rgba(10,132,255,.10)" : ""}">
                  <td><b>${esc(k.konu)}</b> ${konuFlt === k.konu ? `<span class="tag blue">Filtreli</span>` : ""}</td>
                  <td class="num"><span class="tag green">${k.gonderilen}</span></td>
                  <td class="num">${esc(k.gonderilen_tutar)} TL</td>
                  <td class="num"><span class="tag blue">${k.bekleyen}</span></td>
                  <td class="num">${esc(k.bekleyen_tutar)} TL</td>
                  <td class="num">${k.eksik ? `<span class="tag red">${k.eksik}</span>` : "0"}</td>
                  <td class="num"><b>${esc(k.toplam_tutar)} TL</b></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>` : ""}

      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
        ${tabBtn("all", "Tümü", kayitlar.length)}
        ${tabBtn("gonderildi", "✅ Gönderilenler", gonderilenSayi)}
        ${tabBtn("bekliyor", "⏳ Gitmeyen / Kuyrukta", bekleyenSayi)}
        ${tabBtn("eksik", "⚠️ Eksik / Eşleşmeyen", eksikSayi)}
        ${tabBtn("gelmeyen", "📋 Belgesi Gelmeyen Müşteriler", gelmeyen.length)}
        ${konuFlt ? `<button class="btn small danger-soft" id="btnClearKonu">Vergi Filtresini Kaldır (${esc(konuFlt)})</button>` : ""}
      </div>

      ${bodyHtml}
    `;

    $$("[data-sum-tab]", $("#tablePane")).forEach((b) => {
      b.addEventListener("click", () => {
        S.summaryTab = b.getAttribute("data-sum-tab");
        renderSummary(false);
      });
    });
    $$("[data-sum-konu]", $("#tablePane")).forEach((tr) => {
      tr.addEventListener("click", () => {
        const k = tr.getAttribute("data-sum-konu");
        S.summaryKonu = S.summaryKonu === k ? "" : k;
        if (S.summaryTab === "gelmeyen") S.summaryTab = "all";
        renderSummary(false);
      });
    });
    $("#btnClearKonu")?.addEventListener("click", () => {
      S.summaryKonu = "";
      renderSummary(false);
    });
    $$("[data-sum-open]", $("#tablePane")).forEach((tr) => {
      tr.addEventListener("click", async () => {
        const id = Number(tr.getAttribute("data-sum-open"));
        S.selectedId = id;
        await setView("pending");
        await selectItem(id, true);
      });
    });
  }

  async function renderProcessed(fetchData = true) {
    if (fetchData || !S.fileRows.length) {
      S.fileRows = await api("/api/files");
    }
    const rows = S.fileRows;
    refreshMonthOptions(rows, (r) => r.donem);
    syncFilterBarUi();
    const q = S.q.trim().toLocaleLowerCase("tr");
    const flt = rows.filter((r) => {
      if (!matchPeriodAndDate(r.donem, [r.processed_at])) return false;
      if (!q) return true;
      return `${r.path} ${r.vkn || ""} ${r.firma_adi || ""} ${r.konu || ""} ${r.donem || ""} ${r.sonuc || ""} ${r.durum || ""}`.toLocaleLowerCase("tr").includes(q);
    });
    $("#tablePane").innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px">
        <div class="stat-row" style="margin-bottom:0">
          <div class="stat"><b>${rows.length}</b><span>Toplam İşlenen Dosya</span></div>
          <div class="stat"><b>${rows.filter((x) => (x.durum || "") === "Gönderildi" || (x.sonuc || "").includes("gönderildi")).length}</b><span>Gönderilen</span></div>
          <div class="stat"><b>${rows.filter((x) => x.seviye === "ENGEL" || x.seviye === "KRITIK").length}</b><span>Eşleşmeyen / Uyarılı</span></div>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          ${rows.length ? `<button class="btn small danger-soft" id="btnFilesClear">Tümünü Temizle</button>` : ""}
        </div>
      </div>
      <div class="table-card">
        <table class="t">
          <thead><tr><th>İşlenme Zamanı</th><th>Dosya Adı</th><th>VKN</th><th>Müşteri</th><th>Konu / Dönem</th><th>Sonuç / Durum</th><th class="num">İşlem</th></tr></thead>
          <tbody>
            ${flt.map((r) => {
              const ad = (r.path || "").split(/[\\/]/).pop() || r.path;
              const sonuc = r.durum || r.sonuc || "—";
              const cls = sonuc === "Gönderildi" || sonuc.includes("gönderildi") ? "green" : (r.seviye === "ENGEL" || r.seviye === "KRITIK" ? "red" : "blue");
              return `
              <tr>
                <td class="num">${esc((r.processed_at || "").replace("T", " "))}</td>
                <td><b>${esc(ad)}</b><div class="small muted">${esc(r.path)}</div></td>
                <td class="num">${esc(r.vkn || "—")}</td>
                <td>${esc(r.firma_adi || "—")}</td>
                <td>${esc(r.konu || "—")}${r.donem ? " · " + esc(r.donem) : ""}</td>
                <td><span class="tag ${cls}">${esc(sonuc)}</span></td>
                <td class="num"><button class="btn small danger-soft" data-file-del="${esc(r.path)}">Sil</button></td>
              </tr>`;
            }).join("") || `<tr><td colspan="7" class="muted">Henüz işlenen dosya yok.</td></tr>`}
          </tbody>
        </table>
      </div>`;
    $("#btnFilesClear")?.addEventListener("click", () => {
      openSheet("İşlenen Dosyaları Temizle", "<p>İşlenen dosya kayıtlarını temizlemek istiyor musunuz? (Diskteki PDF dosyalarınız silinmez, yalnızca yeniden taranabilir hale gelir.)</p>", [
        { label: "Vazgeç", cls: "capsule" },
        { label: "Evet, Temizle", cls: "danger-soft", onClick: async () => { const r = await api("/api/files/delete", { method: "POST", body: { all: true } }); toast(r.mesaj); await reloadView(false); } },
      ]);
    });
    $$("[data-file-del]", $("#tablePane")).forEach((b) => {
      b.addEventListener("click", async () => {
        const p = b.getAttribute("data-file-del");
        const r = await api("/api/files/delete", { method: "POST", body: { paths: [p] } });
        toast(r.mesaj);
        await reloadView(false);
      });
    });
  }

  async function renderRehber() {
    const data = await api("/api/rehber");
    S.customers = data.kayitlar || [];
    const oz = data.ozet || {};
    const q = S.q.trim().toLocaleLowerCase("tr");
    const mailDurum = (m) => {
      const u = (m.uyarilar || []).join(" ");
      if (!m.ana_mail) return { eksik: true, etiket: "Mail Eksik" };
      if (u.includes("Geçersiz ana mail")) return { eksik: true, etiket: "Geçersiz Mail" };
      return { eksik: false, etiket: "" };
    };
    const mailSayisi = S.customers.filter((m) => !mailDurum(m).eksik).length;
    const mailEksikSayisi = S.customers.length - mailSayisi;
    const flt = S.customers.filter((m) => {
      if (S.rehberSadeceEksik && !mailDurum(m).eksik) return false;
      if (!q) return true;
      return `${m.sira} ${m.vkn} ${m.firma} ${m.kisa_kod} ${m.ana_mail} ${m.cc_ham} ${m.not_} ${m.durum} ${(m.uyarilar || []).join(" ")}`.toLocaleLowerCase("tr").includes(q);
    });
    $("#tablePane").innerHTML = `
      <div class="rehber-toolbar">
        <div class="stat-row" style="margin-bottom:0">
          <div class="stat"><b>${oz.toplam || 0}</b><span>Toplam Mükellef</span></div>
          <div class="stat"><b>${mailSayisi}</b><span>Maili Tanımlı</span></div>
          <div class="stat" style="border-color:${mailEksikSayisi ? "var(--orange,#f59e0b)" : ""}"><b>${mailEksikSayisi}</b><span>Maili Eksik</span></div>
          <div class="stat"><b>${oz.vkn_eksik || 0}</b><span>VKN Eksik</span></div>
          <div class="stat"><b>${oz.pasif || 0}</b><span>Pasif Kayıt</span></div>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
          <div class="muted small">💡 Müşterilerin mail / CC / VKN bilgilerini doğrudan kutulara yazıp <b>Kaydet</b>'e basın (Excel'e otomatik işlenir) veya <b>Mail Hazırla</b> ile hemen hatırlatma yazın.</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button class="btn small success hidden" id="btnRehberSeciliMail">✉️ Seçilenlere Mail Hazırla (<span id="rehberSelCount">0</span>)</button>
            <button class="btn small primary" id="btnRehberEkle">+ Müşteri Ekle</button>
            <label class="btn small capsule" for="rehberImportFile" style="cursor:pointer">📥 Excel İçe Aktar</label>
            <input type="file" id="rehberImportFile" accept=".xlsx" class="hidden">
            <button class="btn small ${S.rehberSadeceEksik ? "primary" : ""}" id="btnRehberEksik">${S.rehberSadeceEksik ? "Tümünü Göster" : `⚠️ Maili Eksik (${mailEksikSayisi})`}</button>
          </div>
        </div>
      </div>
      <div class="table-card">
        <table class="t">
          <thead><tr><th style="width:32px"><input type="checkbox" id="rehberSelAll" title="Tümünü seç"></th><th>Sıra</th><th>Müşteri / Firma Adı</th><th>VKN / T.C. No</th><th>Ana Mail Adresi</th><th>CC Mail Adresleri</th><th>Özel Not / Durum</th><th class="num">İşlemler</th></tr></thead>
          <tbody>
            ${flt.map((m) => {
              const md = mailDurum(m);
              return `
              <tr data-satir="${m.satir}">
                <td><input type="checkbox" class="rehber-chk" data-satir="${m.satir}"></td>
                <td class="num">${esc(m.sira)}</td>
                <td>
                  <b>${esc(m.firma)}</b>
                  <div class="small muted">Kod: <code>${esc(m.kisa_kod)}</code> · <span class="tag ${m.aktif ? "green" : "red"}">${esc(m.durum)}</span>${md.eksik ? ` · <span class="tag orange">⚠️ ${esc(md.etiket)}</span>` : ""}</div>
                </td>
                <td class="num">
                  <input class="inline-input" style="width:125px" data-f="vkn" value="${esc(m.vkn)}" placeholder="VKN girin">
                </td>
                <td>
                  <input class="inline-input mail-cell-input" type="email" data-f="ana_mail" value="${esc(m.ana_mail)}" placeholder="Mail eksik — adres girin" style="${md.eksik ? "border-color:#f59e0b;background:#fffbeb" : ""}">
                </td>
                <td>
                  <input class="inline-input cc-cell-input" type="text" data-f="cc" value="${esc(m.cc_ham)}" placeholder="cc1@..., cc2@...">
                </td>
                <td>
                  <input class="inline-input" style="min-width:150px" type="text" data-f="not_" value="${esc(m.not_)}" placeholder="Özel not...">
                  <input class="inline-input" style="min-width:150px;margin-top:4px" type="text" data-f="telefon" value="${esc(m.telefon || "")}" placeholder="WhatsApp Tel (05xx...)">
                </td>
                <td class="num" style="white-space:nowrap">
                  <button class="btn small capsule" data-rehber-save="${m.satir}" title="Excel'e Kaydet">${icon("check")}<span>Kaydet</span></button>
                  <button class="btn small primary" data-rehber-mail="${m.satir}" title="Bu müşteriye yeni hatırlatma / mail oluştur">${icon("mail")}<span>Mail Hazırla</span></button>
                  ${m.telefon || String(m.ana_mail || "").toUpperCase().includes("WP") ? `<button class="btn small capsule" style="border-color:#22c55e;color:#15803d" data-rehber-wp="${m.satir}" title="Kategori seçip WhatsApp mesajı hazırla">💬 WP</button>` : ""}
                  <button class="btn small capsule" data-rehber-toggle="${m.satir}" data-aktif="${m.aktif ? "1" : "0"}" title="Aktif / Pasif durumunu değiştir">${m.aktif ? "Pasif Yap" : "Aktif Yap"}</button>
                  <button class="btn small danger-soft" data-rehber-del="${m.satir}" data-firma="${esc(m.firma)}" title="Müşteriyi sil">Sil</button>
                </td>
              </tr>`;
            }).join("") || `<tr><td colspan="8" class="muted">Rehber kaydı bulunamadı (${esc(oz.dosya || "")}).</td></tr>`}
          </tbody>
        </table>
      </div>`;
    paintIcons($("#tablePane"));
    const updateRehberSel = () => {
      const chks = $$(".rehber-chk:checked", $("#tablePane"));
      $("#rehberSelCount").textContent = String(chks.length);
      $("#btnRehberSeciliMail")?.classList.toggle("hidden", chks.length === 0);
    };
    $("#rehberSelAll")?.addEventListener("change", (e) => {
      $$(".rehber-chk", $("#tablePane")).forEach((c) => { c.checked = e.target.checked; });
      updateRehberSel();
    });
    $$(".rehber-chk", $("#tablePane")).forEach((c) => c.addEventListener("change", updateRehberSel));
    $("#btnRehberSeciliMail")?.addEventListener("click", () => {
      const ids = new Set($$(".rehber-chk:checked", $("#tablePane")).map((c) => Number(c.getAttribute("data-satir"))));
      const secilenler = S.customers.filter((m) => ids.has(m.satir));
      if (secilenler.length) openCompose(secilenler);
    });
    $("#btnRehberEkle")?.addEventListener("click", () => {
      openSheet(
        "Yeni Müşteri Ekle",
        `<div style="display:grid;gap:10px">
          <div><label class="small muted">Müşteri / Firma Adı *</label><input class="inline-input" style="width:100%" id="addFirma" placeholder="Örn: ABC YAZILIM A.Ş."></div>
          <div><label class="small muted">Vergi No / T.C. No</label><input class="inline-input" style="width:100%" id="addVkn" placeholder="10 veya 11 haneli VKN/TCKN"></div>
          <div><label class="small muted">Ana Mail Adresi</label><input class="inline-input" style="width:100%" id="addMail" type="email" placeholder="ornek@firma.com"></div>
          <div><label class="small muted">CC Mail Adresleri (virgülle ayırabilirsiniz)</label><input class="inline-input" style="width:100%" id="addCc" placeholder="muhasebe@firma.com, ortak@firma.com"></div>
          <div><label class="small muted">Özel Not</label><input class="inline-input" style="width:100%" id="addNot" placeholder="Opsiyonel not..."></div>
          <div><label class="small muted">WhatsApp Telefon</label><input class="inline-input" style="width:100%" id="addTel" placeholder="05xx xxx xx xx"></div>
        </div>`,
        [
          { label: "Vazgeç", cls: "capsule" },
          {
            label: "Müşteriyi Kaydet", cls: "primary", onClick: async () => {
              const body = {
                firma: $("#addFirma")?.value || "",
                vkn: $("#addVkn")?.value || "",
                ana_mail: $("#addMail")?.value || "",
                cc: $("#addCc")?.value || "",
                not_: $("#addNot")?.value || "",
                telefon: $("#addTel")?.value || "",
              };
              const r = await api("/api/rehber/add", { method: "POST", body });
              toast(r.mesaj);
              S.customers = [];
              await renderRehber();
              await reloadState();
            }
          },
        ]
      );
    });
    $("#btnRehberEksik")?.addEventListener("click", () => {
      S.rehberSadeceEksik = !S.rehberSadeceEksik;
      renderRehber();
    });
    $("#rehberImportFile")?.addEventListener("change", async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const r = await api("/api/rehber/import", { method: "POST", body: { base64: reader.result } });
          toast(r.mesaj);
          S.customers = [];
          await renderRehber();
          await reloadState();
        } catch (err) { toast(err.message, true); }
      };
      reader.readAsDataURL(f);
    });
    $$("[data-rehber-toggle]", $("#tablePane")).forEach((btn) => {
      btn.addEventListener("click", async () => {
        const satir = Number(btn.getAttribute("data-rehber-toggle"));
        const yeniDurum = btn.getAttribute("data-aktif") === "1" ? "Pasif" : "Aktif";
        try {
          const r = await api("/api/rehber/update", { method: "POST", body: { satir, durum: yeniDurum } });
          toast(r.mesaj);
          S.customers = [];
          await renderRehber();
          await reloadState();
        } catch (err) { toast(err.message, true); }
      });
    });
    $$("[data-rehber-del]", $("#tablePane")).forEach((btn) => {
      btn.addEventListener("click", () => {
        const satir = Number(btn.getAttribute("data-rehber-del"));
        const firma = btn.getAttribute("data-firma") || "";
        openSheet("Müşteriyi Sil", `<p><b>${esc(firma)}</b> kaydını Excel rehberinden silmek istiyor musunuz?</p>`, [
          { label: "Vazgeç", cls: "capsule" },
          {
            label: "Evet, Sil", cls: "danger-soft", onClick: async () => {
              const r = await api("/api/rehber/delete", { method: "POST", body: { satir } });
              toast(r.mesaj);
              S.customers = [];
              await renderRehber();
              await reloadState();
            }
          },
        ]);
      });
    });

    $$("[data-rehber-wp]", $("#tablePane")).forEach((btn) => {
      btn.addEventListener("click", async () => {
        const satir = Number(btn.getAttribute("data-rehber-wp"));
        const m = S.customers.find((x) => x.satir === satir);
        if (!m) return;
        await ensureCatalogLoaded();
        openSheet(
          `WhatsApp Mesajı Hazırla – ${m.firma}`,
          `<div style="display:grid;gap:10px">
            <div><label class="small muted">Kategori / Şablon Seçin</label><select class="inline-input" style="width:100%" id="wpTplSel">${S.templates.map((s) => `<option value="${esc(s.kod)}">${esc(s.etiket)}</option>`).join("")}</select></div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <div><label class="small muted">Dönem</label><input class="inline-input" style="width:100%" id="wpDonem" value="${esc(defaultPeriodLabel())}"></div>
              <div><label class="small muted">Tutar (Opsiyonel)</label><input class="inline-input" style="width:100%" id="wpTutar" placeholder="Örn: 8.250,00"></div>
            </div>
            <div id="wpEkBox" class="small muted hidden"></div>
            <div><label class="small muted">Mesaj Metni (Düzenleyebilirsiniz)</label><textarea class="inline-input" style="width:100%;min-height:170px;font-family:inherit" id="wpText"></textarea></div>
          </div>`,
          [
            { label: "Kapat", cls: "capsule" },
            {
              label: "💬 WhatsApp Web'de Aç", cls: "success", onClick: async () => {
                const txt = $("#wpText")?.value || "";
                try { await navigator.clipboard.writeText(txt); } catch {}
                const rawDigits = String(m.telefon || "").replace(/\D/g, "");
                const intl = rawDigits.startsWith("90") ? rawDigits : (rawDigits.startsWith("0") ? "9" + rawDigits : (rawDigits ? "90" + rawDigits : ""));
                const url = intl ? `https://wa.me/${intl}?text=${encodeURIComponent(txt)}` : "https://web.whatsapp.com";
                window.open(url, "_blank", "noopener");
                toast("WhatsApp sohbeti açıldı ve mesaj panoya kopyalandı");
              }
            },
          ]
        );
        const updWp = async () => {
          const kod = $("#wpTplSel")?.value || "SIRKULER_2026_096";
          const sb = await api("/api/templates/preview", {
            method: "POST",
            body: { sablon_kod: kod, satir: m.satir, firma_adi: m.mail_firma_adi || m.firma, donem: $("#wpDonem")?.value || "", tutar: $("#wpTutar")?.value || "" },
          });
          if ($("#wpText")) $("#wpText").value = sb.metin || "";
          const ekBox = $("#wpEkBox");
          if (ekBox) {
            if (sb.varsayilan_ek_adi) {
              ekBox.classList.remove("hidden");
              ekBox.innerHTML = `📎 <b>Ek PDF:</b> ${esc(sb.varsayilan_ek_adi)} <button type="button" class="btn small capsule" id="wpRevealEk" style="margin-left:8px;padding:2px 8px">📂 PDF'i Klasörde Göster</button>`;
              $("#wpRevealEk")?.addEventListener("click", async () => {
                const r = await api("/api/templates/reveal-ek", { method: "POST", body: { sablon_kod: kod } });
                toast(r.mesaj, !r.ok);
              });
            } else {
              ekBox.classList.add("hidden");
              ekBox.innerHTML = "";
            }
          }
        };
        $("#wpTplSel")?.addEventListener("change", updWp);
        $("#wpDonem")?.addEventListener("input", updWp);
        $("#wpTutar")?.addEventListener("input", updWp);
        await updWp();
      });
    });
    $$("[data-rehber-save]", $("#tablePane")).forEach((btn) => {
      btn.addEventListener("click", async () => {
        const satir = Number(btn.getAttribute("data-rehber-save"));
        const tr = btn.closest("tr");
        const body = {
          satir,
          vkn: $('[data-f="vkn"]', tr).value,
          ana_mail: $('[data-f="ana_mail"]', tr).value,
          cc: $('[data-f="cc"]', tr).value,
          not_: $('[data-f="not_"]', tr).value,
          telefon: $('[data-f="telefon"]', tr).value,
        };
        try {
          const r = await api("/api/rehber/update", { method: "POST", body });
          const idx = S.customers.findIndex((x) => x.satir === satir);
          if (idx >= 0) S.customers[idx] = r.musteri;
          toast(r.mesaj);
          await reloadState();
        } catch (err) {
          toast(err.message, true);
        }
      });
    });

    // Enter tuşuyla hızlı kaydetme
    $$("input[data-f]", $("#tablePane")).forEach((inp) => {
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          inp.closest("tr")?.querySelector("[data-rehber-save]")?.click();
        }
      });
    });

    $$("[data-rehber-mail]", $("#tablePane")).forEach((btn) => {
      btn.addEventListener("click", () => {
        const satir = Number(btn.getAttribute("data-rehber-mail"));
        const m = S.customers.find((x) => x.satir === satir);
        openCompose(m ? [m] : []);
      });
    });
  }

  /* ---------------- Görünüm Değiştirme ---------------- */
  async function setView(view) {
    if (view === "compose-mobile") {
      return openCompose([]);
    }
    if (view === "more") {
      openSheet("Diğer Görünümler", `<div class="sheet-list">
        <a data-go="all">${icon("tray")}<span>Tümü / Kuyruk</span></a>
        <a data-go="warnings">${icon("warn")}<span>Uyarılar &amp; Eksikler</span></a>
        <a data-go="zero">${icon("zero")}<span>Sıfır / İstisna</span></a>
        <a data-go="sent">${icon("paperplane")}<span>Gönderilmiş Mailler</span></a>
        <a data-go="lastday">${icon("bell")}<span>Son Gün Çağrısı (Herkese)</span></a>
        <a data-go="scan">${icon("folder")}<span>Klasörü Şimdi Tara</span></a>
        <a data-go="refresh">${icon("refresh")}<span>Rehber &amp; Kuyruğu Yenile</span></a>
      </div>`, [{ label: "Kapat", cls: "capsule" }]);
      paintIcons($("#sheet"));
      $$("[data-go]", $("#sheet")).forEach((a) => a.addEventListener("click", async () => {
        closeSheet();
        const g = a.getAttribute("data-go");
        if (g === "lastday") return $("#btnLastDay").click();
        if (g === "scan") return $("#btnScan").click();
        if (g === "refresh") return $("#btnRefresh").click();
        await setView(g);
      }));
      return;
    }
    S.view = view;
    S.checked.clear();
    $("#content").classList.remove("show-detail");
    $("#viewTitle").textContent = TITLES[view] || "Kuyruk";
    $$("#nav a, #tabbar a").forEach((a) => a.classList.toggle("active", a.getAttribute("data-view") === view));

    const isTable = view === "sent" || view === "rehber" || view === "processed" || view === "summary";
    $("#content").classList.toggle("full", isTable);
    $("#listPane").classList.toggle("hidden", isTable);
    $("#detailPane").classList.toggle("hidden", isTable);
    $("#tablePane").classList.toggle("hidden", !isTable);
    $("#segment").classList.toggle("hidden", isTable);
    syncFilterBarUi();

    await reloadView(true);
  }

  async function reloadState() {
    const st = await api("/api/state");
    renderState(st);
    return st;
  }

  async function reloadView(keepSelection = true) {
    const st = await reloadState();
    S.lastVersion = st.version;
    if (S.view === "sent") return renderHistory(true);
    if (S.view === "rehber") { syncFilterBarUi(); return renderRehber(); }
    if (S.view === "processed") return renderProcessed(true);
    if (S.view === "summary") return renderSummary(true);
    S.items = await api(`/api/items?view=${encodeURIComponent(S.view)}`);
    refreshMonthOptions(S.items, (it) => it.donem);
    syncFilterBarUi();
    renderList();
    if (keepSelection && S.selectedId && S.items.some((x) => x.id === S.selectedId)) {
      const d = await api(`/api/items/${S.selectedId}`);
      S.detail = d;
      renderDetail(d);
    } else if (window.innerWidth > 820 && S.items.length) {
      await selectItem(S.items[0].id, false);
    } else if (!S.items.some((x) => x.id === S.selectedId)) {
      await selectItem(null, false);
    }
  }

  async function fullReload() {
    await setView(S.view);
  }

  /* ---------------- İletişim Kutusu (Sheet) ---------------- */
  function openSheet(title, html, actions = []) {
    $("#sheetTitle").textContent = title;
    $("#sheetBody").innerHTML = html;
    const actEl = $("#sheetActions");
    actEl.innerHTML = "";
    actions.forEach((a) => {
      const b = document.createElement("button");
      b.className = `btn ${a.cls || "capsule"}`;
      b.textContent = a.label;
      b.addEventListener("click", async () => {
        closeSheet();
        if (a.onClick) await a.onClick();
      });
      actEl.appendChild(b);
    });
    $("#sheet").classList.remove("hidden");
  }
  function closeSheet() { $("#sheet").classList.add("hidden"); }
  $("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });

  /* ---------------- Olay Bağlantıları ---------------- */
  $("#nav").addEventListener("click", (e) => {
    const a = e.target.closest("a[data-view]");
    if (a) setView(a.getAttribute("data-view"));
  });
  $("#tabbar").addEventListener("click", (e) => {
    const a = e.target.closest("a[data-view]");
    if (a) setView(a.getAttribute("data-view"));
  });
  $("#backBtn").addEventListener("click", () => $("#content").classList.remove("show-detail"));

  $("#segment").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-seg]");
    if (!b) return;
    S.seg = b.getAttribute("data-seg");
    $$("#segment button").forEach((x) => x.classList.toggle("active", x === b));
    renderList();
  });
  $$("#segment button")[0].classList.add("active");

  function rerenderActiveFilters() {
    syncFilterBarUi();
    if (S.view === "sent") renderHistory(false);
    else if (S.view === "rehber") renderRehber();
    else if (S.view === "processed") renderProcessed(false);
    else if (S.view === "summary") renderSummary(false);
    else renderList();
  }

  $("#search").addEventListener("input", (e) => {
    S.q = e.target.value;
    rerenderActiveFilters();
  });
  $("#searchClearBtn")?.addEventListener("click", () => {
    S.q = "";
    if ($("#search")) $("#search").value = "";
    rerenderActiveFilters();
  });
  $("#filterMonth")?.addEventListener("change", (e) => {
    S.month = e.target.value;
    rerenderActiveFilters();
  });
  $("#dayPills")?.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-day]");
    if (!b) return;
    S.day = b.getAttribute("data-day") || "";
    S.date = "";
    if ($("#filterDate")) $("#filterDate").value = "";
    rerenderActiveFilters();
  });
  $("#filterDate")?.addEventListener("change", (e) => {
    S.date = e.target.value || "";
    if (S.date) S.day = "";
    rerenderActiveFilters();
  });
  $("#btnClearFilters")?.addEventListener("click", () => {
    S.q = "";
    S.month = "";
    S.day = "";
    S.date = "";
    if ($("#search")) $("#search").value = "";
    if ($("#filterMonth")) $("#filterMonth").value = "";
    if ($("#filterDate")) $("#filterDate").value = "";
    rerenderActiveFilters();
  });

  $("#list").addEventListener("click", (e) => {
    const chk = e.target.closest("[data-check]");
    if (chk) {
      e.stopPropagation();
      const id = Number(chk.getAttribute("data-check"));
      if (S.checked.has(id)) S.checked.delete(id);
      else S.checked.add(id);
      renderList();
      return;
    }
    const row = e.target.closest(".row[data-id]");
    if (row) selectItem(Number(row.getAttribute("data-id")), true);
  });

  $$("[data-bulk]").forEach((b) => b.addEventListener("click", async () => {
    const onay = b.getAttribute("data-bulk");
    const ids = Array.from(S.checked);
    if (!ids.length) return;
    try {
      const r = await api("/api/items/bulk-onay", { method: "POST", body: { ids, onay } });
      S.checked.clear();
      toast(r.mesaj);
      await reloadView(true);
    } catch (err) { toast(err.message, true); }
  }));

  $("#listSelectAll")?.addEventListener("change", (e) => {
    const rows = filteredItems();
    if (e.target.checked) {
      rows.forEach((r) => S.checked.add(r.id));
    } else {
      rows.forEach((r) => S.checked.delete(r.id));
    }
    renderList();
  });

  $("#bulkSend")?.addEventListener("click", async () => {
    const ids = Array.from(S.checked);
    if (!ids.length) return;
    try {
      await api("/api/items/bulk-onay", { method: "POST", body: { ids, onay: "EVET" } });
      const r = await api("/api/send", { method: "POST", body: { ids } });
      S.checked.clear();
      const extra = !r.ok && r.atlanan && r.atlanan.length ? ` (${r.atlanan[0].neden})` : "";
      toast((r.mesaj || "") + extra, !r.ok);
      await reloadView(true);
    } catch (err) { toast(err.message, true); }
  });
  $("#bulkClear").addEventListener("click", () => { S.checked.clear(); renderList(); });
  $("#bulkDelete")?.addEventListener("click", () => {
    const ids = Array.from(S.checked);
    if (!ids.length) return;
    openSheet("Kuyruktan Sil", `<p>Seçili <b>${ids.length}</b> kaydı kuyruktan kalıcı olarak silmek istiyor musunuz?</p>`, [
      { label: "Vazgeç", cls: "capsule" },
      {
        label: "Evet, Kuyruktan Sil", cls: "danger-soft", onClick: async () => {
          const r = await api("/api/items/bulk-delete", { method: "POST", body: { ids } });
          S.checked.clear();
          if (S.selectedId && ids.includes(S.selectedId)) S.selectedId = null;
          toast(r.mesaj);
          await reloadView(true);
        }
      },
    ]);
  });

  $("#btnScan").addEventListener("click", async () => {
    try {
      const r = await api("/api/scan", { method: "POST", body: {} });
      toast(r.mesaj);
      await reloadView(true);
    } catch (err) { toast(err.message, true); }
  });

  $("#btnLastDay").addEventListener("click", () => {
    const varsayilanDonem = defaultPeriodLabel();
    const bugunIso = new Date().toISOString().slice(0, 10);
    openSheet(
      "Son Gün Vergi / Prim Ödeme Çağrısı",
      `
      <p class="muted" style="margin-top:0">Tüm aktif mükelleflere kendi ünvanlarıyla kişiselleştirilmiş <b>BUGÜN SON GÜN</b> hatırlatması hazırlar. Sistemde okunmuş ödemeli <b>THK (Tahakkuk Fişi)</b> bulunan mükelleflere tutar ve PDF eki otomatik bağlanır.</p>
      <div class="c-row" style="margin-bottom:10px">
        <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Vergi / Ödeme Konusu</label>
        <select id="ldVergi" class="inline-input" style="width:100%;padding:8px">
          <option value="">Genel Vergi / Prim Ödemeleri (Tümü)</option>
          <option value="KDV">Katma Değer Vergisi (KDV)</option>
          <option value="MUH">Muhtasar ve SGK Prim (MUHSGK)</option>
          <option value="KDV2">KDV2 (Tevkifat)</option>
          <option value="GECICI">Geçici Vergi</option>
          <option value="DAMGA">Damga Vergisi</option>
          <option value="KURUMLAR">Kurumlar Vergisi</option>
          <option value="GELIR">Yıllık Gelir Vergisi</option>
        </select>
      </div>
      <div class="c-row two-col" style="margin-bottom:10px">
        <div>
          <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Dönem</label>
          <input id="ldDonem" type="text" class="inline-input" style="width:100%;padding:8px" value="${esc(varsayilanDonem)}">
        </div>
        <div>
          <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Son Ödeme Tarihi</label>
          <input id="ldVade" type="date" class="inline-input" style="width:100%;padding:8px" value="${bugunIso}">
        </div>
      </div>
      <div class="c-row" style="margin-bottom:10px">
        <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Gönderim Kapsamı</label>
        <select id="ldKapsam" class="inline-input" style="width:100%;padding:8px">
          <option value="herkes">Herkese Gönder – Tüm Aktif Mükellefler (THK fişi olanlara ekli)</option>
          <option value="odemeli">Yalnızca Ödemeli THK Fişi Bulunan Mükelleflere Gönder</option>
        </select>
      </div>
      <label style="display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer">
        <input id="ldAutoApprove" type="checkbox" checked>
        <span>Sorunsuz kayıtları doğrudan <b>Onay = EVET</b> olarak hazırla</span>
      </label>
      `,
      [
        { label: "Vazgeç", cls: "capsule" },
        {
          label: "Son Gün Çağrılarını Hazırla",
          cls: "primary",
          onClick: async () => {
            const vergi_turu = $("#ldVergi")?.value || "";
            const donem = $("#ldDonem")?.value || varsayilanDonem;
            const vade = $("#ldVade")?.value || bugunIso;
            const kapsam = $("#ldKapsam")?.value || "herkes";
            const hemen_onayla = !!$("#ldAutoApprove")?.checked;
            try {
              const r = await api("/api/son-gun-cagrisi", {
                method: "POST",
                body: { vergi_turu, donem, vade, kapsam, hemen_onayla },
              });
              toast(r.mesaj, !r.ok);
              await setView("vade");
            } catch (err) {
              toast(err.message, true);
            }
          },
        },
      ]
    );
  });

  $("#btnRefresh").addEventListener("click", async () => {
    try {
      const r = await api("/api/refresh", { method: "POST", body: {} });
      toast(r.mesaj);
      await reloadView(true);
    } catch (err) { toast(err.message, true); }
  });

  $("#btnTest").addEventListener("click", async () => {
    try {
      const r = await api("/api/test-mail", { method: "POST", body: { id: S.selectedId } });
      toast(r.mesaj, !r.ok);
      await reloadState();
    } catch (err) { toast(err.message, true); }
  });

  function openSmtpDialog() {
    const sb = (S.state && S.state.smtp_bilgi) || {};
    openSheet(
      "Gönderen Mail & Şifre Ayarları",
      `
      <p class="muted" style="margin-top:0">Gmail kullanıyorsanız 16 harfli <b>Uygulama Şifrenizi</b> (boşluklu kopyalasanız da olur), kurumsal şirket maili kullanıyorsanız normal mail şifrenizi girin.</p>
      <div class="c-row" style="margin-bottom:10px">
        <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Gönderen Mail Adresi</label>
        <input id="smUser" type="email" class="inline-input" style="width:100%;padding:8px" value="${esc(sb.user || "")}" placeholder="ornek@gmail.com veya info@sirketiniz.com">
      </div>
      <div class="c-row" style="margin-bottom:10px">
        <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Mail / Uygulama Şifresi ${sb.sifre_var ? '<span class="tag green">Tanımlı</span>' : '<span class="tag red">Girilmedi</span>'}</label>
        <input id="smPass" type="password" class="inline-input" style="width:100%;padding:8px" placeholder="${sb.sifre_var ? "Değiştirmek için yeni şifreyi yapıştırın..." : "16 haneli Gmail Uygulama Şifresi veya mail şifresi"}">
      </div>
      <div class="c-row two-col" style="margin-bottom:10px">
        <div>
          <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">SMTP Sunucu</label>
          <input id="smHost" type="text" class="inline-input" style="width:100%;padding:8px" value="${esc(sb.host || "smtp.gmail.com")}">
        </div>
        <div>
          <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Port</label>
          <input id="smPort" type="text" class="inline-input" style="width:100%;padding:8px" value="${esc(sb.port || "587")}">
        </div>
      </div>
      <div class="c-row" style="margin-bottom:4px">
        <label style="display:block;font-size:12px;font-weight:600;margin-bottom:4px">Görünecek Gönderen Adı (Opsiyonel)</label>
        <input id="smName" type="text" class="inline-input" style="width:100%;padding:8px" value="${esc(sb.from_name || "")}" placeholder="Orion Denetim / Mali Müşavirlik">
      </div>
      `,
      [
        { label: "Vazgeç", cls: "capsule" },
        {
          label: "Kaydet",
          cls: "primary",
          onClick: async () => {
            const body = {
              SMTP_USER: $("#smUser")?.value || "",
              SMTP_HOST: $("#smHost")?.value || "",
              SMTP_PORT: $("#smPort")?.value || "587",
              MAIL_FROM_NAME: $("#smName")?.value || "",
            };
            const pw = $("#smPass")?.value || "";
            if (pw.trim()) body.SMTP_PASSWORD = pw;
            try {
              const r = await api("/api/settings", { method: "POST", body });
              if (r.state) renderState(r.state);
              toast("Gönderen mail ve şifre ayarları kaydedildi!");
            } catch (err) {
              toast(err.message, true);
            }
          },
        },
      ]
    );
  }
  $("#btnSmtp")?.addEventListener("click", openSmtpDialog);

  $("#btnSend").addEventListener("click", () => {
    const st = S.state || {};
    const cnt = (st.sayilar && st.sayilar.approved) || 0;
    if (!cnt) return;
    const modAciklama = st.test_modu
      ? `<p><b>TEST MODU AÇIK:</b> Onaylı <b>${cnt}</b> taslak gerçek mükellefler yerine <code>${esc(st.test_mail || "TEST_MAIL")}</code> adresine gönderilecek.</p>`
      : `<p><b>CANLI GÖNDERİM:</b> Onaylı <b>${cnt}</b> taslak <code>${esc(st.gonderen)}</code> üzerinden gerçek mükellef ve CC adreslerine, PDF tahakkuk ekleriyle birlikte aralıklı olarak gönderilecek.</p>`;
    openSheet("Onaylananları Gönder", modAciklama, [
      { label: "Vazgeç", cls: "capsule" },
      {
        label: st.test_modu ? "Test Olarak Gönder" : "Canlı Gönderimi Başlat",
        cls: st.test_modu ? "primary" : "success",
        onClick: async () => {
          const r = await api("/api/send", { method: "POST", body: {} });
          const extra = !r.ok && r.atlanan && r.atlanan.length ? ` (${r.atlanan[0].neden})` : "";
          toast((r.mesaj || "") + extra, !r.ok);
          await reloadView(true);
        },
      },
    ]);
  });

  $("#modeBadge").addEventListener("click", () => {
    if (!S.state || !S.state.yerel) return;
    const yeni = !S.state.test_modu;
    openSheet(
      yeni ? "Test Moduna Geç" : "Canlı Gönderim Moduna Geç",
      yeni
        ? "<p>Test modunda tüm gönderimler yalnızca <code>TEST_MAIL</code> adresine yönlendirilir.</p>"
        : "<p><b>DİKKAT:</b> Canlı modda <code>Onay = EVET</code> verdiğiniz kayıtlar doğrudan müşterilerin gerçek mail ve CC adreslerine gönderilir.</p>",
      [
        { label: "Vazgeç", cls: "capsule" },
        {
          label: yeni ? "Test Modunu Aç" : "Canlı Moda Geç",
          cls: yeni ? "primary" : "danger",
          onClick: async () => {
            await api("/api/settings", { method: "POST", body: { test_modu: yeni } });
            await reloadState();
            toast(yeni ? "Test modu açıldı" : "Canlı gönderim modu aktif");
          },
        },
      ]
    );
  });

  /* ---------------- Gmail Tarzı Yeni Mail / Hatırlatma Penceresi ---------------- */
  async function ensureCatalogLoaded() {
    if (!S.templates.length) {
      const t = await api("/api/templates");
      S.templates = t.sablonlar || [];
      const sel = $("#composeTpl");
      sel.innerHTML = S.templates.map((s) => `<option value="${esc(s.kod)}">${esc(s.etiket)}</option>`).join("");
    }
    if (!S.customers.length) {
      const r = await api("/api/rehber");
      S.customers = r.kayitlar || [];
    }
  }

  function defaultPeriodLabel() {
    const aylar = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"];
    const d = new Date();
    const prev = new Date(d.getFullYear(), d.getMonth() - 1, 1);
    return `${aylar[prev.getMonth()]} ${prev.getFullYear()}`;
  }

  async function openCompose(preselected = []) {
    await ensureCatalogLoaded();
    S.composeSelected = [...preselected];
    S.composeFileObj = null;
    $("#composeFile").value = "";
    $("#composeFileName").textContent = "Ek seçilmedi";
    $("#composeFileClear").classList.add("hidden");
    if (!$("#composeDonem").value) $("#composeDonem").value = defaultPeriodLabel();
    $("#composeTutar").value = "";
    $("#composeVade").value = "";
    $("#composeCustSearch").value = "";
    $("#composeDropdown").classList.add("hidden");
    renderComposeChips();
    await refreshComposeTemplate();
    $("#composeModal").classList.remove("hidden");
    paintIcons($("#composeModal"));
  }

  function closeCompose() {
    $("#composeModal").classList.add("hidden");
  }

  function renderComposeChips() {
    const box = $("#composeChips");
    const limit = 10;
    const shown = S.composeSelected.slice(0, limit);
    const rest = S.composeSelected.length - shown.length;
    box.innerHTML = shown.map((m) => `
      <span class="c-chip ${m.ana_mail ? "" : "nomail"}">
        <span>${esc(m.firma)} ${m.ana_mail ? `&lt;${esc(m.ana_mail)}&gt;` : "(Mail tanımsız)"}</span>
        <button type="button" data-rm-cust="${m.satir}" title="Kaldır">×</button>
      </span>`).join("") + (rest > 0 ? `<span class="c-chip" style="background:#e0e7ff;color:#1e3a8a">+${rest} mükellef daha seçili (Toplam ${S.composeSelected.length})</span>` : "");

    $$("[data-rm-cust]", box).forEach((b) => {
      b.addEventListener("click", () => {
        const st = Number(b.getAttribute("data-rm-cust"));
        S.composeSelected = S.composeSelected.filter((x) => x.satir !== st);
        renderComposeChips();
        refreshComposeTemplate();
        if (!$("#composeDropdown").classList.contains("hidden")) {
          renderComposeDropdown($("#composeCustSearch").value);
        }
      });
    });

    const addrRow = $("#composeAddrRow");
    if (S.composeSelected.length === 1) {
      addrRow.classList.remove("hidden");
      $("#composeTo").value = S.composeSelected[0].ana_mail || "";
      $("#composeCc").value = (S.composeSelected[0].cc || []).join(", ");
    } else if (S.composeSelected.length === 0) {
      addrRow.classList.remove("hidden");
    } else {
      addrRow.classList.add("hidden");
    }
  }

  function renderComposeDropdown(query) {
    const dd = $("#composeDropdown");
    const q = query.trim().toLocaleLowerCase("tr");
    const chosen = new Set(S.composeSelected.map((x) => x.satir));
    const matches = S.customers
      .filter((m) => !q || `${m.sira} ${m.firma} ${m.kisa_kod} ${m.vkn} ${m.ana_mail}`.toLocaleLowerCase("tr").includes(q));

    if (!matches.length) {
      dd.innerHTML = `<div class="c-opt"><span class="sub">Eşleşen mükellef bulunamadı</span></div>`;
      dd.classList.remove("hidden");
      return;
    }
    dd.innerHTML = `
      <div style="position:sticky;top:0;background:var(--surface);padding:6px 10px;border-bottom:1px solid var(--sep);display:flex;justify-content:space-between;align-items:center;z-index:2">
        <span class="small muted">${matches.length} mükellef listeleniyor · <b>${S.composeSelected.length}</b> seçili</span>
        <button type="button" class="btn small primary" id="composeDdDone" style="padding:3px 10px;font-size:11.5px">Seçimi Tamamla</button>
      </div>` + matches.map((m) => {
      const checked = chosen.has(m.satir);
      return `
      <label class="c-opt" data-pick="${m.satir}" style="cursor:pointer">
        <div style="display:flex;align-items:center;gap:10px;min-width:0">
          <input type="checkbox" ${checked ? "checked" : ""} style="width:16px;height:16px;flex:0 0 auto;pointer-events:none">
          <div>
            <b>${esc(m.firma)}</b>
            <div class="sub">VKN: ${esc(m.vkn || "Eksik")} · ${m.ana_mail ? esc(m.ana_mail) : "⚠️ Mail adresi girilmemiş"}</div>
          </div>
        </div>
        <span class="tag ${m.aktif ? "green" : "red"}">${esc(m.durum)}</span>
      </label>`;
    }).join("");
    dd.classList.remove("hidden");

    $("#composeDdDone")?.addEventListener("click", (e) => {
      e.stopPropagation();
      dd.classList.add("hidden");
    });

    $$("[data-pick]", dd).forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const satir = Number(el.getAttribute("data-pick"));
        const m = S.customers.find((x) => x.satir === satir);
        if (!m) return;
        const idx = S.composeSelected.findIndex((x) => x.satir === satir);
        if (idx >= 0) {
          S.composeSelected.splice(idx, 1);
        } else {
          S.composeSelected.push(m);
        }
        renderComposeChips();
        refreshComposeTemplate();
        renderComposeDropdown($("#composeCustSearch").value);
      });
    });
  }

  async function refreshComposeTemplate() {
    const sablon_kod = $("#composeTpl").value || "KDV_TAHAKKUK";
    const meta = S.templates.find((x) => x.kod === sablon_kod);
    $("#composeDelTpl")?.classList.toggle("hidden", !(meta && meta.ozel));
    const donem = $("#composeDonem").value || "";
    const tutar = $("#composeTutar").value || "";
    const vade = $("#composeVade").value || "";
    const tek = S.composeSelected.length === 1 ? S.composeSelected[0] : null;
    const coklu = S.composeSelected.length > 1;
    try {
      const sb = await api("/api/templates/preview", {
        method: "POST",
        body: {
          sablon_kod,
          satir: tek ? tek.satir : null,
          firma_adi: coklu ? "{firma}" : (tek ? tek.mail_firma_adi : "Mükellefimiz"),
          donem,
          tutar,
          vade,
        },
      });
      $("#composeSubject").value = sb.konu || "";
      $("#composeText").value = sb.metin || "";
      if (!S.composeFileObj) {
        $("#composeFileName").textContent = sb.varsayilan_ek_adi
          ? `Ek: ${sb.varsayilan_ek_adi} (otomatik)`
          : "Ek seçilmedi";
      }
    } catch { /* sessiz */ }
  }

  async function submitCompose(hemenOnayla, hemenGonder = false) {
    const satirlar = S.composeSelected.map((x) => x.satir);
    const ana_mail = $("#composeTo").value.trim();
    if (!satirlar.length && !ana_mail) {
      return toast("Lütfen en az bir mükellef seçin veya alıcı mail adresi girin.", true);
    }
    // Tek mükellef seçilmişse ve ekrandan yeni bir mail yazılmışsa rehbere de kaydedelim
    if (S.composeSelected.length === 1 && ana_mail && ana_mail !== (S.composeSelected[0].ana_mail || "")) {
      try {
        await api("/api/rehber/update", {
          method: "POST",
          body: { satir: S.composeSelected[0].satir, ana_mail, cc: $("#composeCc").value.trim() },
        });
      } catch { /* Excel açıksa taslağa yine de yazar */ }
    }

    const body = {
      satirlar,
      sablon_kod: $("#composeTpl").value,
      donem: $("#composeDonem").value,
      tutar: $("#composeTutar").value,
      vade: $("#composeVade").value,
      konu: $("#composeSubject").value,
      metin: $("#composeText").value,
      ana_mail,
      cc: $("#composeCc").value,
      ek_adi: S.composeFileObj ? S.composeFileObj.name : "",
      ek_base64: S.composeFileObj ? S.composeFileObj.base64 : "",
      hemen_onayla: hemenOnayla || hemenGonder,
    };
    try {
      const r = await api("/api/compose", { method: "POST", body });
      closeCompose();
      if (hemenGonder && r.ids && r.ids.length) {
        const sr = await api("/api/send", { method: "POST", body: { ids: r.ids } });
        toast(sr.mesaj, !sr.ok);
      } else {
        toast(r.mesaj);
      }
      S.customers = []; // tazele
      await setView(hemenOnayla || hemenGonder ? "all" : "pending");
      if (r.ids && r.ids.length) await selectItem(r.ids[0], false);
    } catch (err) {
      toast(err.message, true);
    }
  }

  $("#btnCompose").addEventListener("click", () => openCompose([]));
  $("#btnBulkQuick")?.addEventListener("click", async () => {
    await ensureCatalogLoaded();
    const aktifler = S.customers.filter((m) => m.aktif && m.ana_mail && m.ana_mail.includes("@"));
    await openCompose(aktifler);
    toast(`${aktifler.length} aktif mükellef seçildi — şablonu/metni seçip 'Hemen Gönder' diyebilirsiniz`);
  });
  $("#composeSendNow")?.addEventListener("click", () => {
    const n = S.composeSelected.length || ($("#composeTo").value.trim() ? 1 : 0);
    if (!n) return toast("Lütfen en az bir mükellef seçin veya alıcı mail adresi girin.", true);
    openSheet(
      "Hızlı Toplu Gönderim",
      `<p><b>${n}</b> alıcıya <b>ayrı ayrı</b> mail gönderilecek. Her müşteri yalnızca kendi mailini ve kendi CC'lerini görecektir (ofis BCC dahil).</p><p>Gönderimi hemen başlatmak istiyor musunuz?</p>`,
      [
        { label: "Vazgeç", cls: "capsule" },
        { label: "Evet, Hemen Gönder", cls: "success", onClick: () => submitCompose(true, true) },
      ]
    );
  });
  $("#composeClose").addEventListener("click", closeCompose);
  $("#composeModal").addEventListener("click", (e) => { if (e.target.id === "composeModal") closeCompose(); });

  $("#composeCustSearch").addEventListener("focus", (e) => renderComposeDropdown(e.target.value));
  $("#composeCustSearch").addEventListener("input", (e) => renderComposeDropdown(e.target.value));
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".c-field")) $("#composeDropdown")?.classList.add("hidden");
  });

  $("#composeAllActive").addEventListener("click", () => {
    const aktifler = S.customers.filter((m) => m.aktif && m.ana_mail && m.ana_mail.includes("@"));
    S.composeSelected = [...aktifler];
    renderComposeChips();
    refreshComposeTemplate();
    toast(`${aktifler.length} aktif (maili tanımlı) mükellef seçildi`);
  });

  $("#composeSaveTpl")?.addEventListener("click", () => {
    const mevcutKod = $("#composeTpl").value;
    const mevcut = S.templates.find((x) => x.kod === mevcutKod);
    openSheet(
      "Şablon Kaydet / Güncelle",
      `<div style="display:grid;gap:10px">
        <div><label class="small muted">Şablon Adı (Listede görünecek ad) *</label><input class="inline-input" style="width:100%" id="tplEtiket" value="${mevcut?.ozel ? esc(mevcut.etiket) : ""}" placeholder="Örn: Yıl Sonu Envanter Hatırlatması"></div>
        <div class="small muted">Konu ve metin olarak şu an pencerede yazılı olan içerik kaydedilecektir. Müşteri adı için <code>{firma}</code> yazabilirsiniz.</div>
      </div>`,
      [
        { label: "Vazgeç", cls: "capsule" },
        {
          label: "Şablonu Kaydet", cls: "primary", onClick: async () => {
            const etiket = $("#tplEtiket")?.value || "";
            const r = await api("/api/templates/save", {
              method: "POST",
              body: {
                kod: mevcut?.ozel ? mevcut.kod : "",
                etiket,
                konu: $("#composeSubject").value,
                metin: $("#composeText").value,
              },
            });
            toast(r.mesaj);
            S.templates = [];
            await ensureCatalogLoaded();
            $("#composeTpl").value = r.sablon.kod;
            await refreshComposeTemplate();
          }
        },
      ]
    );
  });

  $("#composeDelTpl")?.addEventListener("click", async () => {
    const kod = $("#composeTpl").value;
    const r = await api("/api/templates/delete", { method: "POST", body: { kod } });
    toast(r.mesaj, !r.ok);
    if (r.ok) {
      S.templates = [];
      await ensureCatalogLoaded();
      await refreshComposeTemplate();
    }
  });

  $("#composeClearCust").addEventListener("click", () => {
    S.composeSelected = [];
    renderComposeChips();
    refreshComposeTemplate();
  });

  $("#composeTpl").addEventListener("change", refreshComposeTemplate);
  $("#composeDonem").addEventListener("input", refreshComposeTemplate);
  $("#composeTutar").addEventListener("input", refreshComposeTemplate);
  $("#composeVade").addEventListener("change", refreshComposeTemplate);

  $("#composeFile").addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {
      S.composeFileObj = { name: f.name, base64: String(reader.result || "") };
      $("#composeFileName").textContent = `${f.name} (${(f.size / 1024).toFixed(1)} KB)`;
      $("#composeFileClear").classList.remove("hidden");
    };
    reader.readAsDataURL(f);
  });

  $("#composeFileClear").addEventListener("click", () => {
    S.composeFileObj = null;
    $("#composeFile").value = "";
    $("#composeFileName").textContent = "Ek seçilmedi";
    $("#composeFileClear").classList.add("hidden");
  });

  $("#composeQueue").addEventListener("click", () => submitCompose(false));
  $("#composeApproveQueue").addEventListener("click", () => submitCompose(true));

  /* ---------------- Canlı Yenileme Döngüsü ---------------- */
  setInterval(async () => {
    if (!$("#login").classList.contains("hidden")) return;
    if (S.editingDraft || !$("#composeModal").classList.contains("hidden")) return;
    if (S.view === "rehber" && document.activeElement && document.activeElement.matches("input[data-f]")) return;
    try {
      const st = await reloadState();
      if (st.version !== S.lastVersion) {
        S.lastVersion = st.version;
        await reloadView(true);
      }
    } catch { /* bağlantı geçici koparsa sessiz geç */ }
  }, 3500);

  /* ---------------- Başlangıç & PWA Service Worker ---------------- */
  (async () => {
    paintIcons();
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
    try {
      const auth = await api("/api/auth");
      if (!auth.yetkili) return showLogin();
      if (auth.sadece_izleme) {
        S.view = "sent";
      } else {
        await ensureCatalogLoaded();
      }
      await fullReload();
    } catch {
      /* sunucu henüz açılıyor olabilir */
    }
  })();
})();
