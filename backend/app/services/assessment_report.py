"""评价报告领域服务：报告与栖息证据条目的关联、审定门禁和版本追溯。

报告只保存栖息证据快照，不直接读图层当前内容。这样图层后续更新底质、
发布 V2 或转为待更新，都不会改写已审定报告此前的结论。
"""
from __future__ import annotations

from typing import Any

from app.habitat_rules import (
    PUBLISHED,
    build_evidence,
    evidence_is_official,
    evidence_label,
    evidence_version,
    is_published,
    normalize_sea,
    normalize_substrate,
    now_iso,
    same_sea,
    version_number,
)
from app.services.base import BaseModuleService
from app.store import store

class AssessmentReportService(BaseModuleService):
    MODULE = "assessment_report"
    ENTITY = "报告档案"
    OPERATION_TERM = "提交报告"
    LIST_FIELDS = ["报告标题", "监测周期", "评价海域", "环境等级", "主要结论", "编制人", "报告状态", "备注说明"]
    REQUIRED_FIELDS = ["报告标题", "监测周期", "评价海域"]
    STATUS_ORDER = ["编写中", "已提交", "已审定", "已发布"]
    ACTION_RULES = {
        "提交报告": "已提交",
        "审定通过": "已审定",
        "发布报告": "已发布",
        "重新打开": "编写中",
    }
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return entry, missing
        entry["栖息证据"] = []
        entry["审定快照"] = None
        entry["审定图层"] = []
        try:
            entry["报告版本"] = max(1, int(values.get("报告版本") or 1))
        except (TypeError, ValueError):
            entry["报告版本"] = 1
        entry["修订次数"] = 0
        return entry, missing

    # ------------------------------------------------------------------
    # 证据选取
    # ------------------------------------------------------------------
    def select_habitat_evidence(
        self,
        report_id: int,
        layer_id: int,
        *,
        selected_by: str | None = None,
        allow_draft: bool = False,
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None, f"{self.ENTITY} {report_id} 不存在或已归档", None
        layer = store.find("habitat_map", layer_id)
        if layer is None:
            return report, f"栖息地图层 {layer_id} 不存在或已归档", None

        if report.get("status") in ("已审定", "已发布"):
            return report, (
                f"报告已为{report.get('status')}状态，不能换用新证据；如需补充依据请先重新打开报告"
            ), None
        if not same_sea(layer.get("覆盖海域"), report.get("评价海域")):
            return report, (
                f"图层覆盖海域（{layer.get('覆盖海域')}）与报告评价海域"
                f"（{report.get('评价海域')}）不一致，不能作为本报告依据"
            ), None
        if not is_published(layer) and not allow_draft:
            return report, (
                f"图层「{layer.get('图层名称')}」状态为{layer.get('status')}，"
                "属于草稿或待更新的未发布内容，只供预览，不能进入报告"
            ), None

        evidence = build_evidence(layer, selected_by=selected_by)
        evidence["草稿"] = not is_published(layer)
        evidence["可入报告"] = is_published(layer)
        if evidence["草稿"]:
            evidence["预览提示"] = "这份选择只是预览，审定前必须改为已发布版本"

        # 同一系列只能保留一份正式版本：重选版本时替换旧版本，而不是并列两份
        items = report.setdefault("栖息证据", [])
        items[:] = [
            item for item in items
            if not (int(item.get("图层ID") or 0) == int(layer.get("id") or 0))
            and (str(item.get("系列编号") or item.get("series_key") or "") != evidence["系列编号"]
                 or bool(item.get("草稿")))
        ]
        items.append(evidence)
        self._mark_updated(report)
        message = f"已选用 {evidence_label(evidence)} 作为栖息证据"
        if evidence.get("草稿"):
            message += "（仅预览，不能用于审定）"
        elif not layer.get("现行版本"):
            message += "；该版本已被较新发布替代，报告将锁定此版本"
        return report, message, evidence

    def remove_habitat_evidence(
        self, report_id: int, layer_id: int,
    ) -> tuple[dict[str, Any] | None, str]:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None, f"{self.ENTITY} {report_id} 不存在或已归档"
        if report.get("status") in ("已审定", "已发布"):
            return report, f"报告已{report.get('status')}，不能删改证据；请先重新打开报告"
        items = report.setdefault("栖息证据", [])
        remaining = [item for item in items if int(item.get("图层ID") or 0) != int(layer_id)]
        if len(remaining) == len(items):
            return report, f"报告未选用图层 {layer_id}"
        report["栖息证据"] = remaining
        self._mark_updated(report)
        return report, f"已移除图层 {layer_id} 的栖息证据"

    # ------------------------------------------------------------------
    # 可审定性与证据核对
    # ------------------------------------------------------------------
    def review_check(self, report_id: int) -> tuple[dict[str, Any] | None, str]:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None, f"{self.ENTITY} {report_id} 不存在或已归档"
        check = self._review_state(report)
        report["审定核对"] = check
        return report, check["summary"]

    def _review_state(self, report: dict[str, Any]) -> dict[str, Any]:
        evidence = report.get("栖息证据") or []
        report_sea = normalize_sea(report.get("评价海域"))
        issues: list[str] = []
        verified: list[dict[str, Any]] = []
        seen_series: dict[str, str] = {}

        if not evidence:
            issues.append("尚未选用任何栖息证据，报告没有可核对的图层依据")

        for item in evidence:
            series = str(item.get("系列编号") or item.get("series_key") or "")
            label = evidence_label(item)
            if not same_sea(item.get("覆盖海域"), report_sea):
                issues.append(f"{label} 覆盖海域与报告评价海域（{report.get('评价海域')}）不一致")
                continue
            if not evidence_is_official(item):
                issues.append(
                    f"{label} 处在{item.get('发布状态') or '未发布'}状态，"
                    "不是可追溯的正式发布版本"
                )
                continue
            if series in seen_series:
                issues.append(
                    f"{label} 与 {seen_series[series]} 是同一系列图层，"
                    "一份报告只能保留一个正式版本"
                )
                continue
            seen_series[series] = label

            current = store.find("habitat_map", int(item.get("图层ID") or 0))
            drift: list[str] = []
            # 已发布报告回查：后续发布 V2、更新底质都只记录提示，不改此前的证据与结论
            if current is None:
                drift.append("图层已归档，仍按审定快照追溯")
            elif not same_sea(current.get("覆盖海域"), report_sea):
                drift.append("图层当前覆盖海域已变更，本报告仍按审定海域追溯")
            elif version_number(current.get("版本")) < evidence_version(item):
                drift.append("证据版本号高于图层当前版本，需人工核对")
            if current and not is_published(current):
                drift.append("图层当前已不是已发布状态，本报告仍按审定快照追溯")
            elif current and version_number(current.get("版本")) > evidence_version(item):
                drift.append(
                    f"图层已发布较新版本 {current.get('版本')}，本报告仍引用 "
                    f"{item.get('版本')}"
                )
            if current and normalize_substrate(current.get("底质类型")) != normalize_substrate(item.get("底质类型")):
                drift.append(
                    f"图层当前底质为{current.get('底质类型')}，本报告结论仍基于"
                    f"{item.get('底质类型')}"
                )

            # 同系列是否已有更新的正式发布版本（即使本报告引用的历史行没改动）
            newer = [
                row for row in store.rows("habitat_map")
                if str(row.get("系列编号") or "") == series
                and int(row.get("id") or 0) != int(item.get("图层ID") or 0)
                and is_published(row)
                and version_number(row.get("版本")) > evidence_version(item)
            ]
            for row in newer:
                note = (
                    f"同系列已发布 {row.get('版本')}，本报告仍引用 {item.get('版本')}"
                )
                if note not in drift:
                    drift.append(note)

            verified.append({
                "证据": label,
                "图层名称": item.get("图层名称"),
                "系列编号": series,
                "图层ID": item.get("图层ID"),
                "版本": item.get("版本"),
                "覆盖海域": item.get("覆盖海域"),
                "底质类型": item.get("底质类型"),
                "发布时间": item.get("发布时间"),
                "当前图层版本": current.get("版本") if current else "",
                "当前图层状态": current.get("status") if current else "已归档",
                "快照": item.get("快照") or item.get("snapshot"),
                "提示": "；".join(drift),
            })

        if not verified:
            issues.append("缺少可追溯的正式发布图层证据，报告应留在编写中")

        return {
            "report_id": report.get("id"),
            "report_sea": report.get("评价海域"),
            "status": report.get("status"),
            "reviewable": not issues,
            "can_continue": not issues and report.get("status") in ("编写中", "已提交", "已审定"),
            "issues": issues,
            "verified": verified,
            "evidence_count": len(evidence),
            "verified_count": len(verified),
            "summary": (
                f"可用 {len(verified)} 份正式图层证据，可以继续审定"
                if not issues else "；".join(issues)
            ),
        }

    # ------------------------------------------------------------------
    # 动作：审定门禁 + 重新打开
    # ------------------------------------------------------------------
    def run_action_detail(
        self, entry_id: int, action: str, remark: str | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        report = store.find(self.MODULE, entry_id)
        if report is None:
            return False, f"{self.ENTITY} {entry_id} 不存在或已归档", None
        action = action.strip()
        if action not in self.ACTION_RULES:
            return False, f"动作「{action}」不属于{self.MODULE}可执行范围", report

        if action == "提交报告":
            if report.get("status") in ("已审定", "已发布"):
                return False, (
                    f"报告已为{report.get('status')}状态，不能再次提交；"
                    "如需修订请先重新打开报告"
                ), report
            report["status"] = "已提交"
            report["pending"] = True
            report["报告的提交时间"] = now_iso()
            return True, "报告已提交，等待审定", report

        if action == "审定通过":
            if report.get("status") in ("已审定", "已发布"):
                return False, (
                    f"报告已为{report.get('status')}状态，不能重复审定；"
                    "如需再次审定请先重新打开报告"
                ), report
            check = self._review_state(report)
            report["审定核对"] = check
            if not check["reviewable"] or not check["verified"]:
                report["status"] = "编写中"
                report["pending"] = True
                report["审定阻塞"] = check["issues"]
                return False, (
                    "缺少可信的正式图层证据，报告已留回编写中，可继续补证："
                    + "；".join(check["issues"])
                ), report
            report["status"] = "已审定"
            report["pending"] = False
            report["审定时间"] = now_iso()
            report["审定图层"] = [
                {
                    "图层ID": item["图层ID"],
                    "版本": item["版本"],
                    "图层名称": item.get("图层名称"),
                    "覆盖海域": item["覆盖海域"],
                    "底质类型": item["底质类型"],
                    "发布时间": item["发布时间"],
                    "快照": item["快照"],
                }
                for item in check["verified"]
            ]
            report["审定快照"] = {
                "评价海域": report.get("评价海域"),
                "报告版本": report.get("报告版本") or 1,
                "证据": report["审定图层"],
            }
            report["审定阻塞"] = []
            return True, f"报告已审定，引用 {len(report['审定图层'])} 份正式图层证据", report

        if action == "发布报告":
            if report.get("status") != "已审定":
                return False, "只有已审定报告可以发布，请先完成审定", report
            report["status"] = "已发布"
            report["pending"] = False
            report["发布时间"] = now_iso()
            return True, "报告已发布", report

        if action == "重新打开":
            if report.get("status") not in ("已审定", "已发布"):
                return False, "只有已审定或已发布的报告需要重新打开", report
            report["status"] = "编写中"
            report["pending"] = True
            report["报告版本"] = int(report.get("报告版本") or 1) + 1
            report["修订次数"] = int(report.get("修订次数") or 0) + 1
            report["重新打开时间"] = now_iso()
            return True, "报告已重新打开并转为编写中，原有证据快照保留", report

        return False, f"动作「{action}」不属于{self.MODULE}可执行范围", report

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        _, message, entry = self.run_action_detail(entry_id, action)
        return entry, message

    # ------------------------------------------------------------------
    # 报告详情：关联正式图层详情与历史版本
    # ------------------------------------------------------------------
    def detail(self, report_id: int) -> dict[str, Any] | None:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None
        check = self._review_state(report)
        evidence_rows = []
        for item in report.get("栖息证据") or []:
            current = store.find("habitat_map", int(item.get("图层ID") or 0))
            evidence_rows.append({
                "证据": item,
                "当前图层": current,
                "图层已更新": bool(
                    current and (
                        current.get("底质类型") != item.get("底质类型")
                        or version_number(current.get("版本")) != evidence_version(item)
                        or current.get("status") != PUBLISHED
                    )
                ),
            })
        return {
            "report": report,
            "check": check,
            "evidence": evidence_rows,
            "audit_layers": report.get("审定图层") or [],
        }

    def layer_history(self, layer_id: int) -> list[dict[str, Any]]:
        layer = store.find("habitat_map", layer_id)
        if layer is None:
            return []
        key = layer.get("系列编号")
        rows = [
            row for row in store.rows("habitat_map")
            if (row.get("系列编号") or "") == key
        ]
        return sorted(rows, key=lambda row: (version_number(row.get("版本")), int(row.get("id") or 0)))

    def _mark_updated(self, report: dict[str, Any]) -> None:
        # 报告员改动证据后，已审定结论保留在审定快照里，但报告重新进入可审定状态。
        if report.get("status") in ("已审定", "已发布"):
            report["status"] = "编写中"
            report["pending"] = True
            report["报告版本"] = int(report.get("报告版本") or 1) + 1
            report["重开原因"] = "报告员在审定后调整了栖息证据"
