/* iRescue 프런트엔드 — 백엔드 /api 와 주기 폴로링으로 통신 */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const state = {
  env: null, devices: [], hints: [], mode: "real",
  selectedGuide: null, recoveryFound: null,
  firmwares: [], dlJob: null, rsJob: null,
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
function fmtSize(bytes) { return bytes ? fmtBytes(bytes) : "크기 알 수 없음"; }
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

/* ---------------- 낸비게이션 ---------------- */
$$(".nav-item").forEach(btn => btn.onclick = () => {
  $$(".nav-item").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  $$(".page").forEach(p => p.classList.remove("active"));
  $("#page-" + btn.dataset.page).classList.add("active");
  if (btn.dataset.page === "tools") refreshTools();
});

/* ---------------- 환경/모드 ---------------- */
async function loadEnv() {
  state.env = await api("/api/env");
  state.mode = state.env.mode;
  const demo = state.mode === "demo";
  $("#env-badge").innerHTML =
    `<b>${esc(state.env.app)}</b> v${esc(state.env.version)}<br>` +
    `모드: <b>${esc(state.env.mode_label)}</b><br>` +
    `${esc(state.env.os)}<br>` +
    `엔진: pymobiledevice3 ${state.env.pm3_installed ? "v" + esc(state.env.pm3_version) : "<span style='color:var(--warn)'>미설치</span>"}`;
  $("#mode-toggle").textContent = demo ? "실제 기기 모드로" : "데모 모드로 보기";
}

$("#mode-toggle").onclick = async () => {
  const next = state.mode === "demo" ? "real" : "demo";
  await api("/api/mode", { body: { mode: next } });
  await loadEnv();
  toast(next === "demo" ? "데모 모드: 가상 iPhone 13이 연결됩니다." : "실제 기기 모드로 전환했습니다.");
  doScan();
};

$("#btn-try-demo") && ($("#btn-try-demo").onclick = async () => {
  await api("/api/mode", { body: { mode: "demo" } });
  await loadEnv(); doScan();
  toast("데모 모드로 전환했습니다 — 가상 iPhone 13 연결됨");
});

/* ---------------- 장치 스캔 ---------------- */
const MODE_ICON = { normal: "📱", recovery: "🛠", dfu: "⚙️" };
const MODE_LABEL = { normal: "일반 모드", recovery: "복구 모드", dfu: "DFU 모드" };

async function doScan() {
  $("#scan-status") && ($("#scan-status").textContent = "검색 중…");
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
  $("#scan-status") && ($("#scan-status").textContent = new Date().toLocaleTimeString() + " 기준");
}

function renderScan() {
  $("#hints").innerHTML = state.hints.map(h => `<div class="hint">💡 ${esc(h.text)}</div>`).join("");
  const list = $("#device-list");
  $("#no-device").classList.toggle("hidden", state.devices.length > 0);
  list.innerHTML = state.devices.map(d => {
    const icon = MODE_ICON[d.mode] || "📱";
    const name = d.name || d.display_name || (d.mode === "normal" ? "iPhone (정보 미확인)" : "iPhone");
    const badges = [];
    badges.push(`<span class="badge ${d.mode === "normal" ? "ok" : "warn"}">${MODE_LABEL[d.mode] || d.mode}</span>`);
    if (d.mode === "normal") {
      badges.push(d.paired ? `<span class="badge ok">페어링됨</span>` : `<span class="badge gray">잠금/미페어링</span>`);
    }
    if (d.activation === "FactoryActivated") badges.push(`<span class="badge red">활성화 잠금</span>`);
    else if (d.activation === "Activated") badges.push(`<span class="badge ok">활성화 완료</span>`);
    const kv = `
      ${d.product_type ? `<div>모델</div><div>${esc(d.display_name || "")} (${esc(d.product_type)})</div>` : ""}
      ${d.ios ? `<div>iOS</div><div>${esc(d.ios)} (${esc(d.build || "-")})</div>` : ""}
      ${d.udid ? `<div>UDID</div><div>${esc(d.udid)}</div>` : ""}
      ${d.serial ? `<div>일련번호</div><div>${esc(d.serial)}</div>` : ""}
      ${d.ecid ? `<div>ECID</div><div>${esc(d.ecid)}</div>` : ""}
    `;
    let actions = "";
    if (d.mode === "normal") {
      actions += `<button class="btn ghost" onclick="actReboot('${esc(d.udid)}')">🔁 재시동</button>`;
      if (d.paired) actions += `<button class="btn ghost" onclick="actEnterRecovery('${esc(d.udid)}')">🛠 복구 모드 진입</button>`;
      else actions += `<span class="dim small">정보가 안 보이면 기기 잠금을 해제하고 ‘신뢰’를 누르세요. 암호를 모륨 → 잠금 해제 탭</span>`;
    } else {
      actions += `<button class="btn ghost" onclick="actExitRecovery()">⏏ 복구 모드 종료</button>
                  <button class="btn accent" onclick="gotoUnlock()">🔓 이 기기 잠금 해제</button>`;
    }
    return `<div class="device-card">
      <div class="device-top"><div class="device-icon">${icon}</div>
        <div><div class="device-name">${esc(name)}</div>
        <div class="device-sub">${badges.join("")}</div></div></div>
      <div class="kv">${kv}</div>
      <div class="card-actions">${actions}</div>
    </div>`;
  }).join("");

  // 잠금해제 가이드용 기기 선택 셀렉트 갱신
  const sel = $("#guide-device");
  const prev = sel.value;
  sel.innerHTML = state.devices
    .filter(d => d.product_type)
    .map(d => `<option value="${esc(d.product_type)}">${esc(d.display_name || d.product_type)} (${esc(d.product_type)})</option>`)
    .join("");
  if (!sel.innerHTML) sel.innerHTML = `<option value="iPhone14,5">기기 미연결 — 기종 직접 선택은 아래를 참고하세요</option>
      <option value="iPhone15,2">iPhone 14 Pro</option><option value="iPhone14,5">iPhone 13</option>
      <option value="iPhone13,2">iPhone 12</option><option value="iPhone12,1">iPhone 11</option>
      <option value="iPhone11,8">iPhone XR</option><option value="iPhone10,3">iPhone X</option>
      <option value="iPhone10,1">iPhone 8</option><option value="iPhone9,1">iPhone 7</option>
      <option value="iPhone8,1">iPhone 6s</option>`;
  if (prev) sel.value = prev;
}

window.actReboot = async (udid) => {
  try { const r = await api("/api/device/reboot", { body: { udid } }); toast(r.text); }
  catch (e) { toast(e.message, true); }
};
window.actEnterRecovery = async (udid) => {
  showModal("복구 모드 진입", "정상 모드 기기를 소프트웨어 명령으로 복구 모드에 진입시킵니다.<br>(데이터는 지워지지 않습니다)", async () => {
    try { const r = await api("/api/recovery/enter", { body: { udid } }); toast(r.text); }
    catch (e) { toast(e.message, true); }
  }, "진입");
};
window.actExitRecovery = async () => {
  try { const r = await api("/api/recovery/exit", { body: {} }); toast(r.text); }
  catch (e) { toast(e.message, true); }
};
window.gotoUnlock = () => {
  $$(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.page === "unlock"));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-unlock"));
};
$("#btn-rescan").onclick = doScan;

