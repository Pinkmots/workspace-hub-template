import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";
import { z } from "zod";

const AUX_PANE_RESULT_SCHEMA = z.object({ isError: z.boolean().optional() }).passthrough();

const DOMAIN_LABELS = {
  hub: "Hub · 总控",
  queue: "Queue · 施工",
  active: "Active · 在用",
  infra: "Infra · 基建",
};

const DOMAIN_CHIP_CLS = {
  hub: "wn-chip-info",
  queue: "wn-chip-warning",
  active: "wn-chip-success",
  infra: "wn-chip-muted",
};

const SYNC_LABELS = {
  github: "GitHub 远端",
  local_git: "纯本地 Git",
  manual: "普通目录",
};

function getZoneLabelMap() {
  const map = { other: "其他" };
  for (const z of state.data?.zones || []) {
    if (z && z.key) {
      map[String(z.key).toLowerCase()] = z.dir || z.label || String(z.key);
    }
  }
  return map;
}

function getZoneDirMap() {
  const map = {};
  for (const z of state.data?.zones || []) {
    if (z && z.key && z.dir) {
      map[String(z.key).toLowerCase()] = String(z.dir);
    }
  }
  return map;
}

function expandZoneTokens(tpl) {
  const dirMap = getZoneDirMap();
  return String(tpl ?? "").replace(/\{zone:([^}]+)\}/g, (full, rawKey) => {
    const k = String(rawKey || "").trim().toLowerCase();
    return dirMap[k] || full;
  });
}

const FILTERS = [
  { id: "all", label: "全部" },
  { id: "domain_queue", label: "queue 施工" },
  { id: "domain_active", label: "active 在用" },
  { id: "domain_hub", label: "hub 总控" },
  { id: "exists", label: "本机在位" },
  { id: "sync_github", label: "github" },
  { id: "sync_local_git", label: "local_git" },
  { id: "sync_manual", label: "manual" },
];

let mcpApp = null;
let toastTimer = null;

const state = {
  data: null,
  activeTab: "projects",
  query: "",
  filter: "all",
  selectedProjectId: null,
  selectedScenarioId: null,
  scenarioInputs: {},
  // Detail panel live --who-uses (on-demand + requestSeq race guard)
  detailWhoUses: {},
  detailWhoUsesLoadingId: null,
  detailWhoUsesSeq: 0,
  // Tab 3 standalone --who-uses
  lookupQuery: "",
  lookupData: null,
  lookupLoading: false,
  lookupSeq: 0,
  // Tab 3 cross-machine .stats panel
  selectedStatsMachine: null,
  statsLoading: false,
  // Tab 4 health check
  healthData: null,
  healthLoading: false,
  // UI toggles
  alertsCollapsed: false,
  cockpitCollapsed: false,
  cockpitExpanded: { now: false, next: false, parked: false },
  contextAttached: false,
  modalPath: "",
  caps: {
    message: false,
    updateModelContext: false,
    serverTools: true,
  },
};

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[ch]);
}

function formatBytes(bytes) {
  let n = Number(bytes || 0);
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  while (n >= 1024 && idx < units.length - 1) {
    n /= 1024;
    idx += 1;
  }
  return idx === 0 ? `${Math.round(n)} B` : `${n.toFixed(2)} ${units[idx]}`;
}

function showToast(msg, isErr = false) {
  const el = document.getElementById("wn-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.toggle("is-err", isErr);
  el.classList.add("is-show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("is-show"), 3200);
}

async function copyText(text, label = "内容") {
  const str = String(text ?? "");
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(str);
      showToast(`已复制${label}`);
      return;
    }
  } catch (_) {
    // Fallback below
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = str;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast(`已复制${label}`);
  } catch (err) {
    showToast(`复制失败：${err.message || err}`, true);
  }
}

async function callServer(name, args = {}) {
  if (!mcpApp) throw new Error("尚未连接 Antigravity MCP 宿主");
  const res = await mcpApp.callServerTool({ name, arguments: args });
  if (res && res.isError) {
    const msg = res.structuredContent?.error || res.content?.[0]?.text || `工具 ${name} 执行失败`;
    throw new Error(msg);
  }
  return res?.structuredContent ?? {};
}

async function attachContextToChat(label, text) {
  if (!mcpApp || !state.caps.updateModelContext) {
    await copyText(text, "上下文内容");
    return;
  }
  try {
    await mcpApp.updateModelContext({
      content: [
        {
          type: "text",
          text,
          _meta: { "com.google.antigravity/ui": { label } },
        },
      ],
    });
    state.contextAttached = true;
    const btn = document.getElementById("btn-clear-ctx");
    if (btn) btn.style.display = "inline-flex";
    showToast(`已挂载胶囊「${label}」到对话输入框`);
  } catch (err) {
    showToast(`带入上下文失败：${err.message || err}`, true);
  }
}

async function clearAttachedContext() {
  if (!mcpApp || !state.caps.updateModelContext) return;
  try {
    await mcpApp.updateModelContext({ content: [] });
    state.contextAttached = false;
    const btn = document.getElementById("btn-clear-ctx");
    if (btn) btn.style.display = "none";
    showToast("已清除挂载的上下文胶囊");
  } catch (err) {
    showToast(`清除失败：${err.message || err}`, true);
  }
}

async function sendToChat(text) {
  if (!mcpApp || !state.caps.message) {
    await copyText(text, "提示词");
    return;
  }
  try {
    const res = await mcpApp.sendMessage({
      role: "user",
      content: [{ type: "text", text }],
    });
    if (res?.isError) {
      showToast("发送被宿主拒绝或当前视图无对话", true);
      return;
    }
    showToast("已发送到当前对话");
  } catch (err) {
    showToast(`发送失败：${err.message || err}`, true);
  }
}

async function openOrPreviewDoc(docPath, fileUri) {
  if (mcpApp && fileUri) {
    try {
      const res = await mcpApp.request(
        {
          method: "com.google.antigravity/toggle-aux-pane",
          params: { tabType: "fileView", uri: fileUri },
        },
        AUX_PANE_RESULT_SCHEMA
      );
      if (!res || !res.isError) {
        showToast("已在侧栏打开文件");
        return;
      }
    } catch (_) {
      // Fallback to read-only modal preview
    }
  }
  try {
    const preview = await callServer("nav_read_doc_preview", { path: docPath });
    openDocModal(preview.name, preview.path, preview.content, preview.truncated);
  } catch (err) {
    showToast(`预览失败：${err.message || err}`, true);
  }
}

function openDocModal(title, fullPath, content, truncated) {
  state.modalPath = fullPath || "";
  document.getElementById("doc-modal-title").textContent = title || "文档预览";
  document.getElementById("doc-modal-path").textContent =
    (fullPath || "") + (truncated ? "（已截断前 24K 字符）" : "");
  document.getElementById("doc-modal-body").textContent = content || "";
  document.getElementById("doc-modal").style.display = "flex";
}

function closeDocModal() {
  document.getElementById("doc-modal").style.display = "none";
}

function applyHostTheme(ctx) {
  if (!ctx) return;
  if (ctx.theme) {
    applyDocumentTheme(ctx.theme);
    document.documentElement.setAttribute("data-theme", ctx.theme);
  }
  if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
}

function syncDomainCardHighlights() {
  document.querySelectorAll(".wn-domain-card[data-domain]").forEach((card) => {
    const domKey = card.dataset.domain;
    const isInfra = domKey === "infra" || card.dataset.action === "open_lookup";
    const active = isInfra
      ? state.activeTab === "lookup"
      : state.activeTab === "projects" && state.filter === `domain_${domKey}`;
    card.classList.toggle("is-active", active);
  });
}

