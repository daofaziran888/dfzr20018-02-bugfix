"""质量检测领域服务：校验采收批次存在，校验加工批次存在，检测通过后才能确认。

串批防护：同时提供采收和加工来源时，两条链必须指到同一笔采收登记
（按采收登记编号核对，不能只比较品种名），防止把其他采收批次的加工件
挂到本报告上。只填采收批次的原药检测仍可正常办理。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class QualityTestService(BaseModuleService):
    MODULE = "quality_test"
    ENTITY = "检测报告"
    OPERATION_TERM = "提交检测"
    LIST_FIELDS = ["检测项目", "检测标准", "检测结果", "检测日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["检测项目", "检测标准", "检测结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交检测": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    @staticmethod
    def _chain_mismatch(harvest_id: str, process_id: str) -> str | None:
        """同时提供采收和加工来源时，两条链必须指到同一笔采收登记。"""
        if not harvest_id or not process_id:
            return None
        proc = store.find_by_field("processing", "登记编号", process_id)
        if proc is None:
            return None  # 加工批次不存在的问题由存在性校验单独报告
        source = str(proc.get("关联采收批次") or "").strip()
        if source != harvest_id:
            return (
                f"加工批次 {process_id} 的采收来源为 {source or '（未登记）'}，"
                f"与报告采收批次 {harvest_id} 不是同一笔采收登记，检测报告不能串批"
            )
        return None

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        harvest_id = values.get("关联采收批次")
        if harvest_id:
            harvest = store.find_by_field("harvest", "登记编号", harvest_id)
            if harvest is None:
                errors.append(f"采收批次 {harvest_id} 不存在")
            elif harvest.get("status") != "已确认":
                errors.append(f"采收批次 {harvest_id} 状态为 {harvest.get('status')}，无法关联检测")
        process_id = values.get("关联加工批次")
        if process_id:
            proc = store.find_by_field("processing", "登记编号", process_id)
            if proc is None:
                errors.append(f"加工批次 {process_id} 不存在")
        mismatch = self._chain_mismatch(
            str(harvest_id or "").strip(), str(process_id or "").strip())
        if mismatch:
            errors.append(mismatch)
        return errors

    def _validate_action(self, entry: dict[str, Any], action: str) -> str | None:
        if action in ("提交检测", "提交确认"):
            harvest_id = entry.get("关联采收批次")
            if harvest_id:
                harvest = store.find_by_field("harvest", "登记编号", harvest_id)
                if harvest and harvest.get("status") != "已确认":
                    return f"采收批次 {harvest_id} 未确认，无法关联检测"
            process_id = entry.get("关联加工批次")
            if process_id:
                proc = store.find_by_field("processing", "登记编号", process_id)
                if proc is None:
                    return f"加工批次 {process_id} 不存在，无法{action}"
                if proc.get("status") != "已确认":
                    return f"加工批次 {process_id} 状态为 {proc.get('status')}，无法{action}"
            mismatch = self._chain_mismatch(
                str(harvest_id or "").strip(), str(process_id or "").strip())
            if mismatch:
                return f"{mismatch}，无法{action}"
        return None
