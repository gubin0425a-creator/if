/* iRescue 프런트엔드 — /api 폴로링 UI (iPhone + Android) */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const state = {
  env: null, devices: [], hints: [], mode: "real",
  firmwares: [], recoveryFound: null, androidFound: null,
};

/* ---------------- 유틸 ---------------- */
async function api(path, opts = {}) {
  if (opts.body) {
    opts.method = opts.method || "POST";
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(opts.body);
  }
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}
function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isErr ? " err" : "");
  setTimeout(() => t.classList.add("hidden"), 3600);
}
function fmtBytes(n) {
  if (!n) return "-";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(1)} ${u[i]}`;
}
function fmtSize(b) { return b ? fmtBytes(b) : "크기 알 수 없음"; }
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function showModal(title, bodyHtml, onOk, okLabel = "확인") {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-ok").textContent = okLabel;
  $("#modal").classList.remove("hidden");
  const close = () => $("#modal").classList.add("hidden");
  $("#modal-cancel").onclick = close;
  $("#modal-ok").onclick = () => { close(); onOk && onOk(); };
}

/* ---------------- 낸비게이션/세그먼트 ---------------- */
$$(".nav-item").forEach(btn => btn.onclick = () => {
  $$(".nav-item").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  $$(".page").forEach(p => p.classList.remove("active"));
  $("#page-" + btn.dataset.page).classList.add("active");
  if (btn.dataset.page === "tools") refreshTools();
});
function gotoPage(name) {
  $$(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.page === name));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + name));
  if (name === "tools") refreshTools();
}
function bindSeg(segId, fn) {
  $$(`#${segId} .seg-btn`).forEach(b => b.onclick = () => {
    $$(`#${segId} .seg-btn`).forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    fn(b.dataset.plat);
  });
}

/* ---------------- 환경/모드 ---------------- */
async function loadEnv() {
  state.env = await api("/api/env");
  state.mode = state.env.mode;
  const demo = state.mode === "demo";
  const andro = state.env.android && state.env.android.tools;
  $("#env-badge").innerHTML =
    `<b>${esc(state.env.app)}</b> v${esc(state.env.version)}<br>` +
    `모드: <b>${esc(state.env.mode_label)}</b><br>${esc(state.env.os)}<br>` +
    `iOS 엔진: pymobiledevice3 ${state.env.pm3_installed ? "v" + esc(state.env.pm3_version) : "<span style='color:var(--warn)'>미설치</span>"}<br>` +
    `ADB: ${andro && andro.adb ? "설치됨" : "<span style='color:var(--warn)'>미설치</span>"} · Fastboot: ${andro && andro.fastboot ? "설치됨" : "<span style='color:var(--warn)'>미설치</span>"}`;
  $("#mode-toggle").textContent = demo ? "실제 기기 모드로" : "데모 모드로 보기";
}
$("#mode-toggle").onclick = async () => {
  const next = state.mode === "demo" ? "real" : "demo";
  await api("/api/mode", { body: { mode: next } });
  await loadEnv(); doScan();
  toast(next === "demo" ? "데모 모드: 가상 iPhone 13 + Galaxy S23 이 연결됩니다." : "실제 기기 모드로 전환했습니다.");
};
$("#btn-try-demo") && ($("#btn-try-demo").onclick = async () => {
  await api("/api/mode", { body: { mode: "demo" } });
  await loadEnv(); doScan();
  toast("데모 모드로 전환했습니다");
});

/* ---------------- 장치 스캔 ---------------- */
const MODE_ICON = { normal: "📱", recovery: "🛠", dfu: "⚙️", adb: "🤖", unauthorized: "🔒", fastboot: "⚡", download: "⬇️", offline: "💤" };
const MODE_LABEL = { normal: "일반 모드", recovery: "복구 모드", dfu: "DFU 모드", adb: "디버깅 연결됨", unauthorized: "승인 대기(잠김)", fastboot: "Fastboot 모드", download: "다운로드(Odin) 모드", offline: "오프라인" };

async function doScan() {
  const el = $("#scan-status");
  el && (el.textContent = "검색 중…");
  try {
    const data = await api("/api/scan");
    state.devices = data.devices || [];
    state.hints = data.hints || [];
  } catch (e) {
    state.devices = [];
    state.hints = [{ kind: "err", text: String(e.message || e) }];
  }
  renderScan();
  updateRecoveryDetect();
  updateAndroidDetect();
  el && ($("#scan-status").textContent = new Date().toLocaleTimeString() + " 기준");
}