function syncCockpitTruncation() {
  const body = document.getElementById("cockpit-body");
  if (!body || state.cockpitCollapsed) return;
  body.querySelectorAll(".wn-cockpit-item[data-cockpit-key]").forEach((card) => {
    const key = card.dataset.cockpitKey;
    const expanded = Boolean(state.cockpitExpanded[key]);
    if (expanded) {
      card.classList.remove("is-truncated");
      return;
    }
    const contentEl = card.querySelector(".wn-cockpit-text, .wn-cockpit-parked-wrap");
    if (!contentEl) return;
    const truncated = contentEl.scrollHeight > contentEl.clientHeight + 2;
    card.classList.toggle("is-truncated", truncated);
  });
}

function toggleCockpitItem(key) {
  const card = document.querySelector(`.wn-cockpit-item[data-cockpit-key="${key}"]`);
  const expanded = Boolean(state.cockpitExpanded[key]);
  if (!expanded && card && !card.classList.contains("is-truncated")) return;
  state.cockpitExpanded[key] = !expanded;
  renderHeaderAndCockpit();
}

function switchTab(tabId) {
  state.activeTab = tabId;
  document.querySelectorAll(".wn-tab").forEach((btn) => {
    const active = btn.dataset.tab === tabId;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".wn-panel").forEach((sec) => {
    sec.classList.toggle("is-active", sec.id === `panel-${tabId}`);
  });
  syncDomainCardHighlights();
}

function getFilteredProjects() {
  const all = state.data?.projects || [];
  const q = state.query.trim().toLowerCase();
  const zoneLabelMap = getZoneLabelMap();
  return all.filter((p) => {
    if (state.filter.startsWith("domain_") && p.domain !== state.filter.slice(7)) return false;
    if (state.filter === "exists" && !p.exists) return false;
    if (state.filter.startsWith("sync_") && p.sync !== state.filter.slice(5)) return false;

    if (!q) return true;
    const hay = [
      p.id,
      p.name,
      p.path,
      p.domain,
      p.zone,
      zoneLabelMap[String(p.zone || "").toLowerCase()] || "",
      p.sync,
      p.notes,
      ...(p.aliases || []),
      ...(p.present_on || []),
    ]
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  });
}

function renderTopAlerts() {
  const d = state.data;
  const strip = document.getElementById("top-alerts-strip");
  const body = document.getElementById("top-alerts-body");
  const btn = document.getElementById("btn-toggle-alerts");
  const alerts = d?.top_alerts || [];
  if (!alerts.length) {
    strip.style.display = "none";
    return;
  }
  strip.style.display = "block";
  strip.classList.toggle("is-collapsed", state.alertsCollapsed);
  btn.textContent = state.alertsCollapsed ? "展开" : "收起";
  body.innerHTML = alerts
    .map(
      (a, idx) =>
        `<div class="wn-top-alert-line"><span class="wn-top-alert-dot">${idx + 1}.</span><span>${esc(a.text)}</span></div>`
    )
    .join("");
}

function renderHeaderAndCockpit() {
  const d = state.data;
  if (!d) return;

  renderTopAlerts();

  const mBadge = document.getElementById("machine-badge");
  mBadge.textContent = d.machine_configured ? `机器: ${d.machine}` : "未部署 local.json";
  mBadge.className = `wn-chip ${d.machine_configured ? "wn-chip-info" : "wn-chip-warning"}`;

  document.getElementById("mode-badge").textContent = state.caps.updateModelContext
    ? "辅助面板 · 按点击注入"
    : "独立工作台 · 0 注入";
  document.getElementById("subtitle-meta").textContent =
    `${d.workspace_root} · 活跃登记 ${d.stats.total} 项 · 本机在位 ${d.stats.exists_on_disk} · Git ${d.stats.git_count} · 快照机数 ${d.stats.binding_machines}`;

  document.getElementById("tab-count-projects").textContent = String(d.stats.total);
  document.getElementById("tab-count-scenarios").textContent = String((d.scenarios || []).length);
  const snapMachines = new Set([
    ...Object.keys(d.stats_snapshots || {}),
    ...(d.binding_snapshots_meta || []).map((m) => m.machine_id),
  ]);
  document.getElementById("tab-count-machines").textContent = String(snapMachines.size);

  const c = d.cockpit || {};
  const strip = document.getElementById("cockpit-strip");
  strip.classList.toggle("is-collapsed", state.cockpitCollapsed);
  document.getElementById("btn-toggle-cockpit").textContent = state.cockpitCollapsed ? "展开" : "收起";

  const nowExp = Boolean(state.cockpitExpanded.now);
  const nextExp = Boolean(state.cockpitExpanded.next);
  const parkedExp = Boolean(state.cockpitExpanded.parked);
  const parkedRaw = (c.parked || "").trim();
  const parkedItems = parkedRaw
    ? parkedRaw.split(/\s*[·•]\s*/).map((s) => s.trim()).filter(Boolean)
    : [];
  const parkedTagsHtml = parkedItems.length
    ? parkedItems.map((item) => `<span class="wn-parked-tag">${esc(item)}</span>`).join("")
    : `<span class="wn-muted">—</span>`;

  const cockpitBody = document.getElementById("cockpit-body");
  cockpitBody.innerHTML = `
    <div class="wn-cockpit-item ${nowExp ? "is-expanded" : ""}" data-cockpit-key="now" title="${esc(c.now || "未读取到 Now")}">
      <div class="wn-cockpit-item-row">
        <div class="wn-cockpit-text"><strong>Now</strong>${esc(c.now || "—")}</div>
        <button type="button" class="wn-cockpit-toggle" data-cockpit-toggle="now">${nowExp ? "收起 ▴" : "展开 ▾"}</button>
      </div>
    </div>
    <div class="wn-cockpit-item ${nextExp ? "is-expanded" : ""}" data-cockpit-key="next" title="${esc(c.next || "未读取到 Next")}">
      <div class="wn-cockpit-item-row">
        <div class="wn-cockpit-text"><strong>Next</strong>${esc(c.next || "—")}</div>
        <button type="button" class="wn-cockpit-toggle" data-cockpit-toggle="next">${nextExp ? "收起 ▴" : "展开 ▾"}</button>
      </div>
    </div>
    <div class="wn-cockpit-item wn-cockpit-item-full ${parkedExp ? "is-expanded" : ""}" data-cockpit-key="parked" title="${esc(parkedRaw || "未读取到 Parked")}">
      <div class="wn-cockpit-item-row">
        <div class="wn-cockpit-parked-wrap">
          <strong>Parked</strong>
          <span class="wn-parked-tags">${parkedTagsHtml}</span>
        </div>
        <button type="button" class="wn-cockpit-toggle" data-cockpit-toggle="parked">${parkedExp ? "收起 ▴" : "展开 ▾"}</button>
      </div>
    </div>
  `;

  cockpitBody.querySelectorAll(".wn-cockpit-item[data-cockpit-key]").forEach((card) => {
    card.addEventListener("click", () => toggleCockpitItem(card.dataset.cockpitKey));
  });
  requestAnimationFrame(syncCockpitTruncation);

  const domains = d.domains || [];
  const docCount = (d.key_docs || []).length;
  const infraBadge = `${snapMachines.size} 机 · ${docCount} 文档`;
  const domEl = document.getElementById("domain-strip");
  domEl.innerHTML = domains
    .map((dom) => {
      const isInfra = dom.action === "open_lookup" || dom.action === "open_doc" || dom.key === "infra";
      const isActive = isInfra
        ? state.activeTab === "lookup"
        : state.activeTab === "projects" && state.filter === `domain_${dom.key}`;
      const countHtml = isInfra
        ? `<span class="wn-chip wn-chip-muted">${esc(infraBadge)}</span>`
        : `<span class="wn-domain-count">${esc(dom.count)}</span>`;
      const cardTitle = isInfra
        ? "点击切至「反查与空间」页签（空间统计 / 护栏 / 规范文档）；点下方链接预览 infra/README.md"
        : "点击筛选该域项目";
      return `
        <div class="wn-domain-card ${isActive ? "is-active" : ""}" data-domain="${esc(dom.key)}" data-action="${esc(dom.action)}" data-doc="${esc(dom.dashboard_path)}" data-uri="${esc(dom.dashboard_uri)}" role="button" tabindex="0" title="${esc(cardTitle)}">
          <div class="wn-domain-top">
            <span class="wn-chip ${DOMAIN_CHIP_CLS[dom.key] || "wn-chip-muted"}">${esc(dom.key)}</span>
            ${countHtml}
          </div>
          <div class="wn-domain-label">${esc(dom.label)}</div>
          ${
            dom.dashboard_exists
              ? `<button class="wn-link-btn" data-domain-doc="${esc(dom.dashboard_path)}" data-domain-uri="${esc(dom.dashboard_uri)}">📄 ${esc(dom.dashboard)}</button>`
              : `<span class="wn-muted">入口缺失：${esc(dom.dashboard || "未登记")}</span>`
          }
        </div>`;
    })
    .join("");

  const activateDomainCard = (card) => {
    const isInfra = card.dataset.action === "open_lookup" || card.dataset.action === "open_doc" || card.dataset.domain === "infra";
    if (isInfra) {
      switchTab("lookup");
      return;
    }
    const fid = `domain_${card.dataset.domain}`;
    state.filter = state.filter === fid ? "all" : fid;
    switchTab("projects");
    renderHeaderAndCockpit();
    renderFilterPills();
    renderProjects();
  };

  domEl.querySelectorAll(".wn-domain-card").forEach((card) => {
    card.addEventListener("click", (ev) => {
      const docBtn = ev.target.closest("[data-domain-doc]");
      if (docBtn) {
        ev.stopPropagation();
        openOrPreviewDoc(docBtn.dataset.domainDoc, docBtn.dataset.domainUri);
        return;
      }
      activateDomainCard(card);
    });
    card.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        if (ev.target.closest("[data-domain-doc]")) return;
        ev.preventDefault();
        activateDomainCard(card);
      }
    });
  });
}

