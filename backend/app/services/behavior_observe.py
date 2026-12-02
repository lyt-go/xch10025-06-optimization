"""行为观测领域服务：L6链起点(行为观测→数据分析)。

群次口径
--------
同一夜可能有多个观测队在不同位点分别记录，例如 A 队 35 只、B 队 35 只。
夜间群次是这一夜实际在场的独立个体数：两队的原始观测（``参与个体数``）
各自保留、可以分别打开，审核时再按可证明的重合只数把整夜记录折算成一个
区间，而不是把两份人数直接相加当成核实结果。

审核时写入的群次字段（不在登记表单里，只能由审核动作维护）：

* ``重合只数区间``：经照片/签到等证据可证明的重合只数；
* ``重合核实``：``部分核实`` 时重合必须是区间，``完全核实`` 时才允许单一点值；
* ``当夜群次区间``：按 ``整夜原始只数 - 重合`` 计算并存档；
* ``群次口径说明``：把算法和证据来源写清楚，供分析员与后来的审核复核。

没有完全核实重合时不得写出单一核实值：部分核实必须给出跨度非零的区间
（例如 10-24 只），系统据此只能给出 46-60 只这样的区间；补拍照片完全
核实重合 18 只后，才允许把当夜独立数量核实为 52 只。

免巡确认
--------
数据分析发出覆盖核对后，观测队在本模块对当夜记录执行“确认免巡”，
写入核对编号并核对台账状态；没有发出的覆盖结论不能确认免巡。
"""
from __future__ import annotations

import re
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 允许审核/免巡动作写入的群次字段，不会出现在登记表单里。
GROUP_FIELDS = ["重合只数区间", "重合核实", "当夜群次区间", "群次口径说明"]
EXEMPTION_FIELDS = ["免巡核对", "免巡确认"]

PARTIAL = "部分核实"
COMPLETE = "完全核实"


def parse_group_count(value: Any) -> tuple[int, int] | None:
    """把“35”“10-24”“10 到 24”“10~24”解析成闭区间。"""
    text = str(value or "").strip()
    if not text:
        return None
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if not numbers:
        return None
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    low, high = numbers[0], numbers[1]
    if low > high:
        low, high = high, low
    return low, high


def format_interval(low: int, high: int) -> str:
    return str(low) if low == high else f"{low}-{high}"