function renderScan() {
  $("#hints").innerHTML = state.hints.map(h => `<div class="hint">💡 ${esc(h.text)}</div>`).join("");
  const list = $("#device-list");
  $("#no-device").classList.toggle("hidden", state.devices.length > 0);
  list.innerHTML = state.devices.map(d => d.platform === "android" ? androidCard(d) : iosCard(d)).join("");
  refreshIosGuideSelect();
  refreshAndroidGuideSelect();
}

/* ----- iPhone 카드 ----- */
function iosCard(d) {
  const badges = [`<span class="badge ios">iOS</span>`,
    `<span class="badge ${d.mode === "normal" ? "ok" : "gray"}">${MODE_LABEL[d.mode] || d.mode}</span>`];
  if (d.mode === "normal") badges.push(d.paired ? `<span class="badge ok">페어링됨</span>` : `<span class="badge gray">잠금/미페어링</span>`);
  if (d.activation === "FactoryActivated") badges.push(`<span class="badge red">활성화 잠금</span>`);
  else if (d.activation === "Activated") badges.push(`<span class="badge ok">활성화 완료</span>`);
  let actions = "";
  if (d.mode === "normal") {
    actions += `<button class="btn ghost" onclick="actReboot('${esc(d.udid)}')">🔁 재시동</button>`;
    actions += d.paired
      ? `<button class="btn ghost" onclick="actEnterRecovery('${esc(d.udid)}')">🛠 복구 모드 진입</button>`
      : `<span class="dim small">암호를 모륩니다 → 잠금 해제 탭</span>`;
  } else {
    actions += `<button class="btn ghost" onclick="actExitRecovery()">⏏ 복구 모드 종료</button>
                <button class="btn accent" onclick="gotoUnlockIos()">🔓 이 기기 잠금 해제</button>`;
  }
  return `<div class="device-card">
    <div class="device-top"><div class="device-icon">${MODE_ICON[d.mode] || "📱"}</div>
      <div><div class="device-name">${esc(d.name || d.display_name || "iPhone")}</div>
      <div class="device-sub">${badges.join("")}</div></div></div>
    <div class="kv">
      ${d.product_type ? `<div>모델</div><div>${esc(d.display_name || "")} (${esc(d.product_type)})</div>` : ""}
      ${d.ios ? `<div>iOS</div><div>${esc(d.ios)} (${esc(d.build || "-")})</div>` : ""}
      ${d.udid ? `<div>UDID</div><div>${esc(d.udid)}</div>` : ""}
      ${d.serial ? `<div>일련번호</div><div>${esc(d.serial)}</div>` : ""}
      ${d.ecid ? `<div>ECID</div><div>${esc(d.ecid)}</div>` : ""}
    </div>
    <div class="card-actions">${actions}</div></div>`;
}

/* ----- Android 카드 ----- */
function androidCard(d) {
  const badges = [`<span class="badge android">Android</span>`,
    `<span class="badge ${d.mode === "adb" ? "ok" : "warn"}">${MODE_LABEL[d.mode] || d.mode}</span>`];
  if (d.authorized === true) badges.push(`<span class="badge ok">디버깅 허용됨</span>`);
  if (d.authorized === false) badges.push(`<span class="badge gray">미승인/잠김</span>`);
  if (d.frp_simulated_on) badges.push(`<span class="badge red">FRP 구글 잠금</span>`);
  let actions = "";
  if (d.mode === "adb") {
    actions += `<button class="btn ghost" onclick="actAdbReboot('${esc(d.serial)}','system')">🔁 재시동</button>
                <button class="btn ghost" onclick="actAdbReboot('${esc(d.serial)}','recovery')">🛠 복구 모드 재부팅</button>
                <button class="btn ghost" onclick="actAdbReboot('${esc(d.serial)}','bootloader')">⚡ Fastboot 재부팅</button>`;
  } else if (d.mode === "unauthorized") {
    actions = `<span class="dim small">화면 잠금 상태에선 'USB 디버깅 허용'을 누를 수 없습니다 → 잠금 해제 탭의 복구 모드 가이드</span>`;
    if (state.mode === "demo")
      actions += ` <button class="btn ghost" onclick="demoSetAndroid({adb_authorized:true, mode:'adb'})">🎮 데모: 디버깅 허용됨으로</button>`;
  } else if (d.mode === "fastboot") {
    actions += `<button class="btn accent" onclick="gotoUnlockAndroid()">🔓 이 기기 초기화(잠금 해제)</button>`;
  } else if (d.mode === "recovery") {
    actions += `<button class="btn accent" onclick="gotoUnlockAndroid()">🔓 복구 메뉴에서 초기화</button>`;
  } else if (d.mode === "download") {
    actions += `<span class="dim small">삼성 다운로드(Odin) 모드 — 펌웨어 플래시 모드입니다. 잠금 해제엔 복구 모드를 사용하세요.</span>`;
  }
  return `<div class="device-card">
    <div class="device-top"><div class="device-icon">${MODE_ICON[d.mode] || "🤖"}</div>
      <div><div class="device-name">${esc(d.name || "Android 기기")}</div>
      <div class="device-sub">${badges.join("")}</div></div></div>
    <div class="kv">
      ${d.model ? `<div>모델</div><div>${esc(d.model)} (${esc(d.brand || "")})</div>` : ""}
      ${d.android ? `<div>Android</div><div>${esc(d.android)} (${esc(d.build || "-")})</div>` : ""}
      ${d.serial ? `<div>일련번호</div><div>${esc(d.serial)}</div>` : ""}
    </div>
    <div class="card-actions">${actions}</div></div>`;
}

