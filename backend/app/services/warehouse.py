"""仓储管理领域服务：登记入库前用质检批次核对凭据核对报告实际覆盖的货。

质检批次核对凭据：以检测报告当前实际覆盖范围（采收批次 + 加工批次）为准，
核对眼前的货。报告错配（串批）、上游被更正或撤回时，该报告即无法用于本次
入库；加工件只能凭覆盖自己的报告收货，不能借同批次其他加工件的报告入库。
已完成的收货会把当时实际采用的采收、加工登记编号留存在入库记录上，供回查。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class WarehouseService(BaseModuleService):
    MODULE = "warehouse"
    ENTITY = "入库记录"
    OPERATION_TERM = "登记入库"
    LIST_FIELDS = ["批次编号", "入库数量", "仓储条件", "入库日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["批次编号", "入库数量", "仓储条件"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记入库": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    # ---- 质检批次核对凭据 ----

    @staticmethod
    def _report_coverage(report: dict[str, Any]) -> dict[str, str]:
        """报告实际覆盖范围：采收批次 + 加工批次（加工批次可反推采收来源）。"""
        harvest_id = str(report.get("关联采收批次") or "").strip()
        process_id = str(report.get("关联加工批次") or "").strip()
        if not harvest_id and process_id:
            proc = store.find_by_field("processing", "登记编号", process_id)
            if proc:
                harvest_id = str(proc.get("关联采收批次") or "").strip()
        return {"harvest": harvest_id, "process": process_id}

    def _chain_issue(self, report: dict[str, Any]) -> str | None:
        """报告链路当前是否仍可用于入库：不串批、上游登记仍确认有效。"""
        qual_id = report.get("登记编号")
        harvest_id = str(report.get("关联采收批次") or "").strip()
        process_id = str(report.get("关联加工批次") or "").strip()
        if harvest_id:
            harvest = store.find_by_field("harvest", "登记编号", harvest_id)
            if harvest is None:
                return f"检测报告 {qual_id} 关联的采收批次 {harvest_id} 已不存在，该报告已无法用于本次入库"
            if harvest.get("status") != "已确认":
                return (f"检测报告 {qual_id} 关联的采收批次 {harvest_id} 状态为 "
                        f"{harvest.get('status')}，该报告已无法用于本次入库")
        if process_id:
            proc = store.find_by_field("processing", "登记编号", process_id)
            if proc is None:
                return f"检测报告 {qual_id} 关联的加工批次 {process_id} 已不存在，该报告已无法用于本次入库"
            if proc.get("status") != "已确认":
                return (f"检测报告 {qual_id} 关联的加工批次 {process_id} 状态为 "
                        f"{proc.get('status')}，该报告已无法用于本次入库")
            source = str(proc.get("关联采收批次") or "").strip()
            if harvest_id and source != harvest_id:
                return (f"检测报告 {qual_id} 串批：加工批次 {process_id} 的采收来源为 "
                        f"{source or '（未登记）'}，与报告采收批次 {harvest_id} 不是同一笔采收登记，"
                        f"该报告已无法用于本次入库")
        return None

    def _goods_issue(self, values: dict[str, Any], report: dict[str, Any]) -> str | None:
        """核对眼前的货：入库单上登记的采收/加工批次必须落在报告覆盖范围内。"""
        qual_id = report.get("登记编号")
        coverage = self._report_coverage(report)
        cov_harvest, cov_process = coverage["harvest"], coverage["process"]
        named_process = str(values.get("关联加工批次") or "").strip()
        if named_process:
            if not cov_process:
                return (f"检测报告 {qual_id} 为采收批次 {cov_harvest} 的原药检测，"
                        f"未覆盖任何加工成品，加工批次 {named_process} 不能据此入库")
            if named_process != cov_process:
                return (f"检测报告 {qual_id} 在采收批次 {cov_harvest} 下仅覆盖加工批次 "
                        f"{cov_process}，加工批次 {named_process} 不在报告覆盖范围内，不能借该报告入库")
        named_harvest = str(values.get("关联采收批次") or "").strip()
        if named_harvest and cov_harvest and named_harvest != cov_harvest:
            return (f"检测报告 {qual_id} 实际覆盖采收批次 {cov_harvest}，"
                    f"与本次入库的采收批次 {named_harvest} 不符")
        return None

    def _intake_issue(self, values: dict[str, Any]) -> str | None:
        """报告凭据核对 + 眼前的货核对（报告须已确认，由调用方先判）。"""
        qual_id = str(values.get("关联检测报告") or "").strip()
        if not qual_id:
            return None
        report = store.find_by_field("quality_test", "登记编号", qual_id)
        if report is None:
            return None  # 存在性由各自的入口校验报告
        return self._chain_issue(report) or self._goods_issue(values, report)

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        qual_id = values.get("关联检测报告")
        if qual_id:
            qual = store.find_by_field("quality_test", "登记编号", qual_id)
            if qual is None:
                errors.append(f"检测报告 {qual_id} 不存在")
            elif qual.get("status") != "已确认":
                errors.append(f"检测报告 {qual_id} 状态为 {qual.get('status')}，需先确认检测结果")
            else:
                issue = self._intake_issue(values)
                if issue:
                    errors.append(issue)
        return errors

    def _validate_action(self, entry: dict[str, Any], action: str) -> str | None:
        if action in ("登记入库", "提交确认"):
            qual_id = entry.get("关联检测报告")
            if qual_id:
                qual = store.find_by_field("quality_test", "登记编号", qual_id)
                if qual is None:
                    return f"检测报告 {qual_id} 不存在，无法{action}"
                if qual.get("status") != "已确认":
                    return f"检测报告 {qual_id} 未确认，无法{action}"
                return self._intake_issue(entry)
        return None

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super()._run_action(entry_id, action)
        if entry is not None and action == "登记入库":
            self._snapshot_coverage(entry)
        return entry, message

    def _snapshot_coverage(self, entry: dict[str, Any]) -> None:
        """收货完成时留存本次实际采用的采收、加工登记编号，供历史回查。"""
        qual_id = str(entry.get("关联检测报告") or "").strip()
        if not qual_id:
            return
        report = store.find_by_field("quality_test", "登记编号", qual_id)
        if report is None:
            return
        coverage = self._report_coverage(report)
        if coverage["harvest"] and not str(entry.get("关联采收批次") or "").strip():
            entry["关联采收批次"] = coverage["harvest"]
        if coverage["process"] and not str(entry.get("关联加工批次") or "").strip():
            entry["关联加工批次"] = coverage["process"]
