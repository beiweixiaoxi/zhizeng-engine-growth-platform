"""智增引擎 · Streamlit 应用入口。

启动：
    streamlit run app.py
"""
from __future__ import annotations

from datetime import datetime
import traceback

import pandas as pd
import streamlit as st

from src import ui
from src.ai_service import answer_assistant, config_status
from src.analytics import diagnose, product_performance, summary_metrics, valid_orders
from src.config import APP_NAME, APP_SUBTITLE, DEMO_LABEL, PAGE_ICONS, PAGE_LABELS, SHOP_NAME
from src.data_loader import load_demo_data
from src.segmentation import segment_summary_dict, segment_users
from src.storage import init_db, log_event
from src.views import navigate
from src.views import content as content_view
from src.views import dashboard as dashboard_view
from src.views import growth as growth_view
from src.views import home as home_view
from src.views import insights as insights_view
from src.views import planning as planning_view

st.set_page_config(
    page_title="智增引擎 · AI 电商增长平台",
    page_icon="↗",
    layout="wide",
    initial_sidebar_state="auto",
    menu_items={"About": "智增引擎：基于 AI 与数据智能的电商全链路商业增长平台。全部默认数据为模拟数据。"},
)
ui.load_css()
init_db()


def _init_state() -> None:
    if "frames" not in st.session_state:
        st.session_state.frames = load_demo_data()
        st.session_state.dataset_source = f"平台演示数据 · {DEMO_LABEL}"
        st.session_state.dataset_version = 1
    st.session_state.setdefault("page", "home")
    requested_page = st.query_params.get("page")
    if requested_page in PAGE_LABELS:
        st.session_state.page = requested_page
    st.session_state.setdefault("selected_segment", "流失风险用户")
    st.session_state.setdefault("campaign_status", "未创建")
    st.session_state.setdefault("upload_messages", [])
    st.session_state.setdefault("assistant_result", None)
    st.session_state.setdefault("data_updated_at", datetime.now().strftime("%Y-%m-%d %H:%M"))
    st.session_state.setdefault("session_upload_paths", [])
    valid = valid_orders(st.session_state.frames.get("orders", pd.DataFrame()))
    latest_date = pd.Timestamp(valid["order_date"].max()).date() if not valid.empty else datetime.now().date()
    st.session_state.setdefault("analysis_date", latest_date)
    status = config_status()
    st.session_state.ai_configured = status["configured"]
    st.session_state.ai_label = status["label"]


_init_state()
frames = st.session_state.frames
counts = sum(len(v) for v in frames.values() if isinstance(v, pd.DataFrame))

