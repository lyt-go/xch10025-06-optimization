"""数据分析领域服务：L5链终点+L6链终点(栖息地+行为→数据分析)。

夜间群次对照
------------
同一夜若有多份行为观测，原始只数不能直接相加。分析员在对照里引用
“对比夜”和“基准夜”的行为观测记录编号，服务端以行为观测审核时存档的
``当夜群次区间`` 为准，重新计算方向：

* 只有两夜区间不重叠时才存在可核实的方向；
* 区间重叠时方向记为“方向未核实”，不得提交对照，也不得把未经核实的
  增减方向写进发给观测队的覆盖结论；
* 已提交的对照必须能回查两份原记录编号、各自原始只数和实际采用的群次区间。

覆盖时段核对
------------
覆盖核对只认观测签到：同一夜至少两份已审核签到，且签到覆盖时段包含
两队的观测起止时间，才能证明覆盖时段没有缩短。分析员交付覆盖结论后
签发覆盖核对台账（coverage_ledger），观测队凭核对编号在行为观测里
确认免巡。台账保存发出当时的签到清单与群次区间快照，后续补证不会改写
已经送出的结论。
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

DIRECTION_INCREASE = "增加"
DIRECTION_DECREASE = "减少"
DIRECTION_UNVERIFIED = "方向未核实"

TREND_WORDS = ("增长", "增加", "上升", "下降", "减少", "多出", "多于", "少于", "比前夜")
COUNT_CLAIM = re.compile(r"(\d+)\s*只")
RANGE_CLAIM = re.compile(r"(\d+)\s*[-~到至]\s*(\d+)\s*只")

COMPARISON_FIELDS = [
    "对照对象", "对比夜", "对比夜观测记录", "基准夜", "基准夜观测记录",
    "当夜群次区间", "基准夜群次区间", "差异结论", "方向",
    "覆盖核对", "关联签到", "覆盖结论", "对照状态",
]


def _parse_ids(value: Any) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", str(value or ""))]


def _parse_tokens(value: Any) -> list[str]:
    return [token.strip() for token in re.split(r"[,，;；\s]+", str(value or "")) if token.strip()]


def _parse_interval(value: Any) -> tuple[int, int] | None:
    numbers = [int(n) for n in re.findall(r"\d+", str(value or ""))]
    if not numbers:
        return None
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    low, high = sorted(numbers[:2])
    return low, high


def _format_interval(low: int, high: int) -> str:
    return str(low) if low == high else f"{low}-{high}"


DAY = date(2000, 1, 1)


def _parse_moment(value: Any, day: date | None = None) -> datetime | None:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            clock = datetime.strptime(text, fmt).time()
        except ValueError:
            continue
        base = day or DAY
        return datetime.combine(base, clock)
    return None


_MOMENT_RE = re.compile(r"(?:(\d{4}-\d{2}-\d{2})\s*)?(\d{1,2}:\d{2}(?::\d{2})?)")


def _parse_span(value: Any) -> tuple[datetime, datetime] | None:
    """解析“2026-06-03 21:20-23:50”或跨日的“2026-04-01 18:00-2026-04-02 02:00”。"""
    text = str(value or "").strip()
    found = _MOMENT_RE.findall(text)
    if len(found) < 2:
        return None
    (first_day, first_clock), (second_day, second_clock) = found[0], found[1]
    base = date.fromisoformat(first_day) if first_day else None
    start = _parse_moment(f"{first_day} {first_clock}" if first_day else first_clock, base)
    end = _parse_moment(
        f"{second_day or first_day} {second_clock}" if (second_day or first_day) else second_clock,
        base)
    if start is None or end is None:
        return None
    if end < start and second_day is None:
        end = end.replace(day=end.day + 1)
    return start, end


class DataAnalysisService(BaseModuleService):
    MODULE = "data_analysis"
    ENTITY = "分析记录"
    LIST_FIELDS = [
        "分析主题", "数据来源", "分析方法", "分析结论", "可视化产出",
        "分析人", "分析日期", "备注说明",
        *COMPARISON_FIELDS,
    ]
    REQUIRED_FIELDS = ["分析主题", "数据来源", "分析方法"]
    STATUS_ORDER = ["待分析", "分析中", "已报告", "待复核"]
    ACTION_RULES = {
        "开始分析": "分析中",
        "暂存对照": "分析中",
        "提交对照": "已报告",
        "提交报告": "已报告",
        "确认对照": "已报告",
        "交付覆盖结论": "分析中",
        "申请复核": "待复核",
    }
    NEGATIVE_ACTIONS = []
    ACCEPTS_ACTION_VALUES = True
    ACTION_VALUE_FIELDS = COMPARISON_FIELDS

    MODULE_SOURCE = "behavior_observe"
    MODULE_CHECKIN = "observation_checkin"

    # ── 群次口径 ──
    def _resolve_night(
        self, ids: list[int], label: str, night: str = ""
    ) -> tuple[dict[str, Any] | None, str | None]:
        """按记录编号取回同一夜的观测，并返回审核存档的群次区间。"""
        if not ids:
            return None, f"请填写{label}的行为观测记录编号"
        rows = []
        for entry_id in ids:
            row = store.find(self.MODULE_SOURCE, entry_id)
            if row is None:
                return None, f"{label}引用的行为观测记录 {entry_id} 不存在"
            rows.append(row)
        nights = {str(row.get("观测日期") or "") for row in rows}
        if len(nights) != 1:
            return None, f"{label}引用的记录不属于同一夜：{'、'.join(sorted(nights))}"
        actual_night = nights.pop()
        if night and night != actual_night:
            return None, f"{label}填写的日期{night}与引用记录的观测日期{actual_night}不一致"
        unapproved = [row["id"] for row in rows if row.get("status") != "已审核"]
        if unapproved:
            return None, (
                f"{label}的记录 {'、'.join(map(str, unapproved))} 尚未审核通过，"
                "不能作为对照依据")

        night_rows = [
            row for row in store.rows(self.MODULE_SOURCE)
            if str(row.get("观测日期") or "") == actual_night
        ]
        unapproved_night = [row["id"] for row in night_rows if row.get("status") != "已审核"]
        if unapproved_night:
            return None, (
                f"{actual_night} 还有记录 {'、'.join(map(str, unapproved_night))} 未审核，"
                "当夜群次未定，不能作为对照依据")
        lows, highs = [], []
        for row in night_rows:
            interval = _parse_interval(row.get("当夜群次区间"))
            if interval is None:
                return None, (
                    f"{label}所在夜记录 {row['id']} 缺少审核存档的当夜群次区间，"
                    "请先完成群次审核")
            lows.append(interval[0])
            highs.append(interval[1])
        return {
            "night": actual_night,
            "low": min(lows),
            "high": max(highs),
            "interval": _format_interval(min(lows), max(highs)),
            "records": rows,
        }, None

    def _comparison(self, entry: dict[str, Any]) -> dict[str, Any]:
        """即时重算对照：引用记录、原始只数、采用区间、方向与缺项。"""
        compare_ids = _parse_ids(entry.get("对比夜观测记录"))
        base_ids = _parse_ids(entry.get("基准夜观测记录"))
        compare, compare_error = self._resolve_night(
            compare_ids, "对比夜", str(entry.get("对比夜") or "").strip())
        base, base_error = self._resolve_night(
            base_ids, "基准夜", str(entry.get("基准夜") or "").strip())
        missing: list[str] = []
        if compare_error:
            missing.append(compare_error)
        if base_error:
            missing.append(base_error)

        direction = DIRECTION_UNVERIFIED
        difference: dict[str, Any] | None = None
        if compare and base:
            if compare["high"] < base["low"]:
                direction = DIRECTION_DECREASE
            elif compare["low"] > base["high"]:
                direction = DIRECTION_INCREASE
            else:
                missing.append(
                    f"方向核实：对比夜{compare['interval']}只与前夜{base['interval']}只区间重叠，"
                    "尚不能判定增减，需要补充重合照片或签到证据")
            low = compare["low"] - base["high"]
            high = compare["high"] - base["low"]
            difference = {"low": low, "high": high, "text": _format_interval(low, high)}

        degree = ""
        if compare:
            night_rows = self._night_records(compare["night"])
            degrees = {str(row.get("重合核实") or "") for row in night_rows}
            single = compare["low"] == compare["high"]
            if single and degrees <= {"", "完全核实"}:
                degree = "完全核实"
            elif degrees == {"完全核实"} and single:
                degree = "完全核实"
            else:
                degree = "部分核实"

        records_view = []
        for label, resolved in (("对比夜", compare), ("基准夜", base)):
            if resolved is None:
                continue
            for row in resolved["records"]:
                records_view.append({
                    "role": label,
                    "module": self.MODULE_SOURCE,
                    "id": row["id"],
                    "观测对象": row.get("观测对象", ""),
                    "参与个体数": row.get("参与个体数", ""),
                    "观测人": row.get("观测人", ""),
                    "观测日期": row.get("观测日期", ""),
                    "status": row.get("status", ""),
                    "当夜群次区间": row.get("当夜群次区间", ""),
                    "群次口径说明": row.get("群次口径说明", ""),
                })

        coverage = self._coverage(entry)
        ledger = self._find_ledger(entry.get("覆盖核对"))
        return {
            "对比夜": compare,
            "基准夜": base,
            "采用区间": {
                "对比夜": compare["interval"] if compare else "",
                "基准夜": base["interval"] if base else "",
            },
            "方向": direction,
            "对比夜核实程度": degree,
            "差值": difference,
            "原始记录": records_view,
            "缺项": missing,
            "足以继续对照": not missing,
            "覆盖核对": ledger,
            "覆盖时段核对": coverage,
        }

    def _night_records(self, night: str) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(self.MODULE_SOURCE)
            if str(row.get("观测日期") or "") == night
        ]

    def _coverage(self, entry: dict[str, Any]) -> dict[str, Any]:
        """以已审核签到证明覆盖时段未缩短；不依赖对照方向是否已核实。"""
        night = str(entry.get("对比夜") or "").strip()
        if not night:
            ids = _parse_ids(entry.get("对比夜观测记录"))
            first = store.find(self.MODULE_SOURCE, ids[0]) if ids else None
            night = str((first or {}).get("观测日期") or "")
        if not night:
            return {"status": "缺观测夜", "message": "请填写对比夜或对比夜观测记录", "checkins": []}
        numbers = _parse_tokens(entry.get("关联签到"))
        if not numbers:
            return {"status": "缺签到", "message": "请填写覆盖核对采用的签到编号", "checkins": []}
        checkins = []
        for number in numbers:
            row = next(
                (item for item in store.rows(self.MODULE_CHECKIN)
                 if str(item.get("签到编号", "")) == number), None)
            if row is None:
                return {"status": "缺签到", "message": f"签到「{number}」不存在", "checkins": []}
            checkins.append(row)
        unapproved = [row["签到编号"] for row in checkins if row.get("status") != "已审核"]
        if unapproved:
            return {"status": "签到未审", "message": f"签到 {'、'.join(unapproved)} 尚未审核，不能证明覆盖时段",
                    "checkins": checkins}
        wrong_night = [row["签到编号"] for row in checkins if str(row.get("观测夜", "")) != night]
        if wrong_night:
            return {"status": "签到夜不符", "message": f"签到 {'、'.join(wrong_night)} 不属于{night}",
                    "checkins": checkins}
        if len(checkins) < 2:
            return {"status": "签到不足", "message": "覆盖核对至少需要同夜两份已审核签到", "checkins": checkins}
        observed = self._night_records(night)
        if not observed:
            return {"status": "缺观测记录", "message": f"{night} 没有行为观测记录", "checkins": checkins}

        teams = {str(row.get("观测队", "")) for row in checkins}
        observed_teams = {str(row.get("观测人", "")) for row in observed}
        if len(teams) < 2:
            return {"status": "签到不足", "message": "两份签到来自同一观测队，不能互相证明", "checkins": checkins}
        if len(observed_teams - {""}) > len(teams):
            return {"status": "签到不足", "message": "签到队数少于当夜观测队数", "checkins": checkins}

        latest_start = None
        earliest_end = None
        for row in observed:
            span = _parse_span(row.get("起止时间"))
            if span is None:
                return {"status": "时段无法解析", "message": f"记录{row['id']}起止时间格式无法解析", "checkins": checkins}
            start, end = span
            latest_start = start if latest_start is None or start > latest_start else latest_start
            earliest_end = end if earliest_end is None or end < earliest_end else earliest_end

        for row in checkins:
            arrived = _parse_moment(row.get("到位时间"))
            left = _parse_moment(row.get("撤离时间"))
            if arrived is None or left is None:
                return {"status": "签到时段无法解析", "message": f"签到{row['签到编号']}时间格式无法解析", "checkins": checkins}
            if arrived > latest_start or left < earliest_end:
                return {
                    "status": "覆盖缩短",
                    "message": f"签到{row['签到编号']}覆盖{row.get('覆盖时段', '')}，未覆盖观测时段",
                    "checkins": checkins,
                }
        return {
            "status": "覆盖未缩短",
            "message": f"{night} 两份已审核签到覆盖全部观测时段，没有缩短",
            "checkins": checkins,
        }

    @staticmethod
    def _find_ledger(ledger_no: Any) -> dict[str, Any] | None:
        key = str(ledger_no or "").strip()
        if not key:
            return None
        return next(
            (row for row in store.rows("coverage_ledger") if str(row.get("核对编号", "")) == key),
            None,
        )

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        comparison = self._comparison(entry)
        entry["对照追溯"] = comparison
        entry["覆盖核对快照"] = comparison["覆盖核对"]
        entry["可继续对照"] = comparison["足以继续对照"]
        entry["待补复核"] = comparison["缺项"]
        entry["可交付覆盖结论"] = comparison["覆盖时段核对"]["status"] == "覆盖未缩短"
        return entry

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

        # 覆盖核对草稿：把观测队签到固化成台账草稿，待覆盖结论交付时签发。
        if str(values.get("覆盖核对") or "").strip():
            ledger = self._upsert_ledger(entry, values)
            entry["覆盖核对"] = ledger["核对编号"]
            entry["关联签到"] = ledger.get("关联签到", entry.get("关联签到", ""))
        return entry, []

    def _upsert_ledger(self, entry: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
        ledger_rows = store.rows("coverage_ledger")
        number = str(entry.get("覆盖核对") or "").strip()
        existing = next(
            (row for row in ledger_rows if str(row.get("核对编号", "")) == number), None)
        if existing is not None:
            return existing
        record = {
            "id": max((int(row.get("id", 0)) for row in ledger_rows), default=0) + 1,
            "核对编号": number,
            "观测夜": str(values.get("对比夜") or "").strip(),
            "对比夜": str(values.get("对比夜") or ""),
            "基准夜": str(values.get("基准夜") or ""),
            "关联签到": str(values.get("关联签到") or "").strip(),
            "签到快照": [],
            "当夜群次区间": str(values.get("当夜群次区间") or "").strip(),
            "基准夜群次区间": str(values.get("基准夜群次区间") or "").strip(),
            "覆盖结论": "",
            "关联分析": entry["id"],
            "状态": "草稿",
            "发出时间": "",
            "数据来源分析": entry["id"],
            "备注说明": "等待覆盖结论交付",
        }
        ledger_rows.append(record)
        return record

    # ── 动作 ──
    def _run_action(self, entry_id: int, action: str):
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        data_source = str(entry.get("数据来源", ""))

        if action == "开始分析":
            if not entry.get("分析日期"):
                return None, "请先填写分析日期"
            source_modules = data_source.replace("+", " ").replace("_", " ").split(" ")
            source_keys = [s.strip() for s in source_modules if s.strip() and not s.strip().isdigit()]
            for sk in source_keys:
                if sk in store.module_names():
                    src_rows = store.rows(sk)
                    if len(src_rows) < 3:
                        return None, f"数据源「{sk}」仅有{len(src_rows)}条数据，不满足最小分析样本量(3)"

        if action in ("提交报告", "暂存对照", "提交对照"):
            error = self._save_comparison(entry, strict=action == "提交对照")
            if error:
                return None, error
            if action != "暂存对照":
                if not str(entry.get("分析结论", "")).strip():
                    return None, "请先填写分析结论"
                if not str(entry.get("可视化产出", "")).strip():
                    return None, "请先产出可视化结果"
            entry["对照状态"] = "已提交" if action == "提交对照" else "已暂存"

        if action == "确认对照":
            error = self._confirm_comparison(entry)
            if error:
                return None, error

        if action == "交付覆盖结论":
            error = self._deliver_coverage(entry)
            if error:
                return None, error

        if action == "申请复核":
            entry["备注说明"] = str(entry.get("备注说明", "")) + "（已申请复核）"

        entry["status"] = target
        entry["pending"] = target not in ("已报告", "待复核")
        entry["abnormal"] = False
        return self.get_entry(entry_id), f"{self.ENTITY}已{action}"

    def _save_comparison(self, entry: dict[str, Any], *, strict: bool) -> str | None:
        """校验并落库对照引用；strict=True 时用于提交对照。"""
        if not _parse_ids(entry.get("对比夜观测记录")) or not _parse_ids(entry.get("基准夜观测记录")):
            return "请填写对比夜与基准夜的行为观测记录编号，才能形成可回查的对照"
        comparison = self._comparison(entry)
        if comparison["对比夜"] is None or comparison["基准夜"] is None:
            return "；".join(comparison["缺项"])

        entry["当夜群次区间"] = comparison["采用区间"]["对比夜"]
        entry["基准夜群次区间"] = comparison["采用区间"]["基准夜"]
        entry["方向"] = comparison["方向"]

        conclusion = str(entry.get("差异结论", "")).strip()
        if comparison["方向"] == DIRECTION_UNVERIFIED:
            if strict:
                return (
                    f"当夜群次{comparison['采用区间']['对比夜']}只与前夜"
                    f"{comparison['采用区间']['基准夜']}只区间重叠，方向尚不能核实，"
                    "不能提交对照；请先补齐重合证据，或使用暂存对照")
            if conclusion and any(word in conclusion for word in TREND_WORDS):
                return (
                    "方向尚未核实，差异结论里不能写入增减方向；"
                    "请改为暂存，或先补齐重合证据")
        else:
            if not conclusion:
                return "方向已核实，请填写差异结论"
            expected = comparison["差值"]
            if expected and expected["low"] == expected["high"]:
                magnitude = abs(expected["low"])
                if str(magnitude) not in conclusion:
                    return (
                        f"差异结论与采用的群次区间不一致：按当前记录应为"
                        f"{'多' if expected['low'] > 0 else '少'}{magnitude}只")
            if comparison["方向"] == DIRECTION_DECREASE and not any(
                    word in conclusion for word in ("少", "减少", "下降")):
                return "差异结论的方向与采用的群次区间不一致，应为减少"
            if comparison["方向"] == DIRECTION_INCREASE and not any(
                    word in conclusion for word in ("多", "增加", "上升")):
                return "差异结论的方向与采用的群次区间不一致，应为增加"
        claim_error = self._check_group_claims(
            conclusion, comparison, where="差异结论")
        if claim_error:
            return claim_error
        return None

    def _confirm_comparison(self, entry: dict[str, Any]) -> str | None:
        """报告审核：方向未核实的整份对照不能确认。"""
        if entry.get("对照状态") != "已提交":
            return "整份对照尚未提交，不能确认"
        comparison = self._comparison(entry)
        if comparison["方向"] == DIRECTION_UNVERIFIED:
            return "这两夜的方向尚未核实，不能确认整份对照；请先补齐重合证据"
        if comparison["缺项"]:
            return "；".join(comparison["缺项"])
        entry["对照状态"] = "已确认"
        return None

    def _check_group_claims(
        self, text: str, comparison: dict[str, Any], *, where: str
    ) -> str | None:
        """未完全核实重合时，任何“N只”单一点数都不能当作核实结果。"""
        if not text:
            return None
        ranges = [(int(low), int(high)) for low, high in RANGE_CLAIM.findall(text)]
        claims = [int(value) for value in COUNT_CLAIM.findall(text)
                  if not any(low <= int(value) <= high for low, high in ranges)]
        if not claims:
            return None
        night = comparison["采用区间"]["对比夜"]
        low, high = comparison["对比夜"]["low"], comparison["对比夜"]["high"]
        if comparison["对比夜核实程度"] != "完全核实":
            # 未完全核实：允许区间内的中间值，但不能把某个端点的单点当作已核群次。
            if any(value in (low, high) for value in claims):
                return (
                    f"{where}里不能把单一点数当作核实结果：当夜群次仍是区间{night}，"
                    f"请写成{night}只这样的区间，或先补齐重合证据完全核实")
            return None
        wrong = [value for value in claims if not low <= value <= high]
        if wrong and comparison["差值"] is None:
            return (
                f"{where}里的只数{'、'.join(map(str, wrong))}与核实的当夜群次{night}不一致")
        return None

    def _deliver_coverage(self, entry: dict[str, Any]) -> str | None:
        ledger = self._find_ledger(entry.get("覆盖核对"))
        if ledger is None:
            return "请先填写覆盖核对编号（观测队签到已记录在观测签到）"
        if ledger.get("状态") == "已发出":
            return f"覆盖核对{ledger['核对编号']}已发出，不能重复交付"
        conclusion = str(entry.get("覆盖结论", "")).strip()
        if not conclusion:
            return "请填写覆盖结论后再交付给观测队"

        comparison = self._comparison(entry)
        live_direction = comparison["方向"]
        if live_direction == DIRECTION_UNVERIFIED and any(
                word in conclusion for word in TREND_WORDS):
            return (
                "该对照的方向尚未核实，覆盖结论只能写覆盖时段结论，"
                "不能把未核实的增减方向发给观测队")
        if live_direction == DIRECTION_DECREASE and any(
                word in conclusion for word in ("增长", "增加", "上升", "多出", "多于")):
            return "覆盖结论里的增长/增加方向与已核实的对照方向（减少）不一致，请先核对"
        if live_direction == DIRECTION_INCREASE and any(
                word in conclusion for word in ("下降", "减少", "少于")):
            return "覆盖结论里的下降/减少方向与已核实的对照方向（增加）不一致，请先核对"

        coverage = self._coverage(entry)
        if coverage["status"] != "覆盖未缩短":
            return f"覆盖时段核对未通过：{coverage['message']}"
        claim_error = self._check_group_claims(
            conclusion, comparison, where="覆盖结论")
        if claim_error:
            return claim_error
        used_night = comparison["采用区间"]["对比夜"] or str(entry.get("当夜群次区间") or "")
        used_base = comparison["采用区间"]["基准夜"] or str(entry.get("基准夜群次区间") or "")

        # 发出即快照：后续补证不改写这次交付所采用的签到与群次口径。
        ledger["观测夜"] = str(entry.get("对比夜") or ledger.get("观测夜", ""))
        ledger["对比夜"] = str(entry.get("对比夜") or "")
        ledger["基准夜"] = str(entry.get("基准夜") or "")
        ledger["关联签到"] = str(entry.get("关联签到") or "")
        ledger["当夜群次区间"] = used_night
        ledger["基准夜群次区间"] = used_base
        ledger["签到快照"] = [
            {
                "签到编号": row.get("签到编号", ""),
                "观测队": row.get("观测队", ""),
                "覆盖时段": row.get("覆盖时段", ""),
                "status": row.get("status", ""),
            }
            for row in coverage["checkins"]
        ]
        ledger["覆盖结论"] = conclusion
        ledger["状态"] = "已发出"
        ledger["发出时间"] = date.today().isoformat()
        ledger["备注说明"] = "覆盖时段核对结论已交付观测队，可据此确认免巡"
        entry["对照状态"] = "覆盖结论已交付"
        return None
