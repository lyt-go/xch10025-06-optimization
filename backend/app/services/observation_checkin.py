"""观测签到领域服务：同一夜各观测队的到位/撤离凭证。

覆盖时段核对只用签到证明：已审核的签到可以证明观测覆盖时段没有缩短，
数据分析据此发出覆盖结论，观测队再在行为观测里确认免巡。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ObservationCheckinService(BaseModuleService):
    MODULE = "observation_checkin"
    ENTITY = "签到记录"
    LIST_FIELDS = ["签到编号", "观测夜", "观测队", "到位时间", "撤离时间", "覆盖时段", "记录人", "备注说明"]
    REQUIRED_FIELDS = ["签到编号", "观测夜", "观测队"]
    STATUS_ORDER = ["待审核", "已审核", "已作废"]
    ACTION_RULES = {"审核签到": "已审核", "作废签到": "已作废"}
    NEGATIVE_ACTIONS = ["作废签到"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f, "")).strip()]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        if any(str(row.get("签到编号", "")) == str(values.get("签到编号")) for row in rows):
            return None, [f"签到编号「{values.get('签到编号')}」已存在"]
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []
