from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .analyzer import analyze_semantic_graph
from .demo_data import get_default_demo, get_demo_by_id, list_demos
from .importers import parse_source
from .loader import load_process_definition
from .query_engine import build_query_catalog, run_query
from .reporting import build_html_report, build_pdf_report, build_text_report
from .schema_registry import load_schema_registry
from .semantic_model import build_semantic_graph, serialize_graph_for_visualization
from .storage import load_snapshot, list_snapshots, save_snapshot


BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="Semantic Business Process Analyzer",
    version="0.2.0",
    description="Prototype semantic knowledge model for intelligent business process analysis.",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class AnalyzeRequest(BaseModel):
    payload: dict[str, Any] | None = None
    raw_input: str | None = None
    source_format: str = "auto"


class QueryRequest(BaseModel):
    payload: dict[str, Any]
    query_name: str
    target_id: str | None = None


class SnapshotRequest(BaseModel):
    name: str
    payload: dict[str, Any]
    raw_input: str = ""
    source_format: str = "json"
    query_results: list[dict[str, Any]] = Field(default_factory=list)


class ExportRequest(BaseModel):
    payload: dict[str, Any]
    query_results: list[dict[str, Any]] = Field(default_factory=list)


def _serialize_loaded(loaded) -> dict[str, Any]:
    return {
        "errors": [item.model_dump(mode="json") for item in loaded.errors],
        "warnings": [item.model_dump(mode="json") for item in loaded.warnings],
    }


def _sanitize_filename(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_") or "semantic_report"


def _extract_payload(
    *,
    payload: dict[str, Any] | None,
    raw_input: str | None,
    source_format: str,
) -> tuple[dict[str, Any], str, str]:
    if payload is not None:
        normalized_format = source_format if source_format != "auto" else "json"
        normalized_raw = raw_input or json.dumps(payload, ensure_ascii=False, indent=2)
        return payload, normalized_format, normalized_raw

    if not raw_input:
        raise HTTPException(status_code=400, detail="Нужно передать либо payload, либо raw_input.")

    try:
        normalized_payload, detected_format = parse_source(raw_input, source_format)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return normalized_payload, detected_format, raw_input


def _build_model(payload: dict[str, Any]):
    loaded = load_process_definition(payload)
    if loaded.definition is None or loaded.errors:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Проверка входных данных завершилась с ошибками.",
                "validation": _serialize_loaded(loaded),
            },
        )
    return loaded, build_semantic_graph(loaded.definition, loaded.entity_index)


def _build_analysis_bundle(
    payload: dict[str, Any],
    *,
    query_results: list[dict[str, Any]] | None = None,
) -> tuple[Any, Any, dict[str, Any], str]:
    loaded, model = _build_model(payload)
    analysis = analyze_semantic_graph(model)
    report_html = build_html_report(model, loaded, analysis, query_results=query_results)
    return loaded, model, analysis, report_html


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "title": "Семантическая модель знаний для анализа бизнес-процессов",
        },
    )


@app.get("/api/demos")
async def demos_endpoint() -> JSONResponse:
    return JSONResponse({"items": list_demos()})


@app.get("/api/schema")
async def schema_endpoint() -> JSONResponse:
    return JSONResponse(load_schema_registry())


@app.get("/api/demo")
async def demo_payload() -> JSONResponse:
    return JSONResponse(get_default_demo())


@app.get("/api/demo/{demo_id}")
async def demo_by_id_endpoint(demo_id: str) -> JSONResponse:
    try:
        demo = get_demo_by_id(demo_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(demo)


@app.get("/api/snapshots")
async def snapshots_endpoint() -> JSONResponse:
    return JSONResponse({"items": list_snapshots()})


@app.get("/api/snapshots/{snapshot_id}")
async def snapshot_by_id_endpoint(snapshot_id: str) -> JSONResponse:
    try:
        snapshot = load_snapshot(snapshot_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(snapshot)


@app.post("/api/snapshots")
async def create_snapshot_endpoint(request: SnapshotRequest) -> JSONResponse:
    _, model, analysis, _ = _build_analysis_bundle(request.payload, query_results=request.query_results)
    metadata = save_snapshot(
        name=request.name,
        source_format=request.source_format,
        raw_input=request.raw_input,
        payload=request.payload,
        analysis=analysis,
        query_results=request.query_results,
    )
    return JSONResponse(metadata)


@app.post("/api/analyze")
async def analyze_endpoint(request: AnalyzeRequest) -> JSONResponse:
    payload, detected_format, normalized_raw = _extract_payload(
        payload=request.payload,
        raw_input=request.raw_input,
        source_format=request.source_format,
    )
    loaded, model, analysis, report_html = _build_analysis_bundle(payload)
    graph = serialize_graph_for_visualization(
        model,
        analysis.get("highlight_map", {}),
        analysis.get("problem_map", {}),
    )
    return JSONResponse(
        {
            "process": {
                "id": model.definition.process_id,
                "name": model.definition.name,
                "description": model.definition.description,
            },
            "normalized_payload": payload,
            "raw_input": normalized_raw,
            "source_format": detected_format,
            "schema": load_schema_registry(),
            "validation": _serialize_loaded(loaded),
            "analysis": analysis,
            "graph": graph,
            "queries": build_query_catalog(model),
            "report_html": report_html,
        }
    )


@app.post("/api/query")
async def query_endpoint(request: QueryRequest) -> JSONResponse:
    _, model = _build_model(request.payload)
    try:
        result = run_query(model, request.query_name, request.target_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(result)


@app.post("/api/export/{export_format}")
async def export_endpoint(export_format: str, request: ExportRequest) -> Response:
    loaded, model, analysis, report_html = _build_analysis_bundle(
        request.payload,
        query_results=request.query_results,
    )
    filename_base = _sanitize_filename(model.definition.name)

    if export_format == "html":
        return Response(
            content=report_html,
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.html"'},
        )
    if export_format == "txt":
        report_text = build_text_report(model, loaded, analysis, request.query_results)
        return Response(
            content=report_text.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.txt"'},
        )
    if export_format == "pdf":
        try:
            report_pdf = build_pdf_report(model, loaded, analysis, request.query_results)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return Response(
            content=report_pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.pdf"'},
        )
    raise HTTPException(status_code=404, detail=f"Неподдерживаемый формат экспорта: '{export_format}'.")