with st.sidebar:
    ui.brand_block()
    ui.shop_chip(SHOP_NAME)
    st.markdown('<div class="nav-caption">工作台导航</div>', unsafe_allow_html=True)
    for page_key, label in PAGE_LABELS.items():
        is_current = st.session_state.page == page_key
        if st.button(
            f"{PAGE_ICONS[page_key]}  {label}",
            key=f"side_nav_{page_key}",
            use_container_width=True,
            type="primary" if is_current else "secondary",
        ):
            if not is_current:
                navigate(page_key)
    st.markdown("---")
    st.markdown(
        f"""
        <div class="sidebar-foot">
          <b>当前案例</b><br>{SHOP_NAME}<br>
          保温杯 / 便携水杯 / 智能保温杯<br><br>
          <span style="color:#a06c23">● {DEMO_LABEL if "演示" in st.session_state.dataset_source else "商家上传"}</span> · 当前会话<br>
          RFM 截止：{st.session_state.get('analysis_date', '最新')}<br>
          数据更新时间：{st.session_state.data_updated_at}
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("智增引擎 V2.2.1 · 单店铺演示版")

current_page = st.session_state.page
ui.topbar(
    st.session_state.dataset_source,
    counts,
    st.session_state.ai_label,
    extra=f"活动状态：{st.session_state.get('campaign_status', '未创建')}",
    demo_label=DEMO_LABEL if "演示" in st.session_state.dataset_source else "",
    page_name=PAGE_LABELS.get(current_page, "平台首页"),
    updated_at=st.session_state.data_updated_at,
)

try:
    page = st.session_state.page
    if page == "home":
        home_view.render(frames)
    elif page == "dashboard":
        dashboard_view.render(frames)
    elif page == "insights":
        insights_view.render(frames)
    elif page == "planning":
        planning_view.render(frames)
    elif page == "content":
        content_view.render(frames)
    elif page == "growth":
        growth_view.render(frames)
    else:
        st.session_state.page = "home"
        st.rerun()
except Exception as exc:
    traceback.print_exc()
    st.error(f"页面运行出现异常：{exc}")
    st.caption("已保留当前会话状态。请检查数据字段或查看终端日志，不要重复上传未知来源文件。")
    log_event("page_exception", {"page": st.session_state.page, "error": str(exc)})
    if st.button("返回平台首页"):
        navigate("home")

def _assistant_context() -> tuple[dict, list[dict], dict]:
    orders = st.session_state.frames.get("orders", pd.DataFrame())
    behavior = st.session_state.frames.get("behavior", pd.DataFrame())
    products = st.session_state.frames.get("products", pd.DataFrame())
    users = st.session_state.frames.get("users", pd.DataFrame())
    metrics = summary_metrics(orders, behavior, 30)
    diagnosis = diagnose(orders, products, behavior, 30)
    _, summary, meta = segment_users(orders, users, as_of=st.session_state.get("analysis_date"))
    perf = product_performance(orders, products, behavior, 30).head(5)
    top_products = [
        {
            "product_name": str(row.product_name),
            "sales": round(float(row.sales), 2),
            "views": int(row.views),
            "conversion_rate": round(float(row.conversion_rate), 2),
        }
        for row in perf.itertuples()
    ]
    dashboard = {
        "gmv": round(metrics["gmv"], 2),
        "total_sales": round(metrics["total_sales"], 2),
        "orders": metrics["orders"],
        "buyers": metrics["buyers"],
        "aov": round(metrics["aov"], 2),
        "conversion_rate": round(metrics["conversion_rate"], 2),
        "sales_change": round(metrics["sales_change"], 2),
        "repeat_rate": round(metrics["repeat_rate"], 2),
    }
    extra = {
        "issues": diagnosis["issues"],
        "top_products": top_products,
        "analysis_date": meta.get("as_of", str(st.session_state.get("analysis_date", "最新"))),
        "metric_definitions": metrics.get("definitions", {}),
    }
    return dashboard, segment_summary_dict(summary), extra


assistant_prompt = st.chat_input("◈ AI 增长助手：问经营、用户、活动或平台使用方法…")
if assistant_prompt:
    dashboard, segments, extra = _assistant_context()
    with st.spinner("AI 正在读取当前店铺已计算指标…"):
        result = answer_assistant(
            assistant_prompt,
            dashboard,
            segments,
            st.session_state.get("active_campaign"),
            extra=extra,
        )
    st.session_state.assistant_result = result
    st.session_state.assistant_question = assistant_prompt

if st.session_state.get("assistant_result"):
    st.markdown('<div class="assistant-anchor"></div>', unsafe_allow_html=True)
    with st.chat_message("assistant", avatar="◈"):
        st.markdown(f"**你问：** {ui.escape(st.session_state.get('assistant_question', '经营问题'))}")
        st.markdown(ui.ai_badge(st.session_state.assistant_result.mode, st.session_state.assistant_result.label), unsafe_allow_html=True)
        st.markdown(st.session_state.assistant_result.content)
        if st.session_state.assistant_result.error:
            st.caption(f"降级原因：{st.session_state.assistant_result.error}")
        st.caption("助手只读取本平台已计算指标；预测与演示结果不会当作实际经营数据。")

st.markdown(
    """
    <div style="margin-top:2.2rem;padding-top:1rem;border-top:1px solid #e7eaf3;color:#a0a8b9;font-size:11.5px;line-height:1.7">
      智增引擎 V2.2.1 · 基于 AI 与数据智能的电商全链路商业增长平台。
      单店铺演示系统；默认数据为模拟数据；营销执行仅记录状态，不对接真实短信或广告投放平台。
    </div>
    """,
    unsafe_allow_html=True,
)