/* 书海识类前端逻辑：原生 JS，不依赖外部库 */
const $ = (id) => document.getElementById(id);
let busy = false;
let classifyBusy = false;
let currentSampleGenre = null;
let currentSampleText = null;
let classifySamples = [];

function fmtPct(x) {
  if (x === null || x === undefined || Number.isNaN(Number(x))) return "--";
  return (Number(x) * 100).toFixed(1) + "%";
}

async function fetchJSON(url, options) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
  return data;
}

function setBadge(id, text, cls) {
  const el = $(id);
  if (!el) return;
  el.textContent = text;
  el.className = "pill " + (cls || "muted");
}

function renderStats(stats) {
  $("statGenres").textContent = stats.num_genres ?? "--";
  $("statBooks").textContent = stats.num_books != null ? Number(stats.num_books).toLocaleString() : "--";
  $("statChars").textContent = stats.avg_description_chars != null ? Math.round(stats.avg_description_chars) : "--";

  const base = stats.baseline || {};
  const bert = stats.bert || {};
  let f1 = base.test_macro_f1;
  let label = "TF-IDF Macro-F1";
  if (bert.test_macro_f1_mean !== undefined) {
    f1 = bert.test_macro_f1_mean;
    label = "BERT Macro-F1";
  }
  $("statF1").textContent = f1 != null ? fmtPct(f1) : "--";
  $("statF1Label").textContent = label;

  const ms = stats.model_status || {};
  const loaded = [];
  if (ms.tfidf) loaded.push("TF-IDF");
  if (ms.bert) loaded.push("BERT");
  setBadge("modelStatus", loaded.length ? loaded.join(" + ") + " 已加载" : "模型未加载", loaded.length ? "" : "amber");

  if (stats.llm_available) {
    setBadge("llmStatus", "大模型已接入 · " + (stats.llm_model || ""), "");
  } else {
    setBadge("llmStatus", "未配置大模型 API · 模板推荐理由", "amber");
  }
  $("useLLM").disabled = !stats.llm_available;
  if (!stats.llm_available) $("useLLM").checked = false;

  const rec = (stats.recommend && stats.recommend.genre_aware) ? stats.recommend.genre_aware : {};
  const parts = [];
  if (base.test_macro_f1 != null) parts.push("TF-IDF Macro-F1 " + fmtPct(base.test_macro_f1));
  if (bert.test_macro_f1_mean != null) parts.push("BERT Macro-F1 " + fmtPct(bert.test_macro_f1_mean));
  if (rec.genre_precision5 != null) parts.push("推荐 Genre P@5 " + fmtPct(rec.genre_precision5));
  $("evalText").textContent = parts.length ? parts.join("；") : "暂无评测结果。";
}

async function loadExamples() {
  const data = await fetchJSON("/api/examples");
  const box = $("examples");
  box.innerHTML = "";
  (data.examples || []).forEach((q) => {
    const btn = document.createElement("button");
    btn.className = "example";
    btn.type = "button";
    btn.textContent = q;
    btn.addEventListener("click", () => {
      switchTab("recommend");
      $("question").value = q;
      ask(q);
    });
    box.appendChild(btn);
  });
}

function runSample(sample) {
  switchTab("classify");
  $("classifyText").value = sample.text;
  currentSampleGenre = sample.true_genre;
  currentSampleText = sample.text;
  setBadge("classifyBadge", "示例真实类型：" + sample.true_genre, "blue");
  classify();
}

async function loadClassifySamples() {
  const data = await fetchJSON("/api/classify_samples");
  classifySamples = data.samples || [];
  const box = $("classifySamples");
  box.innerHTML = "";
  classifySamples.forEach((sample) => {
    const btn = document.createElement("button");
    btn.className = "sample";
    btn.type = "button";
    btn.textContent = sample.label;
    btn.addEventListener("click", () => runSample(sample));
    box.appendChild(btn);
  });
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === name);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("hidden", panel.id !== "panel-" + name);
  });
}