function renderFilterPills() {
  const wrap = document.getElementById("filter-pills");
  wrap.innerHTML = FILTERS.map(
    (f) => `<button class="wn-pill ${state.filter === f.id ? "is-active" : ""}" data-filter="${f.id}">${esc(f.label)}</button>`
  ).join("");
  wrap.querySelectorAll(".wn-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filter = btn.dataset.filter;
      renderHeaderAndCockpit();
      renderFilterPills();
      renderProjects();
    });
  });
}

function buildProjectContextText(p) {
  const bindingsSummary = (p.snapshot_bindings || [])
    .map((b) => `${b.machine}:${b.source}(${b.relation})`)
    .join(", ");
  return [
    `[工作区项目导航上下文 · 来自 registry/projects.yaml]`,
    `- 项目：${p.name}（id: ${p.id}）`,
    `- 精确路径：${p.full_path}（相对：${p.path}）`,
    `- 快捷命令：${p.goto_cmd} | 别名：${(p.aliases || []).join(", ") || "无"}`,
    `- 归属与同步：domain=${p.domain} | zone=${p.zone} | sync=${p.sync} | planned=${p.planned} | 本机在位=${p.exists}`,
    `- 各机存在态（快照）：${(p.present_on || []).join(", ") || "未见快照"}`,
    `- 快照已知工具绑定：${bindingsSummary || "无（删改名前建议跑 --who-uses 实时复核）"}`,
    `- 备注：${p.notes || "无"}`,
    `- 安全提示：永远单开此具体项目目录；删改目录前运行 py -3 ops/check_workspace.py --who-uses ${p.id}。`,
  ].join("\n");
}

function renderWhoUsesBlock(report) {
  if (!report) return "";
  const localHits = report.local_hits || [];
  const remoteHits = report.remote_hits || [];
  const gitDetails = report.git_details || [];
  const safe = Boolean(report.safe_to_delete_or_rename);
  const srcStatus = Object.entries(report.source_statuses || {})
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([k, v]) => `${k}:${v}`)
    .join(" · ");

  return `
    <div class="wn-alert ${safe ? "is-success" : "is-danger"}" style="margin-top:8px">
      <strong>${safe ? "✅ 未发现工具绑定或未提交改动（可安全操作）" : "🛡 检测到工具绑定或未提交改动（删/改名前请务必核对）"}</strong>
      <div class="wn-muted" style="margin-top:2px">扫描源：${esc(srcStatus)}${report.cached ? " · 5s缓存" : ""}</div>
    </div>
    ${
      localHits.length
        ? `<div class="wn-binding-list">
            <div class="wn-kv-k">本机实时命中（${localHits.length}）</div>
            ${localHits
              .map(
                (h) => `<div class="wn-binding-row">
                  <span class="wn-chip wn-chip-info">${esc(h.source.toUpperCase())}</span>
                  <span class="wn-chip wn-chip-muted">${esc(h.relation)}</span>
                  <span class="wn-mono">${esc(h.rel_path || h.path)}</span>
                  ${h.exists ? "" : `<span class="wn-chip wn-chip-warning">缺失</span>`}
                </div>`
              )
              .join("")}
          </div>`
        : ""
    }
    ${
      gitDetails.length
        ? `<div class="wn-binding-list">
            <div class="wn-kv-k">Git / Worktree 状态（${gitDetails.length}）</div>
            ${gitDetails
              .map(
                (g) => `<div class="wn-binding-row">
                  <span class="wn-chip ${g.dirty_count ? "wn-chip-danger" : "wn-chip-success"}">${g.dirty_count ? `dirty(${g.dirty_count})` : "clean"}</span>
                  <span class="wn-chip wn-chip-muted">${esc(g.branch)}</span>
                  <span class="wn-mono">${esc(g.path)}</span>
                </div>`
              )
              .join("")}
          </div>`
        : ""
    }
    ${
      remoteHits.length
        ? `<div class="wn-binding-list">
            <div class="wn-kv-k">跨机快照命中（${remoteHits.length}）</div>
            ${remoteHits
              .map(
                (r) => `<div class="wn-binding-row">
                  <span class="wn-chip wn-chip-warning">${esc(r.machine)}:${esc(r.source.toUpperCase())}</span>
                  <span class="wn-chip wn-chip-muted">${esc(r.relation)} / ${esc(r.source_status)}</span>
                  <span class="wn-mono">${esc(r.rel_path)}</span>
                </div>`
              )
              .join("")}
          </div>`
        : ""
    }
  `;
}

