"use strict";

const $ = (id) => document.getElementById(id);
const localToken = document.querySelector('meta[name="local-token"]').content;
const state = { projectDir: "", scan: null, selected: new Set(), jobId: null, working: false, serverBusy: false, stopped: false };
const number = (value) => Number(value || 0).toLocaleString("zh-CN");

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function bytes(value) {
  const size = Number(value || 0);
  if (size < 1024) return `${number(size)} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  if (size < 1024 * 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`;
  return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

async function api(path, body) {
  const options = { headers: { "X-Local-Token": localToken }, cache: "no-store" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    let message = `请求未完成（${response.status}）`;
    try {
      const error = await response.json();
      if (Array.isArray(error.detail)) message = error.detail.map((item) => item.msg || "参数有误").join("；");
      else if (typeof error.detail === "string") message = error.detail;
      else if (typeof error.message === "string") message = error.message;
    } catch (_) { /* 保留 HTTP 状态提示。 */ }
    throw new Error(message);
  }
  return response.json();
}

function feedback(id, message = "", isError = false) {
  $(id).textContent = message;
  $(id).classList.toggle("hidden", !message);
  $(id).classList.toggle("error", isError);
}

function stepState(id, text, ready = false, error = false) {
  $(id).textContent = text;
  $(id).classList.toggle("ready", ready);
  $(id).classList.toggle("error", error);
}

function updateControls() {
  const locked = state.working || state.serverBusy || state.stopped;
  const keyReady = /^[0-9a-f]{64}$/i.test($("manual-key").value.trim());
  const selectedFiles = state.scan ? state.scan.files.filter((file) => state.selected.has(file.id)) : [];
  const hasWal = selectedFiles.some((file) => Number(file.wal_bytes) > 0);
  for (const id of ["scan-btn", "source-path", "manual-key", "select-all", "exit-confirm"]) $(id).disabled = locked;
  $("use-input-btn").disabled = locked || !state.projectDir;
  $("scan-btn").disabled = locked || !$("source-path").value.trim();
  $("shutdown-btn").disabled = locked;
  if (state.stopped) $("client-refresh").disabled = true;
  document.querySelectorAll(".file-checkbox").forEach((input) => { input.disabled = locked; });
  $("decrypt-btn").disabled = locked || !keyReady || !selectedFiles.length || !$("exit-confirm").checked || hasWal;
  $("selection-count").textContent = `已选 ${state.selected.size} / ${state.scan ? state.scan.files.length : 0} 个`;
  if (state.scan) {
    const encryptedCount = state.scan.files.filter((file) => file.encrypted).length;
    $("select-all").checked = encryptedCount > 0 && state.selected.size === encryptedCount;
    $("select-all").indeterminate = state.selected.size > 0 && state.selected.size < encryptedCount;
  }
  let hint = "准备就绪，可以开始复制并解密。";
  if (state.stopped) hint = "服务已停止。需要继续时，请重新运行启动器。";
  else if (state.working || state.serverBusy) hint = "任务正在处理，请等待完成。";
  else if (!keyReady) hint = "请输入有效的 64 位十六进制密钥。";
  else if (!state.scan) hint = "请先扫描数据库文件夹。";
  else if (!selectedFiles.length) hint = "请至少选择一个需要解密的数据库。";
  else if (hasWal) hint = "所选数据库仍有 WAL 数据，请重新准备写入已完成的离线副本。";
  else if (!$("exit-confirm").checked) hint = "请先确认所选文件为离线副本。";
  $("decrypt-hint").textContent = hint;
  if (!state.working) stepState("account-state", keyReady ? "已准备" : "待准备", keyReady);
}

function invalidateScan() {
  state.scan = null;
  state.selected.clear();
  $("exit-confirm").checked = false;
  $("file-selection").classList.add("hidden");
  $("scan-placeholder").classList.remove("hidden");
  $("wal-notice").classList.add("hidden");
  stepState("scan-state", "待扫描");
  feedback("scan-feedback");
  updateControls();
}

function renderFiles() {
  const list = $("file-list");
  list.replaceChildren();
  for (const file of state.scan.files) {
    const row = element("tr", !file.encrypted ? "plain" : state.selected.has(file.id) ? "selected" : "");
    const cell = element("td");
    const label = element("label", "check-label");
    const input = element("input");
    input.type = "checkbox";
    input.checked = state.selected.has(file.id);
    input.disabled = !file.encrypted;
    if (file.encrypted) input.className = "file-checkbox";
    input.setAttribute("aria-label", `选择 ${file.relative}`);
    input.addEventListener("change", () => {
      if (input.checked) state.selected.add(file.id); else state.selected.delete(file.id);
      row.classList.toggle("selected", input.checked);
      updateControls();
    });
    label.append(input, element("span", "file-name", file.relative));
    cell.append(label);
    const status = element("td");
    const hasWal = Number(file.wal_bytes) > 0;
    const tag = element("span", `tag${!file.encrypted ? " plain" : hasWal ? " warning" : ""}`, !file.encrypted ? "明文 · 无需解密" : hasWal ? "需重新扫描" : "可解密");
    if (hasWal) tag.title = `WAL 数据：${bytes(file.wal_bytes)}`;
    status.append(tag);
    row.append(cell, element("td", "", bytes(file.size)), status);
    list.append(row);
  }
  $("scan-placeholder").classList.add("hidden");
  $("file-selection").classList.remove("hidden");
  $("wal-notice").classList.toggle("hidden", !state.scan.files.some((file) => Number(file.wal_bytes) > 0));
  updateControls();
}

function resultSummary(result) {
  const parts = [];
  if (result.tables !== undefined && result.tables !== null) parts.push(`${number(Array.isArray(result.tables) ? result.tables.length : result.tables)} 张表`);
  if (result.message_count !== undefined && result.message_count !== null) parts.push(`${number(result.message_count)} 条消息`);
  if (result.contact_count !== undefined && result.contact_count !== null) parts.push(`${number(result.contact_count)} 条联系人缓存`);
  return parts.join(" · ");
}

function renderJob(job) {
  $("job-panel").classList.remove("hidden");
  $("job-phase").textContent = job.phase || (job.state === "done" ? "解密完成" : job.state === "failed" ? "任务未完成" : "正在处理");
  $("job-count").textContent = `${number(job.completed)} / ${number(job.total)}`;
  $("job-progress").max = Math.max(1, Number(job.total || 0));
  $("job-progress").value = Number(job.completed || 0);
  const list = $("job-results");
  list.replaceChildren();
  for (const result of job.results || []) {
    const ok = result.state === "ok";
    const row = element("div", `result-row${ok ? "" : " failed"}`);
    const body = element("div");
    body.append(element("strong", "", result.name), element("small", "", ok ? resultSummary(result) || result.message || "解密成功" : result.message || "解密失败"));
    row.append(element("span", "result-symbol", ok ? "✓" : "!"), body);
    list.append(row);
  }
  $("output-area").classList.toggle("hidden", !job.output_dir);
  $("output-path").textContent = job.output_dir || "";
  $("open-output-btn").disabled = !job.output_dir;
}

async function pollJob(failures = 0) {
  try {
    const job = await api(`/jobs/${encodeURIComponent(state.jobId)}`);
    renderJob(job);
    if (job.state === "running") {
      setTimeout(() => pollJob(), 1000);
      return;
    }
    state.working = false;
    state.serverBusy = false;
    const failed = job.state === "failed" || (job.results || []).some((result) => result.state === "failed");
    stepState("decrypt-state", failed ? "有文件未完成" : "已完成", !failed, failed);
    feedback("decrypt-feedback", job.error || (failed ? "部分数据库未能解密，请查看下方逐项结果。" : "解密完成。原数据库未修改，结果已保存到独立目录。"), failed);
    $("decrypt-btn").textContent = "再次复制并解密 →";
    updateControls();
  } catch (error) {
    feedback("decrypt-feedback", `暂时无法获取进度：${error.message}${failures < 3 ? "；正在重新连接…" : "。请检查本机服务是否仍在运行。"}`, true);
    if (failures < 3) setTimeout(() => pollJob(failures + 1), 1500);
  }
}

async function checkClient() {
  const btn = $("client-refresh");
  btn.disabled = true;
  $("client-summary").textContent = "正在检测客户端…";
  $("client-detail").textContent = "仅查询运行状态和版本。";
  try {
    const response = await api("/wechat/status");
    if (response.status !== 0) throw new Error(response.errmsg);
    const info = response.wx_status;
    $("client-summary").textContent = info.is_running
      ? "正在运行 · " + info.name + " · " + (info.version || "版本不可用")
      : "当前未发现微信进程";
    $("client-detail").textContent = info.is_running
      ? "检测到 " + info.count + " 个微信进程。未检查登录状态，未读取聊天数据。"
      : "打开 Windows 微信后，可以重新检测。";
  } catch (error) {
    $("client-summary").textContent = "检测未完成";
    $("client-detail").textContent = error.message;
  } finally {
    btn.disabled = state.stopped;
  }
}

$("client-refresh").addEventListener("click", checkClient);
$("service-address").textContent = location.host;

async function loadStatus() {
  try {
    const status = await api("/status");
    state.projectDir = status.project_dir || "";
    state.serverBusy = Boolean(status.busy);
    $("source-path").value = status.default_source || "";
    $("tool-version").textContent = status.version || "未知";
    checkClient();
    if (status.busy) feedback("page-notice", "已有解密任务正在运行，请等待完成后刷新页面。" );
    updateControls();
  } catch (error) {
    feedback("page-notice", `无法连接本机服务：${error.message}。请检查启动器是否仍在运行。`, true);
    $("tool-version").textContent = "连接失败";
    state.stopped = true;
    updateControls();
  }
}

$("manual-key").addEventListener("input", updateControls);
$("source-path").addEventListener("input", invalidateScan);
$("exit-confirm").addEventListener("change", updateControls);
$("use-input-btn").addEventListener("click", () => {
  $("source-path").value = `${state.projectDir.replace(/[\\/]+$/, "")}\\input`;
  invalidateScan();
});

$("scan-btn").addEventListener("click", async () => {
  const source = $("source-path").value.trim();
  invalidateScan();
  state.working = true;
  $("scan-btn").textContent = "正在扫描…";
  updateControls();
  try {
    state.scan = await api("/scan", { source });
    $("source-path").value = state.scan.source;
    const candidates = state.scan.files.filter((file) => file.encrypted);
    if (candidates.length === 1) state.selected.add(candidates[0].id);
    renderFiles();
    stepState("scan-state", `${state.scan.files.length} 个文件`, true);
    feedback("scan-feedback", !candidates.length ? "扫描到的数据库均为明文，无需解密。" : candidates.length === 1 ? "已选中唯一的加密数据库。" : "请勾选与本次密钥对应的数据库。");
  } catch (error) {
    feedback("scan-feedback", error.message, true);
    stepState("scan-state", "扫描失败", false, true);
  } finally {
    state.working = false;
    $("scan-btn").textContent = "重新扫描";
    updateControls();
  }
});

$("select-all").addEventListener("change", () => {
  state.selected = new Set($("select-all").checked ? state.scan.files.filter((file) => file.encrypted).map((file) => file.id) : []);
  renderFiles();
});

$("decrypt-btn").addEventListener("click", async () => {
  if ($("decrypt-btn").disabled) return;
  const body = { scan_id: state.scan.scan_id, files: [...state.selected] };
  body.key = $("manual-key").value.trim();
  state.working = true;
  $("decrypt-btn").textContent = "正在复制并解密…";
  $("job-panel").classList.add("hidden");
  feedback("decrypt-feedback");
  updateControls();
  try {
    const data = await api("/decrypt", body);
    $("manual-key").value = "";
    state.jobId = data.job_id;
    stepState("decrypt-state", "处理中", true);
    renderJob({ state: "running", phase: "正在准备数据库副本", completed: 0, total: state.selected.size, results: [] });
    pollJob();
  } catch (error) {
    state.working = false;
    feedback("decrypt-feedback", error.message, true);
    stepState("decrypt-state", "未能开始", false, true);
    $("decrypt-btn").textContent = "复制并解密 →";
    updateControls();
  } finally {
    delete body.key;
  }
});

$("open-output-btn").addEventListener("click", async () => {
  try { await api("/open-output", { job_id: state.jobId }); }
  catch (error) { feedback("decrypt-feedback", error.message, true); }
});

$("shutdown-btn").addEventListener("click", async () => {
  if (!window.confirm("停止本机解密服务？网页会保留，继续使用时需重新运行启动器。")) return;
  try {
    await api("/shutdown", {});
    state.stopped = true;
    $("manual-key").value = "";
    feedback("page-notice", "本机服务已停止，可以关闭此页面。继续使用时，请重新运行启动器。" );
    $("open-output-btn").disabled = true;
    updateControls();
  } catch (error) { feedback("page-notice", error.message, true); }
});

window.addEventListener("pagehide", () => { $("manual-key").value = ""; });
updateControls();
loadStatus();