async function loadHistory() {
  const data = await fetchJSON("/api/history");
  const box = $("history");
  box.innerHTML = "";
  if (!data.history || data.history.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = "还没有记录。先去找一本书，或者试一次分类。";
    box.appendChild(empty);
    return;
  }
  data.history.forEach((item) => {
    const row = document.createElement("div");
    row.className = "history-item";
    const kind = document.createElement("span");
    const isRecommend = (item.kind || "recommend") === "recommend";
    kind.className = "h-kind " + (isRecommend ? "recommend" : "classify");
    kind.textContent = isRecommend ? "找书" : "分类";
    const q = document.createElement("div");
    q.className = "h-q";
    q.textContent = item.query;
    const meta = document.createElement("div");
    meta.className = "h-meta";
    const rating = item.rating === 1 ? " · 有帮助" : item.rating === -1 ? " · 没帮助" : "";
    meta.textContent = `${item.genre || ""} · ${Number(item.latency_ms || 0).toFixed(1)}ms${rating}`;
    row.appendChild(kind);
    row.appendChild(q);
    row.appendChild(meta);
    row.addEventListener("click", () => {
      if (isRecommend) {
        switchTab("recommend");
        $("question").value = item.query;
        ask(item.query);
      } else {
        switchTab("classify");
        $("classifyText").value = item.query;
        currentSampleGenre = null;
        currentSampleText = null;
        setBadge("classifyBadge", "重新分类", "muted");
        classify();
      }
    });
    box.appendChild(row);
  });
}

function scrollMessages() {
  const box = $("messages");
  box.scrollTop = box.scrollHeight;
}

function addUserMessage(text) {
  const welcome = document.querySelector(".welcome");
  if (welcome) welcome.remove();
  const row = document.createElement("div");
  row.className = "msg user";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  row.appendChild(bubble);
  $("messages").appendChild(row);
  scrollMessages();
}

function addAssistantLoading() {
  const row = document.createElement("div");
  row.className = "msg assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = "正在理解需求、检索候选小说…";
  row.appendChild(bubble);
  $("messages").appendChild(row);
  scrollMessages();
  return row;
}

function renderBooks(results) {
  const wrap = document.createElement("div");
  (results || []).forEach((r, i) => {
    const card = document.createElement("div");
    card.className = "book-card";

    const head = document.createElement("div");
    head.className = "book-head";
    const rank = document.createElement("div");
    rank.className = "book-rank";
    rank.textContent = String(i + 1);
    const main = document.createElement("div");
    main.className = "book-main";

    const title = document.createElement(r.url ? "a" : "div");
    title.className = "book-title";
    title.textContent = r.title || "";
    if (r.url) {
      title.href = r.url;
      title.target = "_blank";
      title.rel = "noreferrer";
    }
    main.appendChild(title);

    const sub = document.createElement("div");
    sub.className = "book-sub";
    const author = document.createElement("span");
    author.textContent = r.author || "佚名";
    sub.appendChild(author);
    const genre = document.createElement("span");
    genre.className = "book-genre";
    genre.textContent = r.genre || "";
    sub.appendChild(genre);
    if (r.subgenre) {
      const sg = document.createElement("span");
      sg.textContent = r.subgenre;
      sub.appendChild(sg);
    }
    if (r.source_rank) {
      const rk = document.createElement("span");
      rk.textContent = "榜单第 " + r.source_rank + " 位";
      sub.appendChild(rk);
    }
    main.appendChild(sub);

    const score = document.createElement("div");
    score.className = "book-score";
    score.textContent = "匹配分 " + Number(r.score || 0).toFixed(2);

    head.appendChild(rank);
    head.appendChild(main);
    head.appendChild(score);
    card.appendChild(head);

    if (r.tags && r.tags.length) {
      const tags = document.createElement("div");
      tags.className = "book-tags";
      r.tags.slice(0, 6).forEach((t) => {
        const tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = t;
        tags.appendChild(tag);
      });
      card.appendChild(tags);
    }

    const desc = document.createElement("div");
    desc.className = "book-desc";
    desc.textContent = r.description || "";
    card.appendChild(desc);

    const reason = document.createElement("div");
    reason.className = "book-reason";
    reason.textContent = r.reason || "";
    card.appendChild(reason);

    const actions = document.createElement("div");
    actions.className = "book-actions";
    const toggle = document.createElement("button");
    toggle.className = "desc-toggle";
    toggle.type = "button";
    toggle.textContent = "展开简介";
    toggle.addEventListener("click", () => {
      desc.classList.toggle("expanded");
      toggle.textContent = desc.classList.contains("expanded") ? "收起简介" : "展开简介";
    });
    actions.appendChild(toggle);
    if (r.url) {
      const link = document.createElement("a");
      link.className = "book-link";
      link.href = r.url;
      link.target = "_blank";
      link.rel = "noreferrer";
      link.textContent = "起点页面 ↗";
      actions.appendChild(link);
    }
    card.appendChild(actions);
    wrap.appendChild(card);
  });
  return wrap;
}

