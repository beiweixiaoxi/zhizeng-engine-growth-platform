"""商业数据驾驶舱。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from .. import ui
from ..ai_service import generate_diagnosis
from ..analytics import (
    category_distribution,
    conversion_funnel,
    daily_trend,
    diagnose,
    format_money,
    product_performance,
    summary_metrics,
    user_value_distribution,
)
from ..config import PALETTE, SHOP_NAME
from . import data_manager, navigate, shop_and_segment_banner


def render(frames: dict[str, pd.DataFrame]) -> None:
    orders = frames.get("orders", pd.DataFrame())
    products = frames.get("products", pd.DataFrame())
    behavior = frames.get("behavior", pd.DataFrame())
    ui.page_header(
        "dashboard",
        "商业数据驾驶舱",
        "从上传数据实时计算经营表现，用 AI 解释“高浏览、低转化、销售下降”背后的可行动问题。",
    )
    data_manager(frames)
    shop_and_segment_banner()

    if orders.empty:
        ui.empty_state("⇩", "暂无订单数据", "请上传 CSV/Excel 或恢复演示数据，驾驶舱会自动计算经营指标。")
        return

    metrics = summary_metrics(orders, behavior, 30)
    diagnosis = diagnose(orders, products, behavior, 30)

    ui.section_heading(
        "经营概况",
        "统一口径：支付销售额仅含已完成/已支付订单；GMV 含待支付与退款前订单。行为转化率 = 购买事件 ÷ 浏览事件。",
        PALETTE["primary"],
    )
    cols = st.columns(6)
    cards = [
        ("支付销售额", format_money(metrics["total_sales"]), f"GMV {format_money(metrics['gmv'])}", f"{metrics['sales_change']:+.1f}%", "down" if metrics["sales_change"] < 0 else "up", "#6689D8"),
        ("有效订单", f"{metrics['orders']:,} 笔", "支付订单口径", "", "neutral", "#78C8B0"),
        ("购买用户", f"{metrics['buyers']:,} 人", "有效订单去重", "", "neutral", "#A99AE8"),
        ("平均客单价", format_money(metrics["aov"]), "支付销售额 ÷ 订单", "", "neutral", "#F2DE7C"),
        ("复购率", f"{metrics['repeat_rate']:.1f}%", "期内下单≥2 的买家", "", "neutral", "#58A899"),
        ("行为样本转化率", f"{metrics['conversion_rate']:.2f}%", "购买事件 / 浏览事件", "", "neutral", "#6BAE9E"),
    ]
    for col, args in zip(cols, cards):
        with col:
            ui.metric_card(args[0], args[1], args[2], args[3], args[4], args[5])

    st.write("")
    left, right = st.columns([1.55, 1], gap="large")
    with left:
        trend = daily_trend(orders, 30)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=trend["date"],
                y=trend["sales"],
                mode="lines",
                name="销售额",
                line=dict(color=PALETTE["primary"], width=3, shape="spline"),
                fill="tozeroy",
                fillcolor="rgba(96,120,232,.10)",
            )
        )
        fig.add_trace(
            go.Bar(
                x=trend["date"],
                y=trend["orders"],
                name="订单量",
                yaxis="y2",
                marker_color="rgba(112,185,173,.42)",
                hovertemplate="%{x|%m-%d}<br>订单 %{y} 笔<extra></extra>",
            )
        )
        fig.update_layout(
            title=dict(text="销售与订单趋势", font=dict(size=17, color="#344057")),
            yaxis=dict(title="销售额（元）"),
            yaxis2=dict(title="订单量", overlaying="y", side="right", showgrid=False),
        )
        st.plotly_chart(ui.style_fig(fig, 345), use_container_width=True, config={"displayModeBar": False})
    with right:
        cat = category_distribution(orders, products, 30)
        fig = px.pie(
            cat,
            names="category",
            values="sales",
            hole=0.68,
            color_discrete_sequence=["#6689D8", "#78C8B0", "#F2DE7C", "#A99AE8", "#A9B6D9"],
            title="品类销售结构",
        )
        fig.update_traces(textposition="outside", textinfo="percent+label")
        fig.update_layout(showlegend=False)
        st.plotly_chart(ui.style_fig(fig, 345), use_container_width=True, config={"displayModeBar": False})

    st.write("")
    left, right = st.columns([1.05, 1.35], gap="large")
    with left:
        perf = product_performance(orders, products, behavior, 30).head(8)
        fig = px.bar(
            perf.sort_values("sales"),
            x="sales",
            y="product_name",
            orientation="h",
            color="sales",
            color_continuous_scale=["#E1E7FF", "#6689D8"],
            title="商品销售排行 Top 8",
            labels={"sales": "销售额", "product_name": ""},
        )
        fig.update_layout(coloraxis_showscale=False)
        st.plotly_chart(ui.style_fig(fig, 360), use_container_width=True, config={"displayModeBar": False})
    with right:
        st.markdown('<div class="surface-card">', unsafe_allow_html=True)
        st.markdown("#### 用户转化漏斗")
        funnel = conversion_funnel(orders, behavior, 30)
        fig = go.Figure(
            go.Funnel(
                y=funnel["stage"],
                x=funnel["count"],
                textinfo="value+percent initial",
                marker=dict(color=["#A8B6FF", "#A99AE8", "#78C8B0", "#58A899"]),
                connector=dict(line=dict(color="#DDE3F5", width=1)),
            )
        )
        st.plotly_chart(ui.style_fig(fig, 310, False), use_container_width=True, config={"displayModeBar": False})
        st.caption("口径说明：行为数据为抽样记录，漏斗统一使用行为事件，避免把全量订单与行为样本直接混用。")
        st.markdown("</div>", unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([1.15, 1.35], gap="large")
    with left:
        spend = user_value_distribution(orders, 90)
        if not spend.empty:
            chart = spend.groupby("bucket", observed=False).size().reset_index(name="users")
            fig = px.bar(
                chart,
                x="bucket",
                y="users",
                color="users",
                color_continuous_scale=["#EEF3FF", "#78C8B0"],
                title="用户消费金额分布",
                labels={"bucket": "累计消费区间（元）", "users": "用户数"},
            )
            fig.update_layout(coloraxis_showscale=False)
            st.plotly_chart(ui.style_fig(fig, 315, False), use_container_width=True, config={"displayModeBar": False})
    with right:
        weak = diagnosis["weak_products"]
        st.markdown(
            f"""
            <div class="ai-card">
              <div class="ai-label">◈ AI 经营诊断 · 规则依据先行</div>
              <div class="ai-title">当前增长卡点已定位</div>
              <div class="ai-copy">{'<br>'.join(ui.escape(i) for i in diagnosis['issues'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if weak:
            st.caption("高浏览、低转化商品（按浏览排序）")
            display = pd.DataFrame(weak).rename(
                columns={"product_name": "商品", "views": "浏览事件", "conversion_rate": "行为转化率(%)"}
            )
            st.dataframe(display, hide_index=True, use_container_width=True)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("生成 AI 诊断解释", type="primary", use_container_width=True):
                with st.status("AI 正在读取已计算指标…", expanded=True) as status:
                    status.write("校验销售、转化与商品表现口径")
                    result = generate_diagnosis(diagnosis["diagnosis_basis"], diagnosis["issues"])
                    st.session_state.ai_diagnosis = result
                    status.update(label="AI 诊断完成", state="complete")
        with c2:
            if st.button("去识别目标用户", use_container_width=True):
                navigate("insights")
    if st.session_state.get("ai_diagnosis"):
        st.write("")
        ui.show_ai_result(st.session_state.ai_diagnosis, "AI 经营诊断解释", "diagnosis")
        st.caption("AI 输出基于上方 Python 计算指标；不会改写销售额、转化率等事实数值。")

    st.write("")
    left, right = st.columns([1, 1])
    with left:
        if st.button("把经营问题带入 AI 营销策划 →", type="primary", use_container_width=True):
            navigate("planning")
    with right:
        st.caption("驾驶舱问题会自动成为营销方案的数据依据，无需重新填写销售情况。")

    with st.expander("查看统一指标口径", expanded=False):
        definitions = metrics.get("definitions", {})
        st.dataframe(
            pd.DataFrame([{"指标": key, "定义": value} for key, value in definitions.items()]),
            hide_index=True,
            use_container_width=True,
        )
        st.caption("所有默认数据为模拟数据；ROAS 仅表示归因销售额 ÷ 实际投入，不代表利润率。")