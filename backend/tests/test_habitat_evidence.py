"""栖息证据与评价报告关联的规则测试。

覆盖：海域+底质并用筛选、跨区域同名图层归属、草稿只预览、正式版本审定、
V2 发布与报告提交交错到达、已发布报告回查仍引用旧版本、更新底质不回写结论。
"""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store


@pytest.fixture()
def client():
    # 每个用例都从种子数据重新开始，避免版本/报告状态互相污染
    original = copy.deepcopy(store._tables)
    store.__init__()
    with TestClient(app) as test_client:
        yield test_client
    store._tables = original


def _layer(client, layer_id: int) -> dict:
    response = client.get(f"/api/habitat_map/{layer_id}")
    assert response.status_code == 200
    return response.json()


def _report(client, report_id: int) -> dict:
    response = client.get(f"/api/assessment_report/{report_id}")
    assert response.status_code == 200
    return response.json()


class TestHabitatSelection:
    def test_filter_by_sea_and_substrate_together(self, client):
        payload = client.get(
            "/api/habitat_map/selectable",
            params={"sea": "黄海", "substrate": "珊瑚礁", "report_id": 1},
        ).json()
        ids = {item["id"] for item in payload["items"]}
        # 黄海珊瑚礁只有 V1/V2 两行；粉砂质泥、砂泥混合不应命中
        assert ids == {7, 8}
        assert all(item["覆盖海域"] == "黄海" for item in payload["items"])
        assert all(item["底质类型"] == "珊瑚礁" for item in payload["items"])

    def test_same_name_layer_in_other_sea_is_flagged(self, client):
        payload = client.get(
            "/api/habitat_map/selectable",
            params={"sea": "黄海", "substrate": "珊瑚礁", "report_id": 1},
        ).json()
        group = payload["groups"][0]
        other = group["跨区域同名图层"]
        assert any(item["覆盖海域"] == "东海" and not item["归属一致"] for item in other)
        assert any("不属于本报告评价海域" in note for note in payload["notes"])

    def test_cross_region_layer_cannot_be_selected(self, client):
        # 东海同名珊瑚图层 9 不能挂到黄海报告 1（先重开已发布报告）
        client.post("/api/assessment_report/1/actions", json={"action": "重新打开"})
        result = client.post(
            "/api/assessment_report/1/habitat-evidence", json={"layer_id": 9},
        ).json()
        assert result["ok"] is False
        assert "覆盖海域" in result["message"]

    def test_draft_is_preview_only(self, client):
        # 渤海湾栖息地还是待绘制草稿
        result = client.post(
            "/api/assessment_report/4/habitat-evidence",
            json={"layer_id": 4, "allow_draft": True},
        ).json()
        assert result["ok"] is True
        assert "仅预览" in result["message"]
        evidence = result["evidence"]
        assert evidence["草稿"] is True
        assert evidence["可入报告"] is False

        check = client.get("/api/assessment_report/4/review-check").json()
        assert check["reviewable"] is False
        assert any("不是可追溯的正式发布版本" in issue for issue in check["issues"])

    def test_selection_preview_does_not_publish_layer(self, client):
        client.get("/api/habitat_map/4/preview")
        assert _layer(client, 4)["status"] == "待绘制"