function renderFeedback(id, parent) {
  if (!id) return;
  const fb = document.createElement("div");
  fb.className = "feedback";
  const good = document.createElement("button");
  good.className = "feedback-btn";
  good.type = "button";
  good.textContent = "有帮助";
  const bad = document.createElement("button");
  bad.className = "feedback-btn";
  bad.type = "button";
  bad.textContent = "没帮助";
  const done = document.createElement("span");
  done.className = "feedback-done";
  const send = async (rating) => {
    try {
      await fetchJSON("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, rating }),
      });
      done.textContent = rating === 1 ? "已记录：有帮助" : "已记录：没帮助";
      good.disabled = true;
      bad.disabled = true;
      loadHistory();
    } catch (e) {
      done.textContent = "反馈失败";
    }
  };
  good.addEventListener("click", () => send(1));
  bad.addEventListener("click", () => send(-1));
  fb.appendChild(good);
  fb.appendChild(bad);
  fb.appendChild(done);
  parent.appendChild(fb);
}

function addAssistantMessage(data) {
  const row = document.createElement("div");
  row.className = "msg assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const ans = document.createElement("div");
  ans.className = "answer-text";
  ans.textContent = data.answer || "";
  bubble.appendChild(ans);

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.textContent = `${data.method_label || data.method || ""} · Top${data.top_k || ""} · ` +
    `${Number(data.latency_ms || 0).toFixed(1)}ms · ` +
    (data.llm_used ? "大模型润色" : "模板推荐理由");
  bubble.appendChild(meta);

  if (data.genre || (data.keywords && data.keywords.length)) {
    const info = document.createElement("div");
    info.className = "msg-meta";
    const bits = [];
    if (data.genre) bits.push("识别类型：" + data.genre);
    if (data.keywords && data.keywords.length) bits.push("关键词：" + data.keywords.slice(0, 6).join("、"));
    info.textContent = bits.join(" ｜ ");
    bubble.appendChild(info);
  }

  if (data.llm_error) {
    const note = document.createElement("div");
    note.className = "note";
    note.textContent = "大模型润色失败，已使用模板理由：" + data.llm_error;
    bubble.appendChild(note);
  }

  if (data.results && data.results.length) {
    const listLabel = document.createElement("div");
    listLabel.className = "book-list-label";
    listLabel.textContent = "候选书单明细（下面卡片是上面提到的书）";
    bubble.appendChild(listLabel);
    bubble.appendChild(renderBooks(data.results));
  }
  renderFeedback(data.id, bubble);
  row.appendChild(bubble);
  $("messages").appendChild(row);
  scrollMessages();
}

