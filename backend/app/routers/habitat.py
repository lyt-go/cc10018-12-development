"""栖息证据路由：图层选材、预览、更新与报告侧的选用/核对/追溯。

通用资源路由只负责列表和基础动作；这里的接口承载“海域 + 底质”并用筛选、
版本归属对照、正式发布可用性和报告锁定版本等跨模块规则。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import service_for

router = APIRouter(prefix="/api", tags=["栖息证据"])


def _habitat():
    service = service_for("habitat_map")
    if service is None:
        raise HTTPException(status_code=500, detail="栖息地图层服务未注册")
    return service


def _reports():
    service = service_for("assessment_report")
    if service is None:
        raise HTTPException(status_code=500, detail="评价报告服务未注册")
    return service


class EvidenceSelection(BaseModel):
    layer_id: int
    selected_by: str | None = None
    allow_draft: bool = False


class LayerRevision(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("/habitat_map/selectable")
def selectable_layers(
    sea: str | None = Query(default=None, description="覆盖海域"),
    substrate: str | None = Query(default=None, description="底质类型"),
    name: str | None = Query(default=None),
    report_id: int | None = Query(default=None),
    include_preview: bool = Query(default=True),
) -> dict[str, Any]:
    """按海域和底质并用筛选图层；传 report_id 时做归属对照。"""
    return _habitat().selectable_layers(
        sea=sea, substrate=substrate, name=name,
        report_id=report_id, include_preview=include_preview,
    )


@router.get("/habitat_map/series/{layer_id}/history")
def layer_history(layer_id: int) -> dict[str, Any]:
    history = _reports().layer_history(layer_id)
    if not history:
        raise HTTPException(status_code=404, detail=f"栖息地图层 {layer_id} 不存在")
    return {"items": history, "total": len(history)}


@router.get("/habitat_map/{entry_id}/preview")
def preview_layer(entry_id: int) -> dict[str, Any]:
    item = _habitat().preview(entry_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"栖息地图层 {entry_id} 不存在或已归档")
    return item


@router.post("/habitat_map/{entry_id}/revision")
def revise_layer(entry_id: int, payload: LayerRevision) -> dict[str, Any]:
    layer, message = _habitat().revise(entry_id, payload.values)
    return {"ok": layer is not None, "message": message, "entry": layer}


@router.get("/assessment_report/{report_id}/detail")
def report_detail(report_id: int) -> dict[str, Any]:
    detail = _reports().detail(report_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {report_id} 不存在或已归档")
    return detail


@router.get("/assessment_report/{report_id}/review-check")
def review_check(report_id: int) -> dict[str, Any]:
    report, _ = _reports().review_check(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {report_id} 不存在或已归档")
    return report["审定核对"]


@router.get("/assessment_report/{report_id}/habitat-evidence")
def list_evidence(report_id: int) -> dict[str, Any]:
    report = _reports().get_entry(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {report_id} 不存在或已归档")
    items = report.get("栖息证据") or []
    return {"items": items, "total": len(items)}


@router.post("/assessment_report/{report_id}/habitat-evidence")
def select_evidence(report_id: int, payload: EvidenceSelection) -> dict[str, Any]:
    report, message, evidence = _reports().select_habitat_evidence(
        report_id, payload.layer_id,
        selected_by=payload.selected_by, allow_draft=payload.allow_draft,
    )
    if report is None:
        raise HTTPException(status_code=404, detail=message)
    return {
        "ok": evidence is not None,
        "message": message,
        "entry": report,
        "evidence": evidence,
        "check": report.get("审定核对") or _reports()._review_state(report),
    }


@router.delete("/assessment_report/{report_id}/habitat-evidence/{layer_id}")
def remove_evidence(report_id: int, layer_id: int) -> dict[str, Any]:
    report, message = _reports().remove_habitat_evidence(report_id, layer_id)
    if report is None:
        raise HTTPException(status_code=404, detail=message)
    return {
        "ok": bool(report),
        "message": message,
        "entry": report,
        "check": _reports()._review_state(report),
    }