/* ---------------- 잠금 해제 마법사 ---------------- */
async function loadEraseWarnings() {
  const d = await api("/api/guides/erase");
  $("#erase-warn-list").innerHTML = d.warnings.map(w => `<li>${esc(w)}</li>`).join("");
  $("#agree-erase").onchange = (e) => {
    $("#card-step2").classList.toggle("locked", !e.target.checked);
  };
  $("#card-step2").classList.add("locked");
}

$("#btn-guide").onclick = async () => {
  const pt = $("#guide-device").value;
  const g = await api(`/api/guides/recovery?product_type=${encodeURIComponent(pt)}`);
  state.selectedGuide = g;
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
  const dev = state.devices.find(d => d.mode === "normal" && d.paired);
  if (!dev) return toast("페어링된 정상 모드 기기가 없습니다. 잠긴 기기는 버튼 조합으로 진입하세요.", true);
  window.actEnterRecovery(dev.udid);
};

function updateRecoveryDetect() {
  const rec = state.devices.find(d => d.mode === "recovery" || d.mode === "dfu");
  const strip = $("#recovery-detect");
  state.recoveryFound = rec || null;
  if (rec) {
    strip.classList.add("found");
    strip.innerHTML = `<span class="pulse"></span> ✅ ${MODE_LABEL[rec.mode]} 장치 감지됨` +
      (rec.display_name ? ` — ${esc(rec.display_name)}` : "") + (rec.ecid ? ` (ECID ${esc(rec.ecid)})` : "") +
      " → 2단계를 진행하세요";
    $("#step1-status").textContent = "— 완료 ✅";
    if ($("#agree-erase").checked) $("#card-step2").classList.remove("locked");
  } else {
    strip.classList.remove("found");
    strip.innerHTML = `<span class="pulse"></span> 복구 모드 감지 대기 중… (버튼 조합으로 진입하면 자동으로 다음 단계가 열립니다)`;
    $("#step1-status").textContent = "";
  }
}