class BehaviorObserveService(BaseModuleService):
    MODULE = "behavior_observe"
    ENTITY = "观测记录"
    LIST_FIELDS = ["观测对象", "行为类型", "起止时间", "参与个体数", "环境条件", "观测人", "观测日期", "备注说明"]
    REQUIRED_FIELDS = ["观测对象", "行为类型", "起止时间"]
    STATUS_ORDER = ["待提交", "已提交", "已审核", "待补充"]
    ACTION_RULES = {
        "提交记录": "已提交",
        "审核通过": "已审核",
        "复核群次": "已审核",
        "退回补充": "待补充",
        "确认免巡": "已审核",
    }
    NEGATIVE_ACTIONS = ["退回补充"]
    ACCEPTS_ACTION_VALUES = True
    ACTION_VALUE_FIELDS = [*GROUP_FIELDS, *EXEMPTION_FIELDS]

    # ── 当夜口径 ──
    @staticmethod
    def _night_key(entry: dict[str, Any]) -> str:
        date = str(entry.get("观测日期") or "").strip()
        if date:
            return date
        match = re.search(r"\d{4}-\d{2}-\d{2}", str(entry.get("起止时间") or ""))
        return match.group(0) if match else ""

    def night_peers(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        key = self._night_key(entry)
        if not key:
            return []
        return [
            row for row in store.rows(self.MODULE)
            if row["id"] != entry["id"] and self._night_key(row) == key
        ]

    @staticmethod
    def own_interval(entry: dict[str, Any]) -> tuple[int, int] | None:
        """本条记录的原始观测只数区间（不是核实后的群次）。"""
        return parse_group_count(entry.get("参与个体数"))

    def night_group(self, entry: dict[str, Any]) -> dict[str, Any]:
        """给出当夜群次口径：整夜审核完成后以存档区间为准，否则注明未核实。"""
        records = [entry, *self.night_peers(entry)]
        records = [entry, *self.night_peers(entry)]
        raw_low = raw_high = 0
        raw_ok = True
        for row in records:
            interval = self.own_interval(row)
            if interval is None:
                raw_ok = False
                break
            raw_low += interval[0]
            raw_high += interval[1]

        approved = all(row.get("status") == "已审核" for row in records)
        intervals = [parse_group_count(row.get("当夜群次区间")) for row in records]
        verified = approved and all(interval is not None for interval in intervals)
        degree = ""
        if verified:
            degrees = {str(row.get("重合核实") or "") for row in records}
            degree = "完全核实" if degrees == {"完全核实"} else "部分核实"
        result: dict[str, Any] = {
            "night": self._night_key(entry),
            "verified": verified,
            "degree": degree,
            "raw_total": format_interval(raw_low, raw_high) if raw_ok else "",
            "record_ids": [row["id"] for row in records],
            "low": None,
            "high": None,
            "interval": "",
        }
        if verified:
            lows = [interval[0] for interval in intervals if interval]
            highs = [interval[1] for interval in intervals if interval]
            result.update(low=min(lows), high=max(highs),
                          interval=format_interval(min(lows), max(highs)))
        return result

    def entry_view(self, entry: dict[str, Any] | None) -> dict[str, Any] | None:
        if entry is None:
            return None
        entry["群次字段"] = {field: entry.get(field, "") for field in GROUP_FIELDS}
        entry["当夜记录"] = [
            {
                "id": row["id"],
                "观测对象": row.get("观测对象", ""),
                "参与个体数": row.get("参与个体数", ""),
                "观测人": row.get("观测人", ""),
                "status": row.get("status", ""),
                "当夜群次区间": row.get("当夜群次区间", ""),
            }
            for row in [entry, *self.night_peers(entry)]
        ]
        entry["当夜群次"] = self.night_group(entry)
        return entry

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return self.entry_view(store.find(self.MODULE, entry_id))

    def _run_action(self, entry_id: int, action: str):
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        subject = str(entry.get("观测对象", ""))
        animal_name = subject.split("#")[0].strip() if "#" in subject else subject

        if action == "提交记录":
            if not entry.get("观测日期"):
                return None, "请先填写观测日期"
            species_rows = store.rows("species_register")
            known = any(r for r in species_rows if animal_name in str(r.get("物种名称", "")))
            if not known:
                # 无法识别的物种，仍然允许提交但提示
                pass

        if action in ("审核通过", "复核群次"):
            error = self._review_night_group(entry)
            if error:
                return None, error

        if action == "确认免巡":
            error = self._confirm_exemption(entry)
            if error:
                return None, error
            return self.entry_view(entry), (
                f"{self.ENTITY}已确认覆盖核对{entry.get('免巡核对', '')}，该时段免巡")

        entry["status"] = target
        entry["pending"] = target not in ("已审核", "待补充")
        entry["abnormal"] = target == "待补充"
        return self.entry_view(entry), f"{self.ENTITY}已{action}"

    def _review_night_group(self, entry: dict[str, Any]) -> str | None:
        """审核时折算当夜群次，并把口径写到同夜的每份原始记录。"""
        participant_str = str(entry.get("参与个体数", "0"))
        try:
            participants = int(participant_str)
        except ValueError:
            return f"参与个体数「{participant_str}」格式错误，请输入数字"
        if participants > 100:
            return f"参与个体数{participants}偏高，请核验是否为群体行为还是多群混合"

        peers = self.night_peers(entry)
        if not peers:
            entry.update({
                "重合只数区间": "",
                "重合核实": "",
                "当夜群次区间": str(participants),
                "群次口径说明": (
                    f"{self._night_key(entry)} 当夜仅本条观测，参与个体数{participants}只。"),
            })
            return None

        overlap_value = str(entry.get("重合只数区间", "") or "").strip()
        degree = str(entry.get("重合核实", "") or "").strip()
        if not overlap_value:
            return (
                "同一夜存在多份观测，请先登记可证明的重合只数区间"
                "（例如 10-24），不得把两队的原始只数直接相加当作核实结果")
        if degree not in (PARTIAL, COMPLETE):
            return "请填写重合核实程度：部分核实 或 完全核实"
        overlap = parse_group_count(overlap_value)
        if overlap is None:
            return f"重合只数区间「{overlap_value}」格式错误，请填写整数或闭区间"
        if degree == PARTIAL and overlap[0] == overlap[1]:
            return (
                f"重合「{overlap_value}」只是单一点值，属于尚未完全核实；"
                "部分核实请给出有证据的区间（例如 10-24）")
        if degree == COMPLETE and overlap[0] != overlap[1]:
            return f"完全核实应给出已确认的单一重合只数，而不是区间「{overlap_value}」"

        intervals = []
        for row in [entry, *peers]:
            interval = self.own_interval(row)
            if interval is None:
                return f"同夜记录 {row['id']} 的参与个体数无法解析，请先补齐"
            intervals.append(interval)
        raw_low = sum(interval[0] for interval in intervals)
        raw_high = sum(interval[1] for interval in intervals)
        if overlap[1] > raw_low:
            return (
                f"重合只数{overlap[1]}超过整夜原始观测合计{raw_low}只，"
                "请核对照片与计数")
        if overlap[1] > min(interval[1] for interval in intervals):
            return (
                f"重合只数{overlap[1]}不能超过任一观测队的只数"
                f"（本队{format_interval(*intervals[0])}）")
        low = raw_low - overlap[1]
        high = raw_high - overlap[0]
        if degree == PARTIAL and low == high:
            return "按当前重合区间折算出的当夜群次仍是单一点值，请补充证据或改为完全核实"

        description = (
            f"{self._night_key(entry)} 同夜共 {len(intervals)} 份原始观测，"
            f"合计{format_interval(raw_low, raw_high)}只；"
            f"{'完全核实' if degree == COMPLETE else '部分核实'}重合"
            f"{format_interval(*overlap)}只，"
            f"当夜{'核实' if degree == COMPLETE else '暂定'}群次"
            f"{format_interval(low, high)}只。原始观测各自保留，不合并为单一点值。")
        for row in [entry, *peers]:
            row["重合只数区间"] = format_interval(*overlap)
            row["重合核实"] = degree
            row["当夜群次区间"] = format_interval(low, high)
            row["群次口径说明"] = description
        return None

    def _confirm_exemption(self, entry: dict[str, Any]) -> str | None:
        """观测队收到覆盖结论后，在当夜行为观测确认免巡。"""
        ledger_no = str(entry.get("免巡核对", "") or "").strip()
        if not ledger_no:
            return "请填写已发出的覆盖核对编号（例如 COV-20260603）"
        ledger = next(
            (row for row in store.rows("coverage_ledger")
             if str(row.get("核对编号", "")) == ledger_no), None)
        if ledger is None:
            return f"覆盖核对「{ledger_no}」未找到，请确认核对编号"
        if ledger.get("状态") != "已发出":
            return "该覆盖核对尚未发出，观测队不能确认免巡"
        if str(ledger.get("观测夜") or "") != self._night_key(entry):
            return (
                f"覆盖核对{ledger_no}针对的是{ledger.get('观测夜') or '未填写'}，"
                f"不是本条记录的观测夜{self._night_key(entry)}")

        for row in [entry, *self.night_peers(entry)]:
            row["免巡核对"] = ledger_no
            row["免巡确认"] = "已确认"
        ledger["状态"] = "已确认免巡"
        ledger["备注说明"] = str(ledger.get("备注说明", "")) + "（观测队已确认免巡）"
        return None

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f, "")).strip()]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []
