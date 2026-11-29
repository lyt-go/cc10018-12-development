"""栖息地图层版本与栖息证据的纯规则。

本模块不读取数据仓库，只做版本号、海域归属、发布可信度和证据快照的判定，
供种子数据、栖息地图层服务和评价报告服务共用，避免三处各写一套口径。
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from typing import Any

PUBLISHED = "已发布"
DRAFT_STATUSES = ("待绘制", "已绘制")
PENDING_UPDATE = "待更新"
PREVIEW_STATUSES = (*DRAFT_STATUSES, PENDING_UPDATE)
CST = timezone(timedelta(hours=8))

SNAPSHOT_FIELDS = (
    "图层名称",
    "覆盖海域",
    "底质类型",
    "植被分布",
    "地形特征",
    "制图人",
    "更新日期",
    "备注说明",
)


def now_iso() -> str:
    """统一使用带时区的 ISO 时间，便于比较发布先后与记录审定时刻。"""
    return datetime.now(CST).isoformat(timespec="seconds")


def normalize_sea(value: Any) -> str:
    text = str(value or "").strip()
    return text[:-2].strip() if text.endswith("海域") else text


def same_sea(left: Any, right: Any) -> bool:
    """海域归属按标准化后完全一致判定，不允许把东海图层挂到黄海报告。"""
    left_text = normalize_sea(left)
    right_text = normalize_sea(right)
    return bool(left_text) and left_text == right_text


def normalize_substrate(value: Any) -> str:
    return str(value or "").strip().casefold()


def same_substrate(left: Any, right: Any) -> bool:
    left_text = normalize_substrate(left)
    right_text = normalize_substrate(right)
    return bool(left_text) and left_text == right_text


def version_number(value: Any) -> int:
    match = re.search(r"(\d+)", str(value or ""))
    return int(match.group(1)) if match else 0


def version_text(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return text if text.upper().startswith("V") else f"V{text}"


def series_key(layer: dict[str, Any]) -> str:
    """同名图层跨区域属于不同系列；同海域同名图层才按版本串起来。"""
    return f"{normalize_sea(layer.get('覆盖海域'))}::{str(layer.get('图层名称') or '').strip()}"


def is_published(layer: dict[str, Any] | None) -> bool:
    """只有状态已发布、版本号可解析且记录了发布时间的图层才可信。"""
    if not layer:
        return False
    return (
        layer.get("status") == PUBLISHED
        and version_number(layer.get("版本")) > 0
        and bool(str(layer.get("发布时间") or "").strip())
    )


def published_sort_key(layer: dict[str, Any]) -> tuple[int, str, int]:
    return (
        version_number(layer.get("版本")),
        str(layer.get("发布时间") or ""),
        int(layer.get("id") or 0),
    )


def build_evidence(
    layer: dict[str, Any],
    *,
    selected_at: str | None = None,
    selected_by: str | None = None,
) -> dict[str, Any]:
    """把图层固化成证据快照；此后图层怎么改都不回写这份快照。"""
    snapshot = {field: layer.get(field) for field in SNAPSHOT_FIELDS}
    version = version_text(layer.get("版本"))
    return {
        "layer_id": int(layer.get("id") or 0),
        "图层ID": int(layer.get("id") or 0),
        "系列编号": layer.get("系列编号") or series_key(layer),
        "series_key": series_key(layer),
        "图层名称": layer.get("图层名称"),
        "覆盖海域": layer.get("覆盖海域"),
        "底质类型": layer.get("底质类型"),
        "版本": version,
        "version": version,
        "版本序号": version_number(version),
        "发布时间": layer.get("发布时间"),
        "published_at": layer.get("发布时间"),
        "发布状态": layer.get("status"),
        "status_at_selection": layer.get("status"),
        "选定时间": selected_at or now_iso(),
        "selected_at": selected_at or now_iso(),
        "选定人": selected_by or layer.get("制图人") or "",
        "快照": copy.deepcopy(snapshot),
        "snapshot": copy.deepcopy(snapshot),
    }


def evidence_label(item: dict[str, Any]) -> str:
    return (
        f"{item.get('图层名称') or '未命名图层'} "
        f"{item.get('版本') or '未知版本'}（{item.get('覆盖海域') or '未标注海域'}）"
    )


def evidence_version(item: dict[str, Any]) -> int:
    return version_number(item.get("版本") or item.get("version"))


def evidence_is_official(item: dict[str, Any]) -> bool:
    status = item.get("发布状态") or item.get("status_at_selection")
    return (
        status == PUBLISHED
        and bool(str(item.get("发布时间") or item.get("published_at") or "").strip())
        and evidence_version(item) > 0
    )