/* ----- 2단계: 펌웨어 ----- */
async function loadFirmwares() {
  const dev = state.devices.find(d => d.product_type);
  const identifier = dev ? dev.product_type : ($("#guide-device").value || "iPhone14,5");
  $("#firmware-list").innerHTML = `<option>불러오는 중… (ipsw.me 조회: ${esc(identifier)})</option>`;
  try {
    const d = await api(`/api/firmwares?identifier=${encodeURIComponent(identifier)}`);
    state.firmwares = d.firmwares;
    if (!d.firmwares.length) {
      $("#firmware-list").innerHTML = `<option>현재 서명 가능한 펌웨어 없음</option>`;
      return;
    }
    $("#firmware-list").innerHTML = d.firmwares.map((f, i) =>
      `<option value="${i}">iOS ${esc(f.version)} (${esc(f.buildid)}) — ${d.name || identifier} ${i === 0 ? "· 최신" : ""}</option>`).join("");
    const f = d.firmwares[0];
    $("#fw-size").textContent = `약 ${fmtSize(f.filesize)} — ${state.mode === "demo" ? "(데모: 고속 시뮬레이션)" : "용량이 크므로 시간이 걸립니다"}`;
  } catch (e) {
    $("#firmware-list").innerHTML = `<option>조회 실패: ${esc(e.message)} — 직접 다운로드한 IPSW를 ${"~/.irescue/ipsw"}에 넣으세요</option>`;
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
    state.dlJob = r.job_id;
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

/* ----- 3단계: 복원 ----- */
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
      state.rsJob = r.job_id;
      $("#rs-progress").classList.remove("hidden");
      const log = $("#restore-log");
      log.classList.remove("hidden");
      log.textContent = "";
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
      암호를 모륩시다면 → <a href="#" id="link-fmip-after">나의 찾기 탭의 공식 해제 절차</a>를 따르세요.</p>
      <p>• Wi-Fi 연결 후 새 암호와 Face ID를 다시 설정하면 됩니다.</p>`;
    $("#link-fmip-after").onclick = (e) => {
      e.preventDefault();
      $$(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.page === "fmip"));
      $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-fmip"));
    };
  } else {
    box.innerHTML = `<h3>복원이 완료되지 못했습니다 (${esc(job.status)})</h3><p>${esc(job.message)}</p>
      <p class="dim">로그를 확인하세요. 케이블을 다시 꽂고, 복구 모드에서 재시도하면 대부분 해결됩니다.</p>`;
  }
  refreshJobs();
}

/* ----- 공통: 작업 폴로링 ----- */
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
    if (logEl) {
      logEl.textContent = job.logs.join("\n");
      logEl.scrollTop = logEl.scrollHeight;
    }
    if (job.status !== "running") {
      clearInterval(pollers[jobId]);
      delete pollers[jobId];
      if (job.status === "error") toast(job.message, true);
      onDone && onDone(job);
    }
  }, 900);
}

/* ---------------- 나의 찾기 ---------------- */
async function loadFmip() {
  const d = await api("/api/guides/fmip");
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
  const dev = state.devices.find(d => d.mode === "normal" && d.paired);
  if (!dev) return toast("페어링된 정상 모드 기기가 없습니다.", true);
  window.actReboot(dev.udid);
};

async function refreshJobs() {
  try {
    const d = await api("/api/jobs");
    const tbody = $("#jobs-table tbody");
    tbody.innerHTML = d.jobs.map(j => `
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
  refreshJobs();
}

/* ---------------- 부팅 ---------------- */
(async function init() {
  await loadEnv();
  loadEraseWarnings();
  loadFmip();
  const legal = await api("/api/legal");
  $("#legal-text").textContent = legal.notice;
  refreshLocalIpsw();
  doScan();
  setInterval(doScan, 3000);         // 장치 상태 자동 갱신
  setInterval(refreshJobs, 5000);    // 작업 기록 갱신 (tools 화면)
})();