/* ----- iPhone 액션들 ----- */
window.actReboot = async (udid) => {
  try { const r = await api("/api/device/reboot", { body: { udid } }); toast(r.text); }
  catch (e) { toast(e.message, true); }
};
window.actEnterRecovery = async (udid) => {
  showModal("복구 모드 진입", "정상 모드 iPhone을 소프트웨어 명령으로 복구 모드에 진입시킵니다.<br>(데이터는 지워지지 않습니다)", async () => {
    try { const r = await api("/api/recovery/enter", { body: { udid } }); toast(r.text); }
    catch (e) { toast(e.message, true); }
  }, "진입");
};
window.actExitRecovery = async () => {
  try { const r = await api("/api/recovery/exit", { body: {} }); toast(r.text); }
  catch (e) { toast(e.message, true); }
};
window.gotoUnlockIos = () => { gotoPage("unlock"); setSeg("unlock-seg", "ios"); };

/* ----- Android 액션들 ----- */
window.actAdbReboot = async (serial, target) => {
  const labels = { system: "재시동", recovery: "복구 모드 재부팅", bootloader: "Fastboot 재부팅" };
  showModal(labels[target], `기기를 <b>${labels[target]}</b> 상태로 재부팅합니다. 진행할까요?`, async () => {
    try { const r = await api("/api/android/reboot", { body: { serial, target } }); toast(r.text); }
    catch (e) { toast(e.message, true); }
  }, labels[target]);
};
window.gotoUnlockAndroid = () => { gotoPage("unlock"); setSeg("unlock-seg", "android"); };
window.demoSetAndroid = async (obj) => {
  await api("/api/demo/set", { body: { platform: "android", ...obj } });
  doScan();
};
function setSeg(segId, plat) {
  $$(`#${segId} .seg-btn`).forEach(x => x.classList.toggle("active", x.dataset.plat === plat));
  if (segId === "unlock-seg") showUnlockPlat(plat);
  if (segId === "fmip-seg") loadFmip(plat);
}
$("#btn-rescan").onclick = doScan;

/* ---------------- iOS 잠금 해제 마법사 ---------------- */
async function loadEraseWarnings() {
  const d = await api("/api/guides/erase");
  $("#erase-warn-list").innerHTML = d.warnings.map(w => `<li>${esc(w)}</li>`).join("");
  $("#agree-erase").onchange = (e) => {
    $("#card-step2").classList.toggle("locked", !e.target.checked);
  };
  $("#card-step2").classList.add("locked");
}
function refreshIosGuideSelect() {
  const sel = $("#guide-device");
  const prev = sel.value;
  const ios = state.devices.filter(d => d.platform === "ios" && d.product_type);
  sel.innerHTML = ios.map(d => `<option value="${esc(d.product_type)}">${esc(d.display_name || d.product_type)} (${esc(d.product_type)})</option>`).join("");
  if (!sel.innerHTML) sel.innerHTML = `<option value="iPhone14,5">기기 미연결 — 아래에서 기종 선택</option>
    <option value="iPhone15,2">iPhone 14 Pro</option><option value="iPhone14,5">iPhone 13</option>
    <option value="iPhone13,2">iPhone 12</option><option value="iPhone12,1">iPhone 11</option>
    <option value="iPhone11,8">iPhone XR</option><option value="iPhone10,3">iPhone X</option>
    <option value="iPhone10,1">iPhone 8</option><option value="iPhone9,1">iPhone 7</option>
    <option value="iPhone8,1">iPhone 6s</option>`;
  if (prev) sel.value = prev;
}
$("#btn-guide").onclick = async () => {
  const pt = $("#guide-device").value;
  const g = await api(`/api/guides/recovery?product_type=${encodeURIComponent(pt)}`);
  const others = g.others.map(o => `
    <details class="others"><summary>다른 기종: ${esc(o.title)}</summary>
      <div class="models">${esc(o.models)}</div>
      <ol>${o.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
    </details>`).join("");
  $("#recovery-guide").classList.remove("hidden");
  $("#recovery-guide").innerHTML = `
    <h3>${esc(g.guide.title)}</h3>
    <div class="models">${esc(g.guide.models)}</div>
    <ol>${g.guide.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
    ${g.guide.note ? `<p class="dim" style="margin-top:10px">💡 ${esc(g.guide.note)}</p>` : ""}
    ${others}`;
};
$("#btn-sw-recovery").onclick = async () => {
  const dev = state.devices.find(d => d.platform === "ios" && d.mode === "normal" && d.paired);
  if (!dev) return toast("페어링된 정상 모드 iPhone이 없습니다. 잠긴 기기는 버튼 조합으로 진입하세요.", true);
  window.actEnterRecovery(dev.udid);
};
function updateRecoveryDetect() {
  const rec = state.devices.find(d => d.platform === "ios" && (d.mode === "recovery" || d.mode === "dfu"));
  const strip = $("#recovery-detect");
  state.recoveryFound = rec || null;
  if (rec) {
    strip.classList.add("found");
    strip.innerHTML = `<span class="pulse"></span> ✅ iPhone ${MODE_LABEL[rec.mode]} 감지됨` +
      (rec.display_name ? ` — ${esc(rec.display_name)}` : "") + (rec.ecid ? ` (ECID ${esc(rec.ecid)})` : "") + " → 2단계 진행";
    $("#step1-status").textContent = "— 완료 ✅";
    if ($("#agree-erase").checked) $("#card-step2").classList.remove("locked");
  } else {
    strip.classList.remove("found");
    strip.innerHTML = `<span class="pulse"></span> 복구 모드 감지 대기 중… (버튼 조합으로 진입하면 자동으로 다음 단계가 열립니다)`;
    $("#step1-status").textContent = "";
  }
}
/* 2단계: 펌웨어 */
async function loadFirmwares() {
  const dev = state.devices.find(d => d.platform === "ios" && d.product_type);
  const identifier = dev ? dev.product_type : ($("#guide-device").value || "iPhone14,5");
  $("#firmware-list").innerHTML = `<option>불러오는 중… (ipsw.me 조회: ${esc(identifier)})</option>`;
  try {
    const d = await api(`/api/firmwares?identifier=${encodeURIComponent(identifier)}`);
    state.firmwares = d.firmwares;
    if (!d.firmwares.length) { $("#firmware-list").innerHTML = `<option>현재 서명 가능한 펌웨어 없음</option>`; return; }
    $("#firmware-list").innerHTML = d.firmwares.map((f, i) =>
      `<option value="${i}">iOS ${esc(f.version)} (${esc(f.buildid)}) — ${d.name || identifier} ${i === 0 ? "· 최신" : ""}</option>`).join("");
    $("#fw-size").textContent = `약 ${fmtSize(d.firmwares[0].filesize)} — ${state.mode === "demo" ? "(데모: 고속 시뮬레이션)" : "용량이 크므로 시간이 걸립니다"}`;
  } catch (e) {
    $("#firmware-list").innerHTML = `<option>조회 실패: ${esc(e.message)} — IPSW를 직접 받아 ~/.irescue/ipsw 에 넣으세요</option>`;
  }
}
$("#btn-load-fw").onclick = loadFirmwares;
$("#firmware-list").onchange = () => {
  const f = state.firmwares[+$("#firmware-list").value];
  if (f) $("#fw-size").textContent = `약 ${fmtSize(f.filesize)}`;
};
function ipswFilename(entry) {
  const fromUrl = (entry.url || "").split("/").pop();
  return fromUrl && fromUrl.endsWith(".ipsw") ? fromUrl : `firmware_${entry.version}_${entry.buildid}.ipsw`;
}
$("#btn-download").onclick = async () => {
  const f = state.firmwares[+$("#firmware-list").value];
  if (!f) return toast("다운로드할 펌웨어를 선택하세요.", true);
  try {
    const r = await api("/api/download/start", { body: { url: f.url, filename: ipswFilename(f) } });
    $("#dl-progress").classList.remove("hidden");
    pollJob(r.job_id, "#dl-progress", () => { refreshLocalIpsw(); toast("펌웨어 다운로드 완료"); });
    toast("다운로드를 시작했습니다.");
  } catch (e) { toast(e.message, true); }
};
async function refreshLocalIpsw() {
  try {
    const d = await api("/api/local-ipsws");
    $("#local-ipsw").innerHTML = d.ipsws.length
      ? d.ipsws.map(p => `<option value="${esc(p.path)}">${esc(p.name)} (${fmtBytes(p.size)})</option>`).join("")
      : `<option value="">저장된 IPSW 없음 — 위에서 다운로드하세요</option>`;
    $("#ipsw-dir").textContent = d.dir;
    $("#ipsw-storage").innerHTML = d.ipsws.map(p => `<li>📦 ${esc(p.name)} — ${fmtBytes(p.size)}</li>`).join("");
  } catch (e) { /* 무시 */ }
}
$("#btn-refresh-local").onclick = refreshLocalIpsw;
/* 3단계: 복원 */
$("#btn-restore").onclick = () => {
  const path = $("#local-ipsw").value;
  if (!$("#agree-erase").checked) return toast("경고문에 먼저 동의해 주세요.", true);
  if (!path) return toast("복원에 사용할 IPSW를 다운로드/선택하세요.", true);
  const rec = state.recoveryFound;
  showModal("정말로 공장 초기화할까요?", `
    <ul>
      <li>대상: <b>${rec ? esc(rec.display_name || "복구 모드 iPhone") + " (" + esc(rec.ecid || "") + ")" : "복구 모드로 전환될 iPhone"}</b></li>
      <li>펌웨어: <code>${esc(path.split("/").pop())}</code></li>
      <li>사진·연락처·앱 등 <b style="color:var(--danger)">모든 데이터가 삭제</b>됩니다.</li>
      <li>‘나의 찾기’가 켜져 있었다면 복원 후에도 <b>활성화 잠금</b>이 유지되며, 원래 Apple ID가 필요합니다.</li>
    </ul>`, async () => {
    try {
      const r = await api("/api/restore/start", { body: { ipsw_path: path, ecid: rec ? rec.ecid : null, confirm_erase: true } });
      $("#rs-progress").classList.remove("hidden");
      const log = $("#restore-log");
      log.classList.remove("hidden"); log.textContent = "";
      pollJob(r.job_id, "#rs-progress", onRestoreDone, log);
    } catch (e) { toast(e.message, true); }
  }, "예, 초기화합니다");
};
async function onRestoreDone(job) {
  const box = $("#unlock-done");
  box.classList.remove("hidden");
  if (job.status === "done") {
    box.innerHTML = `<h3>🎉 초기화 완료</h3>
      <p>iPhone이 재시동하며 "안녕하세요" 초기 설정 화면이 나타납니다. 화면 암호/Face ID 잠금은 제거되었습니다.</p>
      <p style="margin-top:8px">• '나의 찾기'가 켜져 있었다면 <b>활성화 잠금</b> 화면에서 원래 Apple ID로 로그인해야 합니다.
      암호를 모륩니다면 → <a href="#" id="link-fmip-after">계정 잠금 해제 탭</a>의 공식 절차를 따르세요.</p>`;
    $("#link-fmip-after").onclick = (e) => { e.preventDefault(); gotoPage("fmip"); setSeg("fmip-seg", "ios"); };
  } else {
    box.innerHTML = `<h3>완료되지 못했습니다 (${esc(job.status)})</h3><p>${esc(job.message)}</p>
      <p class="dim">케이블 재연결 후 복구 모드에서 다시 시도하세요.</p>`;
  }
  refreshJobs();
}

