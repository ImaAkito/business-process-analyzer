from __future__ import annotations

from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
except ImportError:  # pragma: no cover - optional dependency in local demos
    A4 = None
    ParagraphStyle = None
    getSampleStyleSheet = None
    mm = None
    pdfmetrics = None
    TTFont = None
    Paragraph = None
    SimpleDocTemplate = None
    Spacer = None

from .loader import LoadedProcess
from .semantic_model import SemanticGraph


def _render_list(items: list[str]) -> str:
    if not items:
        return "<p class='empty'>Не обнаружено.</p>"
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in items) + "</ul>"


def _render_issue_list(issues: list[dict[str, Any]] | list[Any]) -> str:
    if not issues:
        return "<p class='empty'>Замечания отсутствуют.</p>"
    rendered = []
    for issue in issues:
        if hasattr(issue, "message"):
            rendered.append(f"<li><strong>{escape(issue.code)}</strong>: {escape(issue.message)}</li>")
        else:
            rendered.append(f"<li>{escape(str(issue))}</li>")
    return "<ul>" + "".join(rendered) + "</ul>"


def _percent(value: float | None) -> str:
    if value is None:
        return "н/д"
    return f"{round(float(value) * 100, 1)}%"


def _load_level_label(value: str | None) -> str:
    labels = {
        "critical": "критическая",
        "high": "высокая",
        "medium": "средняя",
        "low": "низкая",
    }
    return labels.get(str(value), str(value or "не указан"))


def _analysis_lists(analysis: dict[str, Any]) -> dict[str, list[str]]:
    distribution = analysis.get("task_type_distribution", {})
    return {
        "cycles": [" -> ".join(item["label"] for item in cycle) for cycle in analysis.get("cycles", [])],
        "duplicates": [", ".join(group["labels"]) for group in analysis.get("duplicate_tasks", [])],
        "no_incoming": [item["label"] for item in analysis.get("tasks_without_incoming_links", [])],
        "no_outgoing": [item["label"] for item in analysis.get("tasks_without_outgoing_links", [])],
        "isolated": [item["label"] for item in analysis.get("isolated_tasks", [])],
        "overloaded": [
            f"{item['label']} ({item['task_count']} задач, {_load_level_label(item['load_level'])})"
            for item in analysis.get("overloaded_performers", [])
        ],
        "performer_load": [
            (
                f"{item['label']}: уровень {_load_level_label(item['load_level'])}, загрузка {item['utilization_percent']}%, "
                f"задач {item['task_count']}, длительность {item['total_duration_minutes']} мин"
            )
            for item in analysis.get("performer_load", [])
        ],
        "resources": [
            f"{item['label']}: {', '.join(task['label'] for task in item['tasks'])}"
            for item in analysis.get("shared_resources", [])
        ],
        "bottlenecks": [
            f"{item['label']} ({', '.join(item['reasons'])})"
            for item in analysis.get("bottlenecks", [])
        ],
        "sequences": [
            " -> ".join(item["label"] for item in sequence)
            for sequence in analysis.get("execution_sequences", [])
        ],
        "longest_paths": [
            " -> ".join(item["label"] for item in path)
            for path in analysis.get("longest_paths", [])
        ],
        "connectivity": [
            f"{item['label']} ({item['type']}): {item['degree']}"
            for item in analysis.get("high_connectivity_nodes", [])
        ],
        "recommendations": [
            f"{item['title']}: {item['description']}"
            for item in analysis.get("recommendations", [])
        ],
        "high_risk_tasks": [
            (
                f"{item['label']} ({item['task_type']}, {item['duration_minutes']} мин, "
                f"ошибка {_percent(item['error_probability'])})"
            )
            for item in analysis.get("high_risk_tasks", [])
        ],
        "manual_work": [
            f"Ручных задач: {item['count']} ({_percent(item['share'])})"
            for item in analysis.get("excessive_manual_work", [])
        ],
        "approval_stages": [
            (
                f"Контрольных точек: {item['count']} ({_percent(item['share'])}), "
                f"максимальная цепочка согласований: {item['max_chain']}"
            )
            for item in analysis.get("excessive_approval_stages", [])
        ],
        "task_types": [
            f"Ручные: {distribution.get('manual_count', 0)} ({_percent(distribution.get('shares', {}).get('manual'))})",
            f"Автоматические: {distribution.get('automatic_count', 0)} ({_percent(distribution.get('shares', {}).get('automatic'))})",
            f"Контрольные точки: {distribution.get('control_point_count', 0)} ({_percent(distribution.get('shares', {}).get('control_point'))})",
        ],
    }


def _render_query_section(query_results: list[dict[str, Any]]) -> str:
    if not query_results:
        return ""
    items = []
    for query in query_results:
        if query.get("mode") == "paths":
            body = _render_list(
                [" -> ".join(step["label"] for step in path) for path in query.get("items", [])]
            )
        else:
            body = _render_list([item.get("label", str(item)) for item in query.get("items", [])])
        items.append(
            "<section class='query-block'>"
            f"<h3>{escape(query['title'])}</h3>"
            f"<p>{escape(query.get('target_label') or 'Без привязки к конкретному элементу')}</p>"
            f"{body}"
            "</section>"
        )
    return "<section><h2>Результаты пользовательских запросов</h2>" + "".join(items) + "</section>"


def build_html_report(
    model: SemanticGraph,
    loaded: LoadedProcess,
    analysis: dict[str, Any],
    query_results: list[dict[str, Any]] | None = None,
) -> str:
    query_results = query_results or []
    summary = analysis["summary"]
    lists = _analysis_lists(analysis)
    counts = "".join(
        f"<li><strong>{escape(entity_type)}</strong>: {count}</li>"
        for entity_type, count in summary["entity_counts"].items()
    )
    relation_counts = "".join(
        f"<li><strong>{escape(relation)}</strong>: {count}</li>"
        for relation, count in summary["relation_counts"].items()
    )
    metric_cards = [
        ("Процесс", summary["process_name"]),
        ("Сущностей", summary["entity_count"]),
        ("Связей", summary["relation_count"]),
        ("Суммарная длительность", f"{summary['total_duration_minutes']} мин"),
        ("Средний риск ошибки", _percent(summary["average_error_probability"])),
        ("Подозрительных петель", summary["suspicious_loop_count"]),
    ]
    metrics_markup = "".join(
        f"<div class='metric-card'><span>{escape(label)}</span><strong>{escape(str(value))}</strong></div>"
        for label, value in metric_cards
    )

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Отчёт по семантическому анализу</title>
  <style>
    body {{
      font-family: "Trebuchet MS", "Segoe UI", sans-serif;
      background: #f5f1e8;
      color: #172122;
      margin: 0;
      padding: 32px;
      line-height: 1.5;
    }}
    h1, h2, h3 {{
      font-family: Georgia, "Palatino Linotype", serif;
      color: #12343b;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 24px;
    }}
    section {{
      background: rgba(255, 255, 255, 0.8);
      border: 1px solid rgba(18, 52, 59, 0.12);
      border-radius: 16px;
      padding: 18px 20px;
      margin-bottom: 18px;
      box-shadow: 0 10px 30px rgba(18, 52, 59, 0.08);
    }}
    .metric-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 16px;
      margin-bottom: 22px;
    }}
    .metric-card {{
      background: linear-gradient(140deg, rgba(18, 52, 59, 0.95), rgba(27, 75, 84, 0.88));
      color: #fff7ec;
      border-radius: 18px;
      padding: 16px 18px;
    }}
    .metric-card span {{
      font-size: 0.92rem;
      opacity: 0.84;
    }}
    .metric-card strong {{
      display: block;
      margin-top: 8px;
      font-size: 1.45rem;
    }}
    .empty {{
      color: #6a6f73;
    }}
    ul {{
      margin: 0;
      padding-left: 18px;
    }}
    .meta {{
      display: flex;
      gap: 18px;
      flex-wrap: wrap;
      margin-bottom: 18px;
    }}
    .badge {{
      background: #12343b;
      color: #fff7ec;
      padding: 10px 14px;
      border-radius: 999px;
    }}
  </style>
</head>
<body>
  <h1>Отчёт по семантическому анализу бизнес-процесса</h1>
  <div class="meta">
    <div class="badge">Процесс: {escape(summary["process_name"])}</div>
    <div class="badge">Сущностей: {summary["entity_count"]}</div>
    <div class="badge">Связей: {summary["relation_count"]}</div>
  </div>
  <div class="metric-grid">{metrics_markup}</div>
  <section>
    <h2>Краткая характеристика процесса</h2>
    <p>{escape(model.definition.description or "Описание процесса не предоставлено.")}</p>
  </section>
  <div class="grid">
    <section>
      <h2>Сущности модели</h2>
      <ul>{counts}</ul>
    </section>
    <section>
      <h2>Связи модели</h2>
      <ul>{relation_counts}</ul>
    </section>
    <section>
      <h2>Диагностика входных данных</h2>
      <h3>Ошибки</h3>
      {_render_issue_list(loaded.errors)}
      <h3>Предупреждения</h3>
      {_render_issue_list(loaded.warnings)}
    </section>
    <section>
      <h2>Процессные показатели</h2>
      <h3>Типы задач</h3>
      {_render_list(lists["task_types"])}
      <h3>Загрузка исполнителей</h3>
      {_render_list(lists["performer_load"])}
    </section>
  </div>
  <div class="grid">
    <section>
      <h2>Логические проблемы</h2>
      <h3>Подозрительные петли</h3>
      {_render_list(lists["cycles"])}
      <h3>Дублирующие задачи</h3>
      {_render_list(lists["duplicates"])}
      <h3>Без входящих связей</h3>
      {_render_list(lists["no_incoming"])}
      <h3>Без исходящих связей</h3>
      {_render_list(lists["no_outgoing"])}
      <h3>Полностью изолированные</h3>
      {_render_list(lists["isolated"])}
    </section>
    <section>
      <h2>Риски процесса</h2>
      <h3>Критичные по риску задачи</h3>
      {_render_list(lists["high_risk_tasks"])}
      <h3>Избыточная ручная работа</h3>
      {_render_list(lists["manual_work"])}
      <h3>Избыточные согласования</h3>
      {_render_list(lists["approval_stages"])}
      <h3>Узкие места</h3>
      {_render_list(lists["bottlenecks"])}
    </section>
    <section>
      <h2>Последовательности выполнения</h2>
      {_render_list(lists["sequences"])}
      <h3>Наиболее длинные цепочки</h3>
      {_render_list(lists["longest_paths"])}
    </section>
    <section>
      <h2>Структурные характеристики</h2>
      <h3>Перегруженные исполнители</h3>
      {_render_list(lists["overloaded"])}
      <h3>Общие ресурсы</h3>
      {_render_list(lists["resources"])}
      <h3>Узлы высокой связности</h3>
      {_render_list(lists["connectivity"])}
    </section>
  </div>
  <section>
    <h2>Рекомендации</h2>
    {_render_list(lists["recommendations"])}
  </section>
  {_render_query_section(query_results)}
  <section>
    <h2>Итоговые выводы</h2>
    <p>
      Построенная модель показывает не только структуру процесса и связи между сущностями, но и ключевые
      процессные показатели: длительность операций, риск ошибок, уровень загрузки исполнителей,
      долю ручных операций и насыщенность контрольными точками.
    </p>
  </section>
</body>
</html>"""


def build_text_report(
    model: SemanticGraph,
    loaded: LoadedProcess,
    analysis: dict[str, Any],
    query_results: list[dict[str, Any]] | None = None,
) -> str:
    query_results = query_results or []
    summary = analysis["summary"]
    lists = _analysis_lists(analysis)

    sections = [
        (
            "Процесс",
            [
                f"Наименование: {summary['process_name']}",
                f"Сущностей: {summary['entity_count']}",
                f"Связей: {summary['relation_count']}",
                f"Суммарная длительность: {summary['total_duration_minutes']} мин",
                f"Средняя длительность задачи: {summary['average_task_duration_minutes']} мин",
                f"Средняя вероятность ошибки: {_percent(summary['average_error_probability'])}",
                f"Описание: {model.definition.description or 'не предоставлено'}",
            ],
        ),
        ("Ошибки валидации", [f"{issue.code}: {issue.message}" for issue in loaded.errors]),
        ("Предупреждения валидации", [f"{issue.code}: {issue.message}" for issue in loaded.warnings]),
        ("Типы задач", lists["task_types"]),
        ("Загрузка исполнителей", lists["performer_load"]),
        ("Последовательности выполнения", lists["sequences"]),
        ("Длинные цепочки", lists["longest_paths"]),
        ("Подозрительные петли", lists["cycles"]),
        ("Дубли задач", lists["duplicates"]),
        ("Без входящих связей", lists["no_incoming"]),
        ("Без исходящих связей", lists["no_outgoing"]),
        ("Изолированные задачи", lists["isolated"]),
        ("Перегруженные исполнители", lists["overloaded"]),
        ("Критичные задачи", lists["high_risk_tasks"]),
        ("Избыточная ручная работа", lists["manual_work"]),
        ("Избыточные согласования", lists["approval_stages"]),
        ("Общие ресурсы", lists["resources"]),
        ("Кандидаты в узкие места", lists["bottlenecks"]),
        ("Узлы высокой связности", lists["connectivity"]),
        ("Рекомендации", lists["recommendations"]),
    ]

    if query_results:
        for query in query_results:
            if query.get("mode") == "paths":
                items = [" -> ".join(step["label"] for step in path) for path in query.get("items", [])]
            else:
                items = [item.get("label", str(item)) for item in query.get("items", [])]
            sections.append((query["title"], items or [query["empty_message"]]))

    lines = ["Отчёт по семантическому анализу бизнес-процесса", "=" * 54, ""]
    for title, items in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if items:
            lines.extend(f"* {item}" for item in items)
        else:
            lines.append("* Не обнаружено.")
        lines.append("")
    return "\n".join(lines)


def build_pdf_report(
    model: SemanticGraph,
    loaded: LoadedProcess,
    analysis: dict[str, Any],
    query_results: list[dict[str, Any]] | None = None,
) -> bytes:
    if SimpleDocTemplate is None:
        raise RuntimeError("PDF export is unavailable because reportlab is not installed.")
    query_results = query_results or []
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    font_name = _register_pdf_font()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=18,
        leading=22,
        textColor="#12343b",
        spaceAfter=12,
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=13,
        leading=17,
        textColor="#12343b",
        spaceBefore=10,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )

    story: list[Any] = [Paragraph("Отчёт по семантическому анализу бизнес-процесса", title_style)]
    for line in build_text_report(model, loaded, analysis, query_results).splitlines():
        if not line.strip():
            story.append(Spacer(1, 4))
            continue
        if set(line) == {"="} or set(line) == {"-"}:
            continue
        style = heading_style if not line.startswith("* ") and ":" not in line[:24] else body_style
        text = line[2:] if line.startswith("* ") else line
        story.append(Paragraph(escape(text), style))
    document.build(story)
    return buffer.getvalue()


def _register_pdf_font() -> str:
    if pdfmetrics is None or TTFont is None:
        return "Helvetica"
    for font_name in ("ArialUnicode", "ArialCyr", "DejaVuSansCustom"):
        if font_name in pdfmetrics.getRegisteredFontNames():
            return font_name

    candidates = [
        ("ArialUnicode", Path("C:/Windows/Fonts/arial.ttf")),
        ("ArialCyr", Path("C:/Windows/Fonts/tahoma.ttf")),
        ("DejaVuSansCustom", Path("C:/Windows/Fonts/calibri.ttf")),
    ]
    for font_name, path in candidates:
        if path.exists():
            pdfmetrics.registerFont(TTFont(font_name, str(path)))
            return font_name
    return "Helvetica"
