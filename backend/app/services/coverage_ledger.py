"""覆盖核对台账：数据分析签发的覆盖时段结论，观测队凭编号在行为观测确认免巡。

台账只读：写入发生在数据分析的“交付覆盖结论”动作里，这里提供查询视图，
并把当前分析记录、对比夜/基准夜的群次区间和签到快照一并带出，方便回查
“当时采用的签到和群次区间”是否就是发出时的那一份。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class CoverageLedgerService(BaseModuleService):
    MODULE = "coverage_ledger"
    ENTITY = "覆盖核对"
    LIST_FIELDS = [
        "核对编号", "对比夜", "基准夜", "关联签到", "当夜群次区间",
        "基准夜群次区间", "覆盖结论", "关联分析", "状态", "发出时间",
        "数据来源分析", "备注说明",
    ]
    REQUIRED_FIELDS = ["核对编号"]
    STATUS_ORDER = ["草稿", "已发出", "已确认免巡", "已撤回"]
    ACTION_RULES = {"确认免巡": "已确认免巡", "撤回核对": "已撤回"}
    NEGATIVE_ACTIONS = []

    def entry_view(self, entry: dict[str, Any] | None) -> dict[str, Any] | None:
        """补充分析记录当前口径，便于对照台账的发出快照。"""
        if entry is None:
            return None
        analysis = store.find("data_analysis", int(entry.get("数据来源分析") or 0))
        entry["分析记录"] = analysis
        if analysis:
            entry["分析对照追溯"] = self._analysis_trace(analysis)
        return entry

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return self.entry_view(store.find(self.MODULE, entry_id))

    def _analysis_trace(self, analysis: dict[str, Any]) -> dict[str, Any]:
        """回查分析记录当前引用的原记录与区间（台账保存的是发出时快照）。"""
        from app.services import service_for

        service = service_for("data_analysis")
        if service is None:
            return {}
        detail = service.get_entry(analysis["id"])  # type: ignore[attr-defined]
        return (detail or {}).get("对照追溯", {})

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        return None, ["覆盖核对只能由数据分析交付覆盖结论时签发，不能直接登记"]

    def _run_action(self, entry_id: int, action: str):
        """覆盖核对只读；确认免巡由行为观测的“免巡确认”动作写入。"""
        return None, "覆盖核对台账只读，请在行为观测记录执行“免巡确认”"