async function triggerDetailWhoUses(projectId, forceRefresh = false) {
  state.detailWhoUsesSeq += 1;
  const seq = state.detailWhoUsesSeq;
  state.detailWhoUsesLoadingId = projectId;
  renderProjects();
  try {
    const res = await callServer("nav_who_uses", { target: projectId, force_refresh: forceRefresh });
    if (seq !== state.detailWhoUsesSeq) return;
    state.detailWhoUses[projectId] = res;
  } catch (err) {
    if (seq === state.detailWhoUsesSeq) {
      showToast(`反查失败：${err.message || err}`, true);
    }
  } finally {
    if (seq === state.detailWhoUsesSeq) {
      state.detailWhoUsesLoadingId = null;
      renderProjects();
    }
  }
}

function renderProjects() {
  const listEl = document.getElementById("project-list");
  const detailEl = document.getElementById("project-detail");
  const filtered = getFilteredProjects();

  if (!filtered.length) {
    listEl.innerHTML = `<div class="wn-empty">没有匹配的项目，请调整搜索词或筛选条件。</div>`;
    detailEl.innerHTML = `<div class="wn-empty">请选择左侧项目查看路径、跨机存在态与绑定反查。</div>`;
    return;
  }

  if (!state.selectedProjectId || !filtered.some((p) => p.id === state.selectedProjectId)) {
    state.selectedProjectId = filtered[0].id;
  }

  listEl.innerHTML = filtered
    .map((p) => {
      const selected = p.id === state.selectedProjectId;
      const domChip = `<span class="wn-chip ${DOMAIN_CHIP_CLS[p.domain] || "wn-chip-muted"}">${esc(p.domain)}</span>`;
      const syncChip =
        p.sync === "github"
          ? `<span class="wn-chip wn-chip-info">github</span>`
          : p.sync === "local_git"
          ? `<span class="wn-chip wn-chip-warning">local_git</span>`
          : `<span class="wn-chip wn-chip-muted">manual</span>`;
      const zoneChip = `<span class="wn-chip wn-chip-muted">${esc(p.zone)}</span>`;
      const bindCount = (p.snapshot_bindings || []).length;
      const bindChip = bindCount ? `<span class="wn-chip wn-chip-danger" title="跨机快照中存在工具绑定">🔗 ${bindCount}</span>` : "";
      const existDot = p.exists ? "●" : p.planned ? "◌" : "○";
      const existCls = p.exists ? "wn-chip-success" : "wn-chip-muted";
      return `
        <button class="wn-item ${selected ? "is-selected" : ""}" data-pid="${esc(p.id)}" role="option" aria-selected="${selected}">
          <div class="wn-item-top">
            <span class="wn-item-name">${esc(p.name)}</span>
            <span class="wn-chip ${existCls}" title="${p.exists ? "本机在位" : p.planned ? "规划中" : "本机未拉取"}">${existDot} ${esc(p.id)}</span>
          </div>
          <div class="wn-item-path">${esc(p.path)}</div>
          <div class="wn-item-tags">${domChip}${syncChip}${zoneChip}${bindChip}</div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".wn-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedProjectId = el.dataset.pid;
      renderProjects();
    });
  });

  const p = filtered.find((x) => x.id === state.selectedProjectId);
  if (!p) return;

  const warnings = [];
  if (p.sync === "local_git") {
    warnings.push(
      `<div class="wn-alert">🚫 <strong>纯本地 Git 仓（local_git）</strong>：全局 pre-push 默认阻断推送至外网远端，跨机同步走离线 --bare 或 git bundle。</div>`
    );
  }
  if ((p.notes || "").includes("严禁原地修改")) {
    warnings.push(
      `<div class="wn-alert is-danger">🔒 <strong>冻结基线提示</strong>：${esc(p.notes)}</div>`
    );
  }

  const quickDocsHtml = (p.quick_docs || [])
    .map(
      (doc) =>
        `<button class="wn-btn wn-btn-secondary wn-btn-sm" data-doc-path="${esc(doc.path)}" data-doc-uri="${esc(doc.uri)}">📄 ${esc(doc.name)}</button>`
    )
    .join("");

  const injectBtnHtml = state.caps.updateModelContext
    ? `<button id="btn-proj-inject" class="wn-btn wn-btn-primary">📎 带入当前对话</button>`
    : "";
  const sendBtnHtml = state.caps.message
    ? `<button id="btn-proj-send" class="wn-btn wn-btn-secondary">💬 发给 AI 问路</button>`
    : "";

  const presenceChips = (p.present_on || []).length
    ? p.present_on.map((m) => `<span class="wn-chip wn-chip-success">${esc(m)}</span>`).join(" ")
    : p.planned
    ? `<span class="wn-chip wn-chip-muted">planned（尚未落盘）</span>`
    : `<span class="wn-chip wn-chip-warning">未见于任何快照</span>`;

  const snapBindings = p.snapshot_bindings || [];
  const snapBindingHtml = snapBindings.length
    ? `<div class="wn-binding-list">
        ${snapBindings
          .map(
            (b) => `<div class="wn-binding-row">
              <span class="wn-chip wn-chip-warning">${esc(b.machine)}:${esc(b.source.toUpperCase())}</span>
              <span class="wn-chip wn-chip-muted">${esc(b.relation)}</span>
              <span class="wn-mono">${esc(b.rel_path)}</span>
            </div>`
          )
          .join("")}
      </div>`
    : `<div class="wn-muted" style="margin-top:4px">跨机绑定快照中暂未命中（可点右侧按钮跑本机实时反查）。</div>`;

  const liveWho = state.detailWhoUses[p.id];
  const isLoadingWho = state.detailWhoUsesLoadingId === p.id;

  const zoneLabelMap = getZoneLabelMap();
  const zoneDisplay = zoneLabelMap[String(p.zone || "").toLowerCase()] || p.zone;

  detailEl.innerHTML = `
    <div>
      <div class="wn-title-row">
        <h2 class="wn-detail-title">${esc(p.name)}</h2>
        <span class="wn-chip ${DOMAIN_CHIP_CLS[p.domain] || "wn-chip-muted"}">${esc(DOMAIN_LABELS[p.domain] || p.domain)}</span>
        <span class="wn-chip wn-chip-muted">${esc(zoneDisplay)}</span>
        <span class="wn-chip ${p.exists ? "wn-chip-success" : "wn-chip-muted"}">${p.exists ? "本机在位" : p.planned ? "规划中" : "本机未拉取"}</span>
      </div>
      <div class="wn-muted" style="margin-top:3px">id: ${esc(p.id)} · 别名：${esc((p.aliases || []).join(" · ") || "无")}</div>
    </div>

    ${warnings.join("")}

    <div>
      <div class="wn-kv-k" style="margin-bottom:4px">精确目录路径（永远单开此级目录）</div>
      <div class="wn-code-box">
        <span class="wn-mono">${esc(p.full_path)}</span>
        <button id="btn-copy-path" class="wn-btn wn-btn-secondary wn-btn-sm">复制路径</button>
      </div>
    </div>

    <div class="wn-action-row">
      <button id="btn-copy-goto" class="wn-btn wn-btn-secondary">⌘ 复制 ${esc(p.goto_cmd)}</button>
      ${p.exists ? `<button id="btn-open-explorer" class="wn-btn wn-btn-secondary">📂 资源管理器打开</button>` : ""}
      ${injectBtnHtml}
      ${sendBtnHtml}
    </div>

    ${quickDocsHtml ? `<div><div class="wn-kv-k" style="margin-bottom:4px">项目文档</div><div class="wn-action-row">${quickDocsHtml}</div></div>` : ""}

    <div class="wn-divider"></div>

    <div class="wn-kv-grid">
      <div class="wn-kv"><div class="wn-kv-k">同步方式</div><div class="wn-kv-v">${esc(SYNC_LABELS[p.sync] || p.sync)}（${esc(p.sync)}）</div></div>
      <div class="wn-kv"><div class="wn-kv-k">Git 自动推导 / 可选提示</div><div class="wn-kv-v">${p.has_own_git ? "独立 Git 仓" : p.is_git ? "父仓子目录" : "非 Git 目录"}${p.ai_files_detected ? " · 检出 AGENTS+.aiignore" : ""}</div></div>
      <div class="wn-kv" style="grid-column: 1 / -1"><div class="wn-kv-k">各机存在态（本机 + 跨机快照）</div><div class="wn-kv-v" style="margin-top:3px">${presenceChips}</div></div>
    </div>

    <div class="wn-kv">
      <div class="wn-kv-k">现状与说明</div>
      <div class="wn-kv-v">${esc(p.notes || "—")}</div>
    </div>

    <div class="wn-kv">
      <div class="wn-section-head" style="margin-bottom:4px">
        <div class="wn-kv-k" style="font-weight:600">多工具绑定快照（首屏秒读，零阻塞）</div>
        <button id="btn-detail-who-uses" class="wn-btn wn-btn-secondary wn-btn-sm" ${isLoadingWho ? "disabled" : ""}>
          ${isLoadingWho ? "反查中…" : liveWho ? "↻ 刷新实时 --who-uses" : "🔍 实时反查 --who-uses"}
        </button>
      </div>
      ${snapBindingHtml}
      ${liveWho ? renderWhoUsesBlock(liveWho) : ""}
    </div>
  `;

  document.getElementById("btn-copy-path")?.addEventListener("click", () => copyText(p.full_path, "完整路径"));
  document.getElementById("btn-copy-goto")?.addEventListener("click", () => copyText(p.goto_cmd, "goto 命令"));
  document.getElementById("btn-open-explorer")?.addEventListener("click", async () => {
    try {
      await callServer("nav_open_in_explorer", { path: p.full_path });
      showToast("已在资源管理器中打开目录");
    } catch (err) {
      showToast(err.message || "打开失败", true);
    }
  });
  document.getElementById("btn-proj-inject")?.addEventListener("click", () => {
    attachContextToChat(`项目：${p.id}`, buildProjectContextText(p));
  });
  document.getElementById("btn-proj-send")?.addEventListener("click", () => {
    sendToChat(
      `${buildProjectContextText(p)}\n\n请基于以上登记表与快照信息，告诉我接下来在这个项目里开工的最小步骤与注意事项。`
    );
  });
  document.getElementById("btn-detail-who-uses")?.addEventListener("click", () => {
    triggerDetailWhoUses(p.id, Boolean(liveWho));
  });
  detailEl.querySelectorAll("[data-doc-path]").forEach((btn) => {
    btn.addEventListener("click", () => openOrPreviewDoc(btn.dataset.docPath, btn.dataset.docUri));
  });
}

function getScenarioPath(sc) {
  const inputs = state.scenarioInputs[sc.id] || {};
  let rel = expandZoneTokens(sc.path_template);
  for (const ph of sc.placeholders || []) {
    const val = (inputs[ph.key] ?? ph.default ?? "").trim() || ph.default;
    rel = rel.replace(`{${ph.key}}`, val);
  }
  if (/^[A-Za-z]:[\\/]/.test(rel)) {
    return rel.replace(/\//g, "\\");
  }
  const root = (state.data?.workspace_root || "D:\\Workspace").replace(/[\\/]+$/, "");
  return `${root}\\${rel.replace(/\//g, "\\")}`;
}

function renderPlacement() {
  const d = state.data;
  if (!d) return;
  const scenarios = d.scenarios || [];
  if (!state.selectedScenarioId && scenarios.length) {
    state.selectedScenarioId = scenarios[0].id;
  }

  const grid = document.getElementById("scenario-grid");
  grid.innerHTML = scenarios
    .map(
      (sc) => `
      <button class="wn-scenario-card ${sc.id === state.selectedScenarioId ? "is-selected" : ""}" data-sc="${esc(sc.id)}">
        <span class="wn-scenario-cat">#${sc.index} · ${esc(sc.category)}</span>
        <span class="wn-scenario-title">${esc(sc.title)}</span>
      </button>
    `
    )
    .join("");

  grid.querySelectorAll(".wn-scenario-card").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedScenarioId = el.dataset.sc;
      renderPlacement();
    });
  });

  const sc = scenarios.find((x) => x.id === state.selectedScenarioId) || scenarios[0];
  const builder = document.getElementById("scenario-builder");
  if (sc) {
    const curInputs = state.scenarioInputs[sc.id] || {};
    const computedPath = getScenarioPath(sc);
    const fieldsHtml = (sc.placeholders || [])
      .map((ph) => {
        const val = curInputs[ph.key] ?? ph.default;
        return `
          <div class="wn-field">
            <label>${esc(ph.label)} <span class="wn-muted">(${esc(ph.hint || "")})</span></label>
            <input class="wn-input" data-ph="${esc(ph.key)}" value="${esc(val)}" />
          </div>
        `;
      })
      .join("");

    const injectBtn = state.caps.updateModelContext
      ? `<button id="btn-sc-inject" class="wn-btn wn-btn-primary">📎 带入落位规范到对话</button>`
      : "";
    const sendBtn = state.caps.message
      ? `<button id="btn-sc-send" class="wn-btn wn-btn-secondary">💬 让 AI 帮我建最小骨架</button>`
      : "";

    builder.innerHTML = `
      <div class="wn-section-head">
        <h2>#${sc.index} ${esc(sc.title)}</h2>
        <span class="wn-chip wn-chip-info">${esc(sc.category)}</span>
      </div>
      <div class="wn-form-grid">${fieldsHtml}</div>
      <div class="wn-kv-k" style="margin-bottom:4px">计算出的精确落位路径</div>
      <div class="wn-code-box">
        <span id="sc-computed-path" class="wn-mono">${esc(computedPath)}</span>
        <button id="btn-sc-copy" class="wn-btn wn-btn-secondary wn-btn-sm">复制路径</button>
      </div>
      <div class="wn-kv" style="margin-top:8px">
        <div class="wn-kv-k">工作区打开层级</div>
        <div class="wn-kv-v">${esc(sc.open_level)}</div>
      </div>
      <div class="wn-kv" style="margin-top:8px">
        <div class="wn-kv-k">场景避坑护栏</div>
        <ul class="wn-ul">${(sc.guardrails || []).map((g) => `<li>${esc(g)}</li>`).join("")}</ul>
      </div>
      <div class="wn-action-row" style="margin-top:10px">${injectBtn}${sendBtn}</div>
    `;

    builder.querySelectorAll("[data-ph]").forEach((inp) => {
      inp.addEventListener("input", () => {
        if (!state.scenarioInputs[sc.id]) state.scenarioInputs[sc.id] = {};
        state.scenarioInputs[sc.id][inp.dataset.ph] = inp.value;
        document.getElementById("sc-computed-path").textContent = getScenarioPath(sc);
      });
    });

    const buildScenarioCtx = () => {
      const targetPath = getScenarioPath(sc);
      const openLevel = expandZoneTokens(sc.open_level);
      const guards = (sc.guardrails || []).map((g) => expandZoneTokens(g));
      return [
        `[工作区新建/落位规范 · 场景 #${sc.index} ${sc.title}]`,
        `- 目标精确路径：${targetPath}`,
        `- 打开层级：${openLevel}`,
        `- 场景护栏：`,
        ...guards.map((g) => `  * ${g}`),
        `- 通用要求：零空壳起步，项目内部规范完全自治；若为长期活跃项目，建成后登记进 registry/projects.yaml。`,
      ].join("\n");
    };

    document.getElementById("btn-sc-copy")?.addEventListener("click", () => copyText(getScenarioPath(sc), "落位路径"));
    document.getElementById("btn-sc-inject")?.addEventListener("click", () => {
      attachContextToChat(`落位：${sc.category}`, buildScenarioCtx());
    });
    document.getElementById("btn-sc-send")?.addEventListener("click", () => {
      sendToChat(`${buildScenarioCtx()}\n\n请按上述落位路径帮我创建最小可用目录骨架（先确认清单再写盘）。`);
    });
  }

  document.getElementById("boundary-grid").innerHTML = (d.boundaries || [])
    .map(
      (b) => `
      <div class="wn-mini-card">
        <div class="wn-title-row"><strong>${esc(b.zone)}</strong><span class="wn-muted">${esc(b.title)}</span></div>
        <div><strong style="color:var(--text-success)">放什么：</strong>${esc(b.put)}</div>
        <div><strong style="color:var(--text-danger)">不放什么：</strong>${esc(b.avoid)}</div>
      </div>
    `
    )
    .join("");
}