class TestReviewGate:
    def test_report_without_evidence_stays_in_progress(self, client):
        response = client.post(
            "/api/assessment_report/4/actions", json={"action": "审定通过"},
        )
        payload = response.json()
        assert payload["ok"] is False
        assert payload["entry"]["status"] == "编写中"
        assert client.get("/api/assessment_report/4").json()["status"] == "编写中"

    def test_report_with_official_evidence_can_be_audited(self, client):
        # 报告 1 种子里引用 V1；先重开，再核对→审定
        client.post("/api/assessment_report/1/actions", json={"action": "重新打开"})
        check = client.get("/api/assessment_report/1/review-check").json()
        assert check["reviewable"] is True
        assert check["verified_count"] >= 1

        response = client.post(
            "/api/assessment_report/1/actions", json={"action": "审定通过"},
        ).json()
        assert response["ok"] is True
        assert response["entry"]["status"] == "已审定"
        assert response["entry"]["审定图层"]

    def test_duplicate_series_is_rejected(self, client):
        # 重选同系列版本会替换旧版本，不会并列两份
        client.post("/api/assessment_report/2/actions", json={"action": "重新打开"})
        client.post("/api/assessment_report/2/habitat-evidence", json={"layer_id": 10})
        first = client.get("/api/assessment_report/2").json()
        client.post("/api/assessment_report/2/habitat-evidence", json={"layer_id": 10})
        second = client.get("/api/assessment_report/2").json()
        assert len(second["栖息证据"]) == len(first["栖息证据"]) == 1

        # 直接注入一条重复系列证据，核对逻辑仍应拦截
        stored = store.find("assessment_report", 2)
        duplicate = dict(stored["栖息证据"][0], 版本="V2")
        stored["栖息证据"] = [stored["栖息证据"][0], duplicate]
        check = client.get("/api/assessment_report/2/review-check").json()
        assert any("同一系列图层" in issue for issue in check["issues"])


class TestPublishedReportAudit:
    def test_published_report_still_cites_original_version(self, client):
        # 报告 6 在 V1 上审定，之后 V2 已发布
        detail = client.get("/api/assessment_report/6/detail").json()
        assert [(row["图层ID"], row["版本"]) for row in detail["audit_layers"]] == [(7, "V1")]
        assert detail["evidence"][0]["证据"]["版本"] == "V1"
        assert detail["evidence"][0]["证据"]["覆盖海域"] == "黄海"
        assert "V2" in detail["check"]["verified"][0]["提示"]
        assert detail["check"]["reviewable"] is True

    def test_substrate_update_does_not_rewrite_conclusion(self, client):
        before = _report(client, 6)
        client.post("/api/habitat_map/7/revision", json={"values": {"底质类型": "砂质泥"}})
        after = _report(client, 6)
        assert after["主要结论"] == before["主要结论"]
        assert after["栖息证据"][0]["底质类型"] == "珊瑚礁"
        assert after["栖息证据"][0]["快照"]["底质类型"] == "珊瑚礁"
        assert _layer(client, 7)["底质类型"] == "砂质泥"

        detail = client.get("/api/assessment_report/6/detail").json()
        assert any("底质" in item["提示"] for item in detail["check"]["verified"])


class TestInterleavedPublishAndSubmit:
    def test_two_versions_hit_selection_keeps_auditable(self, client):
        """黄海珊瑚 V1 与 V2 都已在同一筛选条件命中，报告仍可继续审定。"""
        payload = client.get(
            "/api/habitat_map/selectable",
            params={"sea": "黄海", "substrate": "珊瑚礁", "report_id": 6},
        ).json()
        versions = {item["版本"] for item in payload["items"]}
        assert versions == {"V1", "V2"}
        # 两个版本都是正式发布，可选；汇总只把最新发布标为现行
        assert all(item["正式发布"] for item in payload["items"])
        assert payload["groups"][0]["现行发布版本"] == "V2"
        assert client.get("/api/assessment_report/6/review-check").json()["reviewable"] is True

    def test_v2_publish_with_old_report_reopened_still_cites_v1(self, client):
        """V2 在 V1 之后发布；重新打开已发布旧报告后仍引用 V1。"""
        # 1) V2 已是较新发布版本，V1 仍是历史发布版本
        assert _layer(client, 8)["现行版本"] is True
        assert _layer(client, 7)["现行版本"] is False
        # 2) 报告 6 在 V1 上审定过；重新打开后再审定仍锁定 V1
        client.post("/api/assessment_report/6/actions", json={"action": "重新打开"})
        response = client.post(
            "/api/assessment_report/6/actions", json={"action": "审定通过"},
        ).json()
        assert response["ok"] is True
        assert [(row["图层ID"], row["版本"]) for row in response["entry"]["审定图层"]] == [(7, "V1")]
        # 3) 再发布并重新打开，回查仍是 V1 和当次快照
        client.post("/api/assessment_report/6/actions", json={"action": "发布报告"})
        client.post("/api/assessment_report/6/actions", json={"action": "重新打开"})
        detail = client.get("/api/assessment_report/6/detail").json()
        assert [(row["图层ID"], row["版本"]) for row in detail["audit_layers"]] == [(7, "V1")]
        assert detail["evidence"][0]["证据"]["版本"] == "V1"
        assert detail["report"]["报告版本"] == 3
        assert "V2" in detail["check"]["verified"][0]["提示"]

    def test_select_newer_version_when_v2_meets_submission(self, client):
        """报告提交时若选定 V2，则审定使用 V2 而不是 V1。"""
        client.post("/api/assessment_report/6/actions", json={"action": "重新打开"})
        selected = client.post(
            "/api/assessment_report/6/habitat-evidence", json={"layer_id": 8},
        ).json()
        assert selected["ok"] is True
        # 替换同一系列后只保留 V2 一份证据
        assert [item["版本"] for item in selected["entry"]["栖息证据"]] == ["V2"]
        check = client.get("/api/assessment_report/6/review-check").json()
        assert check["reviewable"] is True
        assert [row["版本"] for row in check["verified"]] == ["V2"]