/* ---------------- Android 잠금 해제 마법사 ---------------- */
async function loadEraseWarningsAndroid() {
  const d = await api("/api/guides/erase-android");
  $("#erase-warn-list-a").innerHTML = d.warnings.map(w => `<li>${esc(w)}</li>`).join("");
}
function showUnlockPlat(plat) {
  $("#unlock-ios").classList.toggle("hidden", plat !== "ios");
  $("#unlock-android").classList.toggle("hidden", plat !== "android");
}
async function refreshAndroidGuideSelect() {
  const sel = $("#aguide-device");
  const prev = sel.value;
  if (!sel.dataset.loaded) {
    const d = await api("/api/guides/android/brands");
    sel.dataset.brands = JSON.stringify(d.brands);
    sel.dataset.loaded = "1";
  }
  const brands = JSON.parse(sel.dataset.brands || "[]");
  const dev = state.devices.find(d => d.platform === "android" && d.guide_key);
  const def = dev ? dev.guide_key : "samsung_new";
  sel.innerHTML = brands.map(b =>
    `<option value="${esc(b.key)}" ${b.key === def ? "selected" : ""}>${esc(b.title)}</option>`).join("");
  if (prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;
}
$("#btn-aguide").onclick = async () => {
  const key = $("#aguide-device").value;
  const g = await api(`/api/guides/android/recovery?brand=${encodeURIComponent(key)}`);
  const others = (g.others || []).map(o => `
    <details class="others"><summary>다른 경우: ${esc(o.title)}</summary>
      <div class="models">${esc(o.models)}</div>
      <ol>${o.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
    </details>`).join("");
  $("#recovery-guide-a").classList.remove("hidden");
  $("#recovery-guide-a").innerHTML = `
    <h3>${esc(g.title)}</h3>
    <div class="models">${esc(g.models)}</div>
    <ol>${g.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
    ${g.note ? `<p class="dim" style="margin-top:10px">💡 ${esc(g.note)}</p>` : ""}
    <details class="others"><summary>복구 메뉴에서 초기화하는 법(공통)</summary>
      <ol>${g.wipe_steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
    </details>
    ${others}`;
};
$("#btn-a-recovery").onclick = async () => {
  const dev = state.devices.find(d => d.platform === "android" && d.mode === "adb");
  if (!dev) return toast("USB 디버깅이 허용된 Android 기기가 없습니다. 잠긴 기기는 버튼 조합을 사용하세요.", true);
  window.actAdbReboot(dev.serial, "recovery");
};
function updateAndroidDetect() {
  const dev = state.devices.find(d => d.platform === "android");
  state.androidFound = dev || null;
  const strip = $("#android-detect");
  if (dev && (dev.mode === "fastboot" || dev.mode === "recovery")) {
    strip.classList.add("found");
    strip.innerHTML = `<span class="pulse"></span> ✅ Android ${MODE_LABEL[dev.mode]} 감지됨 (${esc(dev.serial || "")}) → 2단계 진행`;
    $("#astep1-status").textContent = "— 완료 ✅";
  } else {
    strip.classList.remove("found");
    strip.innerHTML = `<span class="pulse"></span> 복구/Fastboot 모드 대기 중… ${dev ? `(현재: ${MODE_LABEL[dev.mode] || dev.mode})` : "(기기 없음)"}`;
    $("#astep1-status").textContent = "";
  }
  renderAndroidActionBox();
}
function renderAndroidActionBox() {
  const box = $("#android-action-box");
  const dev = state.androidFound;
  if (!dev) {
    box.innerHTML = `<p class="dim">연결된 Android 기기가 없습니다. 케이블로 연결하거나 복구/Fastboot 모드로 진입하세요.</p>`;
    return;
  }
  if (dev.mode === "fastboot") {
    box.innerHTML = `
      <p><b>Fastboot 모드 감지됨.</b> 아래 버튼으로 공장 초기화(<code>fastboot -w</code>)를 실행합니다.</p>
      <p class="dim small">⚠️ 부트로더가 잠긴 일부 기기(삼성 등)는 이 명령을 거절합니다. 거절되면 복구 모드 버튼 조합 방식을 사용하세요.</p>
      <button class="btn danger" id="btn-awipe">🧨 fastboot 공장 초기화 실행 — 모든 데이터 삭제</button>
      ${state.mode === "demo" ? "" : ""}`;
    $("#btn-awipe").onclick = startAndroidWipe;
  } else if (dev.mode === "recovery") {
    box.innerHTML = `
      <p><b>복구 모드 감지됨.</b> 이 단계는 폰 화면에서 진행합니다:</p>
      <ol style="margin:10px 0 0 20px;display:flex;flex-direction:column;gap:8px">
        <li>볼륨 버튼으로 <b>Wipe data/factory reset</b>으로 이동 → 전원 버튼 선택</li>
        <li><b>Yes / Factory data reset</b> 선택</li>
        <li>완료 후 <b>Reboot system now</b> 선택</li>
      </ol>
      <p class="dim" style="margin-top:10px">초기화 후 구글 계정 잠금(FRP) 화면이 뜨면 계정 잠금 해제 탭의 공식 절차를 따르세요.</p>`;
  } else if (dev.mode === "adb") {
    box.innerHTML = `
      <p class="dim">기기가 정상 모드입니다(디버깅 허용됨). 잠금 해제를 하려면 1단계에서 복구 모드로 재부팅하세요.</p>
      <button class="btn" id="btn-arec">🛠 복구 모드로 재부팅</button>
      <button class="btn ghost" id="btn-afastboot">⚡ Fastboot 모드로 재부팅</button>`;
    $("#btn-arec").onclick = () => window.actAdbReboot(dev.serial, "recovery");
    $("#btn-afastboot").onclick = () => window.actAdbReboot(dev.serial, "bootloader");
  } else {
    box.innerHTML = `<p class="dim">현재 상태: ${MODE_LABEL[dev.mode] || dev.mode}. 잠긴 기기는 1단계 가이드의 <b>버튼 조합</b>으로 복구 모드에 진입하세요.</p>`;
  }
}
async function startAndroidWipe() {
  if (!$("#agree-erase-a").checked) return toast("경고문에 먼저 동의해 주세요.", true);
  const dev = state.androidFound;
  showModal("Android 공장 초기화", `
    <ul>
      <li>대상: <b>${esc(dev.name)} (${esc(dev.serial || "")})</b></li>
      <li><b style="color:var(--danger)">모든 사용자 데이터가 삭제</b>됩니다.</li>
      <li>초기화 후에도 <b>구글 계정 잠금(FRP)</b>은 남습니다 — 원래 구글 계정이 필요합니다.</li>
    </ul>`, async () => {
    try {
      const r = await api("/api/android/wipe", { body: { serial: dev.serial, confirm_erase: true } });
      $("#aw-progress").classList.remove("hidden");
      const log = $("#aw-log");
      log.classList.remove("hidden"); log.textContent = "";
      pollJob(r.job_id, "#aw-progress", onAndroidWipeDone, log);
    } catch (e) { toast(e.message, true); }
  }, "예, 초기화합니다");
}
function onAndroidWipeDone(job) {
  const box = $("#unlock-done-a");
  box.classList.remove("hidden");
  if (job.status === "done") {
    box.innerHTML = `<h3>🎉 초기화 완료</h3>
      <p>기기가 초기 설정 화면으로 부팅합니다. 화면 잠금은 제거되었습니다.</p>
      <p style="margin-top:8px">• <b>구글 계정 잠금(FRP)</b> 화면이 뜨면 기기에 로그인돼 있던 구글 계정으로 잠금 해제하거나
      → <a href="#" id="link-frp-after">계정 잠금 해제 탭</a>의 공식 절차를 따르세요.</p>`;
    $("#link-frp-after").onclick = (e) => { e.preventDefault(); gotoPage("fmip"); setSeg("fmip-seg", "android"); };
  } else {
    box.innerHTML = `<h3>완료되지 못했습니다 (${esc(job.status)})</h3><p>${esc(job.message)}</p>
      <p class="dim">로그를 확인하세요. 'FAILED'이면 부트로더 잠금 기기일 수 있습니다 → 복구 모드 버튼 조합 방식을 사용하세요.</p>`;
  }
  refreshJobs();
}

/* ---------------- 계정 잠금 해제 (나의 찾기/FRP) ---------------- */
async function loadFmip(plat = "ios") {
  const d = await api(plat === "android" ? "/api/guides/frp" : "/api/guides/fmip");
  $("#fmip-banner").textContent = "🛡 " + d.banner;
  $("#fmip-paths").innerHTML = d.paths.map(p => `
    <div class="path-card">
      <h3>${esc(p.title)}</h3>
      <div class="summary">${esc(p.summary)}</div>
      <ol>${p.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
      ${p.links.length ? `<div class="links">${p.links.map(l =>
        `<a class="btn ghost" href="${esc(l.url)}" target="_blank" rel="noopener">🔗 ${esc(l.label)}</a>`).join("")}</div>` : ""}
    </div>`).join("");
}

/* ---------------- 도구 ---------------- */
$("#btn-exit-recovery").onclick = async () => {
  try { const r = await api("/api/recovery/exit", { body: {} }); toast(r.text); }
  catch (e) { toast(e.message, true); }
};
$("#btn-reboot").onclick = async () => {
  const ios = state.devices.find(d => d.platform === "ios" && d.mode === "normal" && d.paired);
  if (ios) return window.actReboot(ios.udid);
  const ad = state.devices.find(d => d.platform === "android" && d.mode === "adb");
  if (ad) return window.actAdbReboot(ad.serial, "system");
  toast("재시동 가능한 정상 모드 기기가 없습니다.", true);
};
async function refreshAndroidTools() {
  try {
    const t = await api("/api/android/tools");
    let html = "";
    html += t.adb ? `✅ adb: ${esc(t.adb.version)}<br>` : `❌ adb 미설치<br>`;
    html += t.fastboot ? `✅ fastboot: ${esc(t.fastboot.version)}<br>` : `❌ fastboot 미설치<br>`;
    if (t.hint) html += `<br>💡 ${esc(t.hint)}`;
    $("#tools-status").innerHTML = html;
  } catch (e) { $("#tools-status").textContent = "확인 실패: " + e.message; }
}
$("#btn-tools-refresh").onclick = refreshAndroidTools;

/* ---------------- 작업 폴로링/기록 ---------------- */
const pollers = {};
function pollJob(jobId, barSel, onDone, logEl) {
  if (pollers[jobId]) return;
  pollers[jobId] = setInterval(async () => {
    let job;
    try { job = await api(`/api/job/${jobId}`); } catch (e) { return; }
    const bar = $(barSel);
    bar.querySelector(".bar").style.width = job.pct + "%";
    let label = `${job.pct.toFixed(0)}%`;
    if (job.detail && job.detail.speed) label += ` · ${fmtBytes(job.detail.speed)}/s`;
    if (job.kind === "restore") label = `${job.stage} · ${label}`;
    bar.querySelector(".pct").textContent = label;
    if (logEl) { logEl.textContent = job.logs.join("\n"); logEl.scrollTop = logEl.scrollHeight; }
    if (job.status !== "running") {
      clearInterval(pollers[jobId]);
      delete pollers[jobId];
      if (job.status === "error") toast(job.message, true);
      onDone && onDone(job);
    }
  }, 900);
}
async function refreshJobs() {
  try {
    const d = await api("/api/jobs");
    $("#jobs-table tbody").innerHTML = d.jobs.map(j => `
      <tr>
        <td>${new Date(j.created * 1000).toLocaleTimeString()}</td>
        <td>${esc(j.title)}</td>
        <td>${({ running: "⏳ 진행 중", done: "✅ 완료", error: "❌ 오류", cancelled: "🚫 취소" })[j.status] || j.status}</td>
        <td>${j.pct}%</td>
        <td>${j.status === "running" ? `<button class="btn ghost" style="padding:4px 10px" onclick="cancelJob('${j.id}')">취소</button>` : ""}</td>
      </tr>`).join("") || `<tr><td colspan="5" class="dim">기록 없음</td></tr>`;
  } catch (e) { /* 무시 */ }
}
window.cancelJob = async (id) => { await api(`/api/job/${id}/cancel`, { body: {} }); refreshJobs(); };

async function refreshTools() {
  const d = await api("/api/legal");
  $("#legal-text").textContent = d.notice;
  refreshLocalIpsw();
  refreshAndroidTools();
  refreshJobs();
}

/* ---------------- 부팅 ---------------- */
(async function init() {
  await loadEnv();
  loadEraseWarnings();
  loadEraseWarningsAndroid();
  bindSeg("unlock-seg", showUnlockPlat);
  bindSeg("fmip-seg", loadFmip);
  loadFmip("ios");
  const legal = await api("/api/legal");
  $("#legal-text").textContent = legal.notice;
  refreshLocalIpsw();
  refreshAndroidTools();
  doScan();
  setInterval(doScan, 3000);
  setInterval(refreshJobs, 5000);
})();
