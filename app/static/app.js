const GRAPH_NODE_WIDTH = 188;
const GRAPH_NODE_HEIGHT = 76;
const GRAPH_PADDING = 110;
const GRAPH_MIN_ZOOM = 0.45;
const GRAPH_MAX_ZOOM = 4.6;

const TASK_FLOW_RELATIONS = new Set(["precedes", "depends_on"]);
const CORE_RELATIONS = new Set([
  "contains",
  "precedes",
  "depends_on",
  "executed_by",
  "produces_result",
]);

const HIGHLIGHT_STYLES = {
  cycle: { fill: "#b74134", label: "Цикл" },
  duplicate: { fill: "#c4661f", label: "Дубликат" },
  isolated: { fill: "#6e5b3c", label: "Изолированная задача" },
  bottleneck: { fill: "#1f6f5a", label: "Узкое место" },
  no_incoming: { fill: "#836524", label: "Нет входящих связей" },
  no_outgoing: { fill: "#466772", label: "Нет исходящих связей" },
};
HIGHLIGHT_STYLES.cycle.label = "Подозрительная петля";
HIGHLIGHT_STYLES.high_risk = { fill: "#8d3d5f", label: "Высокий риск ошибки" };

const GRAPH_PROBLEM_OPTIONS = [
  { value: "all", label: "Все узлы" },
  { value: "cycle", label: "Только циклы" },
  { value: "duplicate", label: "Только дубликаты" },
  { value: "no_incoming", label: "Без входящих связей" },
  { value: "no_outgoing", label: "Без исходящих связей" },
  { value: "isolated", label: "Полностью изолированные" },
  { value: "bottleneck", label: "Кандидаты в узкие места" },
];
const cycleProblemOption = GRAPH_PROBLEM_OPTIONS.find((option) => option.value === "cycle");
if (cycleProblemOption) {
  cycleProblemOption.label = "Подозрительные петли";
}
GRAPH_PROBLEM_OPTIONS.push({ value: "high_risk", label: "Высокий риск ошибки" });

const GRAPH_RELATION_OPTIONS = [
  { value: "all", label: "Все связи" },
  { value: "core", label: "Ключевые связи" },
  { value: "task_flow", label: "Только поток задач" },
  { value: "explicit", label: "Только явно заданные" },
];

const BOTTLENECK_REASON_LABELS = {
  high_intermediation: "высокая посредническая роль",
  many_prerequisites: "много входных зависимостей",
  many_dependents: "много зависимых задач",
  assigned_to_busy_performer: "назначено перегруженному исполнителю",
};
BOTTLENECK_REASON_LABELS.long_duration = "длительное выполнение";
BOTTLENECK_REASON_LABELS.high_error_probability = "высокая вероятность ошибки";

const SEVERITY_LABELS = {
  high: "Высокий приоритет",
  medium: "Средний приоритет",
  low: "Наблюдение",
};

const state = {
  schema: {
    entity_labels: {},
    relation_labels: {},
    supported_formats: {},
  },
  demos: [],
  snapshots: [],
  payload: null,
  rawInput: "",
  sourceFormat: "auto",
  analysisData: null,
  queryCatalog: [],
  queryHistory: [],
  baseReportHtml: "",
  graphData: null,
  currentGraphView: null,
  graphViewport: null,
  graphBaseViewport: null,
  graphDrag: null,
  graphSuppressClick: false,
  selectedNodeId: null,
  graphFilters: {
    search: "",
    problem: "all",
    relationMode: "all",
    showDerived: true,
    showEdgeLabels: false,
    typeVisibility: {},
  },
};

const elements = {
  input: document.getElementById("json-input"),
  sourceFormat: document.getElementById("source-format"),
  demoSelect: document.getElementById("demo-select"),
  loadDemo: document.getElementById("load-demo"),
  snapshotSelect: document.getElementById("snapshot-select"),
  loadSnapshot: document.getElementById("load-snapshot"),
  fileInput: document.getElementById("file-input"),
  analyze: document.getElementById("analyze-process"),
  saveSnapshot: document.getElementById("save-snapshot"),
  toggleSource: document.getElementById("toggle-source"),
  status: document.getElementById("status-banner"),
  editorMeta: document.getElementById("editor-meta"),
  editorSource: document.getElementById("editor-source"),
  empty: document.getElementById("analysis-empty"),
  results: document.getElementById("analysis-results"),
  summaryCards: document.getElementById("summary-cards"),
  processMetrics: document.getElementById("process-metrics-list"),
  taskTypes: document.getElementById("task-types-list"),
  manualWork: document.getElementById("manual-work-list"),
  approvalIssues: document.getElementById("approval-issues-list"),
  performerLoad: document.getElementById("performer-load-list"),
  highRiskTasks: document.getElementById("high-risk-tasks-list"),
  validationErrors: document.getElementById("validation-errors"),
  validationWarnings: document.getElementById("validation-warnings"),
  cycles: document.getElementById("cycles-list"),
  duplicates: document.getElementById("duplicates-list"),
  noIncoming: document.getElementById("no-incoming-list"),
  noOutgoing: document.getElementById("no-outgoing-list"),
  isolated: document.getElementById("isolated-list"),
  overloaded: document.getElementById("overloaded-list"),
  resources: document.getElementById("resources-list"),
  bottlenecks: document.getElementById("bottlenecks-list"),
  connectivity: document.getElementById("connectivity-list"),
  recommendations: document.getElementById("recommendations-list"),
  sequences: document.getElementById("sequences-list"),
  longestPaths: document.getElementById("longest-paths-list"),
  entityCounts: document.getElementById("entity-counts-list"),
  relationCounts: document.getElementById("relation-counts-list"),
  graph: document.getElementById("graph-canvas"),
  graphViewport: document.getElementById("graph-viewport"),
  graphLegend: document.getElementById("graph-legend"),
  graphSearch: document.getElementById("graph-search"),
  graphSearchButton: document.getElementById("graph-search-button"),
  graphProblemFilter: document.getElementById("graph-problem-filter"),
  graphRelationMode: document.getElementById("graph-relation-mode"),
  graphShowDerived: document.getElementById("graph-show-derived"),
  graphShowEdgeLabels: document.getElementById("graph-show-edge-labels"),
  graphTypeFilters: document.getElementById("graph-type-filters"),
  graphResetFilters: document.getElementById("graph-reset-filters"),
  graphZoomIn: document.getElementById("graph-zoom-in"),
  graphZoomOut: document.getElementById("graph-zoom-out"),
  graphFit: document.getElementById("graph-fit"),
  graphResetSelection: document.getElementById("graph-reset-selection"),
  graphDetails: document.getElementById("graph-details"),
  querySelect: document.getElementById("query-select"),
  queryTargetGroup: document.getElementById("query-target-group"),
  queryTargetSelect: document.getElementById("query-target-select"),
  runQuery: document.getElementById("run-query"),
  queryResult: document.getElementById("query-result"),
  reportFrame: document.getElementById("report-frame"),
  exportHtml: document.getElementById("export-html"),
  exportTxt: document.getElementById("export-txt"),
  exportPdf: document.getElementById("export-pdf"),
};

function setStatus(message, tone = "neutral") {
  elements.status.textContent = message;
  elements.status.className = `status status-${tone}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll("\"", "&quot;")
    .replaceAll("'", "&#039;");
}

function normalizeText(value) {
  return String(value ?? "").trim().toLowerCase();
}

function entityLabel(type) {
  return state.schema.entity_labels?.[type] || type;
}

function relationLabel(relation) {
  return state.schema.relation_labels?.[relation] || relation;
}

function problemLabel(problem) {
  return HIGHLIGHT_STYLES[problem]?.label || problem;
}

function severityLabel(severity) {
  return SEVERITY_LABELS[severity] || severity;
}

function loadLevelLabel(level) {
  const labels = {
    critical: "критическая",
    high: "высокая",
    medium: "средняя",
    low: "низкая",
  };
  return labels[level] || level || "не указан";
}

function taskTypeLabel(taskType) {
  const labels = {
    manual: "Ручная",
    automatic: "Автоматическая",
    control_point: "Контрольная точка",
  };
  return labels[taskType] || taskType || "не указан";
}

function formatPercent(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "н/д";
  }
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

function formatMinutes(value) {
  if (value === null || value === undefined || value === "") {
    return "н/д";
  }
  return `${Number(value).toFixed(Number(value) % 1 === 0 ? 0 : 1)} мин`;
}

function formatBottleneckReasons(reasons) {
  return reasons.map((reason) => BOTTLENECK_REASON_LABELS[reason] || reason).join(", ");
}

function renderSimpleList(container, items, formatter, emptyMessage) {
  if (!items || items.length === 0) {
    container.innerHTML = `<p class="empty-copy">${escapeHtml(emptyMessage)}</p>`;
    return;
  }
  container.innerHTML = `<ul>${items.map((item) => `<li>${formatter(item)}</li>`).join("")}</ul>`;
}

function renderKeyValueList(container, items, emptyMessage) {
  if (!items.length) {
    container.innerHTML = `<p class="empty-copy">${escapeHtml(emptyMessage)}</p>`;
    return;
  }
  container.innerHTML = `<ul>${items
    .map(
      (item) =>
        `<li><strong>${escapeHtml(item.label)}</strong>: ${escapeHtml(item.value)}</li>`
    )
    .join("")}</ul>`;
}

function createSvgElement(name, attributes) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
  return element;
}

function wrapLabel(label) {
  const words = String(label).split(/\s+/);
  const lines = [];
  let current = "";
  words.forEach((word) => {
    const candidate = current ? `${current} ${word}` : word;
    if (candidate.length > 22 && current) {
      lines.push(current);
      current = word;
      return;
    }
    current = candidate;
  });
  if (current) {
    lines.push(current);
  }
  return lines.slice(0, 3);
}

function setAnalysisMode(active) {
  document.body.classList.toggle("analysis-active", active);
  elements.editorMeta.hidden = !active;
}

function setSourceCollapsed(collapsed) {
  elements.editorSource.hidden = collapsed;
  elements.toggleSource.textContent = collapsed ? "Показать источник" : "Свернуть источник";
}

function resetAnalysisState() {
  state.payload = null;
  state.analysisData = null;
  state.queryCatalog = [];
  state.queryHistory = [];
  state.baseReportHtml = "";
  state.graphData = null;
  state.currentGraphView = null;
  state.graphViewport = null;
  state.graphBaseViewport = null;
  state.selectedNodeId = null;
  elements.results.hidden = true;
  elements.empty.hidden = false;
  elements.summaryCards.innerHTML = "";
  elements.queryResult.innerHTML = "";
  elements.reportFrame.srcdoc = "";
  elements.graph.innerHTML = "";
  renderGraphDetails();
  setAnalysisMode(false);
}

function getInputText() {
  return elements.input.value.trim();
}

function syncSourceFormatOptions() {
  const previousValue = elements.sourceFormat.value || state.sourceFormat || "auto";
  const options = [
    { value: "auto", label: "Автоопределение" },
    ...Object.entries(state.schema.supported_formats || {}).map(([value, label]) => ({
      value,
      label,
    })),
  ];
  elements.sourceFormat.innerHTML = options
    .map((option) => `<option value="${escapeHtml(option.value)}">${escapeHtml(option.label)}</option>`)
    .join("");
  elements.sourceFormat.value = options.some((option) => option.value === previousValue)
    ? previousValue
    : "auto";
}

function renderDemoOptions() {
  if (!state.demos.length) {
    elements.demoSelect.innerHTML = '<option value="">Нет демонстрационных сценариев</option>';
    return;
  }
  elements.demoSelect.innerHTML = state.demos
    .map(
      (demo) =>
        `<option value="${escapeHtml(demo.id)}">${escapeHtml(demo.label)} (${escapeHtml(
          demo.source_format
        )})</option>`
    )
    .join("");
}

function renderSnapshotOptions() {
  if (!state.snapshots.length) {
    elements.snapshotSelect.innerHTML = '<option value="">Снимки пока не сохранены</option>';
    return;
  }
  elements.snapshotSelect.innerHTML = state.snapshots
    .map((snapshot) => {
      const date = snapshot.created_at
        ? new Date(snapshot.created_at).toLocaleString("ru-RU")
        : "без даты";
      return `<option value="${escapeHtml(snapshot.id)}">${escapeHtml(snapshot.name)} | ${escapeHtml(
        date
      )}</option>`;
    })
    .join("");
}

function renderEditorMeta(body) {
  const summary = body.analysis.summary;
  const payload = body.normalized_payload;
  const chips = [
    { label: "Процесс", value: body.process.name },
    { label: "Формат", value: body.source_format },
    { label: "Задач", value: payload.tasks?.length || 0 },
    { label: "Исполнителей", value: payload.performers?.length || 0 },
    { label: "Ресурсов", value: payload.resources?.length || 0 },
    { label: "Сущностей", value: summary.entity_count },
    { label: "Связей", value: summary.relation_count },
  ];
  chips.push({ label: "Длительность", value: formatMinutes(summary.total_duration_minutes) });
  chips.push({ label: "Средний риск", value: formatPercent(summary.average_error_probability) });
  elements.editorMeta.innerHTML = chips
    .map(
      (chip) =>
        `<div class="editor-meta-chip">${escapeHtml(chip.label)}: ${escapeHtml(chip.value)}</div>`
    )
    .join("");
}

function renderSummary(body) {
  const summary = body.analysis.summary;
  const cards = [
    { label: "Процесс", value: body.process.name },
    { label: "Сущности", value: summary.entity_count },
    { label: "Связи", value: summary.relation_count },
    { label: "Типы сущностей", value: Object.keys(summary.entity_counts || {}).length },
    { label: "Источник", value: body.source_format.toUpperCase() },
  ];
  cards.push({ label: "Суммарная длительность", value: formatMinutes(summary.total_duration_minutes) });
  cards.push({ label: "Средний риск ошибки", value: formatPercent(summary.average_error_probability) });
  cards.push({ label: "Подозрительные петли", value: summary.suspicious_loop_count ?? 0 });
  cards.push({ label: "Ручные операции", value: formatPercent(summary.manual_task_share) });
  elements.summaryCards.innerHTML = cards
    .map(
      (card) => `
        <article class="summary-card">
          <span>${escapeHtml(card.label)}</span>
          <strong>${escapeHtml(card.value)}</strong>
        </article>
      `
    )
    .join("");
}

function renderValidation(validation) {
  renderSimpleList(
    elements.validationErrors,
    validation.errors,
    (item) => `<strong>${escapeHtml(item.code)}</strong>: ${escapeHtml(item.message)}`,
    "Критических ошибок не обнаружено."
  );
  renderSimpleList(
    elements.validationWarnings,
    validation.warnings,
    (item) => `<strong>${escapeHtml(item.code)}</strong>: ${escapeHtml(item.message)}`,
    "Предупреждения отсутствуют."
  );
}

function renderOperationalMetrics(analysis) {
  const summary = analysis.summary || {};
  const distribution = analysis.task_type_distribution || {};

  renderSimpleList(
    elements.processMetrics,
    [
      { label: "Суммарная длительность процесса", value: formatMinutes(summary.total_duration_minutes) },
      { label: "Средняя длительность задачи", value: formatMinutes(summary.average_task_duration_minutes) },
      { label: "Средняя вероятность ошибки", value: formatPercent(summary.average_error_probability) },
      { label: "Наблюдаемые циклы", value: analysis.loop_statistics?.observed_loops ?? 0 },
      { label: "Подозрительные петли", value: analysis.loop_statistics?.suspicious_loops ?? 0 },
      { label: "Обычные рабочие возвраты", value: analysis.loop_statistics?.regular_loops ?? 0 },
    ],
    (item) => `<strong>${escapeHtml(item.label)}</strong>: ${escapeHtml(item.value)}`,
    "Процессные показатели пока не рассчитаны."
  );

  renderSimpleList(
    elements.taskTypes,
    [
      {
        label: "Ручные задачи",
        value: `${distribution.manual_count ?? 0} (${formatPercent(distribution.shares?.manual)})`,
      },
      {
        label: "Автоматические задачи",
        value: `${distribution.automatic_count ?? 0} (${formatPercent(distribution.shares?.automatic)})`,
      },
      {
        label: "Контрольные точки",
        value: `${distribution.control_point_count ?? 0} (${formatPercent(distribution.shares?.control_point)})`,
      },
    ],
    (item) => `<strong>${escapeHtml(item.label)}</strong>: ${escapeHtml(item.value)}`,
    "Типы задач пока не определены."
  );

  renderSimpleList(
    elements.manualWork,
    analysis.excessive_manual_work || [],
    (item) =>
      `Ручных задач: <strong>${escapeHtml(item.count)}</strong>, доля: <strong>${escapeHtml(
        formatPercent(item.share)
      )}</strong>${item.labels?.length ? `, этапы: ${escapeHtml(item.labels.join(", "))}` : ""}`,
    "Избыточная доля ручных операций не обнаружена."
  );

  renderSimpleList(
    elements.approvalIssues,
    analysis.excessive_approval_stages || [],
    (item) =>
      `Контрольных точек: <strong>${escapeHtml(item.count)}</strong>, доля: <strong>${escapeHtml(
        formatPercent(item.share)
      )}</strong>, максимальная цепочка согласований: <strong>${escapeHtml(item.max_chain)}</strong>`,
    "Избыточные этапы согласования не выделены."
  );

  renderSimpleList(
    elements.performerLoad,
    analysis.performer_load || [],
    (item) =>
      `${escapeHtml(item.label)}: уровень <strong>${escapeHtml(loadLevelLabel(item.load_level))}</strong>, загрузка <strong>${escapeHtml(
        `${item.utilization_percent}%`
      )}</strong>, задач ${escapeHtml(item.task_count)}, длительность ${escapeHtml(
        formatMinutes(item.total_duration_minutes)
      )}`,
    "Показатели нагрузки исполнителей пока не рассчитаны."
  );

  renderSimpleList(
    elements.highRiskTasks,
    analysis.high_risk_tasks || [],
    (item) =>
      `${escapeHtml(item.label)}: ${escapeHtml(taskTypeLabel(item.task_type))}, ${escapeHtml(
        formatMinutes(item.duration_minutes)
      )}, риск ${escapeHtml(formatPercent(item.error_probability))}${
        item.performer_label ? `, исполнитель: ${escapeHtml(item.performer_label)}` : ""
      }`,
    "Критичные по риску задачи не выделены."
  );
}

function renderFindings(analysis) {
  renderSimpleList(
    elements.cycles,
    analysis.cycles,
    (cycle) => escapeHtml(cycle.map((item) => item.label).join(" -> ")),
    "Циклические зависимости не обнаружены."
  );
  renderSimpleList(
    elements.duplicates,
    analysis.duplicate_tasks,
    (group) => escapeHtml(group.labels.join(", ")),
    "Подозрительных дублей задач не найдено."
  );
  renderSimpleList(
    elements.noIncoming,
    analysis.tasks_without_incoming_links,
    (item) => escapeHtml(item.label),
    "Все задачи имеют входящие связи."
  );
  renderSimpleList(
    elements.noOutgoing,
    analysis.tasks_without_outgoing_links,
    (item) => escapeHtml(item.label),
    "Все задачи имеют исходящие связи."
  );
  renderSimpleList(
    elements.isolated,
    analysis.isolated_tasks,
    (item) => escapeHtml(item.label),
    "Полностью изолированных задач не обнаружено."
  );
  renderSimpleList(
    elements.overloaded,
    analysis.overloaded_performers,
    (item) =>
      `${escapeHtml(item.label)}: ${escapeHtml(item.task_count)} задач, уровень ${escapeHtml(
        loadLevelLabel(item.load_level)
      )}, загрузка ${escapeHtml(`${item.utilization_percent}%`)}`,
    "Явно перегруженные исполнители не выделены."
  );
  renderSimpleList(
    elements.resources,
    analysis.shared_resources,
    (item) =>
      `${escapeHtml(item.label)}: ${escapeHtml(item.tasks.map((task) => task.label).join(", "))}`,
    "Конфликтов по общим ресурсам не найдено."
  );
  renderSimpleList(
    elements.bottlenecks,
    analysis.bottlenecks,
    (item) => `${escapeHtml(item.label)}: ${escapeHtml(formatBottleneckReasons(item.reasons))}`,
    "Выраженные узкие места не определены."
  );
  renderSimpleList(
    elements.connectivity,
    analysis.high_connectivity_nodes,
    (item) => `${escapeHtml(item.label)} (${escapeHtml(entityLabel(item.type))}): ${escapeHtml(item.degree)}`,
    "Узлы повышенной связности не обнаружены."
  );
  renderSimpleList(
    elements.sequences,
    analysis.execution_sequences,
    (sequence) => escapeHtml(sequence.map((item) => item.label).join(" -> ")),
    "Последовательности выполнения не построены."
  );
  renderSimpleList(
    elements.longestPaths,
    analysis.longest_paths || [],
    (path) => escapeHtml(path.map((item) => item.label).join(" -> ")),
    "Выделенные длинные пути отсутствуют."
  );
}

function renderCounts(summary) {
  const entityItems = Object.entries(summary.entity_counts || {}).map(([type, count]) => ({
    label: entityLabel(type),
    value: count,
  }));
  const relationItems = Object.entries(summary.relation_counts || {}).map(([type, count]) => ({
    label: relationLabel(type),
    value: count,
  }));
  renderKeyValueList(elements.entityCounts, entityItems, "Типы сущностей пока не подсчитаны.");
  renderKeyValueList(elements.relationCounts, relationItems, "Типы связей пока не подсчитаны.");
}

function renderRecommendations(recommendations) {
  if (!recommendations || recommendations.length === 0) {
    elements.recommendations.innerHTML = '<p class="empty-copy">Рекомендации пока не сформированы.</p>';
    return;
  }
  elements.recommendations.innerHTML = recommendations
    .map(
      (item) => `
        <article class="recommendation-card" data-severity="${escapeHtml(item.severity)}">
          <span class="severity-badge">${escapeHtml(severityLabel(item.severity))}</span>
          <h4>${escapeHtml(item.title)}</h4>
          <p>${escapeHtml(item.description)}</p>
        </article>
      `
    )
    .join("");
}

function populateQueryTargets() {
  const definition = state.queryCatalog.find((item) => item.name === elements.querySelect.value);
  if (!definition || !definition.target_type) {
    elements.queryTargetGroup.hidden = true;
    elements.queryTargetSelect.innerHTML = "";
    return;
  }
  elements.queryTargetGroup.hidden = false;
  elements.queryTargetSelect.innerHTML = definition.targets
    .map((target) => `<option value="${escapeHtml(target.id)}">${escapeHtml(target.label)}</option>`)
    .join("");
}

function renderQueryCatalog(catalog) {
  state.queryCatalog = catalog || [];
  if (!state.queryCatalog.length) {
    elements.querySelect.innerHTML = '<option value="">Запросы недоступны</option>';
    elements.queryTargetGroup.hidden = true;
    return;
  }
  elements.querySelect.innerHTML = state.queryCatalog
    .map((query) => `<option value="${escapeHtml(query.name)}">${escapeHtml(query.label)}</option>`)
    .join("");
  populateQueryTargets();
}

function formatQueryItem(item) {
  const label = item.label || JSON.stringify(item);
  const meta = [];
  if (item.type) {
    meta.push(entityLabel(item.type));
  }
  if (typeof item.dependency_score === "number") {
    meta.push(`индекс зависимостей: ${item.dependency_score}`);
  }
  if (Array.isArray(item.meta)) {
    item.meta.filter(Boolean).forEach((value) => meta.push(value));
  }
  return meta.length ? `${label} (${meta.join(", ")})` : label;
}

function renderQueryResult(result) {
  if (!result.items || result.items.length === 0) {
    elements.queryResult.innerHTML = `<p class="empty-copy">${escapeHtml(result.empty_message)}</p>`;
    return;
  }

  if (result.mode === "paths") {
    elements.queryResult.innerHTML = `
      <strong>${escapeHtml(result.title)}</strong>
      <p>${escapeHtml(result.target_label || "")}</p>
      <ul>${result.items
        .map((path) => `<li>${escapeHtml(path.map((step) => step.label).join(" -> "))}</li>`)
        .join("")}</ul>
    `;
    return;
  }

  elements.queryResult.innerHTML = `
    <strong>${escapeHtml(result.title)}</strong>
    <p>${escapeHtml(result.target_label || "Без привязки к конкретному элементу")}</p>
    <ul>${result.items.map((item) => `<li>${escapeHtml(formatQueryItem(item))}</li>`).join("")}</ul>
  `;
}

function buildQueryHistoryMarkup() {
  if (!state.queryHistory.length) {
    return "";
  }

  const blocks = state.queryHistory
    .map((entry) => {
      const items =
        entry.mode === "paths"
          ? entry.items.map((path) => path.map((step) => step.label).join(" -> "))
          : entry.items.map((item) => formatQueryItem(item));
      return `
        <section style="background:rgba(255,255,255,0.82);border:1px solid rgba(18,52,59,0.12);border-radius:16px;padding:18px 20px;margin-bottom:18px;">
          <h3 style="margin-top:0;">${escapeHtml(entry.title)}</h3>
          <p>${escapeHtml(entry.target_label || "Без привязки к конкретному элементу")}</p>
          ${items.length ? `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>` : `<p>${escapeHtml(entry.empty_message)}</p>`}
        </section>
      `;
    })
    .join("");

  return `<section><h2>Результаты пользовательских запросов</h2>${blocks}</section>`;
}

function injectQueryHistory(reportHtml) {
  if (!state.queryHistory.length) {
    return reportHtml;
  }
  const addon = buildQueryHistoryMarkup();
  return reportHtml.includes("</body>") ? reportHtml.replace("</body>", `${addon}</body>`) : reportHtml + addon;
}

function updateReportPreview() {
  if (!state.baseReportHtml) {
    elements.reportFrame.srcdoc = "";
    return;
  }
  elements.reportFrame.srcdoc = injectQueryHistory(state.baseReportHtml);
}

function getGraphScreenSize() {
  const rect = elements.graphViewport.getBoundingClientRect();
  return {
    width: Math.max(rect.width || 0, 360),
    height: Math.max(rect.height || 0, 420),
  };
}

function createFittedViewport(graph) {
  const screen = getGraphScreenSize();
  const paddedWidth = graph.width + GRAPH_PADDING * 2;
  const paddedHeight = graph.height + GRAPH_PADDING * 2;
  const screenAspect = screen.width / screen.height;
  let width = paddedWidth;
  let height = paddedHeight;

  if (width / height > screenAspect) {
    height = width / screenAspect;
  } else {
    width = height * screenAspect;
  }

  return {
    x: (graph.width - width) / 2,
    y: (graph.height - height) / 2,
    width,
    height,
  };
}

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function clampGraphViewport(viewport) {
  if (!state.currentGraphView || !state.graphBaseViewport) {
    return viewport;
  }

  const screen = getGraphScreenSize();
  const aspect = screen.width / screen.height;
  const minWidth = Math.max(220, state.graphBaseViewport.width / GRAPH_MAX_ZOOM);
  const maxWidth = state.graphBaseViewport.width / GRAPH_MIN_ZOOM;
  const width = clamp(viewport.width, minWidth, maxWidth);
  const height = width / aspect;
  const limitX = GRAPH_PADDING * 1.4;
  const limitY = GRAPH_PADDING * 1.4;
  const minX = -limitX;
  const maxX = state.currentGraphView.width - width + limitX;
  const minY = -limitY;
  const maxY = state.currentGraphView.height - height + limitY;

  return {
    x: maxX >= minX ? clamp(viewport.x, minX, maxX) : (state.currentGraphView.width - width) / 2,
    y: maxY >= minY ? clamp(viewport.y, minY, maxY) : (state.currentGraphView.height - height) / 2,
    width,
    height,
  };
}

function applyGraphViewport() {
  if (!state.graphViewport) {
    return;
  }

  const { x, y, width, height } = state.graphViewport;
  elements.graph.setAttribute("viewBox", `${x} ${y} ${width} ${height}`);

  const zoom = state.graphBaseViewport ? state.graphBaseViewport.width / width : 1;
  elements.graph.querySelectorAll(".edge-label").forEach((label) => {
    const isActive = label.classList.contains("is-active");
    const showPassiveLabels = state.graphFilters.showEdgeLabels && zoom >= 1.25;
    label.style.opacity = isActive ? "1" : showPassiveLabels ? "0.82" : "0";
  });
  elements.graph.querySelectorAll(".node-type").forEach((label) => {
    label.style.opacity = zoom >= 0.9 ? "1" : "0.78";
  });
}

function setGraphViewport(viewport) {
  state.graphViewport = clampGraphViewport(viewport);
  applyGraphViewport();
}

function fitGraphToViewport() {
  if (!state.currentGraphView) {
    return;
  }
  state.graphBaseViewport = createFittedViewport(state.currentGraphView);
  setGraphViewport(state.graphBaseViewport);
}

function zoomGraph(factor, anchor = null) {
  if (!state.graphViewport) {
    return;
  }

  const screen = getGraphScreenSize();
  const current = state.graphViewport;
  const point = anchor || { x: screen.width / 2, y: screen.height / 2 };
  const worldX = current.x + (point.x / screen.width) * current.width;
  const worldY = current.y + (point.y / screen.height) * current.height;
  const width = current.width * factor;
  const height = current.height * factor;

  setGraphViewport({
    x: worldX - (point.x / screen.width) * width,
    y: worldY - (point.y / screen.height) * height,
    width,
    height,
  });
}

function readDataAttribute(element, name) {
  if (!element || typeof element.getAttribute !== "function") {
    return null;
  }
  return element.getAttribute(`data-${name}`);
}

function findGraphNodeElement(target) {
  let current = target;
  while (current && current !== elements.graphViewport) {
    if (readDataAttribute(current, "node-id")) {
      return current;
    }
    current = current.parentNode;
  }
  return null;
}

function getNodeSearchMatches() {
  const term = normalizeText(state.graphFilters.search);
  if (!term || !state.currentGraphView) {
    return new Set();
  }
  return new Set(
    state.currentGraphView.nodes
      .filter((node) => normalizeText(node.label).includes(term) || normalizeText(node.id).includes(term))
      .map((node) => node.id)
  );
}

function updateSelectedNodeStyles() {
  const selectedId = state.selectedNodeId;
  const connectedIds = new Set(selectedId ? [selectedId] : []);

  elements.graph.querySelectorAll(".graph-edge, .graph-edge-label").forEach((edge) => {
    if (!selectedId) {
      edge.classList.remove("is-active", "is-muted");
      return;
    }
    const isActive =
      readDataAttribute(edge, "source") === selectedId ||
      readDataAttribute(edge, "target") === selectedId;
    edge.classList.toggle("is-active", isActive);
    edge.classList.toggle("is-muted", !isActive);
    if (isActive) {
      connectedIds.add(readDataAttribute(edge, "source"));
      connectedIds.add(readDataAttribute(edge, "target"));
    }
  });

  elements.graph.querySelectorAll(".graph-node").forEach((node) => {
    const nodeId = readDataAttribute(node, "node-id");
    const isSelected = nodeId === selectedId;
    const isConnected = connectedIds.has(nodeId);
    node.classList.toggle("is-selected", isSelected);
    node.classList.toggle("is-connected", !isSelected && isConnected && Boolean(selectedId));
    node.classList.toggle("is-muted", Boolean(selectedId) && !isConnected);
  });

  applyGraphViewport();
}

function findGraphNodeData(nodeId) {
  return state.graphData?.nodes.find((item) => item.id === nodeId) || null;
}

function graphNodeLabel(nodeId) {
  return findGraphNodeData(nodeId)?.label || nodeId || "не указан";
}

function renderGraphDetails() {
  if (!state.graphData || !state.selectedNodeId) {
    elements.graphDetails.innerHTML = `
      <h4>Выбранный узел</h4>
      <p class="empty-copy">Выберите элемент графа, чтобы увидеть его тип, идентификатор и ближайшие связи.</p>
    `;
    return;
  }

  const node = findGraphNodeData(state.selectedNodeId);
  if (!node) {
    state.selectedNodeId = null;
    renderGraphDetails();
    return;
  }

  const incoming = state.graphData.edges
    .filter((edge) => edge.target === node.id)
    .slice(0, 8)
    .map((edge) => {
      return `${source ? source.label : edge.source} — ${relationLabel(edge.relation)}`;
    });
  const outgoing = state.graphData.edges
    .filter((edge) => edge.source === node.id)
    .slice(0, 8)
    .map((edge) => {
      const target = state.graphData.nodes.find((item) => item.id === edge.target);
      return `${relationLabel(edge.relation)} — ${target ? target.label : edge.target}`;
    });
  const problemTags = node.problem_tags || [];

  elements.graphDetails.innerHTML = `
    <h4>Выбранный узел</h4>
    <div class="graph-detail-meta">
      <div class="graph-detail-item"><span class="graph-detail-title">Название:</span> ${escapeHtml(node.label)}</div>
      <div class="graph-detail-item"><span class="graph-detail-title">Тип:</span> ${escapeHtml(entityLabel(node.type))}</div>
      <div class="graph-detail-item"><span class="graph-detail-title">Идентификатор:</span> <code>${escapeHtml(node.id)}</code></div>
      <div class="graph-detail-item"><span class="graph-detail-title">Описание:</span> ${escapeHtml(node.description || "не указано")}</div>
    </div>
    <div class="list-block">
      <h4>Проблемные метки</h4>
      ${
        problemTags.length
          ? `<div class="problem-tags">${problemTags
              .map((tag) => `<span class="problem-tag">${escapeHtml(problemLabel(tag))}</span>`)
              .join("")}</div>`
          : `<p class="empty-copy">Для выбранного узла специальные проблемные метки не назначены.</p>`
      }
    </div>
    <div class="list-block">
      <h4>Входящие связи</h4>
      ${
        incoming.length
          ? `<ul>${incoming.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : `<p class="empty-copy">Входящие связи не выделены.</p>`
      }
    </div>
    <div class="list-block">
      <h4>Исходящие связи</h4>
      ${
        outgoing.length
          ? `<ul>${outgoing.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : `<p class="empty-copy">Исходящие связи не выделены.</p>`
      }
    </div>
  `;
  elements.graphDetails.scrollTop = 0;
}

renderGraphDetails = function renderGraphDetailsEnhanced() {
  if (!state.graphData || !state.selectedNodeId) {
    elements.graphDetails.innerHTML = `
      <h4>Выбранный узел</h4>
      <p class="empty-copy">Выберите элемент графа, чтобы увидеть его тип, идентификатор, метрики и ближайшие связи.</p>
    `;
    return;
  }

  const node = findGraphNodeData(state.selectedNodeId);
  if (!node) {
    state.selectedNodeId = null;
    renderGraphDetails();
    return;
  }

  const incoming = state.graphData.edges
    .filter((edge) => edge.target === node.id)
    .slice(0, 8)
    .map((edge) => `${graphNodeLabel(edge.source)} -> ${relationLabel(edge.relation)}`);
  const outgoing = state.graphData.edges
    .filter((edge) => edge.source === node.id)
    .slice(0, 8)
    .map((edge) => `${relationLabel(edge.relation)} -> ${graphNodeLabel(edge.target)}`);
  const problemTags = node.problem_tags || [];

  const detailItems = [
    { label: "Название", value: node.label },
    { label: "Тип", value: entityLabel(node.type) },
    { label: "Идентификатор", value: `<code>${escapeHtml(node.id)}</code>`, raw: true },
    { label: "Описание", value: escapeHtml(node.description || "не указано"), raw: true },
  ];
  if (node.type === "task") {
    detailItems.push({ label: "Тип задачи", value: taskTypeLabel(node.task_type) });
    detailItems.push({ label: "Длительность", value: formatMinutes(node.duration_minutes) });
    detailItems.push({ label: "Вероятность ошибки", value: formatPercent(node.error_probability) });
    detailItems.push({
      label: "Ответственная роль",
      value: graphNodeLabel(node.responsible_role_id),
    });
    detailItems.push({
      label: "Роль принятия решения",
      value: graphNodeLabel(node.decision_role_id),
    });
  }

  const detailMarkup = detailItems
    .map((item) => {
      const value = item.raw ? item.value : escapeHtml(item.value);
      return `<div class="graph-detail-item"><span class="graph-detail-title">${escapeHtml(
        item.label
      )}:</span> ${value}</div>`;
    })
    .join("");

  elements.graphDetails.innerHTML = `
    <h4>Выбранный узел</h4>
    <div class="graph-detail-meta">${detailMarkup}</div>
    <div class="list-block">
      <h4>Проблемные метки</h4>
      ${
        problemTags.length
          ? `<div class="problem-tags">${problemTags
              .map((tag) => `<span class="problem-tag">${escapeHtml(problemLabel(tag))}</span>`)
              .join("")}</div>`
          : `<p class="empty-copy">Для выбранного узла специальные проблемные метки не назначены.</p>`
      }
    </div>
    <div class="list-block">
      <h4>Входящие связи</h4>
      ${
        incoming.length
          ? `<ul>${incoming.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : `<p class="empty-copy">Входящие связи не выделены.</p>`
      }
    </div>
    <div class="list-block">
      <h4>Исходящие связи</h4>
      ${
        outgoing.length
          ? `<ul>${outgoing.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : `<p class="empty-copy">Исходящие связи не выделены.</p>`
      }
    </div>
  `;
  elements.graphDetails.scrollTop = 0;
};

function selectGraphNode(nodeId) {
  state.selectedNodeId = nodeId;
  updateSelectedNodeStyles();
  renderGraphDetails();
}

function clearGraphSelection() {
  state.selectedNodeId = null;
  updateSelectedNodeStyles();
  renderGraphDetails();
}

function renderGraphLegend() {
  elements.graphLegend.innerHTML = Object.values(HIGHLIGHT_STYLES)
    .map(
      (item) => `
        <div class="legend-item">
          <span class="legend-swatch" style="background:${item.fill}"></span>
          <span>${escapeHtml(item.label)}</span>
        </div>
      `
    )
    .join("");
}

function initializeGraphFilters(graph) {
  state.graphFilters.search = "";
  state.graphFilters.problem = "all";
  state.graphFilters.relationMode = "all";
  state.graphFilters.showDerived = true;
  state.graphFilters.showEdgeLabels = false;
  state.graphFilters.typeVisibility = Object.fromEntries(
    (graph.type_order || []).map((type) => [type, true])
  );

  elements.graphSearch.value = "";
  elements.graphProblemFilter.value = "all";
  elements.graphRelationMode.value = "all";
  elements.graphShowDerived.checked = true;
  elements.graphShowEdgeLabels.checked = false;
  renderGraphTypeFilters();
}

function renderGraphTypeFilters() {
  if (!state.graphData) {
    elements.graphTypeFilters.innerHTML = "";
    return;
  }
  elements.graphTypeFilters.innerHTML = (state.graphData.type_order || [])
    .map(
      (type) => `
        <label class="type-chip">
          <input type="checkbox" data-type="${escapeHtml(type)}" ${
            state.graphFilters.typeVisibility[type] ? "checked" : ""
          }>
          <span>${escapeHtml(entityLabel(type))}</span>
        </label>
      `
    )
    .join("");

  elements.graphTypeFilters.querySelectorAll("input[type='checkbox']").forEach((input) => {
    input.addEventListener("change", (event) => {
      const type = event.currentTarget.getAttribute("data-type");
      state.graphFilters.typeVisibility[type] = event.currentTarget.checked;
      renderGraph();
    });
  });
}

function isNodeVisible(node) {
  if (state.graphFilters.typeVisibility[node.type] === false) {
    return false;
  }
  if (state.graphFilters.problem !== "all" && !(node.problem_tags || []).includes(state.graphFilters.problem)) {
    return false;
  }
  return true;
}

function isEdgeVisible(edge) {
  if (!state.graphFilters.showDerived && edge.derived) {
    return false;
  }
  if (state.graphFilters.relationMode === "explicit" && edge.derived) {
    return false;
  }
  if (state.graphFilters.relationMode === "core" && !CORE_RELATIONS.has(edge.relation)) {
    return false;
  }
  if (state.graphFilters.relationMode === "task_flow" && !TASK_FLOW_RELATIONS.has(edge.relation)) {
    return false;
  }
  return true;
}

function getFilteredGraphData() {
  if (!state.graphData) {
    return null;
  }
  const nodes = state.graphData.nodes.filter(isNodeVisible);
  const visibleNodeIds = new Set(nodes.map((node) => node.id));
  const edges = state.graphData.edges.filter(
    (edge) => visibleNodeIds.has(edge.source) && visibleNodeIds.has(edge.target) && isEdgeVisible(edge)
  );
  const width = Math.max(...nodes.map((node) => node.x), 240) + 220;
  const height = Math.max(...nodes.map((node) => node.y), 140) + 180;
  return { nodes, edges, width, height };
}

function renderGraph() {
  if (!state.graphData) {
    elements.graph.innerHTML = "";
    return;
  }

  const view = getFilteredGraphData();
  state.currentGraphView = view;
  if (!view.nodes.some((node) => node.id === state.selectedNodeId)) {
    state.selectedNodeId = null;
  }

  const nodeMap = new Map(view.nodes.map((node) => [node.id, node]));
  const searchMatches = getNodeSearchMatches();
  const svg = elements.graph;
  svg.innerHTML = "";
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");

  if (!view.nodes.length) {
    svg.setAttribute("viewBox", "0 0 640 360");
    const emptyLabel = createSvgElement("text", {
      x: "320",
      y: "180",
      "text-anchor": "middle",
      class: "graph-empty-label",
    });
    emptyLabel.textContent = "По текущим фильтрам узлы не отображаются.";
    svg.appendChild(emptyLabel);
    renderGraphDetails();
    return;
  }

  const defs = createSvgElement("defs", {});
  const marker = createSvgElement("marker", {
    id: "arrowhead",
    viewBox: "0 0 10 10",
    refX: "8",
    refY: "5",
    markerWidth: "7",
    markerHeight: "7",
    orient: "auto-start-reverse",
  });
  marker.appendChild(createSvgElement("path", { d: "M 0 0 L 10 5 L 0 10 z", fill: "#7b8c91" }));
  defs.appendChild(marker);
  svg.appendChild(defs);

  const edgeLayer = createSvgElement("g", { id: "graph-edge-layer" });
  const nodeLayer = createSvgElement("g", { id: "graph-node-layer" });

  view.edges.forEach((edge, edgeIndex) => {
    const source = nodeMap.get(edge.source);
    const target = nodeMap.get(edge.target);
    if (!source || !target) {
      return;
    }

    const line = createSvgElement("line", {
      class: "graph-edge",
      "data-source": edge.source,
      "data-target": edge.target,
      x1: source.x,
      y1: source.y,
      x2: target.x,
      y2: target.y,
      stroke: edge.derived ? "rgba(91, 111, 114, 0.55)" : "rgba(196, 102, 31, 0.85)",
      "stroke-width": edge.derived ? "1.6" : "2.2",
      "marker-end": "url(#arrowhead)",
    });
    const lineTitle = createSvgElement("title", {});
    lineTitle.textContent = `${source.label} -> ${target.label} (${relationLabel(edge.relation)})`;
    line.appendChild(lineTitle);
    edgeLayer.appendChild(line);

    if (!["contains", "executed_by"].includes(edge.relation)) {
      const dx = target.x - source.x;
      const dy = target.y - source.y;
      const length = Math.hypot(dx, dy) || 1;
      const normalX = -dy / length;
      const normalY = dx / length;
      const direction = edgeIndex % 2 === 0 ? 1 : -1;
      const offset = 12 + (edgeIndex % 3) * 7;
      const label = createSvgElement("text", {
        class: "edge-label graph-edge-label",
        "data-source": edge.source,
        "data-target": edge.target,
        x: (source.x + target.x) / 2 + normalX * offset * direction,
        y: (source.y + target.y) / 2 + normalY * offset * direction,
        "text-anchor": "middle",
      });
      label.textContent = relationLabel(edge.relation);
      edgeLayer.appendChild(label);
    }
  });

  view.nodes.forEach((node) => {
    const style = HIGHLIGHT_STYLES[node.highlight || node.problem_tags?.[0]] || { fill: "#12343b" };
    const group = createSvgElement("g", {
      class: "graph-node",
      "data-node-id": node.id,
      tabindex: "0",
    });
    if (searchMatches.has(node.id)) {
      group.classList.add("is-match");
    }
    group.addEventListener("pointerdown", (event) => {
      event.stopPropagation();
    });
    group.addEventListener("pointerup", (event) => {
      event.stopPropagation();
      if (!state.graphDrag || !state.graphDrag.moved) {
        selectGraphNode(node.id);
      }
    });
    group.addEventListener("click", (event) => {
      event.stopPropagation();
      selectGraphNode(node.id);
    });
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectGraphNode(node.id);
      }
    });

    const rect = createSvgElement("rect", {
      x: node.x - GRAPH_NODE_WIDTH / 2,
      y: node.y - GRAPH_NODE_HEIGHT / 2,
      rx: "18",
      width: `${GRAPH_NODE_WIDTH}`,
      height: `${GRAPH_NODE_HEIGHT}`,
      fill: style.fill,
      stroke: "rgba(255, 248, 238, 0.32)",
      "stroke-width": node.highlight ? "2.2" : "1",
    });
    const rectTitle = createSvgElement("title", {});
    rectTitle.textContent = `${entityLabel(node.type)}: ${node.label}`;
    rect.appendChild(rectTitle);
    group.appendChild(rect);

    const text = createSvgElement("text", {
      x: node.x,
      y: node.y - 12,
      class: "node-label",
      "text-anchor": "middle",
    });
    wrapLabel(node.label).forEach((line, index) => {
      const tspan = createSvgElement("tspan", {
        x: node.x,
        dy: index === 0 ? "0" : "14",
      });
      tspan.textContent = line;
      text.appendChild(tspan);
    });
    group.appendChild(text);

    const typeText = createSvgElement("text", {
      x: node.x,
      y: node.y + 26,
      class: "node-type",
      "text-anchor": "middle",
    });
    typeText.textContent = entityLabel(node.type);
    group.appendChild(typeText);
    nodeLayer.appendChild(group);
  });

  svg.appendChild(edgeLayer);
  svg.appendChild(nodeLayer);
  fitGraphToViewport();
  updateSelectedNodeStyles();
  renderGraphDetails();
}

function centerOnNode(nodeId) {
  const node = state.currentGraphView?.nodes.find((item) => item.id === nodeId);
  if (!node) {
    return;
  }
  if (!state.graphViewport) {
    fitGraphToViewport();
  }
  const current = state.graphViewport || state.graphBaseViewport;
  if (!current) {
    return;
  }
  setGraphViewport({
    x: node.x - current.width / 2,
    y: node.y - current.height / 2,
    width: current.width,
    height: current.height,
  });
}

function handleGraphWheel(event) {
  if (!state.graphViewport) {
    return;
  }
  event.preventDefault();
  const rect = elements.graphViewport.getBoundingClientRect();
  zoomGraph(event.deltaY < 0 ? 0.88 : 1.14, {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
  });
}

function handleGraphPointerDown(event) {
  if (!state.graphViewport || event.button !== 0) {
    return;
  }
  if (findGraphNodeElement(event.target)) {
    return;
  }
  state.graphDrag = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    startViewport: { ...state.graphViewport },
    moved: false,
  };
  elements.graphViewport.classList.add("is-dragging");
  elements.graphViewport.setPointerCapture(event.pointerId);
}

function handleGraphPointerMove(event) {
  if (!state.graphDrag || state.graphDrag.pointerId !== event.pointerId) {
    return;
  }

  const screen = getGraphScreenSize();
  const dx = event.clientX - state.graphDrag.startX;
  const dy = event.clientY - state.graphDrag.startY;
  if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
    state.graphDrag.moved = true;
  }

  setGraphViewport({
    x: state.graphDrag.startViewport.x - (dx / screen.width) * state.graphDrag.startViewport.width,
    y: state.graphDrag.startViewport.y - (dy / screen.height) * state.graphDrag.startViewport.height,
    width: state.graphDrag.startViewport.width,
    height: state.graphDrag.startViewport.height,
  });
}

function handleGraphPointerUp(event) {
  if (!state.graphDrag || state.graphDrag.pointerId !== event.pointerId) {
    return;
  }

  if (state.graphDrag.moved) {
    state.graphSuppressClick = true;
    window.setTimeout(() => {
      state.graphSuppressClick = false;
    }, 0);
  }

  elements.graphViewport.classList.remove("is-dragging");
  if (elements.graphViewport.hasPointerCapture(event.pointerId)) {
    elements.graphViewport.releasePointerCapture(event.pointerId);
  }
  state.graphDrag = null;
}

function handleGraphViewportClick(event) {
  if (state.graphSuppressClick) {
    return;
  }
  if (!findGraphNodeElement(event.target)) {
    clearGraphSelection();
  }
}

function renderGraphFilterOptions() {
  elements.graphProblemFilter.innerHTML = GRAPH_PROBLEM_OPTIONS.map(
    (option) => `<option value="${escapeHtml(option.value)}">${escapeHtml(option.label)}</option>`
  ).join("");
  elements.graphRelationMode.innerHTML = GRAPH_RELATION_OPTIONS.map(
    (option) => `<option value="${escapeHtml(option.value)}">${escapeHtml(option.label)}</option>`
  ).join("");
}

function searchGraphNode() {
  if (!state.graphData) {
    return;
  }
  state.graphFilters.search = elements.graphSearch.value;
  renderGraph();
  const matches = [...getNodeSearchMatches()];
  if (!matches.length) {
    setStatus("Поиск не дал совпадений на текущем графе.", "warning");
    return;
  }
  selectGraphNode(matches[0]);
  centerOnNode(matches[0]);
  setStatus(`Найден узел: ${state.graphData.nodes.find((node) => node.id === matches[0])?.label || matches[0]}.`, "success");
}

async function parseResponseBody(response) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return response.json();
  }
  return response.text();
}

function buildErrorMessage(body, response) {
  if (!body) {
    return `Ошибка запроса (${response.status}).`;
  }
  if (typeof body === "string") {
    return body;
  }
  const detail = body.detail ?? body;
  if (typeof detail === "string") {
    return detail;
  }
  if (detail.message) {
    const firstIssue =
      detail.validation?.errors?.[0]?.message || detail.validation?.warnings?.[0]?.message;
    return firstIssue ? `${detail.message} ${firstIssue}` : detail.message;
  }
  return JSON.stringify(detail);
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const body = await parseResponseBody(response);
  if (!response.ok) {
    throw new Error(buildErrorMessage(body, response));
  }
  return body;
}

function detectFileFormat(name) {
  const lowered = String(name).toLowerCase();
  if (lowered.endsWith(".json")) {
    return "json";
  }
  if (lowered.endsWith(".txt")) {
    return "text";
  }
  return "auto";
}

function applyInputSource(rawInput, sourceFormat) {
  elements.input.value = rawInput;
  state.rawInput = rawInput;
  state.sourceFormat = sourceFormat || "auto";
  elements.sourceFormat.value = sourceFormat || "auto";
}

async function refreshSchema() {
  state.schema = await fetchJson("/api/schema");
  syncSourceFormatOptions();
}

async function refreshDemos() {
  const response = await fetchJson("/api/demos");
  state.demos = response.items || [];
  renderDemoOptions();
}

async function refreshSnapshots() {
  const response = await fetchJson("/api/snapshots");
  state.snapshots = response.items || [];
  renderSnapshotOptions();
}

async function loadSelectedDemo({ silent = false } = {}) {
  const demoId = elements.demoSelect.value;
  if (!demoId) {
    setStatus("Сначала выберите демонстрационный сценарий.", "warning");
    return;
  }
  const demo = await fetchJson(`/api/demo/${encodeURIComponent(demoId)}`);
  resetAnalysisState();
  applyInputSource(
    demo.raw_input || JSON.stringify(demo.payload || {}, null, 2),
    demo.source_format || "json"
  );
  setSourceCollapsed(false);
  if (!silent) {
    setStatus(`Загружен демонстрационный сценарий: ${demo.label}.`, "success");
  }
}

function loadFile(file) {
  const reader = new FileReader();
  reader.onload = () => {
    resetAnalysisState();
    applyInputSource(String(reader.result || ""), detectFileFormat(file.name));
    setSourceCollapsed(false);
    setStatus(`Файл ${file.name} загружен в редактор.`, "success");
  };
  reader.onerror = () => {
    setStatus(`Не удалось прочитать файл ${file.name}.`, "error");
  };
  reader.readAsText(file, "utf-8");
}

async function runAnalysis(options = {}) {
  const rawInput = getInputText();
  if (!rawInput) {
    setStatus("Поле источника пустое. Загрузите описание процесса.", "warning");
    return;
  }

  const requestedFormat = elements.sourceFormat.value || "auto";
  elements.analyze.disabled = true;
  setStatus("Строю семантическую модель и запускаю анализ...", "neutral");

  try {
    const body = await fetchJson("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        raw_input: rawInput,
        source_format: requestedFormat,
      }),
    });

    state.analysisData = body;
    state.payload = body.normalized_payload;
    state.rawInput = body.raw_input;
    state.sourceFormat = body.source_format;
    state.schema = body.schema || state.schema;
    state.baseReportHtml = body.report_html || "";
    state.queryHistory = Array.isArray(options.queryHistory) ? [...options.queryHistory] : [];
    state.graphData = body.graph;
    state.selectedNodeId = null;

    syncSourceFormatOptions();
    elements.sourceFormat.value = body.source_format;
    elements.input.value = body.raw_input;

    renderSummary(body);
    renderEditorMeta(body);
    renderValidation(body.validation);
    renderOperationalMetrics(body.analysis);
    renderFindings(body.analysis);
    renderRecommendations(body.analysis.recommendations || []);
    renderCounts(body.analysis.summary);
    renderGraphLegend();
    initializeGraphFilters(body.graph);
    renderGraph();
    renderQueryCatalog(body.queries);
    updateReportPreview();

    elements.queryResult.innerHTML = state.queryHistory.length
      ? '<p class="empty-copy">История запросов восстановлена и уже включена в отчёт.</p>'
      : '<p class="empty-copy">Запрос ещё не выполнялся.</p>';
    if (state.queryHistory.length) {
      renderQueryResult(state.queryHistory[state.queryHistory.length - 1]);
    }

    setAnalysisMode(true);
    setSourceCollapsed(true);
    elements.empty.hidden = true;
    elements.results.hidden = false;

    window.requestAnimationFrame(() => {
      fitGraphToViewport();
    });

    if (options.successMessage) {
      setStatus(options.successMessage, "success");
      return;
    }

    const warningCount = body.validation.warnings.length;
    if (warningCount > 0) {
      setStatus(`Анализ завершён. Найдено предупреждений: ${warningCount}.`, "warning");
    } else {
      setStatus("Анализ завершён без критических замечаний.", "success");
    }
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    elements.analyze.disabled = false;
  }
}

async function runQuery() {
  if (!state.payload) {
    setStatus("Сначала выполните анализ процесса.", "warning");
    return;
  }

  const definition = state.queryCatalog.find((item) => item.name === elements.querySelect.value);
  const targetId = definition && definition.target_type ? elements.queryTargetSelect.value : null;
  setStatus("Выполняю семантический запрос...", "neutral");

  try {
    const body = await fetchJson("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        payload: state.payload,
        query_name: elements.querySelect.value,
        target_id: targetId,
      }),
    });
    state.queryHistory.push(body);
    renderQueryResult(body);
    updateReportPreview();
    setStatus("Запрос выполнен. Результат добавлен в отчёт.", "success");
  } catch (error) {
    setStatus(error.message, "error");
  }
}

async function saveSnapshot() {
  if (!state.payload || !state.analysisData) {
    setStatus("Снимок можно сохранить только после анализа.", "warning");
    return;
  }
  const defaultName = `${state.analysisData.process.name} ${new Date().toLocaleString("ru-RU")}`;
  const name = window.prompt("Введите имя снимка:", defaultName);
  if (!name) {
    return;
  }

  elements.saveSnapshot.disabled = true;
  setStatus("Сохраняю снимок анализа...", "neutral");
  try {
    const snapshot = await fetchJson("/api/snapshots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        payload: state.payload,
        raw_input: state.rawInput || getInputText(),
        source_format: state.sourceFormat || elements.sourceFormat.value || "auto",
        query_results: state.queryHistory,
      }),
    });
    await refreshSnapshots();
    if (snapshot.id) {
      elements.snapshotSelect.value = snapshot.id;
    }
    setStatus(`Снимок "${name}" сохранён.`, "success");
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    elements.saveSnapshot.disabled = false;
  }
}

async function loadSnapshot() {
  const snapshotId = elements.snapshotSelect.value;
  if (!snapshotId) {
    setStatus("Сначала выберите снимок.", "warning");
    return;
  }
  elements.loadSnapshot.disabled = true;
  try {
    const snapshot = await fetchJson(`/api/snapshots/${encodeURIComponent(snapshotId)}`);
    resetAnalysisState();
    applyInputSource(
      snapshot.raw_input || JSON.stringify(snapshot.payload || {}, null, 2),
      snapshot.source_format || "json"
    );
    setSourceCollapsed(false);
    await runAnalysis({
      queryHistory: snapshot.query_results || [],
      successMessage: `Снимок "${snapshot.name}" восстановлен.`,
    });
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    elements.loadSnapshot.disabled = false;
  }
}

function parseContentDispositionFilename(headerValue, fallback) {
  if (!headerValue) {
    return fallback;
  }
  const utf8Match = headerValue.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match) {
    return decodeURIComponent(utf8Match[1]);
  }
  const plainMatch = headerValue.match(/filename="([^"]+)"/i);
  if (plainMatch) {
    return plainMatch[1];
  }
  return fallback;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

async function exportReport(format) {
  if (!state.payload) {
    setStatus("Сначала выполните анализ, затем экспортируйте отчёт.", "warning");
    return;
  }

  setStatus(`Формирую ${format.toUpperCase()}-отчёт...`, "neutral");
  try {
    const response = await fetch(`/api/export/${encodeURIComponent(format)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        payload: state.payload,
        query_results: state.queryHistory,
      }),
    });
    if (!response.ok) {
      const body = await parseResponseBody(response);
      throw new Error(buildErrorMessage(body, response));
    }
    const blob = await response.blob();
    const filename = parseContentDispositionFilename(
      response.headers.get("Content-Disposition"),
      `semantic-report.${format}`
    );
    downloadBlob(blob, filename);
    setStatus(`${format.toUpperCase()}-отчёт сформирован и загружен.`, "success");
  } catch (error) {
    setStatus(error.message, "error");
  }
}

function resetGraphFilters() {
  if (!state.graphData) {
    return;
  }
  initializeGraphFilters(state.graphData);
  renderGraph();
}

function bindEvents() {
  elements.loadDemo.addEventListener("click", () => {
    loadSelectedDemo().catch((error) => setStatus(error.message, "error"));
  });
  elements.loadSnapshot.addEventListener("click", () => {
    loadSnapshot().catch((error) => setStatus(error.message, "error"));
  });
  elements.fileInput.addEventListener("change", (event) => {
    const [file] = event.target.files || [];
    if (file) {
      loadFile(file);
    }
  });
  elements.toggleSource.addEventListener("click", () => {
    setSourceCollapsed(!elements.editorSource.hidden);
  });
  elements.analyze.addEventListener("click", () => {
    runAnalysis().catch((error) => setStatus(error.message, "error"));
  });
  elements.saveSnapshot.addEventListener("click", () => {
    saveSnapshot().catch((error) => setStatus(error.message, "error"));
  });
  elements.querySelect.addEventListener("change", populateQueryTargets);
  elements.runQuery.addEventListener("click", () => {
    runQuery().catch((error) => setStatus(error.message, "error"));
  });
  elements.exportHtml.addEventListener("click", () => {
    exportReport("html").catch((error) => setStatus(error.message, "error"));
  });
  elements.exportTxt.addEventListener("click", () => {
    exportReport("txt").catch((error) => setStatus(error.message, "error"));
  });
  elements.exportPdf.addEventListener("click", () => {
    exportReport("pdf").catch((error) => setStatus(error.message, "error"));
  });

  elements.graphSearch.addEventListener("input", () => {
    state.graphFilters.search = elements.graphSearch.value;
    if (state.graphData) {
      renderGraph();
    }
  });
  elements.graphSearch.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      searchGraphNode();
    }
  });
  elements.graphSearchButton.addEventListener("click", searchGraphNode);
  elements.graphProblemFilter.addEventListener("change", () => {
    state.graphFilters.problem = elements.graphProblemFilter.value;
    renderGraph();
  });
  elements.graphRelationMode.addEventListener("change", () => {
    state.graphFilters.relationMode = elements.graphRelationMode.value;
    renderGraph();
  });
  elements.graphShowDerived.addEventListener("change", () => {
    state.graphFilters.showDerived = elements.graphShowDerived.checked;
    renderGraph();
  });
  elements.graphShowEdgeLabels.addEventListener("change", () => {
    state.graphFilters.showEdgeLabels = elements.graphShowEdgeLabels.checked;
    applyGraphViewport();
  });
  elements.graphResetFilters.addEventListener("click", resetGraphFilters);
  elements.graphZoomIn.addEventListener("click", () => zoomGraph(0.86));
  elements.graphZoomOut.addEventListener("click", () => zoomGraph(1.16));
  elements.graphFit.addEventListener("click", fitGraphToViewport);
  elements.graphResetSelection.addEventListener("click", clearGraphSelection);
  elements.graphViewport.addEventListener("wheel", handleGraphWheel, { passive: false });
  elements.graphViewport.addEventListener("pointerdown", handleGraphPointerDown);
  elements.graphViewport.addEventListener("pointermove", handleGraphPointerMove);
  elements.graphViewport.addEventListener("pointerup", handleGraphPointerUp);
  elements.graphViewport.addEventListener("pointerleave", handleGraphPointerUp);
  elements.graphViewport.addEventListener("click", handleGraphViewportClick);

  window.addEventListener("resize", () => {
    if (state.currentGraphView) {
      fitGraphToViewport();
    }
  });
}

async function bootstrap() {
  renderGraphFilterOptions();
  bindEvents();
  await refreshSchema();
  await Promise.all([refreshDemos(), refreshSnapshots()]);
  if (state.demos.length) {
    elements.demoSelect.value = state.demos[0].id;
    await loadSelectedDemo({ silent: true });
    setStatus("Демонстрационный сценарий загружен. Можно запускать анализ.", "success");
  } else {
    setStatus("Демо-сценарии не найдены. Загрузите собственное описание процесса.", "warning");
  }
}

bootstrap().catch((error) => {
  setStatus(error.message || "Не удалось инициализировать интерфейс.", "error");
});