function renderStatsPanel() {
  const d = state.data;
  const pillsEl = document.getElementById("stats-machine-pills");
  const bodyEl = document.getElementById("stats-panel-body");
  if (!d || !pillsEl || !bodyEl) return;

  if (state.statsLoading) {
    bodyEl.innerHTML = `<div class="wn-empty">正在统计各分区与已登记项目占用，请稍候…</div>`;
    return;
  }

  const snaps = d.stats_snapshots || {};
  const machines = Object.keys(snaps).sort();
  if (!machines.length) {
    pillsEl.innerHTML = "";
    bodyEl.innerHTML = `<div class="wn-empty">尚无跨机空间快照（infra/machines/snapshots/*.stats.json）。点击上方「▶ 实时统计本机」或「💾 统计并更新快照」即可生成。</div>`;
    return;
  }

  if (!state.selectedStatsMachine || !snaps[state.selectedStatsMachine]) {
    state.selectedStatsMachine = snaps[d.machine] ? d.machine : machines[0];
  }

  pillsEl.innerHTML = machines
    .map(
      (m) => `<button class="wn-pill ${state.selectedStatsMachine === m ? "is-active" : ""}" data-stats-m="${esc(m)}">${esc(m)}（${formatBytes(snaps[m].total_bytes)}）</button>`
    )
    .join("");
  pillsEl.querySelectorAll("[data-stats-m]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedStatsMachine = btn.dataset.statsM;
      renderStatsPanel();
    });
  });

  const cur = snaps[state.selectedStatsMachine];
  const totalBytes = Math.max(Number(cur.total_bytes || 0), 1);
  const zones = cur.zones || [];
  const topProjects = [...(cur.projects || [])]
    .filter((p) => p.exists)
    .sort((a, b) => (b.size_bytes || 0) - (a.size_bytes || 0))
    .slice(0, 15);

  bodyEl.innerHTML = `
    <div class="wn-health-cards" style="margin-bottom:8px">
      <div class="wn-stat-card"><div class="wn-kv-k">当前展示机器</div><div class="wn-stat-val">${esc(cur.machine_id)}</div><div class="wn-muted">脱敏边界：仅配置分区 + 已登记项</div></div>
      <div class="wn-stat-card"><div class="wn-kv-k">工作区总占用</div><div class="wn-stat-val">${formatBytes(cur.total_bytes)}</div><div class="wn-muted">${Number(cur.total_files || 0).toLocaleString()} 个文件</div></div>
      <div class="wn-stat-card"><div class="wn-kv-k">已登记在位项目</div><div class="wn-stat-val">${(cur.projects || []).filter((p) => p.exists).length} / ${(cur.projects || []).length}</div><div class="wn-muted">按体积倒序展示前 15 项</div></div>
    </div>

    <div class="wn-table-wrap" style="margin-bottom:10px">
      <table class="wn-table">
        <thead><tr><th>大区目录</th><th>文件数</th><th>体积</th><th style="width:36%">占比</th></tr></thead>
        <tbody>
          ${zones
            .map((z) => {
              const pct = Math.min(100, ((z.size_bytes || 0) / totalBytes) * 100);
              return `<tr>
                <td class="wn-mono"><strong>${esc(z.dir)}</strong>${z.exists ? "" : " <span class='wn-muted'>[缺失]</span>"}</td>
                <td>${Number(z.file_count || 0).toLocaleString()}</td>
                <td class="wn-mono">${formatBytes(z.size_bytes)}</td>
                <td>
                  <div style="display:flex;align-items:center;gap:6px">
                    <div class="wn-bar-track"><div class="wn-bar-fill" style="width:${pct.toFixed(1)}%"></div></div>
                    <span class="wn-muted" style="min-width:40px;text-align:right">${pct.toFixed(1)}%</span>
                  </div>
                </td>
              </tr>`;
            })
            .join("")}
        </tbody>
      </table>
    </div>

    <div class="wn-kv-k" style="margin-bottom:4px">已登记项目体积 Top 15</div>
    <div class="wn-table-wrap">
      <table class="wn-table">
        <thead><tr><th>ID</th><th>域</th><th>文件数</th><th>体积</th><th>相对路径</th></tr></thead>
        <tbody>
          ${topProjects
            .map(
              (p) => `<tr>
                <td class="wn-mono">${esc(p.id)}</td>
                <td><span class="wn-chip ${DOMAIN_CHIP_CLS[p.domain] || "wn-chip-muted"}">${esc(p.domain)}</span></td>
                <td>${Number(p.file_count || 0).toLocaleString()}</td>
                <td class="wn-mono">${formatBytes(p.size_bytes)}</td>
                <td class="wn-mono wn-muted">${esc(p.path)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderLookupTab() {
  const d = state.data;
  if (!d) return;

  const resEl = document.getElementById("lookup-result");
  const injectBtn = document.getElementById("btn-inject-lookup");
  if (state.lookupLoading) {
    resEl.innerHTML = `<div class="wn-empty">正在递归扫描本机工具绑定与跨机快照，请稍候…</div>`;
  } else if (state.lookupData) {
    const tgt = state.lookupData.target || {};
    resEl.innerHTML = `
      <div class="wn-code-box" style="margin-bottom:6px">
        <span class="wn-mono">${esc(tgt.abs_path || tgt.query)} (${tgt.exists ? "存在" : "不存在"})</span>
        <span class="wn-chip ${state.lookupData.safe_to_delete_or_rename ? "wn-chip-success" : "wn-chip-danger"}">${state.lookupData.safe_to_delete_or_rename ? "SAFE" : "PROTECTED"}</span>
      </div>
      ${renderWhoUsesBlock(state.lookupData)}
    `;
    if (injectBtn && state.caps.updateModelContext) injectBtn.style.display = "inline-flex";
  } else {
    resEl.innerHTML = `<div class="wn-muted" style="margin-top:6px">输入任意项目 ID、别名或路径（支持未登记目录、子目录与 Worktree），点击「🔍 实时反查」即可核对是否可安全删除或重命名。</div>`;
    if (injectBtn) injectBtn.style.display = "none";
  }

  renderStatsPanel();

  document.getElementById("guardrails-grid").innerHTML = (d.guardrails || [])
    .map(
      (g) => `
      <div class="wn-mini-card ${g.severity === "critical" ? "is-critical" : g.severity === "high" ? "is-high" : ""}">
        <strong>${esc(g.title)}</strong>
        <div style="font-size:12px">${esc(g.summary)}</div>
        <div class="wn-muted" style="color:var(--text-secondary)">${esc(g.rule)}</div>
      </div>
    `
    )
    .join("");

  const docsWrap = document.getElementById("key-docs-list");
  docsWrap.innerHTML = (d.key_docs || [])
    .map(
      (doc) => `
      <div class="wn-doc-row">
        <div style="min-width:0">
          <div style="font-weight:600;font-size:12px">${esc(doc.title)}</div>
          <div class="wn-mono wn-muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(doc.path)}</div>
        </div>
        <button class="wn-btn wn-btn-secondary wn-btn-sm" data-kdoc-path="${esc(doc.path)}" data-kdoc-uri="${esc(doc.uri)}" ${doc.exists ? "" : "disabled"}>查看</button>
      </div>
    `
    )
    .join("");
  docsWrap.querySelectorAll("[data-kdoc-path]").forEach((btn) => {
    btn.addEventListener("click", () => openOrPreviewDoc(btn.dataset.kdocPath, btn.dataset.kdocUri));
  });
}

function renderHealth() {
  const wrap = document.getElementById("health-result");
  const injectBtn = document.getElementById("btn-inject-health");
  const h = state.healthData;

  if (state.healthLoading) {
    wrap.innerHTML = `<div class="wn-section-card wn-empty">正在运行 ops/check_workspace.py，请稍候…</div>`;
    return;
  }
  if (!h) {
    wrap.innerHTML = `<div class="wn-section-card wn-empty">点击上方「▶ 运行只读体检」即可实时检查本机登记表、路径、Git 远端与 hooksPath、多工具绑定断链、5 文件全局防泄露钩子及导航插件一致性。</div>`;
    if (injectBtn) injectBtn.style.display = "none";
    return;
  }

  if (injectBtn && state.caps.updateModelContext) {
    injectBtn.style.display = "inline-flex";
  }

  const errs = h.errors || [];
  const warns = h.warnings || [];
  const repos = h.git_repos || [];
  const cleanRepos = repos.filter((r) => r.state === "clean").length;
  const pstats = h.paths || {};
  const binfo = h.bindings || {};
  const nav = h.navigator || {};
  const domC = h.domain_counts || {};

  wrap.innerHTML = `
    <div class="wn-section-card">
      <div class="wn-section-head">
        <h2>体检总结果：${h.passed ? `<span class="wn-chip wn-chip-success">PASS</span>` : `<span class="wn-chip wn-chip-danger">FAIL</span>`}</h2>
        <span class="wn-muted">machine=${esc(h.machine)} · errors=${errs.length} · warnings=${warns.length}</span>
      </div>
      <div class="wn-health-cards">
        <div class="wn-stat-card"><div class="wn-kv-k">[1/6] Registry & placement</div><div class="wn-stat-val">${esc(h.total_entries)} 项</div><div class="wn-muted">hub:${domC.hub || 0} · queue:${domC.queue || 0} · active:${domC.active || 0}</div></div>
        <div class="wn-stat-card"><div class="wn-kv-k">[2/6] 路径存在性</div><div class="wn-stat-val">${esc(pstats.present ?? 0)} 在位</div><div class="wn-muted">未拉取 ${pstats.unpulled ?? 0} · planned ${pstats.planned ?? 0}</div></div>
        <div class="wn-stat-card"><div class="wn-kv-k">[3/6] Git 仓库</div><div class="wn-stat-val">${cleanRepos} / ${repos.length}</div><div class="wn-muted">clean / checked</div></div>
        <div class="wn-stat-card"><div class="wn-kv-k">[4/6] 多工具绑定</div><div class="wn-stat-val">断链 ${esc(binfo.broken_links ?? 0)}</div><div class="wn-muted">跨机快照 ${(binfo.snapshot_machines || []).join(",") || "无"}${binfo.snapshot_drift ? " · 有变动" : ""}</div></div>
        <div class="wn-stat-card"><div class="wn-kv-k">[5/6] 全局 git_guard</div><div class="wn-stat-val">${esc(h.git_guard?.parity || "?")}</div><div class="wn-muted">gitleaks ${esc(h.git_guard?.gitleaks || "?")}</div></div>
        <div class="wn-stat-card"><div class="wn-kv-k">[6/6] 导航插件挂载</div><div class="wn-stat-val">AGY:${esc(nav.agy_status || "?")} / DSH:${esc(nav.dsh_status || "?")}</div><div class="wn-muted">UI 新鲜=${nav.ui_dist_fresh ? "是" : "过时"}</div></div>
      </div>

      ${errs.length ? `<div class="wn-alert is-danger" style="margin-bottom:8px"><strong>Errors (${errs.length})</strong><ul class="wn-ul">${errs.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}
      ${warns.length ? `<div class="wn-alert" style="margin-bottom:8px"><strong>Warnings (${warns.length})</strong><ul class="wn-ul">${warns.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}

      <div class="wn-table-wrap">
        <table class="wn-table">
          <thead><tr><th>仓库 ID</th><th>同步方式</th><th>分支</th><th>HEAD</th><th>状态</th><th>本地钩子覆写</th><th>相对路径</th></tr></thead>
          <tbody>
            ${repos
              .map(
                (r) => `
              <tr>
                <td class="wn-mono">${esc(r.id)}</td>
                <td>${esc(r.sync)}</td>
                <td class="wn-mono">${esc(r.branch)}</td>
                <td class="wn-mono">${esc(r.head)}</td>
                <td><span class="wn-chip ${r.state === "clean" ? "wn-chip-success" : "wn-chip-warning"}">${esc(r.state)}</span></td>
                <td>${r.local_hooks_path ? `<span class="wn-chip wn-chip-warning">${esc(r.local_hooks_path)}</span>` : `<span class="wn-muted">—</span>`}</td>
                <td class="wn-mono wn-muted">${esc(r.path)}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderAll() {
  renderHeaderAndCockpit();
  renderFilterPills();
  renderProjects();
  renderPlacement();
  renderLookupTab();
  renderHealth();
}

function applyOverview(payload) {
  if (!payload || !Array.isArray(payload.projects)) return;
  state.data = payload;
  if (payload.initial_tab && ["projects", "placement", "lookup", "health"].includes(payload.initial_tab)) {
    switchTab(payload.initial_tab);
  }
  renderAll();
}

async function refreshOverview() {
  try {
    const data = await callServer("nav_get_overview", {});
    applyOverview(data);
    showToast("已刷新最新工作区数据");
  } catch (err) {
    showToast(err.message || "刷新失败", true);
  }
}

async function triggerLookup() {
  const input = document.getElementById("lookup-input");
  const target = (input?.value || "").trim();
  if (!target) {
    showToast("请先输入项目 ID、别名或路径", true);
    return;
  }
  state.lookupQuery = target;
  state.lookupSeq += 1;
  const seq = state.lookupSeq;
  state.lookupLoading = true;
  renderLookupTab();
  try {
    const res = await callServer("nav_who_uses", { target, force_refresh: true });
    if (seq !== state.lookupSeq) return;
    state.lookupData = res;
    showToast(res.safe_to_delete_or_rename ? "反查完成：无绑定（SAFE）" : "反查完成：发现绑定或改动（PROTECTED）");
  } catch (err) {
    if (seq === state.lookupSeq) {
      showToast(err.message || "反查执行失败", true);
    }
  } finally {
    if (seq === state.lookupSeq) {
      state.lookupLoading = false;
      renderLookupTab();
    }
  }
}

async function triggerDirStats(updateSnapshot = false) {
  state.statsLoading = true;
  renderStatsPanel();
  try {
    const res = await callServer("nav_run_dir_stats", { update_snapshot: updateSnapshot });
    if (state.data && res.stats_snapshots) {
      state.data.stats_snapshots = res.stats_snapshots;
      state.selectedStatsMachine = res.local_stats?.machine_id || state.selectedStatsMachine;
    }
    showToast(
      updateSnapshot
        ? res.snapshot_updated
          ? "统计完成并已更新本机 .stats.json 快照"
          : "统计完成（快照内容无变化）"
        : "本机实时空间统计完成"
    );
  } catch (err) {
    showToast(err.message || "空间统计失败", true);
  } finally {
    state.statsLoading = false;
    renderHeaderAndCockpit();
    renderStatsPanel();
  }
}

async function triggerHealthCheck(updateSnapshots = false) {
  state.healthLoading = true;
  renderHealth();
  const btn = document.getElementById("btn-run-health");
  const btnSnap = document.getElementById("btn-update-bind-snap");
  if (btn) btn.disabled = true;
  if (btnSnap) btnSnap.disabled = true;
  try {
    const strictDirty = Boolean(document.getElementById("chk-strict-dirty")?.checked);
    state.healthData = await callServer("nav_run_health_check", {
      strict_dirty: strictDirty,
      update_snapshots: updateSnapshots,
    });
    if (updateSnapshots) {
      const fresh = await callServer("nav_get_overview", {});
      applyOverview(fresh);
    }
    showToast(
      updateSnapshots
        ? "绑定快照已刷新并完成体检"
        : state.healthData.passed
        ? "体检通过（PASS）"
        : "体检发现异常，请查看详情",
      !state.healthData.passed
    );
  } catch (err) {
    showToast(err.message || "体检执行失败", true);
  } finally {
    state.healthLoading = false;
    if (btn) btn.disabled = false;
    if (btnSnap) btnSnap.disabled = false;
    renderHealth();
  }
}

function wireEvents() {
  document.querySelectorAll(".wn-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderProjects();
  });

  document.getElementById("btn-refresh").addEventListener("click", refreshOverview);
  document.getElementById("btn-clear-ctx").addEventListener("click", clearAttachedContext);
  document.getElementById("btn-toggle-alerts").addEventListener("click", () => {
    state.alertsCollapsed = !state.alertsCollapsed;
    renderTopAlerts();
  });
  document.getElementById("btn-toggle-cockpit").addEventListener("click", () => {
    state.cockpitCollapsed = !state.cockpitCollapsed;
    renderHeaderAndCockpit();
  });
  document.getElementById("btn-open-hub").addEventListener("click", () => {
    const c = state.data?.cockpit;
    if (c?.path) openOrPreviewDoc(c.path, c.uri);
  });

  document.getElementById("btn-run-lookup").addEventListener("click", triggerLookup);
  document.getElementById("lookup-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") triggerLookup();
  });
  document.getElementById("btn-inject-lookup").addEventListener("click", () => {
    const r = state.lookupData;
    if (!r) return;
    const text = [
      `[--who-uses 反查结果 · target=${r.target?.abs_path}]`,
      `- 结论：${r.safe_to_delete_or_rename ? "SAFE" : "PROTECTED"}`,
      `- 本机命中 (${(r.local_hits || []).length})：${(r.local_hits || []).map((h) => `${h.source}:${h.rel_path || h.path}`).join(" | ") || "无"}`,
      `- 跨机命中 (${(r.remote_hits || []).length})：${(r.remote_hits || []).map((h) => `${h.machine}:${h.source}:${h.rel_path}`).join(" | ") || "无"}`,
    ].join("\n");
    attachContextToChat(`反查：${r.target?.query || "path"}`, text);
  });

  document.getElementById("btn-run-stats").addEventListener("click", () => triggerDirStats(false));
  document.getElementById("btn-update-stats-snap").addEventListener("click", () => triggerDirStats(true));

  document.getElementById("btn-run-health").addEventListener("click", () => triggerHealthCheck(false));
  document.getElementById("btn-update-bind-snap").addEventListener("click", () => triggerHealthCheck(true));
  document.getElementById("btn-inject-health").addEventListener("click", () => {
    const h = state.healthData;
    if (!h) return;
    const summary = [
      `[工作区体检结果 · machine=${h.machine} · ${h.passed ? "PASS" : "FAIL"}]`,
      `- Errors (${(h.errors || []).length}): ${(h.errors || []).join(" | ") || "无"}`,
      `- Warnings (${(h.warnings || []).length}): ${(h.warnings || []).join(" | ") || "无"}`,
      `- Git 仓：${(h.git_repos || []).map((r) => `${r.id}@${r.head}(${r.state})`).join(", ")}`,
    ].join("\n");
    attachContextToChat(`体检：${h.passed ? "PASS" : "FAIL"}`, summary);
  });

  document.getElementById("doc-modal-close").addEventListener("click", closeDocModal);
  document.getElementById("doc-modal-copy").addEventListener("click", () => copyText(state.modalPath, "文档路径"));
  document.getElementById("doc-modal").addEventListener("click", (e) => {
    if (e.target.id === "doc-modal") closeDocModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDocModal();
  });
  window.addEventListener("resize", syncCockpitTruncation);
}

