"""跨页面共享操作：导航、上传数据与工作流重置。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pathlib import Path

from ..analytics import valid_orders
from ..config import DATA_DIR, DEMO_LABEL, UPLOAD_DIR
from ..data_loader import DATA_FILES, download_bundle, load_demo_data, parse_uploads
from ..storage import log_event


def navigate(page: str) -> None:
    st.session_state.page = page
    st.query_params["page"] = page
    st.rerun()


def reset_workflow(keep_data: bool = True) -> None:
    for key in (
        "selected_segment",
        "target_user_ids",
        "current_plan",
        "plan_basis",
        "effect_forecast",
        "current_content",
        "content_result",
        "campaign_status",
        "campaign_executed_at",
        "actual_result",
        "actual_records",
        "activity_messages",
        "uploaded_results",
        "review_result",
        "review_package",
        "next_round_context",
        "ai_diagnosis",
        "assistant_result",
        "analysis_date",
        "plan_goal",
        "plan_budget",
        "budget_plan",
    ):
        st.session_state.pop(key, None)
    st.session_state.setdefault("selected_segment", "流失风险用户")
    st.session_state.setdefault("campaign_status", "未创建")
    if not keep_data:
        st.session_state.frames = load_demo_data()
        st.session_state.dataset_source = f"平台演示数据 · {DEMO_LABEL}"
        st.session_state.dataset_version = st.session_state.get("dataset_version", 0) + 1


def _latest_data_date(frames: dict[str, pd.DataFrame]):
    orders = frames.get("orders", pd.DataFrame())
    valid = valid_orders(orders)
    if valid.empty:
        return None
    return pd.Timestamp(valid["order_date"].max()).date()


def _clear_uploaded_copies() -> int:
    removed = 0
    root = Path(UPLOAD_DIR).resolve()
    for raw in st.session_state.get("session_upload_paths", []):
        try:
            path = Path(raw).resolve()
            if path.is_file() and (path == root or root in path.parents):
                path.unlink()
                removed += 1
        except OSError:
            continue
    st.session_state.session_upload_paths = []
    return removed


def data_manager(frames: dict[str, pd.DataFrame]) -> None:
    with st.expander("数据管理 · 上传 CSV / Excel 并重新计算", expanded=False):
        st.caption(
            "支持订单主表或包含 users/products/orders/behavior/campaigns 多表工作簿。"
            "上传数据仅用于当前会话；原始副本保存在本机 data/uploads，且不会被声称为真实经营数据。"
        )
        files = st.file_uploader(
            "选择经营数据文件",
            type=["csv", "xlsx", "xls"],
            accept_multiple_files=True,
            key="data_uploader",
            help="推荐先下载订单模板；文件名包含 orders/users/products/behavior/campaigns 可辅助识别。",
        )
        c1, c2, c3 = st.columns([1.2, 1, 1.2])
        with c1:
            if st.button("导入并应用数据", type="primary", use_container_width=True, key="apply_upload"):
                if not files:
                    st.warning("请先选择至少一个 CSV 或 Excel 文件。")
                else:
                    try:
                        saved_paths: list[Path] = []
                        updated, messages = parse_uploads(files, frames, saved_paths=saved_paths)
                        st.session_state.frames = updated
                        st.session_state.dataset_source = "商家上传数据 · 本次会话"
                        st.session_state.dataset_version = st.session_state.get("dataset_version", 0) + 1
                        st.session_state.upload_messages = messages
                        st.session_state.setdefault("session_upload_paths", [])
                        st.session_state.session_upload_paths.extend(str(path) for path in saved_paths)
                        reset_workflow(keep_data=True)
                        latest = _latest_data_date(updated)
                        if latest:
                            st.session_state.analysis_date = latest
                        log_event("dataset_upload", {
                            "files": [f.name for f in files],
                            "messages": messages,
                            "saved_paths": [str(path) for path in saved_paths],
                        })
                        st.rerun()
                    except Exception as exc:
                        st.error(f"数据导入失败：{exc}")
        with c2:
            st.download_button(
                "下载订单模板",
                data=pd.read_csv(DATA_DIR / "orders_upload_template.csv", encoding="utf-8-sig").to_csv(index=False).encode("utf-8-sig"),
                file_name="orders_upload_template.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with c3:
            st.download_button(
                "导出当前关联数据",
                download_bundle(frames),
                file_name="zengzeng_engine_data.zip",
                mime="application/zip",
                use_container_width=True,
            )
        if st.button("恢复轻享生活旗舰店演示数据", use_container_width=False, key="reset_demo_data"):
            st.session_state.frames = load_demo_data()
            st.session_state.dataset_source = f"平台演示数据 · {DEMO_LABEL}"
            st.session_state.dataset_version = st.session_state.get("dataset_version", 0) + 1
            st.session_state.upload_messages = []
            reset_workflow(keep_data=True)
            latest = _latest_data_date(st.session_state.frames)
            if latest:
                st.session_state.analysis_date = latest
            log_event("dataset_reset", "restore_demo")
            st.rerun()

        st.markdown("---")
        st.markdown("**数据清除**")
        clear_confirm = st.checkbox(
            "我确认：清除本次会话工作流和本会话上传的原始副本，并恢复模拟数据。",
            key="clear_data_confirm",
        )
        if st.button("清除本会话数据并恢复模拟数据", disabled=not clear_confirm, use_container_width=False):
            removed = _clear_uploaded_copies()
            st.session_state.frames = load_demo_data()
            st.session_state.dataset_source = f"平台演示数据 · {DEMO_LABEL}"
            st.session_state.dataset_version = st.session_state.get("dataset_version", 0) + 1
            st.session_state.upload_messages = []
            reset_workflow(keep_data=True)
            latest = _latest_data_date(st.session_state.frames)
            if latest:
                st.session_state.analysis_date = latest
            log_event("dataset_cleared", {"removed_upload_files": removed})
            st.success(f"已清除会话工作流和 {removed} 个本会话上传副本。")
            st.rerun()

        messages = st.session_state.get("upload_messages", [])
        if messages:
            with st.container(border=True):
                for message in messages[:20]:
                    if message.startswith("✅"):
                        st.success(message)
                    elif message.startswith("⚠️"):
                        st.warning(message)
                    else:
                        st.info(message)

        st.markdown(
            "**字段要求：** `order_id,user_id,product_id,order_date,quantity,unit_price,discount,order_amount,status,channel`。"
            "缺少订单金额时，可用单价 × 数量 ×（1 − 折扣）计算；无法识别的日期行会被剔除并提示。"
        )


def data_counts(frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    return {name: len(frames.get(name, pd.DataFrame())) for name in DATA_FILES}


def shop_and_segment_banner(segment: str | None = None) -> None:
    text = "当前承接：轻享生活旗舰店"
    if segment:
        text += f" · 目标群体「{segment}」"
    st.markdown(f'<div class="info-strip">{text}</div>', unsafe_allow_html=True)