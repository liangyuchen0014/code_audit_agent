// Copyright (c) 2026-2036 BJSASC.
(() => {
// 渲染多选下拉的已选标签，并支持删除
function renderMultiSelectTags(selectId, tagsId) {
  const select = document.getElementById(selectId);
  const tags = document.getElementById(tagsId);
  if (!select || !tags) return;
  tags.innerHTML = "";
  Array.from(select.selectedOptions).forEach((opt) => {
    const tag = document.createElement("span");
    tag.className = "multi-tag";
    tag.textContent = opt.text;
    const close = document.createElement("button");
    close.className = "multi-tag-close";
    close.innerHTML = "<i class='fa-solid fa-xmark'></i>";
    close.onclick = (e) => {
      opt.selected = false;
      renderMultiSelectTags(selectId, tagsId);
      select.dispatchEvent(new Event("change"));
    };
    tag.appendChild(close);
    tags.appendChild(tag);
  });
}

function setupMultiSelectTags() {
  [
    { selectId: "library-category-select", tagsId: "library-category-tags" },
    { selectId: "library-severity-select", tagsId: "library-severity-tags" },
  ].forEach(({ selectId, tagsId }) => {
    const select = document.getElementById(selectId);
    if (!select) return;
    select.addEventListener("change", () => renderMultiSelectTags(selectId, tagsId));
    renderMultiSelectTags(selectId, tagsId);
  });
}
  const DEFAULT_SOURCE_DIR = "C:/wirking/代码走查智能体/code";

  let latestMergedResult = null;
  let latestImportedReports = [];
  let latestExperienceCheckPath = "";
  let editingEntryId = null;
  const parsedReqItems = {}; // reqId → {id, title, description, priority}

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function appendLogLine(container, line) {
    if (!container) return;
    const entry = document.createElement("div");
    entry.textContent = line;
    container.appendChild(entry);
    container.scrollTop = container.scrollHeight;
  }

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = value;
  }

  function setLinkState(id, href, enabled) {
    const link = document.getElementById(id);
    if (!link) return;
    link.href = enabled ? href : "#";
    link.classList.toggle("disabled-link", !enabled);
  }

  function createPathRow(placeholder = "") {
    const template = document.getElementById("path-row-template");
    if (!template) return null;

    const row = template.content.firstElementChild.cloneNode(true);
    const input = $(".path-input", row);
    if (input) input.placeholder = placeholder;

    $(".remove-row", row)?.addEventListener("click", () => {
      const list = row.parentElement;
      row.remove();

      if (list && list.children.length === 0) {
        const fallbackPlaceholder = list.id === "req-source-dir-list"
          ? "Enter source directory for consistency check"
          : DEFAULT_SOURCE_DIR;
        const fallback = createPathRow(fallbackPlaceholder);
        if (fallback) {
          const fallbackInput = $(".path-input", fallback);
          if (fallbackInput && list.id === "source-dir-list") fallbackInput.value = DEFAULT_SOURCE_DIR;
          list.appendChild(fallback);
        }
      }

      updateConfigSummary();
    });

    $(".path-input", row)?.addEventListener("input", updateConfigSummary);
    return row;
  }

  function setupPathLists() {
    [
      { listId: "source-dir-list", buttonId: "add-source-dir", placeholder: DEFAULT_SOURCE_DIR, useDefault: true },
      { listId: "req-source-dir-list", buttonId: "add-req-source-dir", placeholder: "Enter source directory for consistency check", useDefault: false },
    ].forEach(({ listId, buttonId, placeholder, useDefault }) => {
      const list = document.getElementById(listId);
      const button = document.getElementById(buttonId);
      if (!list) return;

      if (list.children.length === 0) {
        const row = createPathRow(placeholder);
        const input = $(".path-input", row);
        if (input && useDefault) input.value = DEFAULT_SOURCE_DIR;
        if (row) list.appendChild(row);
      }

      button?.addEventListener("click", () => {
        const row = createPathRow(placeholder);
        if (!row) return;
        list.appendChild(row);
        $(".path-input", row)?.focus();
        updateConfigSummary();
      });
    });
  }

  const STATIC_REVIEW_PANELS = new Set(["analysis", "insight", "req-check", "design-check"]);

  const DOC_CHECK_PANELS = new Set(["req-check", "design-check"]);

  const SYSADMIN_PANELS = new Set(["sysadmin"]);

  function navigateTo(panelName) {
    $$(".tab-panel").forEach((panel) => panel.classList.toggle("active", panel.id === `panel-${panelName}`));
    $$(".tab[data-tab]").forEach((tab) => tab.classList.toggle("active", tab.dataset.tab === panelName));
    $$(".nav-item[data-nav]").forEach((item) => item.classList.toggle("active", item.dataset.nav === panelName));

    const isStaticReview = STATIC_REVIEW_PANELS.has(panelName);
    const isSysAdmin = SYSADMIN_PANELS.has(panelName);
    const tabBar = document.getElementById("static-review-tabbar");
    if (tabBar) tabBar.style.display = isStaticReview ? "flex" : "none";
    document.getElementById("nav-group-static-review")?.classList.toggle("has-active", isStaticReview);
    // sysadmin is now a single nav-item, no group to update

    // 切换右侧边栏 Agent 流水线
    const isConfig   = panelName === "config";
    const isDocCheck = DOC_CHECK_PANELS.has(panelName);
    const isExpCheck = panelName === "analysis";
    const isInsight  = panelName === "insight";
    const sidebar         = document.querySelector(".progress-sidebar");
    const mainPipeline    = document.getElementById("main-agent-pipeline");
    const reqPipeline     = document.getElementById("reqcheck-agent-pipeline");
    const expPipeline     = document.getElementById("exp-check-agent-pipeline");
    const insightPipeline = document.getElementById("insight-agent-pipeline");
    const sidebarTitle    = document.getElementById("sidebar-pipeline-title");
    const pipelineLog     = document.querySelector(".pipeline-log-section");
    const pipelineSummary = document.querySelector(".pipeline-summary");

    // 参数配置页、系统管理页、经验库管理页、审查报告页不展示流水线侧边栏
    const hideRightPanel = isConfig || isSysAdmin || panelName === "library" || panelName === "report";
    if (sidebar) sidebar.style.display = hideRightPanel ? "none" : "";
    document.querySelector(".app-layout")?.classList.toggle("no-right-panel", hideRightPanel);

    if (mainPipeline)    mainPipeline.style.display    = (isDocCheck || isExpCheck || isInsight) ? "none" : "";
    if (reqPipeline)     reqPipeline.style.display     = isDocCheck ? "" : "none";
    if (expPipeline)     expPipeline.style.display     = isExpCheck ? "" : "none";
    if (insightPipeline) insightPipeline.style.display = isInsight  ? "" : "none";
    if (pipelineLog)     pipelineLog.style.display     = isExpCheck ? "none" : "";
    if (pipelineSummary) pipelineSummary.style.display = (isExpCheck || isInsight) ? "none" : "";

    if (sidebarTitle) {
      if (isDocCheck) {
        sidebarTitle.innerHTML = '<i class="fa-solid fa-robot"></i> 需求设计检查 Agents';
      } else if (isExpCheck) {
        sidebarTitle.innerHTML = '<i class="fa-solid fa-magnifying-glass-code"></i> 经验智能校验 Agent';
      } else if (isInsight) {
        sidebarTitle.innerHTML = '<i class="fa-solid fa-brain"></i> 扫描智判 Agents';
      } else {
        sidebarTitle.innerHTML = '<i class="fa-solid fa-list-check"></i> 多智能体分析流水线';
      }
    }

    // 切换到需求/设计检查时同步文档列表
    if (panelName === "req-check") syncDocCheckList("req");
    if (panelName === "design-check") syncDocCheckList("design");
    // 切换到工具扫描智判时同步已导入报告列表
    if (panelName === "insight") syncInsightReportList();
  }

  function setupTabs() {
    const panels = $$(".tab-panel");
    if (!panels.length) return;

    $$(".tab[data-tab]").forEach((tab) => {
      tab.addEventListener("click", () => navigateTo(tab.dataset.tab));
    });
    $$(".nav-item[data-nav]").forEach((item) => {
      item.addEventListener("click", (e) => {
        e.preventDefault();
        navigateTo(item.dataset.nav);
      });
    });

    // 初始状态：以当前 active 面板为准
    const initialPanel = panels.find((p) => p.classList.contains("active"));
    if (initialPanel) navigateTo(initialPanel.id.replace("panel-", ""));
  }

  function activateTab(tabName) {
    navigateTo(tabName);
  }

  function setupSectionCollapsibles() {
    $$(".section-toggle[data-collapse-target]").forEach((toggle) => {
      toggle.addEventListener("click", () => {
        const section = toggle.closest(".panel-section.collapsible");
        const body = document.getElementById(toggle.dataset.collapseTarget);
        if (!section || !body) return;

        const nextCollapsed = !section.classList.contains("collapsed");
        section.classList.toggle("collapsed", nextCollapsed);
        body.setAttribute("aria-hidden", String(nextCollapsed));
      });
    });
  }

  function setupRequirementTreeCollapsibles() {
    document.addEventListener("click", (event) => {
      event.target.closest(".req-category-header")?.closest(".req-category-panel")?.classList.toggle("collapsed");
      event.target.closest(".req-item-group-header")?.closest(".req-item-group")?.classList.toggle("collapsed");
    });
  }

  function setupPrimaryActions() {
    document.getElementById("start-code-review")?.addEventListener("click", startCodeReview);
    document.getElementById("start-consistency-check")?.addEventListener("click", runConsistencyCheck);
    document.getElementById("btn-parse-req")?.addEventListener("click", () => runParseAgent("req"));
    document.getElementById("btn-parse-design")?.addEventListener("click", () => runParseAgent("design"));
  }

  /** 参数配置页『开始代码审查』按钟的入口逻辑 */
  async function startCodeReview() {
    // 1. 校验源码目录
    const sourceDirs = getPathValues("source-dir-list");
    if (!sourceDirs.length) {
      alert("请先配置源代码目录！");
      return;
    }

    // 2. 收集各项配置状态
    const expCategories = Array.from(
      document.getElementById("library-category-select")?.selectedOptions || []
    ).map(o => o.value);
    const expSeverities = Array.from(
      document.getElementById("library-severity-select")?.selectedOptions || []
    ).map(o => o.value);
    const hasExpConfig  = expCategories.length > 0 || expSeverities.length > 0;
    const hasReports    = latestImportedReports.length > 0;
    const hasReqDocs    = docFiles.req.length > 0;
    const hasDesignDocs = docFiles.design.length > 0;

    // 3. 至少需要完成一项
    if (!hasExpConfig && !hasReports && !hasReqDocs && !hasDesignDocs) {
      alert(
        "请至少完成以下一项配置：\n" +
        "• 在经验库配置中选择经验库类别或严重度\n" +
        "• 导入代码扫描报告\n" +
        "• 添加需求文档\n" +
        "• 添加设计文档"
      );
      return;
    }

    saveReviewConfigToStorage();

    // 4. 确定主导航目标：文档检查页优先，其次为 Agent 面板
    //    需求文档 > 设计文档 > 经验智能校验 > 工具扫描智判
    if (hasReqDocs) {
      activateTab("req-check");
    } else if (hasDesignDocs) {
      activateTab("design-check");
    } else if (hasExpConfig) {
      activateTab("analysis");
    } else {
      activateTab("insight");
    }

    // 5. 工具扫描智判仍保持自动启动；经验智能校验改为手动触发，
    //    避免用户刚进入页面时按钮已被后台任务锁住。
    if (hasReports) {
      const delay = 100;
      setTimeout(async () => {
        await mergeUnifiedReport();
        await runUnifiedInsight();
      }, delay);
    }
  }

  function saveReviewConfigToStorage() {
    const config = {
      sourceDirs: getPathValues("source-dir-list"),
      reqDocs: docFiles.req.map(f => ({ name: f.name, size: f.size })),
      designDocs: docFiles.design.map(f => ({ name: f.name, size: f.size })),
      importedReports: latestImportedReports.map(r => ({ tool: r.tool, path: r.normalizedJsonPath })),
      expCategories: Array.from(document.getElementById("library-category-select")?.selectedOptions || []).map(o => o.value),
      expSeverities: Array.from(document.getElementById("library-severity-select")?.selectedOptions || []).map(o => o.value),
    };
    localStorage.setItem("reviewConfig", JSON.stringify(config));
  }

  function loadReviewConfigFromStorage() {
    try {
      const config = JSON.parse(localStorage.getItem("reviewConfig") || "null");
      if (!config) return;
      window.reviewConfig = config;
    } catch {}
  }


  // ─── 文档上传 ─────────────────────────────────────────────────────────────────

  // 文档文件数组（支持多次选择累计）
  const docFiles = { req: [], design: [] };

  function renderDocFileList(type) {
    const listId = type === "req" ? "req-doc-file-list" : "design-doc-file-list";
    const emptyId = type === "req" ? "req-doc-empty" : "design-doc-empty";
    const list = document.getElementById(listId);
    const empty = document.getElementById(emptyId);
    if (!list) return;
    list.innerHTML = "";
    const files = docFiles[type];
    if (files.length === 0) {
      if (empty) empty.style.display = "block";
      return;
    }
    if (empty) empty.style.display = "none";
    files.forEach((file, idx) => {
      const li = document.createElement("li");
      li.className = "doc-file-item";
      const name = document.createElement("span");
      name.className = "doc-file-name";
      name.textContent = file.name;
      const size = document.createElement("span");
      size.className = "doc-file-size";
      size.textContent = `${Math.round(file.size / 1024)} KB`;
      const del = document.createElement("button");
      del.className = "doc-file-del";
      del.type = "button";
      del.title = "删除";
      del.innerHTML = `<i class="fa-solid fa-xmark"></i>`;
      del.onclick = () => {
        docFiles[type].splice(idx, 1);
        renderDocFileList(type);
      };
      li.appendChild(name);
      li.appendChild(size);
      li.appendChild(del);
      list.appendChild(li);
    });
  }

  function addDocFiles(type, fileList) {
    Array.from(fileList).forEach((file) => {
      if (!docFiles[type].some((f) => f.name === file.name && f.size === file.size)) {
        docFiles[type].push(file);
      }
    });
    renderDocFileList(type);
  }

  function setupDocumentUpload() {
    // 需求文档
    document.getElementById("req-doc-input")?.addEventListener("change", (e) => {
      if (e.target.files?.length) addDocFiles("req", e.target.files);
      e.target.value = "";
    });
    // 设计文档
    document.getElementById("design-doc-input")?.addEventListener("change", (e) => {
      if (e.target.files?.length) addDocFiles("design", e.target.files);
      e.target.value = "";
    });
    // 报告路径浏览：上传文件到服务端，获取服务端绝对路径
    document.getElementById("commercial-report-path-picker")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const pathInput = document.getElementById("commercial-report-path");
      if (pathInput) pathInput.value = `正在上传 ${file.name}…`;
      if (pathInput) pathInput.disabled = true;
      try {
        const formData = new FormData();
        formData.append("file", file);
        const resp = await fetch("/api/upload/report", { method: "POST", body: formData });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const result = await resp.json();
        if (result.status !== "ok") throw new Error(result.message || "上传失败");
        if (pathInput) pathInput.value = result.server_path;
      } catch (err) {
        alert(`文件上传失败：${err.message}`);
        if (pathInput) pathInput.value = "";
      } finally {
        if (pathInput) pathInput.disabled = false;
        e.target.value = "";
      }
    });
    renderDocFileList("req");
    renderDocFileList("design");
  }

  // ─── 文档检查面板同步 ─────────────────────────────────────────────────────────

  /** 将 docFiles 中的文件列表同步渲染到 需求/设计 检查面板的只读列表中 */
  function syncDocCheckList(type) {
    const listId = type === "req" ? "req-check-doc-list" : "design-check-doc-list";
    const emptyId = type === "req" ? "req-check-doc-empty" : "design-check-doc-empty";
    const list = document.getElementById(listId);
    const empty = document.getElementById(emptyId);
    if (!list) return;
    list.innerHTML = "";
    const files = docFiles[type];
    if (!files.length) {
      if (empty) empty.style.display = "block";
      return;
    }
    if (empty) empty.style.display = "none";
    files.forEach((file, idx) => {
      const li = document.createElement("li");
      li.className = "doc-file-item";
      // 序号
      const num = document.createElement("span");
      num.className = "doc-file-index";
      num.textContent = (idx + 1) + ". ";
      li.appendChild(num);
      // 文件名
      const name = document.createElement("span");
      name.className = "doc-file-name";
      name.textContent = file.name;
      li.appendChild(name);
      // 文件大小
      const size = document.createElement("span");
      size.className = "doc-file-size";
      size.textContent = `${Math.round(file.size / 1024)} KB`;
      li.appendChild(size);
      list.appendChild(li);
    });
  }

  // ─── 需求/设计解析 Agent ──────────────────────────────────────────────────────

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  // 向面板日志和右侧实时日志同步追加一行
  function appendLog(panelLog, text) {
    appendLogLine(panelLog, text);
    appendLogLine(document.getElementById("pipeline-log"), text);
  }

  function setAgentCardState(cardId, tagId, state) {
    const card = document.getElementById(cardId);
    const tag = document.getElementById(tagId);
    if (card) card.className = `agent-card${state === "active" ? " active" : state === "done" ? " done" : state === "error" ? " error" : ""}`;
    if (tag) { tag.textContent = state === "active" ? "执行中" : state === "done" ? "完成" : state === "error" ? "出错" : "等待中"; }
  }

  /**
   * 读取 SSE 流并逐事件回调。
   * @param {string} url
   * @param {object} body
   * @param {(event: object) => void} onEvent
   */
  async function fetchSSE(url, body, onEvent) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop(); // 保留不完整的最后一行
      for (const line of lines) {
        if (line.startsWith("data: ")) {
          try { onEvent(JSON.parse(line.slice(6))); } catch {}
        }
      }
    }
    // 处理缓冲区剩余内容
    if (buf.startsWith("data: ")) {
      try { onEvent(JSON.parse(buf.slice(6))); } catch {}
    }
  }

  function renderDocCheckTree(containerId, nodes, type) {
    const container = document.getElementById(containerId);
    if (!container) return 0;
    container.innerHTML = "";

    // 切换文档时清空旧的需求注册表
    if (type === "req") Object.keys(parsedReqItems).forEach(k => delete parsedReqItems[k]);

    // 判断格式：nodes[0] 含 children 且含 id/title → 纯树形节点格式
    //           nodes[0] 含 name/items → categories 格式（items 内可能有 children 子需求）
    const isDocTree = nodes.length > 0 && "children" in nodes[0] && !("items" in nodes[0]);

    // ── 递归构建需求行（用于 categories 格式的 items 树）──────────────────
    function buildReqNode(item, depth) {
      const hasChildren = (item.children || []).length > 0;
      const indent = depth * 18;

      // 注册到 parsedReqItems
      if (item.id) parsedReqItems[item.id] = { id: item.id, title: item.title || "", description: item.description || "", priority: item.priority || "" };

      const wrapper = document.createElement("div");
      wrapper.className = "dtree-node";

      const row = document.createElement("div");
      row.className = "dtree-row" + (depth === 0 ? " dtree-root-item" : "");
      row.style.paddingLeft = `${indent + 8}px`;
      if (item.id) row.dataset.reqId = item.id;

      // 展开/折叠
      const toggle = document.createElement("span");
      toggle.className = "dtree-toggle";
      toggle.textContent = hasChildren ? "▼" : "·";
      toggle.style.visibility = hasChildren ? "visible" : "hidden";
      row.appendChild(toggle);

      // 勾选框
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.className = "req-item-check dtree-cb";
      cb.checked = true;
      cb.dataset.id = item.id || "";
      cb.addEventListener("change", (e) => {
        wrapper.querySelectorAll(".req-item-check").forEach(c => { c.checked = e.target.checked; });
        updateCheckSelectedChip(type);
      });
      row.appendChild(cb);

      // 编号
      const idEl = document.createElement("span");
      idEl.className = "dtree-id";
      idEl.textContent = item.id || "";
      row.appendChild(idEl);

      // 标题
      const titleEl = document.createElement("span");
      titleEl.className = "dtree-title" + (depth === 0 ? " dtree-title-root" : "");
      titleEl.textContent = item.title || "";
      row.appendChild(titleEl);

      // 描述
      if (item.description) {
        const descEl = document.createElement("span");
        descEl.className = "dtree-summary";
        descEl.textContent = item.description;
        row.appendChild(descEl);
      }

      // 优先级
      if (item.priority) {
        const prioEl = document.createElement("span");
        prioEl.className = `req-item-priority prio-${item.priority}`;
        prioEl.textContent = item.priority;
        row.appendChild(prioEl);
      }

      wrapper.appendChild(row);

      if (hasChildren) {
        const childWrap = document.createElement("div");
        childWrap.className = "dtree-children";
        item.children.forEach(child => childWrap.appendChild(buildReqNode(child, depth + 1)));
        wrapper.appendChild(childWrap);

        toggle.style.cursor = "pointer";
        toggle.addEventListener("click", (e) => {
          e.stopPropagation();
          const open = childWrap.style.display !== "none";
          childWrap.style.display = open ? "none" : "";
          toggle.textContent = open ? "▶" : "▼";
        });
      }
      return wrapper;
    }

    // ── categories 格式 ───────────────────────────────────────────────────
    if (!isDocTree) {
      let total = 0;
      nodes.forEach((cat) => {
        const panel = document.createElement("div");
        panel.className = "req-category-panel";
        const header = document.createElement("div");
        header.className = "req-category-header";
        header.innerHTML = `<span class="req-category-toggle-icon"><i class="fa-solid fa-chevron-down"></i></span><span class="req-category-name">${cat.name || "未分类"}</span><span class="req-category-count">${(cat.items || []).length} 项</span>`;
        panel.appendChild(header);

        const itemGroup = document.createElement("div");
        itemGroup.className = "req-item-group";
        (cat.items || []).forEach((item) => {
          total++;
          itemGroup.appendChild(buildReqNode(item, 0));
        });
        panel.appendChild(itemGroup);
        container.appendChild(panel);
      });
      return total;
    }

    // ── 纯 nodes 树形格式（目录树） ───────────────────────────────────────
    let totalNodes = 0;

    function buildTreeNodeEl(node, depth) {
      totalNodes++;
      const hasChildren = (node.children || []).length > 0;
      const hasReq = !!node.has_requirements;
      const indent = depth * 18;

      // 注册到 parsedReqItems（用于一致性校验时查找描述）
      if (node.id) parsedReqItems[node.id] = { id: node.id, title: node.title || "", description: node.summary || "", priority: "" };

      const wrapper = document.createElement("div");
      wrapper.className = "dtree-node";

      const row = document.createElement("div");
      row.className = "dtree-row" + (hasReq ? " dtree-has-req" : "") + (depth === 0 ? " dtree-root" : "");
      row.style.paddingLeft = `${indent + 8}px`;
      if (node.id) row.dataset.reqId = node.id;

      const toggle = document.createElement("span");
      toggle.className = "dtree-toggle";
      toggle.textContent = hasChildren ? "▼" : "·";
      toggle.style.visibility = hasChildren ? "visible" : "hidden";
      row.appendChild(toggle);

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.className = "req-item-check dtree-cb";
      cb.checked = hasReq;
      cb.dataset.id = node.id || "";
      cb.addEventListener("change", (e) => {
        wrapper.querySelectorAll(".req-item-check").forEach(c => { c.checked = e.target.checked; });
        updateCheckSelectedChip(type);
      });
      row.appendChild(cb);

      const idEl = document.createElement("span"); idEl.className = "dtree-id"; idEl.textContent = node.id || "";
      const titleEl = document.createElement("span"); titleEl.className = "dtree-title" + (depth === 0 ? " dtree-title-root" : ""); titleEl.textContent = node.title || "";
      row.appendChild(idEl); row.appendChild(titleEl);

      if (node.summary) {
        const sumEl = document.createElement("span"); sumEl.className = "dtree-summary"; sumEl.textContent = node.summary;
        row.appendChild(sumEl);
      }
      if (hasReq) {
        const badge = document.createElement("span"); badge.className = "dtree-badge"; badge.textContent = "含需求";
        row.appendChild(badge);
      }
      wrapper.appendChild(row);

      if (hasChildren) {
        const childWrap = document.createElement("div");
        childWrap.className = "dtree-children";
        node.children.forEach(child => childWrap.appendChild(buildTreeNodeEl(child, depth + 1)));
        wrapper.appendChild(childWrap);

        toggle.style.cursor = "pointer";
        toggle.addEventListener("click", (e) => {
          e.stopPropagation();
          const open = childWrap.style.display !== "none";
          childWrap.style.display = open ? "none" : "";
          toggle.textContent = open ? "▶" : "▼";
        });
      }
      return wrapper;
    }

    nodes.forEach(node => container.appendChild(buildTreeNodeEl(node, 0)));
    return totalNodes;
  }

  function updateCheckSelectedChip(type) {
    const prefix = type === "req" ? "req" : "design";
    const checks = $$(`#${prefix}-category-list .req-item-check`);
    const selected = checks.filter(c => c.checked).length;
    setText(`${prefix}-selected-chip`, `已选 ${selected} 条`);
    const btn = document.getElementById(type === "req" ? "start-consistency-check" : "start-design-check");
    if (btn) btn.disabled = selected === 0;
  }

  // ─── 需求一致性校验 ─────────────────────────────────────────────────────────

  async function runConsistencyCheck() {
    // 1. 收集已勾选的需求条目（去重）
    const checkedIds = new Set();
    $$('#req-category-list .req-item-check').forEach(cb => {
      if (!cb.checked) return;
      // 优先用 checkbox 自身 dataset.id，否则向上找含 data-req-id 的行
      const id = cb.dataset.id || cb.closest('[data-req-id]')?.dataset.reqId;
      if (id) checkedIds.add(id);
    });
    if (!checkedIds.size) { alert("请先勾选至少一条需求条目"); return; }

    // 2. 获取源码目录
    const config = window.reviewConfig || {};
    const sourceDirs = config.sourceDirs || getPathValues("source-dir-list");

    // 3. 重置进度区域与结果区域
    const logEl = document.getElementById("req-log");
    const resultSection = document.getElementById("req-result-section");
    const resultList = document.getElementById("req-result-list");
    if (logEl) logEl.innerHTML = "";
    if (resultSection) resultSection.classList.add("is-hidden");
    if (resultList) resultList.innerHTML = "";

    // 清除树中旧校验标记
    $$('#req-category-list [data-req-id]').forEach(row => {
      row.querySelector(".req-check-badge")?.remove();
    });

    const btn = document.getElementById("start-consistency-check");
    if (btn) btn.disabled = true;
    setAgentCardState("agent-req-check", "agent-req-check-tag", "active");

    const ids = Array.from(checkedIds);
    const total = ids.length;
    let done = 0, implemented = 0, partial = 0, notImpl = 0, errors = 0;
    const issues = []; // 问题单条目：{id, title, status, comment, suggestion}

    const setCheckProgress = (pct, label) => {
      setText("req-progress-label", label);
      setText("req-progress-value", `${pct}%`);
      const fill = document.getElementById("req-progress-fill");
      if (fill) fill.style.width = `${pct}%`;
    };

    // 4. 逐条校验
    for (let i = 0; i < ids.length; i++) {
      const reqId = ids[i];
      const item = parsedReqItems[reqId] || { id: reqId, title: reqId, description: "" };
      const basePct = Math.round((i / total) * 100);
      setCheckProgress(basePct, `校验中 ${i + 1}/${total}：${item.id} ${item.title}`);
      appendLog(logEl, `\n[${i + 1}/${total}] ${item.id}  ${item.title}`);

      // 找到树中对应行（用于写回结果）
      const treeRow = document.querySelector(`#req-category-list [data-req-id="${reqId}"]`);
      let tokenLine = null;

      try {
        await fetchSSE(
          "/api/agents/check-requirement/stream",
          { req_id: item.id, req_title: item.title, req_description: item.description, source_dirs: sourceDirs },
          (event) => {
            switch (event.type) {
              case "progress":
                setCheckProgress(scalePct(event.pct ?? 50), `文档 ${i + 1}/${files.length}：${event.message}`);
                appendLog(logContainer, `  ${event.message}`);
                tokenLine = null;
                break;

              case "token": {
                // token 流：在日志中追加到当前行而非新行
                if (!tokenLine) {
                  tokenLine = document.createElement("div");
                  tokenLine.className = "log-token-stream";
                  if (logContainer) logContainer.appendChild(tokenLine);
                  const pipelineLog = document.getElementById("pipeline-log");
                  if (pipelineLog) {
                    const pl = document.createElement("div");
                    pl.className = "log-token-stream";
                    pipelineLog.appendChild(pl);
                    tokenLine._mirror = pl;
                  }
                }
                const text = event.delta || "";
                tokenLine.textContent = (tokenLine.textContent || "") + text;
                if (tokenLine._mirror) tokenLine._mirror.textContent = tokenLine.textContent;
                if (logContainer) logContainer.scrollTop = logContainer.scrollHeight;
                const pl = document.getElementById("pipeline-log");
                if (pl) pl.scrollTop = pl.scrollHeight;
                break;
              }

              case "result":
                tokenLine = null;
                if (event.nodes) {
                  event.nodes.forEach(n => allNodes.push(n));
                  const countAll = (ns) => ns.reduce((s, n) => s + 1 + countAll(n.children || []), 0);
                  appendLog(logContainer, `  ✓ 解析到 ${countAll(event.nodes)} 个章节`);
                } else {
                  (event.categories || []).forEach(cat => allNodes.push(cat));
                  const count = (event.categories || []).reduce((s, c) => s + (c.items || []).length, 0);
                  appendLog(logContainer, `  ✓ 提取到 ${count} 个条目`);
                }
                break;

              case "error":
                tokenLine = null;
                errors++;
                appendLog(logContainer, `  ✗ ${event.message}`);
                break;

              default:
                break;
            }
          }
        );
      } catch (err) {
        errors++;
        appendLog(logContainer, `  ✗ 请求失败：${err.message}`);
      }
    }

    // 5. 完成
    setCheckProgress(100, `校验完成：共 ${total} 条`);
    setAgentCardState("agent-req-check", "agent-req-check-tag", errors && !done ? "error" : "done");
    if (btn) btn.disabled = false;
    appendLog(logEl, `\n✅ 全部校验完成：已实现 ${implemented}  部分实现 ${partial}  未实现 ${notImpl}${errors ? "  错误 " + errors : ""}`);

    // 6. 渲染校验结果区域
    _renderCheckResult(total, implemented, partial, notImpl, issues);
  }

  function _renderCheckResult(total, implemented, partial, notImpl, issues) {
    const resultSection = document.getElementById("req-result-section");
    const resultList = document.getElementById("req-result-list");
    if (!resultSection) return;

    // 统计摘要
    setText("req-result-summary-text",
      `共校验 ${total} 条需求：已实现 ${implemented} 条，部分实现 ${partial} 条，未实现 ${notImpl} 条`);

    // 统计徽章
    const statsEl = document.getElementById("req-result-stats");
    if (statsEl) {
      statsEl.innerHTML = `
        <span class="stat-chip chk-ok">\u2714 已实现 ${implemented}</span>
        <span class="stat-chip chk-partial">\u25cf 部分实现 ${partial}</span>
        <span class="stat-chip chk-fail">\u2718 未实现 ${notImpl}</span>`;
    }

    // 问题单列表
    if (resultList) {
      resultList.innerHTML = "";
      if (!issues.length) {
        resultList.innerHTML = '<p class="doc-empty-hint" style="margin:16px 0">🎉 所有校验需求均已实现，无需整改</p>';
      } else {
        // 导出按钮
        const exportBar = document.createElement("div");
        exportBar.className = "action-bar mb-12";
        const exportBtn = document.createElement("button");
        exportBtn.className = "btn-secondary";
        exportBtn.type = "button";
        exportBtn.innerHTML = '<i class="fa-solid fa-file-arrow-down"></i> 导出问题单 CSV';
        exportBtn.onclick = () => _exportIssuesCsv(issues);
        exportBar.appendChild(exportBtn);
        resultList.appendChild(exportBar);

        issues.forEach((issue, idx) => {
          const card = document.createElement("div");
          card.className = `issue-card issue-${issue.status === "部分实现" ? "partial" : "fail"}`;
          card.innerHTML = `
            <div class="issue-header">
              <span class="issue-idx">#${idx + 1}</span>
              <span class="issue-id">${issue.id}</span>
              <span class="issue-title">${issue.title}</span>
              <span class="issue-status chk-${issue.status === "部分实现" ? "partial" : "fail"}">${issue.status}</span>
            </div>
            <div class="issue-comment">${issue.comment || ""}</div>
            ${issue.suggestion ? `<div class="issue-suggestion"><strong>建议：</strong>${issue.suggestion}</div>` : ""}`;
          resultList.appendChild(card);
        });
      }
    }

    resultSection.classList.remove("is-hidden");
    resultSection.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function _exportIssuesCsv(issues) {
    const header = "序号,需求ID,需求标题,校验状态,说明,改进建议";
    const rows = issues.map((iss, i) =>
      [i + 1, iss.id, iss.title, iss.status,
       (iss.comment || "").replace(/"/g, "\"\""),
       (iss.suggestion || "").replace(/"/g, "\"\"")
      ].map(v => `"${v}"`).join(",")
    );
    const csv = "\uFEFF" + [header, ...rows].join("\n"); // BOM for Excel
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `需求校验问题单_${new Date().toLocaleDateString("zh-CN").replace(/\//g, "")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function getReqStatusMeta(status) {
    switch (status) {
      case "implemented":
        return { label: "已实现", chipClass: "chk-ok", badgeClass: "implemented", cardClass: "implemented" };
      case "partial":
        return { label: "部分实现", chipClass: "chk-partial", badgeClass: "partial", cardClass: "partial" };
      case "not_found":
        return { label: "未实现", chipClass: "chk-fail", badgeClass: "not_found", cardClass: "not-found" };
      case "error":
        return { label: "错误", chipClass: "chk-error", badgeClass: "error", cardClass: "error" };
      default:
        return { label: status || "未知", chipClass: "chk-error", badgeClass: "error", cardClass: "error" };
    }
  }

  function getReqConfidenceLabel(confidence) {
    switch (confidence) {
      case "high":
        return "高";
      case "medium":
        return "中";
      case "low":
        return "低";
      default:
        return confidence || "-";
    }
  }

  function upsertReqCheckBadge(treeRow, status) {
    if (!treeRow) return;
    treeRow.querySelector(".req-check-badge")?.remove();
    const meta = getReqStatusMeta(status);
    const badge = document.createElement("span");
    badge.className = `req-check-badge ${meta.chipClass}`;
    badge.textContent = meta.label;
    treeRow.appendChild(badge);
  }

  function normalizeReqCheckResult(result, fallbackItem) {
    return {
      id: result.req_id || fallbackItem.id,
      title: result.title || fallbackItem.title,
      status: result.status || "error",
      confidence: result.confidence || "low",
      evidence: result.evidence || result.comment || "",
      source_files: Array.isArray(result.source_files) ? result.source_files : [],
      detail: result.detail || "",
      artifacts: result.artifacts || {},
      comment: result.evidence || result.comment || "",
    };
  }

  function buildReqCheckStats(results) {
    return results.reduce((stats, item) => {
      const key = item.status === "implemented" || item.status === "partial" || item.status === "not_found" || item.status === "error"
        ? item.status
        : "error";
      stats[key] += 1;
      return stats;
    }, { implemented: 0, partial: 0, not_found: 0, error: 0 });
  }

  async function runConsistencyCheck() {
    const checkedIds = new Set();
    $$('#req-category-list .req-item-check').forEach((cb) => {
      if (!cb.checked) return;
      const id = cb.dataset.id || cb.closest("[data-req-id]")?.dataset.reqId;
      if (id) checkedIds.add(id);
    });
    if (!checkedIds.size) {
      alert("请先勾选至少一条需求条目。");
      return;
    }

    const config = window.reviewConfig || {};
    const sourceDirs = (config.sourceDirs || getPathValues("source-dir-list")).filter(Boolean);
    if (!sourceDirs.length) {
      alert("请先配置源码目录。");
      return;
    }

    const pipelineLog = document.getElementById("pipeline-log");
    const resultSection = document.getElementById("req-result-section");
    const resultList = document.getElementById("req-result-list");
    if (pipelineLog) pipelineLog.innerHTML = "";
    if (resultSection) resultSection.classList.add("is-hidden");
    if (resultList) resultList.innerHTML = "";

    $$('#req-category-list [data-req-id]').forEach((row) => {
      row.querySelector(".req-check-badge")?.remove();
    });

    const btn = document.getElementById("start-consistency-check");
    if (btn) btn.disabled = true;
    setAgentCardState("agent-req-check", "agent-req-check-tag", "active");

    const ids = Array.from(checkedIds);
    const total = ids.length;
    const results = [];

    const setCheckProgress = (pct, label) => {
      const safePct = Math.max(0, Math.min(100, Math.round(pct)));
      setText("req-progress-label", label);
      setText("req-progress-value", `${safePct}%`);
      const fill = document.getElementById("req-progress-fill");
      if (fill) fill.style.width = `${safePct}%`;
    };

    for (let i = 0; i < ids.length; i++) {
      const reqId = ids[i];
      const item = parsedReqItems[reqId] || { id: reqId, title: reqId, description: "" };
      const treeRow = document.querySelector(`#req-category-list [data-req-id="${reqId}"]`);
      const baseStart = Math.round((i / total) * 100);
      const baseEnd = Math.round(((i + 1) / total) * 100);
      const scalePct = (localPct) => Math.round(baseStart + ((localPct || 0) / 100) * (baseEnd - baseStart));
      let resolvedResult = null;
      let requestError = "";

      setCheckProgress(baseStart, `需求 ${i + 1}/${total}：${item.id} ${item.title}`);
      appendLog(null, `\n[需求 ${i + 1}/${total}] ${item.id} ${item.title}`);

      try {
        await fetchSSE(
          "/api/agents/check-requirement/stream",
          {
            req_id: item.id,
            req_title: item.title,
            req_description: item.description,
            source_dirs: sourceDirs,
          },
          (event) => {
            switch (event.type) {
              case "progress":
                setCheckProgress(scalePct(event.pct ?? 0), `需求 ${i + 1}/${total}：${event.message || item.title}`);
                if (event.message) appendLog(null, `  ${event.message}`);
                break;
              case "log":
                if (event.message) appendLog(null, `  ${event.message}`);
                break;
              case "result":
                resolvedResult = normalizeReqCheckResult(event, item);
                upsertReqCheckBadge(treeRow, resolvedResult.status);
                appendLog(
                  null,
                  `  结果：${getReqStatusMeta(resolvedResult.status).label}，置信度 ${getReqConfidenceLabel(resolvedResult.confidence)}`
                );
                break;
              case "error":
                requestError = event.message || "校验失败";
                appendLog(null, `  错误：${requestError}`);
                break;
              default:
                break;
            }
          }
        );
      } catch (err) {
        requestError = err.message || String(err);
        appendLog(null, `  错误：${requestError}`);
      }

      if (!resolvedResult) {
        resolvedResult = normalizeReqCheckResult(
          {
            req_id: item.id,
            title: item.title,
            status: "error",
            confidence: "low",
            evidence: requestError || "未返回结构化校验结果。",
            source_files: [],
            detail: requestError || "请求结束前未收到 result 事件。",
            artifacts: {},
          },
          item
        );
        upsertReqCheckBadge(treeRow, resolvedResult.status);
      }

      results.push(resolvedResult);
      setCheckProgress(baseEnd, `需求 ${i + 1}/${total} 已完成：${item.id}`);
    }

    const stats = buildReqCheckStats(results);
    const onlyErrors = results.length > 0 && results.every((item) => item.status === "error");
    setCheckProgress(100, `校验完成：共 ${total} 条需求`);
    setAgentCardState("agent-req-check", "agent-req-check-tag", onlyErrors ? "error" : "done");
    if (btn) btn.disabled = false;
    appendLog(
      null,
      `\n全部校验完成：已实现 ${stats.implemented}，部分实现 ${stats.partial}，未实现 ${stats.not_found}${stats.error ? `，错误 ${stats.error}` : ""}`
    );

    _renderCheckResult(results);
  }

  function _renderCheckResult(results) {
    const resultSection = document.getElementById("req-result-section");
    const resultList = document.getElementById("req-result-list");
    if (!resultSection || !resultList) return;

    const stats = buildReqCheckStats(results);
    setText(
      "req-result-summary-text",
      `共校验 ${results.length} 条需求：已实现 ${stats.implemented}，部分实现 ${stats.partial}，未实现 ${stats.not_found}${stats.error ? `，错误 ${stats.error}` : ""}`
    );

    const statsEl = document.getElementById("req-result-stats");
    if (statsEl) {
      statsEl.innerHTML = `
        <span class="stat-chip chk-ok">✔ 已实现 ${stats.implemented}</span>
        <span class="stat-chip chk-partial">● 部分实现 ${stats.partial}</span>
        <span class="stat-chip chk-fail">✘ 未实现 ${stats.not_found}</span>
        <span class="stat-chip chk-error">! 错误 ${stats.error}</span>`;
    }

    resultList.innerHTML = "";
    if (!results.length) {
      resultList.innerHTML = '<p class="doc-empty-hint" style="margin:16px 0">暂无校验结果。</p>';
      resultSection.classList.remove("is-hidden");
      return;
    }

    const exportBar = document.createElement("div");
    exportBar.className = "action-bar mb-12";
    const exportBtn = document.createElement("button");
    exportBtn.className = "btn-secondary";
    exportBtn.type = "button";
    exportBtn.innerHTML = '<i class="fa-solid fa-file-arrow-down"></i> 导出校验结果 CSV';
    exportBtn.onclick = () => _exportIssuesCsv(results);
    exportBar.appendChild(exportBtn);
    resultList.appendChild(exportBar);

    results.forEach((result) => {
      const meta = getReqStatusMeta(result.status);
      const card = document.createElement("div");
      card.className = `req-result-card ${meta.cardClass}`;

      const header = document.createElement("div");
      header.className = "req-result-header";
      header.innerHTML = `
        <span class="req-result-id">${result.id}</span>
        <span class="req-result-status ${meta.badgeClass}">${meta.label}</span>
        <span class="req-result-confidence">置信度：${getReqConfidenceLabel(result.confidence)}</span>`;
      card.appendChild(header);

      const title = document.createElement("div");
      title.className = "req-result-title";
      title.textContent = result.title || "-";
      card.appendChild(title);

      const evidence = document.createElement("div");
      evidence.className = "req-result-evidence";
      evidence.textContent = result.evidence || "无证据摘要";
      card.appendChild(evidence);

      if (result.source_files?.length) {
        const files = document.createElement("div");
        files.className = "req-result-files";
        result.source_files.forEach((path) => {
          const tag = document.createElement("span");
          tag.className = "req-result-file-tag";
          tag.textContent = path;
          files.appendChild(tag);
        });
        card.appendChild(files);
      }

      if (result.artifacts?.markdown_url || result.artifacts?.csv_url) {
        const artifacts = document.createElement("div");
        artifacts.className = "req-result-artifacts";
        if (result.artifacts.markdown_url) {
          const mdLink = document.createElement("a");
          mdLink.className = "req-result-link";
          mdLink.href = result.artifacts.markdown_url;
          mdLink.target = "_blank";
          mdLink.rel = "noreferrer";
          mdLink.textContent = "查看 Markdown 产物";
          artifacts.appendChild(mdLink);
        }
        if (result.artifacts.csv_url) {
          const csvLink = document.createElement("a");
          csvLink.className = "req-result-link";
          csvLink.href = result.artifacts.csv_url;
          csvLink.target = "_blank";
          csvLink.rel = "noreferrer";
          csvLink.textContent = "查看 CSV 汇总";
          artifacts.appendChild(csvLink);
        }
        card.appendChild(artifacts);
      }

      const detail = document.createElement("div");
      detail.className = "req-result-detail";
      detail.textContent = result.detail || "无详细分析。";
      card.appendChild(detail);

      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "req-result-toggle";
      toggle.textContent = "展开详情";
      toggle.addEventListener("click", () => {
        const expanded = card.classList.toggle("expanded");
        toggle.textContent = expanded ? "收起详情" : "展开详情";
      });
      card.appendChild(toggle);

      resultList.appendChild(card);
    });

    resultSection.classList.remove("is-hidden");
    resultSection.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function _exportIssuesCsv(results) {
    const header = "序号,需求ID,需求标题,校验状态,置信度,证据摘要,关联文件,详细分析,Markdown路径,CSV路径";
    const rows = results.map((result, index) =>
      [
        index + 1,
        result.id,
        result.title,
        getReqStatusMeta(result.status).label,
        getReqConfidenceLabel(result.confidence),
        result.evidence || "",
        (result.source_files || []).join(" | "),
        result.detail || "",
        result.artifacts?.markdown_path || "",
        result.artifacts?.csv_path || "",
      ].map((value) => `"${String(value).replace(/"/g, "\"\"")}"`).join(",")
    );
    const csv = "\uFEFF" + [header, ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `需求一致性校验_${new Date().toLocaleDateString("zh-CN").replace(/\//g, "")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function runParseAgent(type) {
    const files = docFiles[type];
    const apiPath = type === "req" ? "/api/agents/parse-requirements/stream" : "/api/agents/parse-design/stream";
    const progressCardId = type === "req" ? null : "design-parse-progress-card";
    const labelId = type === "req" ? "req-parse-label" : "design-parse-label";
    const fillId = type === "req" ? "req-parse-fill" : "design-parse-fill";
    const valueId = type === "req" ? "req-parse-value" : "design-parse-value";
    const logId = type === "req" ? "req-parse-log" : "design-parse-log";
    const itemsSectionId = type === "req" ? "req-items-section" : "design-items-section";
    const totalInfoId = type === "req" ? "req-total-info" : "design-total-info";
    const categoryListId = type === "req" ? "req-category-list" : "design-category-list";
    const agentCardId = type === "req" ? "agent-req-parse" : "agent-design-desc";
    const agentTagId = type === "req" ? "agent-req-parse-tag" : "agent-design-desc-tag";
    const btnId = type === "req" ? "btn-parse-req" : "btn-parse-design";

    if (!files.length) {
      alert(type === "req" ? "请先在参数配置页添加需求文档" : "请先在参数配置页添加设计文档");
      return;
    }

    // 显示进度卡，清空日志
    const progressCard = progressCardId ? document.getElementById(progressCardId) : null;
    if (progressCard) progressCard.classList.remove("is-hidden");
    const logContainer = document.getElementById(logId);
    if (logContainer) logContainer.innerHTML = "";
    document.getElementById(itemsSectionId)?.classList.add("is-hidden");
    document.getElementById(btnId).disabled = true;
    setAgentCardState(agentCardId, agentTagId, "active");

    const allNodes = [];
    let errors = 0;

    // 找到当前 token 显示行
    let tokenLine = null;

    const setProgress = (pct, label) => {
      setText(labelId, label);
      setText(valueId, `${pct}%`);
      const fill = document.getElementById(fillId);
      if (fill) fill.style.width = `${pct}%`;
    };

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      // 每个文件的基础进度偏移
      const baseStart = Math.round((i / files.length) * 100);
      const baseEnd = Math.round(((i + 1) / files.length) * 100);
      const scalePct = (localPct) => Math.round(baseStart + (localPct / 100) * (baseEnd - baseStart));

      setProgress(baseStart, `文档 ${i + 1}/${files.length}：${file.name}`);
      appendLog(logContainer, `\n[文档 ${i + 1}/${files.length}] ${file.name}`);

      try {
        const b64 = await fileToBase64(file);
        tokenLine = null; // 每个文件重置 token 显示行

        await fetchSSE(
          apiPath,
          { filename: file.name, content_b64: b64 },
          (event) => {
            switch (event.type) {
              case "progress":
                setProgress(scalePct(event.pct ?? 50), `文档 ${i + 1}/${files.length}：${event.message}`);
                appendLog(logContainer, `  ${event.message}`);
                tokenLine = null;
                break;

              case "token": {
                // token 流：在日志中追加到当前行而非新行
                if (!tokenLine) {
                  tokenLine = document.createElement("div");
                  tokenLine.className = "log-token-stream";
                  if (logContainer) logContainer.appendChild(tokenLine);
                  const pipelineLog = document.getElementById("pipeline-log");
                  if (pipelineLog) {
                    const pl = document.createElement("div");
                    pl.className = "log-token-stream";
                    pipelineLog.appendChild(pl);
                    tokenLine._mirror = pl;
                  }
                }
                const text = event.delta || "";
                tokenLine.textContent = (tokenLine.textContent || "") + text;
                if (tokenLine._mirror) tokenLine._mirror.textContent = tokenLine.textContent;
                if (logContainer) logContainer.scrollTop = logContainer.scrollHeight;
                const pl = document.getElementById("pipeline-log");
                if (pl) pl.scrollTop = pl.scrollHeight;
                break;
              }

              case "result":
                tokenLine = null;
                if (event.nodes) {
                  event.nodes.forEach(n => allNodes.push(n));
                  const countAll = (ns) => ns.reduce((s, n) => s + 1 + countAll(n.children || []), 0);
                  appendLog(logContainer, `  ✓ 解析到 ${countAll(event.nodes)} 个章节`);
                } else {
                  (event.categories || []).forEach(cat => allNodes.push(cat));
                  const count = (event.categories || []).reduce((s, c) => s + (c.items || []).length, 0);
                  appendLog(logContainer, `  ✓ 提取到 ${count} 个条目`);
                }
                break;

              case "error":
                tokenLine = null;
                errors++;
                appendLog(logContainer, `  ✗ ${event.message}`);
                break;

              default:
                break;
            }
          }
        );
      } catch (err) {
        errors++;
        appendLog(logContainer, `  ✗ 请求失败：${err.message}`);
      }
    }

    // 全部完成
    const doneLabel = errors ? `解析完成（${errors} 个文档出错）` : "解析完成";
    setProgress(100, doneLabel);
    setAgentCardState(agentCardId, agentTagId, errors && !allNodes.length ? "error" : "done");
    document.getElementById(btnId).disabled = false;

    if (allNodes.length) {
      const total = renderDocCheckTree(categoryListId, allNodes, type);
      const isTree = allNodes[0] && "children" in allNodes[0];
      setText(totalInfoId, isTree ? `共 ${total} 个章节` : `共解析出 ${total} 个条目`);
      document.getElementById(itemsSectionId)?.classList.remove("is-hidden");
      updateCheckSelectedChip(type);
      const msg = isTree
        ? `\n✅ 解析完成，共 ${total} 个章节，请勾选含需求章节后开始校验`
        : `\n✅ 解析完成，共 ${total} 个条目，请勾选后开始校验`;
      appendLog(logContainer, msg);
    } else {
      appendLog(logContainer, "\n⚠️ 未提取到任何条目，请检查文档格式或大模型配置");
    }
  }

  function getPathValues(listId) {
    return $$(`#${listId} .path-input`).map((input) => input.value.trim()).filter(Boolean);
  }

  function updateConfigSummary() {
    const sourceCount = getPathValues("source-dir-list").length;

    setText("source-count", `${sourceCount} 项`);
  }

  function updateReportLinks() {
    const reportUrl = latestMergedResult?.artifacts?.report_url || latestMergedResult?.artifacts?.unified_html_url || "";
    const xmlUrl = "";

    setLinkState("open-report-link", reportUrl, Boolean(reportUrl));
    setLinkState("open-report-link-2", reportUrl, Boolean(reportUrl));
    setLinkState("download-xml-link", xmlUrl, Boolean(xmlUrl));
    setLinkState("download-xml-link-2", xmlUrl, Boolean(xmlUrl));
  }

  function updateAnalysisSummary() {
    const importedCount = latestImportedReports.length;
    const hasExpCheck = Boolean(latestExperienceCheckPath);
    const totalIssues = latestMergedResult?.unified_report?.total_issues;

    const parts = [];
    if (importedCount) parts.push(`${importedCount} 份商业报告`);
    if (hasExpCheck) parts.push("经验库检查结果");

    setText("analysis-status", parts.length ? `已导入：${parts.join(" + ")}` : "未开始");
    setText(
      "report-status",
      latestMergedResult
        ? `已合并${Number.isFinite(totalIssues) ? `（${totalIssues} 条）` : ""}`
        : "等待合并",
    );
    setText("filter-status", latestMergedResult?.artifacts?.unified_json_path ? "可进行智能研判" : "等待统一报告");
  }

  function createCell(row, text) {
    const cell = document.createElement("td");
    cell.textContent = text || "-";
    row.appendChild(cell);
  }

  function renderUnifiedReport() {
    const report = latestMergedResult?.unified_report;
    const summaryPanel = document.getElementById("unified-summary-panel");
    const issuesPanel = document.getElementById("unified-issues-panel");
    const summaryBody = document.getElementById("unified-tool-summary-body");
    const issuesBody = document.getElementById("unified-issues-body");

    if (!summaryPanel || !issuesPanel || !summaryBody || !issuesBody) return;
    summaryBody.innerHTML = "";
    issuesBody.innerHTML = "";

    if (!report?.tools) {
      summaryPanel.classList.add("is-hidden");
      issuesPanel.classList.add("is-hidden");
      setText("unified-summary-meta", "等待生成");
      setText("unified-issues-meta", "等待生成");
      return;
    }

    Object.entries(report.tools).forEach(([toolName, count]) => {
      const row = document.createElement("tr");
      createCell(row, toolName);
      createCell(row, String(count));
      createCell(row, `${toolName} 输出已归一化。`);
      summaryBody.appendChild(row);
    });

    (report.issues || []).forEach((issue) => {
      const row = document.createElement("tr");
      createCell(row, issue.tool);
      createCell(row, issue.severity);
      createCell(row, issue.rule_id);
      createCell(row, `${issue.file || "-"}:${issue.line || 0}:${issue.column || 0}`);
      createCell(row, issue.category);
      createCell(row, issue.message);
      issuesBody.appendChild(row);
    });

    setText("unified-summary-meta", `共 ${report.total_issues || 0} 条`);
    setText("unified-issues-meta", `显示 ${report.issues?.length || 0} 条`);
    summaryPanel.classList.remove("is-hidden");
    issuesPanel.classList.remove("is-hidden");
  }

  function renderIssueSummaryFromReport(reportPayload) {
    const panel = document.getElementById("issue-summary-panel");
    const body = document.getElementById("issue-summary-body");
    if (!panel || !body) return;

    body.innerHTML = "";
    const issues = reportPayload?.issues || [];
    if (!issues.length) {
      panel.classList.add("is-hidden");
      setText("issue-summary-meta", "等待生成");
      return;
    }

    const groups = new Map();
    issues.forEach((issue) => {
      const key = `${issue.tool}::${issue.rule_id}::${issue.severity}::${issue.cwe || ""}`;
      const current = groups.get(key) || {
        defectId: `${issue.tool}/${issue.rule_id}`,
        severity: issue.severity || "-",
        count: 0,
        cwe: issue.cwe || "-",
        message: issue.message || "-",
      };
      current.count += 1;
      groups.set(key, current);
    });

    Array.from(groups.values())
      .sort((left, right) => right.count - left.count)
      .slice(0, 100)
      .forEach((item) => {
        const row = document.createElement("tr");
        createCell(row, item.defectId);
        createCell(row, item.severity);
        createCell(row, String(item.count));
        createCell(row, item.cwe);
        createCell(row, item.message);
        body.appendChild(row);
      });

    setText("issue-summary-meta", `已汇总 ${groups.size} 条规则组`);
    panel.classList.remove("is-hidden");
  }

  function renderCommercialImports() {
    const list = document.getElementById("commercial-import-list");
    if (!list) return;
    list.innerHTML = "";
    if (latestImportedReports.length) {
      latestImportedReports.forEach((item, idx) => {
        const li = document.createElement("li");
        li.className = "scan-report-item";
        const info = document.createElement("span");
        info.className = "scan-report-info";
        info.textContent = item.tool;
        const path = document.createElement("span");
        path.className = "scan-report-path";
        path.textContent = item.normalizedJsonPath;
        const del = document.createElement("button");
        del.className = "btn-icon scan-report-del";
        del.title = "删除";
        del.innerHTML = "<i class='fa-solid fa-xmark'></i>";
        del.onclick = () => {
          latestImportedReports.splice(idx, 1);
          renderCommercialImports();
          updateAnalysisSummary();
        };
        li.appendChild(info);
        li.appendChild(path);
        li.appendChild(del);
        list.appendChild(li);
      });
    }
  }

  // ─── 经验库管理 ─────────────────────────────────────────────────────────────

  async function loadExperienceLibrary() {
    try {
      const response = await fetch("/api/experience-library");
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      const entries = data.entries || [];
      renderExperienceLibrary(entries);
      setText("library-count-chip", `${entries.length} 条`);
      populateLibrarySelects(entries);
    } catch (error) {
      console.error("加载经验库失败:", error.message);
    }
  }

  /**
   * 从经验库条目中提取所有不重复的领域(domain)和严重度(severity)，
   * 动态填充参数配置页的"经验库类别"和"经验库严重度"多选框。
   * 保留用户已选状态。
   */
  function populateLibrarySelects(entries) {
    const catSel  = document.getElementById("library-category-select");
    const sevSel  = document.getElementById("library-severity-select");
    if (!catSel || !sevSel) return;

    // 收集唯一值（保序）
    const domains   = [...new Set(entries.map(e => (e.domain || "").trim()).filter(Boolean))].sort();
    const severities = [...new Set(entries.map(e => (e.severity || "").trim()).filter(Boolean))].sort();

    // 严重度显示文本映射
    const SEV_LABEL = {
      error:       "错误 (Error)",
      warning:     "警告 (Warning)",
      style:       "风格 (Style)",
      performance: "性能 (Performance)",
      portability: "移植性 (Portability)",
      information: "提示 (Information)",
      medium:      "中 (Medium)",
      high:        "高 (High)",
      low:         "低 (Low)",
      info:        "提示 (Info)",
    };

    function rebuildSelect(sel, values, labelFn) {
      const selectedBefore = new Set(Array.from(sel.selectedOptions).map(o => o.value));
      sel.innerHTML = "";
      values.forEach(v => {
        const opt = document.createElement("option");
        opt.value = v;
        opt.textContent = labelFn(v);
        if (selectedBefore.has(v)) opt.selected = true;
        sel.appendChild(opt);
      });
    }

    rebuildSelect(catSel, domains, v => v);
    rebuildSelect(sevSel, severities, v => SEV_LABEL[v] || v);

    // 同步更新 tags UI
    renderMultiSelectTags("library-category-select", "library-category-tags");
    renderMultiSelectTags("library-severity-select", "library-severity-tags");
  }

  function renderExperienceLibrary(entries) {
    const tbody = document.getElementById("library-table-body");
    if (!tbody) return;
    tbody.innerHTML = "";

    if (!entries.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 7;
      cell.className = "empty-hint";
      cell.textContent = '暂无经验条目，点击"新增条目"添加';
      row.appendChild(cell);
      tbody.appendChild(row);
      return;
    }

    entries.forEach((entry) => {
      const row = document.createElement("tr");
      createCell(row, entry.title);

      const descCell = document.createElement("td");
      descCell.textContent = entry.description || "-";
      descCell.style.cssText = "max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
      descCell.title = entry.description || "";
      row.appendChild(descCell);

      createCell(row, entry.category);
      createCell(row, entry.domain || "-");
      createCell(row, entry.severity);

      const suggCell = document.createElement("td");
      suggCell.textContent = entry.suggestion || "-";
      suggCell.style.cssText = "max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
      suggCell.title = entry.suggestion || "";
      row.appendChild(suggCell);

      const actCell = document.createElement("td");
      actCell.innerHTML = `
        <button class="btn-text" data-action="edit-entry" data-entry-id="${entry.id}">
          <i class="fa-solid fa-pen"></i> 编辑
        </button>
        <button class="btn-text danger" data-action="delete-entry" data-entry-id="${entry.id}">
          <i class="fa-solid fa-trash"></i> 删除
        </button>`;
      row.appendChild(actCell);
      tbody.appendChild(row);
    });

    setText("library-count-chip", `${entries.length} 条`);
  }

  function showEntryForm(isEdit = false, entry = null) {
    const section = document.getElementById("add-entry-section");
    const titleEl = document.getElementById("entry-form-title");
    if (!section) return;

    editingEntryId = isEdit && entry ? entry.id : null;
    if (titleEl) {
      titleEl.innerHTML = isEdit
        ? '<i class="fa-solid fa-pen-to-square"></i> 编辑经验条目'
        : '<i class="fa-solid fa-pen-to-square"></i> 新增经验条目';
    }

    document.getElementById("entry-title").value = entry?.title || "";
    document.getElementById("entry-category").value = entry?.category || "";
    document.getElementById("entry-domain").value = entry?.domain || "";
    document.getElementById("entry-severity").value = entry?.severity || "medium";
    document.getElementById("entry-description").value = entry?.description || "";
    document.getElementById("entry-check-pattern").value = entry?.check_pattern || "";
    document.getElementById("entry-suggestion").value = entry?.suggestion || "";

    section.classList.remove("is-hidden");
    document.getElementById("entry-title")?.focus();
  }

  function hideEntryForm() {
    document.getElementById("add-entry-section")?.classList.add("is-hidden");
    editingEntryId = null;
  }

  async function saveExperienceEntry() {
    const title = document.getElementById("entry-title")?.value?.trim() || "";
    if (!title) {
      alert("标题不能为空");
      return;
    }

    const payload = {
      title,
      category: document.getElementById("entry-category")?.value?.trim() || "",
      domain: document.getElementById("entry-domain")?.value?.trim() || "",
      severity: document.getElementById("entry-severity")?.value || "medium",
      description: document.getElementById("entry-description")?.value?.trim() || "",
      check_pattern: document.getElementById("entry-check-pattern")?.value?.trim() || "",
      suggestion: document.getElementById("entry-suggestion")?.value?.trim() || "",
    };

    const isEdit = Boolean(editingEntryId);
    const url = isEdit ? `/api/experience-library/${editingEntryId}` : "/api/experience-library";
    const method = isEdit ? "PUT" : "POST";

    try {
      const response = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      hideEntryForm();
      await loadExperienceLibrary();
    } catch (error) {
      alert(`保存失败：${error.message}`);
    }
  }

  async function deleteExperienceEntry(entryId) {
    if (!confirm("确认删除该经验条目？")) return;
    try {
      const response = await fetch(`/api/experience-library/${entryId}`, { method: "DELETE" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      await loadExperienceLibrary();
    } catch (error) {
      alert(`删除失败：${error.message}`);
    }
  }

  // ─── 经验库检查 ──────────────────────────────────────────────────────────────

  async function runExperienceCheck() {
    const logContainer = document.getElementById("experience-log");
    const button = document.getElementById("run-experience-check");
    const fill = document.getElementById("experience-progress-fill");
    const chip = document.getElementById("experience-check-chip");
    const card = document.getElementById("agent-exp-check");

    const sourceDirs = getPathValues("source-dir-list");
    const seenLogLines = new Set();
    const appendExperienceLog = (line) => {
      if (!line || seenLogLines.has(line)) return;
      seenLogLines.add(line);
      appendLogLine(logContainer, line);
    };
    if (!sourceDirs.length) {
      if (chip) { chip.textContent = "请先配置源码目录"; chip.className = "agent-status-tag error"; }
      return;
    }

    if (logContainer) logContainer.innerHTML = "";
    if (chip) { chip.textContent = "校验中"; chip.className = "agent-status-tag running"; }
    if (card) { card.classList.remove("done", "error"); card.classList.add("active"); }
    setText("experience-progress-label", "校验进度：服务端执行中");
    setText("experience-progress-value", "5%");
    if (fill) fill.style.width = "5%";
    if (button) button.disabled = true;
    appendExperienceLog("已提交校验请求，服务端正在逐文件调用模型，完成前按钮会保持禁用。");
    console.info("[experience-check] request start", {
      sourceDirs,
      startedAt: new Date().toISOString(),
    });

    // 隐藏旧结果
    const resultPanel = document.getElementById("experience-result-panel");
    if (resultPanel) resultPanel.classList.add("is-hidden");

    try {
      const requestStartedAt = performance.now();
      let result = null;
      let streamError = null;

      await fetchSSE("/api/experience-library/check/stream", { source_dirs: sourceDirs }, (event) => {
        console.info("[experience-check] stream event", event);
        if (event.type === "log") {
          if (event.message) appendExperienceLog(event.message);
          return;
        }

        if (event.type === "progress") {
          if (event.message) appendExperienceLog(event.message);
          const pct = Math.max(5, Math.min(95, Number(event.pct) || 5));
          const checked = Number(event.checked) || 0;
          const total = Number(event.total) || 0;
          setText(
            "experience-progress-label",
            total > 0 ? `校验进度：${checked}/${total}` : "校验进度：服务端执行中"
          );
          setText("experience-progress-value", `${pct}%`);
          if (fill) fill.style.width = `${pct}%`;
          return;
        }

        if (event.type === "result") {
          result = event;
          return;
        }

        if (event.type === "error") {
          streamError = new Error(event.message || "检查失败");
        }
      });

      console.info("[experience-check] stream completed", {
        elapsedMs: Math.round(performance.now() - requestStartedAt),
      });

      if (streamError) throw streamError;
      if (!result || result.status !== "ok") throw new Error("检查失败");

      console.info("[experience-check] payload", result);

      latestExperienceCheckPath = result.artifacts?.normalized_json_path || "";
      if (latestExperienceCheckPath && !latestImportedReports.some(r => r.normalizedJsonPath === latestExperienceCheckPath)) {
        latestImportedReports.push({
          tool: "experience_check",
          issueCount: result.summary?.issue_count || 0,
          normalizedJsonPath: latestExperienceCheckPath,
        });
        renderCommercialImports();
      }

      const issueCount = result.summary?.issue_count || 0;
      setText("experience-progress-label", "校验进度：校验完成");
      setText("experience-progress-value", "100%");
      if (fill) fill.style.width = "100%";
      if (chip) { chip.textContent = `完成 · ${issueCount} 条问题`; chip.className = "agent-status-tag done"; }
      if (card) { card.classList.remove("active", "error"); card.classList.add("done"); }

      (result.logs || []).forEach((line) => appendExperienceLog(line));
      renderExperienceCheckResult(result.issues || []);
      updateAnalysisSummary();
    } catch (error) {
      console.error("[experience-check] failed", error);
      setText("experience-progress-label", "校验进度：校验失败");
      setText("experience-progress-value", "0%");
      if (fill) fill.style.width = "0%";
      if (chip) { chip.textContent = "失败"; chip.className = "agent-status-tag error"; }
      if (card) { card.classList.remove("active", "done"); card.classList.add("error"); }
      appendExperienceLog(`错误：${error.message}`);
    } finally {
      console.info("[experience-check] request end", {
        finishedAt: new Date().toISOString(),
      });
      if (button) button.disabled = false;
    }
  }

  function renderExperienceCheckResult(issues) {
    const panel = document.getElementById("experience-result-panel");
    const body = document.getElementById("experience-result-body");
    if (!panel || !body) return;

    body.innerHTML = "";
    if (!issues.length) {
      body.innerHTML = '<p class="exp-empty-hint"><i class="fa-solid fa-circle-check" style="color:#34d399"></i> 未发现与经验库条目不符的代码写法</p>';
      setText("experience-result-meta", "共 0 条问题");
      panel.classList.remove("is-hidden");
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }

    // 按 rule_id（条目标题）分组
    const groups = {};
    issues.forEach((issue) => {
      const key = issue.rule_id || issue.tool || "未知条目";
      if (!groups[key]) groups[key] = { severity: issue.severity || "warning", items: [] };
      groups[key].items.push(issue);
    });

    const sevOrder = { error: 0, warning: 1, style: 2, performance: 3, portability: 4, information: 5 };
    const sevLabel = { error: "错误", warning: "警告", style: "风格", performance: "性能", portability: "移植性", information: "提示" };
    const sevClass = { error: "sev-error", warning: "sev-warning", style: "sev-style", performance: "sev-perf", portability: "sev-port", information: "sev-info" };

    Object.entries(groups)
      .sort(([, a], [, b]) => (sevOrder[a.severity] ?? 9) - (sevOrder[b.severity] ?? 9))
      .forEach(([entryTitle, group]) => {
        const sev = group.severity;
        const label = sevLabel[sev] || sev;
        const cls = sevClass[sev] || "sev-warning";
        const count = group.items.length;

        const card = document.createElement("div");
        card.className = "exp-entry-card";
        card.innerHTML = `
          <div class="exp-entry-header">
            <span class="exp-entry-sev ${cls}">${label}</span>
            <span class="exp-entry-title">${escapeHtml(entryTitle)}</span>
            <span class="exp-entry-count">${count} 处</span>
            <button class="exp-entry-toggle" type="button"><i class="fa-solid fa-chevron-down"></i></button>
          </div>
          <div class="exp-entry-body">
            <table class="exp-issue-table">
              <thead><tr><th>文件</th><th>行号</th><th>问题说明</th></tr></thead>
              <tbody>
                ${group.items.map(issue => `
                  <tr>
                    <td class="exp-file">${escapeHtml(shortPath(issue.file || ""))}</td>
                    <td class="exp-line">${issue.line || "-"}</td>
                    <td>${escapeHtml(issue.message || "")}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>`;

        // 折叠展开
        const toggle = card.querySelector(".exp-entry-toggle");
        const bodyEl = card.querySelector(".exp-entry-body");
        toggle?.addEventListener("click", () => {
          const collapsed = bodyEl.classList.toggle("collapsed");
          const icon = toggle.querySelector("i");
          if (icon) { icon.className = collapsed ? "fa-solid fa-chevron-right" : "fa-solid fa-chevron-down"; }
        });

        body.appendChild(card);
      });

    setText("experience-result-meta", `共 ${issues.length} 条问题 · ${Object.keys(groups).length} 个条目`);
    panel.classList.remove("is-hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "start" });

    function shortPath(p) {
      const parts = p.replace(/\\/g, "/").split("/");
      return parts.length > 3 ? "…/" + parts.slice(-3).join("/") : p;
    }
    function escapeHtml(s) {
      return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }
  }

  // ─── 商业工具导入（调用后端导入并获取归一化JSON路径） ─────────────────────────

  async function importCommercialReport() {
    const toolSelect = document.getElementById("commercial-tool-select");
    const reportPathInput = document.getElementById("commercial-report-path");
    const importBtn = document.getElementById("import-commercial-report");

    const toolValue = toolSelect?.value || "";
    const toolLabel = toolSelect?.options[toolSelect.selectedIndex]?.text || toolValue;
    const reportPath = reportPathInput?.value?.trim() || "";

    if (!reportPath) {
      alert("请输入报告文件路径");
      return;
    }

    // 禁用按钮防止重复点击
    if (importBtn) importBtn.disabled = true;

    try {
      const response = await fetch("/api/import/commercial-report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: toolValue,
          report_path: reportPath,
          project_name: "",
        }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      if (result.status !== "ok") throw new Error(result.message || "导入失败");

      const normalizedPath = result.artifacts?.normalized_json_path || "";
      if (!normalizedPath) throw new Error("服务端未返回归一化报告路径");

      // 检查是否重复
      if (latestImportedReports.some((r) => r.normalizedJsonPath === normalizedPath)) {
        alert("该报告已导入，请勿重复导入");
        return;
      }

      latestImportedReports.push({
        tool: result.summary?.tool || toolLabel,
        issueCount: result.summary?.issue_count || 0,
        normalizedJsonPath: normalizedPath,
      });

      renderCommercialImports();
      updateAnalysisSummary();
      if (reportPathInput) reportPathInput.value = "";

      // 在日志中记录
      const logContainer = document.getElementById("pipeline-log");
      (result.logs || []).forEach((line) => appendLogLine(logContainer, line));
    } catch (error) {
      alert(`报告导入失败：${error.message}`);
    } finally {
      if (importBtn) importBtn.disabled = false;
    }
  }

  // ─── 报告合并 ─────────────────────────────────────────────────────────────────

  async function mergeUnifiedReport() {
    const logContainer = document.getElementById("pipeline-log");

    if (!latestImportedReports.length && !latestExperienceCheckPath) {
      appendLogLine(logContainer, "请先导入商业报告或执行经验库检查。");
      return;
    }

    appendLogLine(logContainer, "开始合并统一报告…");
    const allPaths = latestImportedReports.map((item) => item.normalizedJsonPath).filter(Boolean);

    try {
      const response = await fetch("/api/reports/merge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task_id: "",
          report_title: "unified_report",
          imported_report_paths: allPaths,
        }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      if (result.status !== "ok") throw new Error(result.message || "合并失败");

      latestMergedResult = result;
      (result.logs || []).forEach((line) => appendLogLine(logContainer, line));
    } catch (error) {
      appendLogLine(logContainer, `错误：${error.message}`);
    } finally {
      updateReportLinks();
      updateAnalysisSummary();
      renderUnifiedReport();
    }
  }

  // ─── 工具扫描智判：同步已导入报告列表到 insight 面板 ────────────────────────

  function syncInsightReportList() {
    const list = document.getElementById("insight-report-path-list");
    const empty = document.getElementById("insight-report-empty");
    if (!list) return;
    list.innerHTML = "";
    if (!latestImportedReports.length) {
      const li = document.createElement("li");
      li.className = "doc-empty-hint";
      li.id = "insight-report-empty";
      li.textContent = "暂无导入报告，请先在参数配置页导入代码扫描报告";
      list.appendChild(li);
      return;
    }
    latestImportedReports.forEach((item) => {
      const li = document.createElement("li");
      li.className = "scan-report-item";
      const info = document.createElement("span");
      info.className = "scan-report-info";
      info.textContent = item.tool;
      const path = document.createElement("span");
      path.className = "scan-report-path";
      path.textContent = item.normalizedJsonPath;
      li.appendChild(info);
      li.appendChild(path);
      list.appendChild(li);
    });
  }

  // ─── 智能研判 ─────────────────────────────────────────────────────────────────

  async function loadUnifiedReportPayload() {
    const reportUrl = latestMergedResult?.artifacts?.unified_json_url;
    if (!reportUrl) throw new Error("请先合并统一报告。");
    const response = await fetch(reportUrl);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  /**
   * 智能分析入口：依次执行 问题归并Agent → 智能研判Agent
   */
  async function runUnifiedInsight() {
    const logContainer = document.getElementById("pipeline-log");
    const button = document.getElementById("run-intelligent-analysis");

    // 问题归并 Agent 的 UI 元素
    const mergeCard = document.getElementById("agent-issue-merge");
    const mergeTag  = document.getElementById("agent-issue-merge-tag");

    // 智能研判 Agent 的 UI 元素
    const insightCard = document.getElementById("agent-intelligent-analysis");
    const insightTag  = document.getElementById("agent-analysis-insight-tag");
    const fill        = document.getElementById("insight-progress-fill");

    if (!latestImportedReports.length) {
      appendLogLine(logContainer, "暂无导入报告，请先在参数配置页导入代码扫描报告。");
      return;
    }

    if (button) button.disabled = true;

    // ── 阶段1：问题归并 Agent ──────────────────────────────────────────────
    setAgentCardState("agent-issue-merge", "agent-issue-merge-tag", "active");
    appendLogLine(logContainer, "【问题归并 Agent】开始合并各工具扫描报告…");

    try {
      const allPaths = latestImportedReports.map((item) => item.normalizedJsonPath).filter(Boolean);
      const mergeResp = await fetch("/api/reports/merge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task_id: "",
          report_title: "unified_report",
          imported_report_paths: allPaths,
        }),
      });
      if (!mergeResp.ok) throw new Error(`HTTP ${mergeResp.status}`);
      const mergeResult = await mergeResp.json();
      if (mergeResult.status !== "ok") throw new Error(mergeResult.message || "合并失败");

      latestMergedResult = mergeResult;
      (mergeResult.logs || []).forEach((line) => appendLogLine(logContainer, line));
      updateReportLinks();
      updateAnalysisSummary();
      renderUnifiedReport();

      // 渲染问题归并统计表
      const payload = await loadUnifiedReportPayload();
      renderIssueSummaryFromReport(payload);

      setAgentCardState("agent-issue-merge", "agent-issue-merge-tag", "done");
      appendLogLine(logContainer, `【问题归并 Agent】完成，共归并 ${payload.summary?.total_issues || 0} 条问题。`);
    } catch (error) {
      setAgentCardState("agent-issue-merge", "agent-issue-merge-tag", "error");
      appendLogLine(logContainer, `【问题归并 Agent】失败：${error.message}`);
      if (button) button.disabled = false;
      return; // 归并失败则不继续研判
    }

    // ── 阶段2：智能研判 Agent ──────────────────────────────────────────────
    setAgentCardState("agent-intelligent-analysis", "agent-analysis-insight-tag", "active");
    setText("insight-progress-label", "分析进度：运行中");
    setText("insight-progress-value", "20%");
    if (fill) fill.style.width = "20%";
    appendLogLine(logContainer, "【智能研判 Agent】正在提交统一报告进行智能研判…");

    try {
      const response = await fetch("/api/insight/unified", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report_path: latestMergedResult.artifacts.unified_json_path }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      if (result.status !== "ok") throw new Error(result.message || "研判失败");

      setText("insight-progress-label", "分析进度：已完成");
      setText("insight-progress-value", "100%");
      if (fill) fill.style.width = "100%";
      setAgentCardState("agent-intelligent-analysis", "agent-analysis-insight-tag", "done");
      document.getElementById("analysis-result-card")?.classList.remove("is-hidden");
      setText("analysis-result", result.analysis_text || "");
      (result.logs || []).forEach((line) => appendLogLine(logContainer, line));
      appendLogLine(logContainer, "【智能研判 Agent】完成。");
    } catch (error) {
      setText("insight-progress-label", "分析进度：失败");
      setText("insight-progress-value", "0%");
      if (fill) fill.style.width = "0%";
      setAgentCardState("agent-intelligent-analysis", "agent-analysis-insight-tag", "error");
      appendLogLine(logContainer, `【智能研判 Agent】失败：${error.message}`);
    } finally {
      if (button) button.disabled = false;
    }
  }

  // ─── 事件绑定 ─────────────────────────────────────────────────────────────────

  function setupAnalysisActions() {
    // 商业报告导入
    document.getElementById("import-commercial-report")?.addEventListener("click", importCommercialReport);
    // 智能分析（问题归并 + 智能研判）
    document.getElementById("run-intelligent-analysis")?.addEventListener("click", runUnifiedInsight);
    // 经验库管理
    document.getElementById("refresh-library")?.addEventListener("click", loadExperienceLibrary);
    document.getElementById("show-add-entry")?.addEventListener("click", () => showEntryForm(false));
    document.getElementById("save-entry")?.addEventListener("click", saveExperienceEntry);
    document.getElementById("cancel-entry")?.addEventListener("click", hideEntryForm);
    // 经验库检查
    document.getElementById("run-experience-check")?.addEventListener("click", runExperienceCheck);
    // 经验库表格中的编辑/删除（事件委托）
    document.getElementById("library-table-body")?.addEventListener("click", async (event) => {
      const btn = event.target.closest("[data-action]");
      if (!btn) return;
      const entryId = btn.dataset.entryId;
      if (btn.dataset.action === "delete-entry") {
        await deleteExperienceEntry(entryId);
      } else if (btn.dataset.action === "edit-entry") {
        try {
          const resp = await fetch("/api/experience-library");
          const data = await resp.json();
          const entry = (data.entries || []).find((e) => e.id === entryId);
          if (entry) showEntryForm(true, entry);
        } catch (err) {
          console.error("加载条目失败:", err.message);
        }
      }
    });
  }

  // ─── 健康检查 ─────────────────────────────────────────────────────────────────

  async function pingHealth() {
    const environmentPill = document.getElementById("environment-pill");
    const servicePill = document.getElementById("service-pill");
    try {
      const response = await fetch("/health");
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const health = await response.json();

      const entryCount = health?.experience_library_entries ?? "?";
      if (environmentPill) {
        environmentPill.innerHTML = `<i class="fa-solid fa-circle-check"></i> 服务已连接（经验库 ${entryCount} 条）`;
      }
      if (servicePill) {
        servicePill.classList.remove("muted");
        servicePill.innerHTML = `<i class="fa-solid fa-plug"></i> 本地服务已连接`;
      }
    } catch (error) {
      if (environmentPill) {
        environmentPill.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> 服务未连接`;
      }
      console.error("健康检查失败:", error.message);
    }
  }

  // ─── 初始化 ───────────────────────────────────────────────────────────────────

  document.addEventListener("DOMContentLoaded", () => {
    setupPathLists();
    setupTabs();
    setupPrimaryActions();
    setupDocumentUpload();
    setupMultiSelectTags();
    setupAnalysisActions();
    setupSectionCollapsibles();
    setupRequirementTreeCollapsibles();
    loadReviewConfigFromStorage();
    updateConfigSummary();
    updateReportLinks();
    updateAnalysisSummary();
    renderCommercialImports();
    renderUnifiedReport();
    loadExperienceLibrary();
    setupSysAdmin();
    pingHealth();
  });

  // ─── 系统管理 ─────────────────────────────────────────────────────────────────

  function setupSysAdmin() {
    // ── 主 Tab 切换（用户管理 / 模型管理）───────────────────────────────────
    $$(".sa-main-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.dataset.saTab;
        $$(".sa-main-tab").forEach((b) => b.classList.remove("active"));
        $$(".sa-main-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(targetId)?.classList.add("active");
      });
    });

    // ── 内部 Tab 切换（用户管理页内的用户/角色 Tab）──────────────────────────
    $$(".sysadmin-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.dataset.innerTab;
        $$(".sysadmin-tab").forEach((b) => b.classList.remove("active"));
        $$(".sysadmin-inner-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(targetId)?.classList.add("active");
      });
    });

    // ── 用户管理 ─────────────────────────────────────────────────────────────
    let editingUserId = null;
    const saUsers = [
      { id: "u1", username: "admin",    realname: "系统管理员", role: "admin",    email: "admin@example.com",    status: "启用" },
      { id: "u2", username: "reviewer1", realname: "张三",       role: "reviewer", email: "zhangsan@example.com", status: "启用" },
    ];

    const roleLabels = { admin: "管理员", reviewer: "审查员", viewer: "访客" };

    function renderUserTable() {
      const tbody = document.getElementById("sa-user-table-body");
      if (!tbody) return;
      tbody.innerHTML = "";
      if (!saUsers.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-hint">暂无用户数据</td></tr>';
        return;
      }
      saUsers.forEach((u) => {
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td><strong>${u.username}</strong></td>
          <td>${u.realname}</td>
          <td><span class="sa-role-badge sa-role-${u.role}">${roleLabels[u.role] || u.role}</span></td>
          <td>${u.email || "—"}</td>
          <td><span class="sa-status-chip ${u.status === "启用" ? "sa-enabled" : "sa-disabled"}">${u.status}</span></td>
          <td>
            <button class="btn-icon-sm" data-uid="${u.id}" data-action="edit-user" title="编辑"><i class="fa-solid fa-pen"></i></button>
            <button class="btn-icon-sm danger" data-uid="${u.id}" data-action="toggle-user" title="启用/禁用"><i class="fa-solid fa-power-off"></i></button>
            <button class="btn-icon-sm danger" data-uid="${u.id}" data-action="del-user" title="删除"><i class="fa-solid fa-trash"></i></button>
          </td>`;
        tbody.appendChild(tr);
      });
    }

    function showUserForm(user) {
      editingUserId = user ? user.id : null;
      const card = document.getElementById("sa-user-form-card");
      if (!card) return;
      document.getElementById("sa-user-form-title").innerHTML =
        (user ? '<i class="fa-solid fa-pen-to-square"></i> 编辑用户' : '<i class="fa-solid fa-pen-to-square"></i> 新增用户');
      document.getElementById("sa-user-username").value  = user?.username  || "";
      document.getElementById("sa-user-realname").value  = user?.realname  || "";
      document.getElementById("sa-user-password").value  = "";
      document.getElementById("sa-user-role").value      = user?.role      || "reviewer";
      document.getElementById("sa-user-email").value     = user?.email     || "";
      card.classList.remove("is-hidden");
      document.getElementById("sa-user-username").focus();
    }

    function hideUserForm() {
      document.getElementById("sa-user-form-card")?.classList.add("is-hidden");
      editingUserId = null;
    }

    document.getElementById("sa-add-user-btn")?.addEventListener("click", () => showUserForm(null));
    document.getElementById("sa-user-cancel-btn")?.addEventListener("click", hideUserForm);
    document.getElementById("sa-user-save-btn")?.addEventListener("click", () => {
      const username = document.getElementById("sa-user-username")?.value.trim();
      if (!username) { alert("用户名不能为空"); return; }
      const payload = {
        username,
        realname: document.getElementById("sa-user-realname").value.trim(),
        role:     document.getElementById("sa-user-role").value,
        email:    document.getElementById("sa-user-email").value.trim(),
        status:   "启用",
      };
      if (editingUserId) {
        const idx = saUsers.findIndex((u) => u.id === editingUserId);
        if (idx >= 0) Object.assign(saUsers[idx], payload);
      } else {
        saUsers.push({ id: `u${Date.now()}`, ...payload });
      }
      hideUserForm();
      renderUserTable();
    });

    document.getElementById("sa-user-table-body")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const uid = btn.dataset.uid;
      if (btn.dataset.action === "edit-user") {
        const u = saUsers.find((x) => x.id === uid);
        if (u) showUserForm(u);
      } else if (btn.dataset.action === "toggle-user") {
        const u = saUsers.find((x) => x.id === uid);
        if (u) { u.status = u.status === "启用" ? "禁用" : "启用"; renderUserTable(); }
      } else if (btn.dataset.action === "del-user") {
        if (!confirm("确认删除该用户？")) return;
        const idx = saUsers.findIndex((x) => x.id === uid);
        if (idx >= 0) { saUsers.splice(idx, 1); renderUserTable(); }
      }
    });

    renderUserTable();

    // ── 角色管理 ─────────────────────────────────────────────────────────────
    let editingRoleId = null;
    const saRoles = [
      { id: "r1", name: "管理员",  code: "admin",    perms: ["config","review","report","library","sysadmin"] },
      { id: "r2", name: "审查员",  code: "reviewer", perms: ["config","review","report","library"] },
      { id: "r3", name: "访客",    code: "viewer",   perms: ["report"] },
    ];
    const permLabels = { config:"参数配置", review:"代码审查", report:"审查报告", library:"经验管理", sysadmin:"系统管理" };

    function renderRoleTable() {
      const tbody = document.getElementById("sa-role-table-body");
      if (!tbody) return;
      tbody.innerHTML = "";
      if (!saRoles.length) {
        tbody.innerHTML = '<tr><td colspan="4" class="empty-hint">暂无角色数据</td></tr>';
        return;
      }
      saRoles.forEach((r) => {
        const permText = r.perms.map((p) => permLabels[p] || p).join("、");
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td><strong>${r.name}</strong></td>
          <td><code>${r.code}</code></td>
          <td>${permText}</td>
          <td>
            <button class="btn-icon-sm" data-rid="${r.id}" data-action="edit-role" title="编辑"><i class="fa-solid fa-pen"></i></button>
            <button class="btn-icon-sm danger" data-rid="${r.id}" data-action="del-role" title="删除"><i class="fa-solid fa-trash"></i></button>
          </td>`;
        tbody.appendChild(tr);
      });
    }

    function showRoleForm(role) {
      editingRoleId = role ? role.id : null;
      const card = document.getElementById("sa-role-form-card");
      if (!card) return;
      document.getElementById("sa-role-form-title").innerHTML =
        (role ? '<i class="fa-solid fa-pen-to-square"></i> 编辑角色' : '<i class="fa-solid fa-pen-to-square"></i> 新增角色');
      document.getElementById("sa-role-name").value = role?.name || "";
      document.getElementById("sa-role-code").value = role?.code || "";
      card.querySelectorAll(".sa-perm-item input").forEach((cb) => {
        cb.checked = role ? role.perms.includes(cb.value) : false;
      });
      card.classList.remove("is-hidden");
    }

    function hideRoleForm() {
      document.getElementById("sa-role-form-card")?.classList.add("is-hidden");
      editingRoleId = null;
    }

    document.getElementById("sa-add-role-btn")?.addEventListener("click", () => showRoleForm(null));
    document.getElementById("sa-role-cancel-btn")?.addEventListener("click", hideRoleForm);
    document.getElementById("sa-role-save-btn")?.addEventListener("click", () => {
      const name = document.getElementById("sa-role-name")?.value.trim();
      const code = document.getElementById("sa-role-code")?.value.trim();
      if (!name || !code) { alert("角色名称和代码不能为空"); return; }
      const perms = Array.from(
        document.querySelectorAll("#sa-role-form-card .sa-perm-item input:checked")
      ).map((cb) => cb.value);
      if (editingRoleId) {
        const idx = saRoles.findIndex((r) => r.id === editingRoleId);
        if (idx >= 0) Object.assign(saRoles[idx], { name, code, perms });
      } else {
        saRoles.push({ id: `role_${Date.now()}`, name, code, perms });
      }
      hideRoleForm();
      renderRoleTable();
    });

    document.getElementById("sa-role-table-body")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const rid = btn.dataset.rid;
      if (btn.dataset.action === "edit-role") {
        const r = saRoles.find((x) => x.id === rid);
        if (r) showRoleForm(r);
      } else if (btn.dataset.action === "del-role") {
        if (!confirm("确认删除该角色？")) return;
        const idx = saRoles.findIndex((x) => x.id === rid);
        if (idx >= 0) { saRoles.splice(idx, 1); renderRoleTable(); }
      }
    });

    renderRoleTable();

    // ── 模型管理 ─────────────────────────────────────────────────────────────
    let editingModelId = null;
    let activeModelId  = null;
    const saModels = [];
    const providerLabels = { openai:"OpenAI", azure:"Azure OpenAI", deepseek:"DeepSeek",
      qwen:"通义千问", wenxin:"文心一言", local:"本地部署", other:"其他" };

    function renderModelSelect() {
      const sel = document.getElementById("sa-active-model-select");
      if (!sel) return;
      sel.innerHTML = '<option value="">— 请选择 —</option>';
      saModels.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m.id;
        opt.textContent = `${m.name}（${providerLabels[m.provider] || m.provider}）`;
        if (m.id === activeModelId) opt.selected = true;
        sel.appendChild(opt);
      });
      updateActiveModelDesc();
    }

    function updateActiveModelDesc() {
      const m = saModels.find((x) => x.id === activeModelId);
      const el = document.getElementById("sa-active-model-desc");
      if (!el) return;
      if (!m) { el.textContent = "未选择"; return; }
      el.textContent = `${m.name} · ${providerLabels[m.provider] || m.provider} · ${m.modelId || "—"} · 最大 ${m.maxTokens || "—"} tokens`;
    }

    function renderModelList() {
      const list = document.getElementById("sa-model-list");
      const empty = document.getElementById("sa-model-empty");
      if (!list) return;
      // 清除旧卡片（保留 empty hint）
      Array.from(list.children).forEach((c) => { if (c.id !== "sa-model-empty") c.remove(); });
      if (!saModels.length) {
        if (empty) empty.style.display = "";
        return;
      }
      if (empty) empty.style.display = "none";
      saModels.forEach((m) => {
        const isActive = m.id === activeModelId;
        const card = document.createElement("div");
        card.className = `sa-model-card${isActive ? " sa-model-active" : ""}`;
        card.dataset.mid = m.id;
        card.innerHTML = `
          <div class="sa-model-card-header">
            <span class="sa-provider-badge">${providerLabels[m.provider] || m.provider}</span>
            <strong class="sa-model-card-name">${m.name}</strong>
            ${isActive ? '<span class="sa-active-badge"><i class="fa-solid fa-circle-dot"></i> 使用中</span>' : ""}
            <div class="sa-model-card-actions">
              <button class="btn-icon-sm" data-mid="${m.id}" data-action="edit-model" title="编辑"><i class="fa-solid fa-pen"></i></button>
              <button class="btn-icon-sm danger" data-mid="${m.id}" data-action="del-model" title="删除"><i class="fa-solid fa-trash"></i></button>
            </div>
          </div>
          <div class="sa-model-card-meta">
            <span><i class="fa-solid fa-link"></i> ${m.apiBase || "—"}</span>
            <span><i class="fa-solid fa-tag"></i> Model ID: ${m.modelId || "—"}</span>
            <span><i class="fa-solid fa-coins"></i> Max Tokens: ${m.maxTokens || "—"}</span>
          </div>
          ${m.remark ? `<div class="sa-model-card-remark">${m.remark}</div>` : ""}`;
        list.insertBefore(card, empty || null);
      });
      renderModelSelect();
    }

    function showModelForm(model) {
      editingModelId = model ? model.id : null;
      const card = document.getElementById("sa-model-form-card");
      if (!card) return;
      document.getElementById("sa-model-form-title").innerHTML =
        (model ? '<i class="fa-solid fa-pen-to-square"></i> 编辑模型' : '<i class="fa-solid fa-pen-to-square"></i> 添加模型');
      document.getElementById("sa-model-name").value      = model?.name      || "";
      document.getElementById("sa-model-provider").value  = model?.provider  || "openai";
      document.getElementById("sa-model-api-base").value  = model?.apiBase   || "";
      document.getElementById("sa-model-api-key").value   = "";
      document.getElementById("sa-model-model-id").value  = model?.modelId   || "";
      document.getElementById("sa-model-max-tokens").value = model?.maxTokens || "";
      document.getElementById("sa-model-remark").value    = model?.remark    || "";
      card.classList.remove("is-hidden");
      document.getElementById("sa-model-name").focus();
    }

    function hideModelForm() {
      document.getElementById("sa-model-form-card")?.classList.add("is-hidden");
      editingModelId = null;
    }

    document.getElementById("sa-add-model-btn")?.addEventListener("click", () => showModelForm(null));
    document.getElementById("sa-model-cancel-btn")?.addEventListener("click", hideModelForm);

    document.getElementById("sa-model-save-btn")?.addEventListener("click", () => {
      const name = document.getElementById("sa-model-name")?.value.trim();
      if (!name) { alert("模型名称不能为空"); return; }
      const payload = {
        name,
        provider:  document.getElementById("sa-model-provider").value,
        apiBase:   document.getElementById("sa-model-api-base").value.trim(),
        apiKey:    document.getElementById("sa-model-api-key").value.trim() || undefined,
        modelId:   document.getElementById("sa-model-model-id").value.trim(),
        maxTokens: document.getElementById("sa-model-max-tokens").value.trim(),
        remark:    document.getElementById("sa-model-remark").value.trim(),
      };
      if (editingModelId) {
        const idx = saModels.findIndex((m) => m.id === editingModelId);
        if (idx >= 0) Object.assign(saModels[idx], payload);
      } else {
        const newModel = { id: `model_${Date.now()}`, ...payload };
        saModels.push(newModel);
        if (!activeModelId) { activeModelId = newModel.id; }
      }
      hideModelForm();
      renderModelList();
    });

    document.getElementById("sa-model-test-btn")?.addEventListener("click", () => {
      const apiBase = document.getElementById("sa-model-api-base")?.value.trim();
      if (!apiBase) { alert("请先填写 API 地址"); return; }
      alert(`连接测试功能需后端支持，当前 API 地址：${apiBase}`);
    });

    document.getElementById("sa-set-active-model-btn")?.addEventListener("click", () => {
      const sel = document.getElementById("sa-active-model-select");
      const chosen = sel?.value;
      if (!chosen) { alert("请在下拉框中选择要启用的模型"); return; }
      activeModelId = chosen;
      renderModelList();
      alert("已设为当前使用模型");
    });

    document.getElementById("sa-model-list")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const mid = btn.dataset.mid;
      if (btn.dataset.action === "edit-model") {
        const m = saModels.find((x) => x.id === mid);
        if (m) showModelForm(m);
      } else if (btn.dataset.action === "del-model") {
        if (!confirm("确认删除该模型配置？")) return;
        const idx = saModels.findIndex((x) => x.id === mid);
        if (idx >= 0) {
          if (saModels[idx].id === activeModelId) activeModelId = null;
          saModels.splice(idx, 1);
          renderModelList();
        }
      }
    });

    renderModelList();
  }
})();