async function boot() {
  wireEvents();

  let receivedResult = false;
  let receivedInput = false;

  try {
    mcpApp = new App({ name: "Workspace Navigator", version: "3.0.0" }, {});
    mcpApp.ontoolinput = () => {
      receivedInput = true;
    };
    mcpApp.ontoolresult = (result) => {
      receivedResult = true;
      if (result?.isError) {
        const msg = result.structuredContent?.error || result.content?.[0]?.text || "初始化失败";
        showToast(msg, true);
        return;
      }
      if (result?.structuredContent) {
        applyOverview(result.structuredContent);
      }
    };
    mcpApp.onhostcontextchanged = (ctx) => {
      applyHostTheme(ctx);
    };

    await mcpApp.connect();
    applyHostTheme(mcpApp.getHostContext());

    try {
      const caps = mcpApp.getHostCapabilities?.() || {};
      state.caps.message = Boolean(caps.message);
      state.caps.updateModelContext = Boolean(caps.updateModelContext);
      state.caps.serverTools = Boolean(caps.serverTools ?? true);
    } catch (_) {
      // Keep safe defaults
    }

    setTimeout(async () => {
      if (!receivedResult && !state.data) {
        try {
          const data = await callServer("nav_get_overview", {});
          if (!state.data) applyOverview(data);
        } catch (err) {
          showToast(err.message || "拉取工作区数据失败", true);
        }
      }
    }, receivedInput ? 2200 : 600);
  } catch (err) {
    document.getElementById("subtitle-meta").textContent = `未连接 Antigravity MCP 宿主：${err.message || err}`;
    showToast("未连接到 MCP 宿主", true);
  }
}

boot();