class TestPublishMeetsSubmission:
    def test_v2_publish_after_submission_rechecks_material(self, client):
        """V2 发布与黄海报告提交交错到达：报告仍可按 V1 继续审定。"""
        # 准备：报告 6 以 V1 证据重新打开并提交，此时 V2 尚未发布
        client.post("/api/assessment_report/6/actions", json={"action": "重新打开"})
        v2 = store.find("habitat_map", 8)
        v2["status"] = "已绘制"
        v2["发布时间"] = ""
        v2["现行版本"] = False
        client.post("/api/assessment_report/6/actions", json={"action": "提交报告"})

        before = client.get("/api/assessment_report/6/review-check").json()
        assert before["reviewable"] is True
        assert [row["版本"] for row in before["verified"]] == ["V1"]

        # 交错：V2 在报告提交之后发布
        published = client.post(
            "/api/habitat_map/8/actions", json={"action": "发布图层"},
        ).json()
        assert published["ok"] is True

        after = client.get("/api/assessment_report/6/review-check").json()
        assert after["reviewable"] is True, "较新版本发布不应让已选定的 V1 材料失效"
        assert [row["版本"] for row in after["verified"]] == ["V1"]
        assert any("V2" in row["提示"] for row in after["verified"])

        audited = client.post(
            "/api/assessment_report/6/actions", json={"action": "审定通过"},
        ).json()
        assert audited["ok"] is True
        assert [(row["图层ID"], row["版本"]) for row in audited["entry"]["审定图层"]] == [(7, "V1")]

    def test_submitted_report_with_draft_only_stays_in_progress(self, client):
        """报告只有草稿预览证据时，审定会把报告留回编写中。"""
        client.post("/api/assessment_report/4/actions", json={"action": "提交报告"})
        client.post(
            "/api/assessment_report/4/habitat-evidence",
            json={"layer_id": 4, "allow_draft": True},
        )
        response = client.post(
            "/api/assessment_report/4/actions", json={"action": "审定通过"},
        ).json()
        assert response["ok"] is False
        assert response["entry"]["status"] == "编写中"
        assert response["entry"]["审定阻塞"]


class TestLayerVersioning:
    def test_publish_marks_series_current(self, client):
        client.post("/api/habitat_map/7/actions", json={"action": "发布图层"})
        layer = _layer(client, 7)
        assert layer["status"] == "已发布"
        assert layer["发布时间"]

    def test_revision_of_current_layer_goes_preview(self, client):
        client.post("/api/habitat_map/7/actions", json={"action": "更新图层"})
        layer = _layer(client, 7)
        assert layer["status"] == "待更新"
        assert layer["发布时间"] == ""

    def test_history_lists_versions(self, client):
        history = client.get("/api/habitat_map/series/7/history").json()
        versions = [row["版本"] for row in history["items"]]
        assert versions == ["V1", "V2"]