async function ask(question) {
  if (busy) return;
  question = (question || "").trim();
  if (!question) return;
  busy = true;
  $("sendBtn").disabled = true;
  $("sendBtn").textContent = "检索中";
  addUserMessage(question);
  const loading = addAssistantLoading();
  try {
    const payload = {
      query: question,
      top_k: Number($("topK").value),
      mode: $("mode").value,
      use_llm: $("useLLM").checked,
    };
    const data = await fetchJSON("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    loading.remove();
    addAssistantMessage(data);
    setBadge("answerBadge", data.llm_used ? "大模型润色" : "推荐完成", data.llm_used ? "blue" : "amber");
    await loadHistory();
  } catch (e) {
    loading.remove();
    const row = document.createElement("div");
    row.className = "msg assistant";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = "请求失败：" + e.message;
    row.appendChild(bubble);
    $("messages").appendChild(row);
    setBadge("answerBadge", "请求失败", "amber");
  } finally {
    busy = false;
    $("sendBtn").disabled = false;
    $("sendBtn").textContent = "找书";
    $("question").focus();
  }
}

function renderModelCard(label, model, trueGenre) {
  const card = document.createElement("div");
  card.className = "model-card" + (model && model.available ? "" : " unavailable");
  const head = document.createElement("div");
  head.className = "model-head";
  const name = document.createElement("span");
  name.className = "model-name";
  name.textContent = label;
  const modelName = document.createElement("span");
  modelName.textContent = model && model.model ? model.model : "";
  head.appendChild(name);
  head.appendChild(modelName);
  card.appendChild(head);

  if (!model || !model.available) {
    const err = document.createElement("div");
    err.className = "model-error";
    err.textContent = (model && model.error) ? model.error : "模型未加载";
    card.appendChild(err);
    return card;
  }

  const pred = document.createElement("div");
  pred.className = "model-pred";
  pred.textContent = model.pred || "--";
  card.appendChild(pred);

  const conf = document.createElement("div");
  conf.className = "model-conf";
  conf.textContent = "置信度 " + fmtPct(model.confidence);
  card.appendChild(conf);

  const probs = document.createElement("div");
  probs.className = "prob-list";
  (model.top3 || []).forEach((item) => {
    const row = document.createElement("div");
    row.className = "prob-row";
    const lab = document.createElement("span");
    lab.textContent = item.genre;
    const track = document.createElement("div");
    track.className = "prob-track";
    const fill = document.createElement("div");
    fill.className = "prob-fill";
    fill.style.width = Math.max(0, Math.min(100, Number(item.prob) * 100)) + "%";
    track.appendChild(fill);
    const val = document.createElement("span");
    val.className = "prob-value";
    val.textContent = fmtPct(item.prob);
    row.appendChild(lab);
    row.appendChild(track);
    row.appendChild(val);
    probs.appendChild(row);
  });
  card.appendChild(probs);

  if (trueGenre) {
    const match = document.createElement("div");
    match.className = model.pred === trueGenre ? "model-match" : "model-miss";
    match.textContent = model.pred === trueGenre ? "命中示例真实类型" : "未命中示例真实类型：" + trueGenre;
    card.appendChild(match);
  }
  return card;
}

function renderClassify(data) {
  const box = $("classifyResult");
  box.innerHTML = "";
  const models = data.models || {};
  const tfidf = models.tfidf || {};
  const bert = models.bert || {};

  const summary = document.createElement("div");
  summary.className = "summary-line";
  const parts = [];
  if (tfidf.available) parts.push(`TF-IDF：${tfidf.pred} ${fmtPct(tfidf.confidence)}`);
  if (bert.available) parts.push(`BERT：${bert.pred} ${fmtPct(bert.confidence)}`);
  let text = parts.join(" ｜ ") + ` · ${Number(data.latency_ms || 0).toFixed(1)}ms`;
  if (currentSampleGenre) text += ` · 示例真实类型：${currentSampleGenre}`;
  summary.textContent = text;
  box.appendChild(summary);

  const grid = document.createElement("div");
  grid.className = "model-grid";
  grid.appendChild(renderModelCard("TF-IDF 基线", tfidf, currentSampleGenre));
  grid.appendChild(renderModelCard("BERT 预训练模型", bert, currentSampleGenre));
  box.appendChild(grid);
  renderFeedback(data.id, box);
}

async function classify() {
  if (classifyBusy) return;
  const text = ($("classifyText").value || "").trim();
  if (!text) {
    $("classifyText").focus();
    return;
  }
  classifyBusy = true;
  $("classifyBtn").disabled = true;
  $("classifyBtn").textContent = "推理中";
  $("classifyResult").innerHTML = '<div class="summary-line">正在同时运行 TF-IDF 与 BERT…</div>';
  try {
    const data = await fetchJSON("/api/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    renderClassify(data);
    setBadge("classifyBadge", "分类完成", "");
    await loadHistory();
  } catch (e) {
    $("classifyResult").innerHTML = "";
    const err = document.createElement("div");
    err.className = "summary-line";
    err.textContent = "分类失败：" + e.message;
    $("classifyResult").appendChild(err);
    setBadge("classifyBadge", "请求失败", "amber");
  } finally {
    classifyBusy = false;
    $("classifyBtn").disabled = false;
    $("classifyBtn").textContent = "开始分类";
  }
}

function bind() {
  $("topK").addEventListener("input", () => {
    $("topKVal").textContent = $("topK").value;
  });
  $("askForm").addEventListener("submit", (e) => {
    e.preventDefault();
    ask($("question").value);
  });
  $("question").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      ask($("question").value);
    }
  });
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  });
  $("classifyBtn").addEventListener("click", classify);
  $("classifyText").addEventListener("input", () => {
    if (currentSampleText !== null && $("classifyText").value !== currentSampleText) {
      currentSampleGenre = null;
      currentSampleText = null;
    }
  });
  $("classifyText").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      classify();
    }
  });
  const sidebarToggle = $("sidebarToggle");
  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", () => {
      const layout = document.querySelector(".layout");
      setSidebarCollapsed(!layout.classList.contains("sidebar-collapsed"));
    });
  }
  document.querySelectorAll(".sidebar-card").forEach((card) => {
    const head = card.querySelector(".card-head");
    const toggle = card.querySelector(".card-toggle");
    if (!head || !toggle) return;
    head.addEventListener("click", () => {
      const next = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(next));
      toggle.textContent = next ? "⌄" : "›";
      card.classList.toggle("collapsed", !next);
    });
  });
  document.querySelectorAll(".rail-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setSidebarCollapsed(false);
      const section = document.getElementById(btn.dataset.target || "");
      if (!section) return;
      const toggle = section.querySelector(".card-toggle");
      if (toggle && toggle.getAttribute("aria-expanded") !== "true") {
        toggle.setAttribute("aria-expanded", "true");
        toggle.textContent = "⌄";
        section.classList.remove("collapsed");
      }
      section.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });
}

