"""栖息地制图领域服务：图层版本、发布可信度与按海域/底质并用的选材入口。

图层本身仍走通用列表/登记/动作路由；版本与发布规则集中在这里，
评价报告只根据本服务产出的快照判断证据是否可用。
"""
from __future__ import annotations

from typing import Any

from app.habitat_rules import (
    PUBLISHED,
    build_evidence,
    is_published,
    normalize_sea,
    now_iso,
    same_sea,
    same_substrate,
    series_key,
    version_number,
    version_text,
)
from app.services.base import BaseModuleService
from app.store import store


class HabitatMapService(BaseModuleService):
    MODULE = "habitat_map"
    ENTITY = "栖息地图层"
    OPERATION_TERM = "提交图层"
    LIST_FIELDS = ["图层名称", "覆盖海域", "底质类型", "植被分布", "地形特征", "制图人", "更新日期", "备注说明"]
    REQUIRED_FIELDS = ["图层名称", "覆盖海域", "底质类型"]
    STATUS_ORDER = ["待绘制", "已绘制", "已发布", "待更新"]
    ACTION_RULES = {"提交图层": "已绘制", "发布图层": "已发布", "更新图层": "待更新"}
    NEGATIVE_ACTIONS = []

    # ------------------------------------------------------------------
    # 登记：同名图层自动落到同一系列，跨海域则另起系列
    # ------------------------------------------------------------------
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing

        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})

        key = series_key(entry)
        siblings = [row for row in rows if series_key(row) == key]
        requested = version_text(values.get("版本"))
        if requested and version_number(requested) > 0:
            version = requested
        else:
            version = f"V{max((version_number(row.get('版本')) for row in siblings), default=0) + 1}"

        entry["系列编号"] = key
        entry["版本"] = version
        entry["发布时间"] = ""
        entry["现行版本"] = False
        try:
            entry["上一版本ID"] = int(values.get("上一版本ID") or 0)
        except (TypeError, ValueError):
            entry["上一版本ID"] = 0
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    # ------------------------------------------------------------------
    # 动作：发布时记录发布时间并替代同系列旧现行版本
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "发布图层":
            if entry.get("status") == PUBLISHED:
                return None, f"图层 {entry.get('版本') or ''} 已发布，请更新后再发布新版本"
            if entry.get("status") not in ("已绘制", "待更新"):
                return None, "只有已绘制或待更新的图层可以发布，草稿不能直接进入报告"

            siblings = [
                row for row in store.rows(self.MODULE)
                if int(row.get("id", 0)) != entry_id
                and series_key(row) == series_key(entry)
                and row.get("status") == PUBLISHED
                and row.get("现行版本")
            ]
            for old in siblings:
                old["现行版本"] = False
                old["替代版本ID"] = entry_id
                entry["上一版本ID"] = int(old.get("id", 0))

            if not version_text(entry.get("版本")):
                entry["版本"] = f"V{max((version_number(row.get('版本')) for row in siblings), default=0) + 1}"
            entry["status"] = PUBLISHED
            entry["pending"] = False
            entry["发布时间"] = now_iso()
            entry["现行版本"] = True
            replaced = "、".join(str(old.get("版本")) for old in siblings)
            suffix = f"，已替代 {replaced}；既有报告仍引用各自选定的版本" if replaced else ""
            return entry, f"图层 {entry.get('版本')} 已发布{suffix}"

        if action == "提交图层":
            entry["status"] = "已绘制"
            entry["pending"] = True
            entry["发布时间"] = ""
            entry["现行版本"] = False
            return entry, "图层已提交，仅可预览，尚未发布"

        # 更新图层：把已发布内容转入待更新，未发布前只供预览
        entry["status"] = "待更新"
        entry["pending"] = True
        entry["发布时间"] = ""
        entry["现行版本"] = False
        return entry, "图层已转为待更新，未发布前仅可预览"

    # ------------------------------------------------------------------
    # 选材：海域 + 底质并用筛选，并给出预览/正式与归属对照
    # ------------------------------------------------------------------
    def selectable_layers(
        self,
        *,
        sea: str | None = None,
        substrate: str | None = None,
        name: str | None = None,
        report_id: int | None = None,
        include_preview: bool = True,
    ) -> dict[str, Any]:
        rows = [dict(row) for row in store.rows(self.MODULE)]
        report = None
        if report_id is not None:
            report = store.find("assessment_report", int(report_id))
            if report is None:
                return {"ok": False, "message": f"报告 {report_id} 不存在", "items": [], "total": 0}

        report_sea = normalize_sea(report.get("评价海域")) if report else ""
        requested_sea = normalize_sea(sea) or report_sea

        matches: list[dict[str, Any]] = []
        for row in rows:
            if requested_sea and not same_sea(row.get("覆盖海域"), requested_sea):
                continue
            if substrate and not same_substrate(row.get("底质类型"), substrate):
                continue
            if name and name.casefold() not in str(row.get("图层名称") or "").casefold():
                continue
            if not include_preview and not is_published(row):
                continue
            matches.append(row)

        # 同名图层在其它海域的对照，提示报告员不要选错归属
        names = {str(row.get("图层名称") or "") for row in matches}
        cross_region = [
            row for row in rows
            if str(row.get("图层名称") or "") in names
            and not same_sea(row.get("覆盖海域"), requested_sea or row.get("覆盖海域"))
        ]

        items = []
        for row in matches:
            items.append(self._decorate(row, report))

        items.sort(key=lambda item: (
            item.get("覆盖海域") or "",
            item.get("图层名称") or "",
            -int(item.get("版本序号") or 0),
            int(item.get("id") or 0),
        ))

        groups: dict[str, dict[str, Any]] = {}
        for item in items:
            key = str(item.get("系列编号") or item.get("series_key"))
            group = groups.setdefault(key, {
                "系列编号": key,
                "图层名称": item.get("图层名称"),
                "覆盖海域": item.get("覆盖海域"),
                "版本": [],
                "命中版本数": 0,
                "现行发布版本": "",
                "跨区域同名图层": [],
            })
            group["版本"].append({
                "id": item.get("id"),
                "版本": item.get("版本"),
                "状态": item.get("status"),
                "底质类型": item.get("底质类型"),
                "发布时间": item.get("发布时间"),
                "可入报告": item.get("可入报告"),
            })
            group["命中版本数"] += 1
            if item.get("现行版本") and is_published(item):
                group["现行发布版本"] = item.get("版本")
        for group in groups.values():
            group["跨区域同名图层"] = [
                {
                    "id": row.get("id"),
                    "覆盖海域": row.get("覆盖海域"),
                    "版本": row.get("版本"),
                    "status": row.get("status"),
                    "归属一致": same_sea(row.get("覆盖海域"), group["覆盖海域"]),
                }
                for row in rows
                if str(row.get("图层名称") or "") == str(group["图层名称"] or "")
                and not same_sea(row.get("覆盖海域"), group["覆盖海域"])
            ]

        notes: list[str] = []
        if report:
            notes.append(f"已按报告「{report.get('报告标题')}」的评价海域（{report.get('评价海域')}）做归属对照")
        if len({item.get("版本序号") for item in items}) > 1 and len({item.get("系列编号") for item in items}) == 1:
            notes.append("当前筛选命中同一系列的两个版本，请按发布时间选择，报告会锁定选定版本")
        for row in cross_region:
            if report and not same_sea(row.get("覆盖海域"), report.get("评价海域")):
                notes.append(
                    f"同名图层「{row.get('图层名称')}」在{row.get('覆盖海域')}另有 {row.get('版本')}，"
                    f"不属于本报告评价海域，不能作为依据"
                )

        return {
            "ok": True,
            "items": items,
            "total": len(items),
            "groups": list(groups.values()),
            "notes": list(dict.fromkeys(notes)),
            "filters": {"覆盖海域": requested_sea, "底质类型": substrate or "", "报告ID": report_id},
            "report_sea": report_sea,
        }

    def _decorate(self, layer: dict[str, Any], report: dict[str, Any] | None) -> dict[str, Any]:
        official = is_published(layer)
        current = bool(layer.get("现行版本")) and official
        sea_ok = True
        reasons: list[str] = []
        if report is not None:
            sea_ok = same_sea(layer.get("覆盖海域"), report.get("评价海域"))
            if not sea_ok:
                reasons.append(
                    f"图层覆盖海域（{layer.get('覆盖海域')}）与报告评价海域"
                    f"（{report.get('评价海域')}）不一致，不能作为本报告依据"
                )
        if not official:
            reasons.append(
                f"图层状态为{layer.get('status')}，属于未发布内容，只供预览，不能作为报告证据"
            )
        reminder = (
            f"图层 {layer.get('版本')} 已被同系列较新发布版本替代，选用时将锁定该历史版本"
            if official and not current else ""
        )

        item = dict(layer)
        item.update({
            "可入报告": official and sea_ok,
            "正式发布": official,
            "预览": not official,
            "选用状态": "正式可入报告" if official and sea_ok else ("归属不符" if not sea_ok else "仅预览"),
            "归属一致": sea_ok,
            "归属说明": "" if sea_ok else reasons[0],
            "不可用原因": "；".join(reasons),
            "提醒": reminder if sea_ok else "",
            "版本序号": version_number(layer.get("版本")),
            "系列编号": layer.get("系列编号") or series_key(layer),
        })
        return item

    def preview(self, layer_id: int) -> dict[str, Any] | None:
        layer = store.find(self.MODULE, layer_id)
        if layer is None:
            return None
        item = self._decorate(layer, None)
        item["预览模式"] = not is_published(layer)
        if not is_published(layer):
            item["预览提示"] = "草稿或待更新内容仅用于预览，不会进入已审定报告"
        return item

    # ------------------------------------------------------------------
    # 更新底质等内容：已发布行可就地修订；证据快照不回写
    # ------------------------------------------------------------------
    def revise(self, layer_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        layer = store.find(self.MODULE, layer_id)
        if layer is None:
            return None, f"{self.ENTITY} {layer_id} 不存在或已归档"
        editable = [field for field in self.LIST_FIELDS if field in values]
        if not editable:
            return None, "没有可更新的图层字段"
        for field in editable:
            layer[field] = values.get(field)
        layer["系列编号"] = series_key(layer)
        return layer, (
            "图层内容已更新；已审定报告继续使用选定当时的快照，不受本次更新影响"
            if is_published(layer) else "草稿内容已更新，仍仅可预览"
        )

    def evidence_for_layer(self, layer: dict[str, Any], *, selected_by: str | None = None) -> dict[str, Any]:
        return build_evidence(layer, selected_by=selected_by)