function setSidebarCollapsed(collapsed) {
  const layout = document.querySelector(".layout");
  const toggle = $("sidebarToggle");
  if (!layout || !toggle) return;
  layout.classList.toggle("sidebar-collapsed", collapsed);
  toggle.textContent = collapsed ? "»" : "«";
  toggle.setAttribute("aria-expanded", String(!collapsed));
  toggle.setAttribute("aria-label", collapsed ? "展开侧栏" : "收起侧栏");
  toggle.title = collapsed ? "展开侧栏" : "收起侧栏";
}

async function init() {
  bind();
  switchTab("recommend");
  const params = new URLSearchParams(location.search);
  const sidebarParam = params.get("sidebar");
  const collapsed = sidebarParam === "collapsed" ||
    (sidebarParam !== "expanded" && window.innerWidth <= 980);
  setSidebarCollapsed(collapsed);
  const topKParam = params.get("top_k");
  if (topKParam) {
    $("topK").value = topKParam;
    $("topKVal").textContent = topKParam;
  }
  const modeParam = params.get("mode");
  if (modeParam) $("mode").value = modeParam;
  if (params.get("capture") === "1") {
    document.querySelector(".messages").classList.add("capture");
  }
  try {
    const stats = await fetchJSON("/api/stats");
    renderStats(stats);
  } catch (e) {
    setBadge("modelStatus", "统计加载失败", "amber");
  }
  try { await loadExamples(); } catch (e) { /* ignore */ }
  try { await loadClassifySamples(); } catch (e) { /* ignore */ }
  try { await loadHistory(); } catch (e) { /* ignore */ }

  const q = params.get("q");
  const sample = params.get("sample");
  const tab = params.get("tab");
  if (q) {
    switchTab("recommend");
    $("question").value = q;
    ask(q);
  } else if (sample !== null) {
    const idx = Number(sample);
    if (Number.isInteger(idx) && classifySamples[idx]) {
      runSample(classifySamples[idx]);
    }
  } else if (tab) {
    switchTab(tab);
  }
}

init();
