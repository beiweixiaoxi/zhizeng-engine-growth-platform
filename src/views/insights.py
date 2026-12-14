"""AI 用户洞察：RFM、可解释分群和用户特征。"""
from __future__ import annotations

from datetime import date
import math

import pandas as pd
import streamlit as st

from .. import ui
from ..analytics import format_money, valid_orders
from ..config import SEGMENT_ADVICE, SEGMENT_META, SEGMENTS
from ..segmentation import segment_users
from . import navigate


def _cached_segmentation(orders: pd.DataFrame, users: pd.DataFrame, as_of: date):
    """复用当前数据版本与截止日的分群结果，避免每次控件重跑都重训 K-Means。"""
    key = (
        st.session_state.get("dataset_version", 0),
        as_of.isoformat(),
        len(orders),
        len(users),
    )
    cached = st.session_state.get("_insight_cache")
    if cached and cached.get("key") == key:
        return cached["rfm"], cached["summary"], cached["cluster"]
    rfm, summary, cluster = segment_users(orders, users, as_of=as_of, include_cluster=False)
    st.session_state["_insight_cache"] = {
        "key": key,
        "rfm": rfm,
        "summary": summary,
        "cluster": cluster,
    }
    return rfm, summary, cluster


def _segment_mix(summary: pd.DataFrame) -> str:
    stack = "".join(
        f'<span style="width:{float(row.share):.2f}%;background:{SEGMENT_META[row.segment]["color"]}"></span>'
        for row in summary.itertuples()
    )
    rows = "".join(
        '<div class="segment-mix-row">'
        f'<span class="segment-mix-dot" style="background:{SEGMENT_META[row.segment]["color"]}"></span>'
        f'<span class="segment-mix-name">{ui.escape(row.segment)}</span>'
        f'<span class="segment-mix-meta"><b>{int(row.users):,}</b> 人 · {float(row.share):.1f}%</span>'
        "</div>"
        for row in summary.itertuples()
    )
    return (
        '<div class="segment-mix-card">'
        '<div class="panel-kicker">RFM PORTFOLIO</div>'
        '<div class="panel-title">用户资产结构</div>'
        f'<div class="segment-stack">{stack}</div>'
        f"{rows}"
        '<div class="flow-note" style="margin-top:14px">分群标签由可解释规则生成；颜色仅表示业务语义。</div>'
        "</div>"
    )


def _source_panel(detail: pd.DataFrame, selected: str) -> str:
    if "source_channel" not in detail.columns or not detail["source_channel"].notna().any():
        return '<div class="mini-profile-card"><div class="panel-title">群体来源结构</div><div class="flow-note">暂无来源渠道数据。</div></div>'
    source = detail["source_channel"].dropna().astype(str).value_counts().head(6)
    if source.empty:
        return '<div class="mini-profile-card"><div class="panel-title">群体来源结构</div><div class="flow-note">暂无来源渠道数据。</div></div>'
    top = int(source.max())
    color = SEGMENT_META[selected]["color"]
    bars = "".join(
        '<div class="mini-bar-row">'
        f'<div class="mini-bar-head"><span>{ui.escape(channel)}</span><b>{int(count):,} 人</b></div>'
        f'<div class="mini-bar-track"><div class="mini-bar-fill" style="width:{count / top * 100:.1f}%;background:{color}"></div></div>'
        "</div>"
        for channel, count in source.items()
    )
    return (
        '<div class="mini-profile-card">'
        '<div class="panel-kicker">ACQUISITION MIX</div>'
        '<div class="panel-title">群体来源结构</div>'
        f"{bars}</div>"
    )


def _member_panel(detail: pd.DataFrame) -> str:
    palette = ["#6689D8", "#78C8B0", "#A99AE8", "#F2DE7C", "#9FB0D6"]
    if "member_level" not in detail.columns:
        return '<div class="mini-profile-card"><div class="panel-title">会员等级构成</div><div class="flow-note">暂无会员等级数据。</div></div>'
    member = detail["member_level"].fillna("未分级").astype(str).value_counts()
    total = int(member.sum())
    if total <= 0:
        return '<div class="mini-profile-card"><div class="panel-title">会员等级构成</div><div class="flow-note">暂无会员等级数据。</div></div>'
    stops: list[str] = []
    cursor = 0.0
    for idx, (_, count) in enumerate(member.items()):
        share = count / total * 100
        stops.append(f"{palette[idx % len(palette)]} {cursor:.2f}% {cursor + share:.2f}%")
        cursor += share
    legend = "".join(
        '<div class="member-legend-row">'
        f'<span class="member-legend-dot" style="background:{palette[idx % len(palette)]}"></span>'
        f'<span>{ui.escape(str(level))}</span><b>{count / total * 100:.1f}%</b>'
        "</div>"
        for idx, (level, count) in enumerate(member.items())
    )
    return (
        '<div class="mini-profile-card">'
        '<div class="panel-kicker">MEMBER MIX</div>'
        '<div class="panel-title">会员等级构成</div>'
        '<div class="member-profile">'
        f'<div class="member-donut" style="background:conic-gradient({",".join(stops)})">'
        f'<div class="member-donut-hole"><b>{total:,}</b><span>当前群体</span></div></div>'
        f'<div class="member-legend">{legend}</div>'
        "</div></div>"
    )


def _rfm_scatter_spec(rfm: pd.DataFrame) -> dict:
    fields = [
        "recency_days",
        "monetary",
        "frequency",
        "segment",
    ]
    if "display_name" in rfm.columns:
        fields.append("display_name")
    data = rfm[fields].copy()
    for column in ("recency_days", "monetary", "frequency"):
        data[column] = pd.to_numeric(data[column], errors="coerce").fillna(0)
    tooltips = [
        {"field": "display_name" if "display_name" in data.columns else "segment", "type": "nominal", "title": "用户"},
        {"field": "segment", "type": "nominal", "title": "分群"},
        {"field": "recency_days", "type": "quantitative", "title": "最近购买（天）"},
        {"field": "monetary", "type": "quantitative", "title": "累计消费", "format": ",.0f"},
        {"field": "frequency", "type": "quantitative", "title": "订单数"},
    ]
    return {
        "title": {"text": "RFM 用户价值分布", "anchor": "start", "font": {"size": 16, "color": "#39445B"}},
        "height": 350,
        "autosize": True,
        "data": {"values": data.to_dict("records")},
        "mark": {"type": "circle", "opacity": 0.66, "stroke": "white", "strokeWidth": 0.45},
        "encoding": {
            "x": {"field": "recency_days", "type": "quantitative", "title": "距分析截止日天数"},
            "y": {"field": "monetary", "type": "quantitative", "title": "累计支付金额（元）"},
            "size": {"field": "frequency", "type": "quantitative", "scale": {"range": [35, 220]}, "legend": None},
            "color": {
                "field": "segment",
                "type": "nominal",
                "scale": {
                    "domain": SEGMENTS,
                    "range": [SEGMENT_META[segment]["color"] for segment in SEGMENTS],
                },
                "legend": {"title": None, "orient": "top"},
            },
            "tooltip": tooltips,
        },
        "config": {
            "view": {"stroke": None},
            "axis": {
                "gridColor": "#E8EDF6",
                "labelColor": "#7A879B",
                "titleColor": "#67758C",
                "labelFontSize": 11,
                "titleFontSize": 11,
            },
            "legend": {"labelColor": "#65728A", "labelFontSize": 11, "symbolSize": 70},
        },
    }


def _nice_max(value: float) -> float:
    if value <= 0:
        return 1.0
    exponent = math.floor(math.log10(value))
    base = 10 ** exponent
    for step in (1, 2, 5, 10):
        candidate = step * base
        if candidate >= value:
            return float(candidate)
    return float(10 * base)


def _rfm_scatter_html(rfm: pd.DataFrame) -> str:
    """轻量 SVG 散点图：保留真实点位和原生悬停信息，不加载图表运行时。"""
    width, height = 760, 380
    left, top, plot_w, plot_h = 58, 44, 682, 294
    x_max = _nice_max(float(pd.to_numeric(rfm["recency_days"], errors="coerce").max() or 1))
    y_max = _nice_max(float(pd.to_numeric(rfm["monetary"], errors="coerce").max() or 1))
    grid: list[str] = []
    for i in range(5):
        x = left + plot_w * i / 4
        value = x_max * i / 4
        grid.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top+plot_h}" class="rfm-grid"/>')
        grid.append(f'<text x="{x:.1f}" y="{top+plot_h+20}" text-anchor="middle" class="rfm-tick">{value:.0f}</text>')
        y = top + plot_h - plot_h * i / 4
        value = y_max * i / 4
        grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" class="rfm-grid"/>')
        grid.append(f'<text x="{left-9}" y="{y+4:.1f}" text-anchor="end" class="rfm-tick">{value:,.0f}</text>')
    dots: list[str] = []
    for row in rfm.itertuples():
        xv = max(0.0, float(getattr(row, "recency_days", 0) or 0))
        yv = max(0.0, float(getattr(row, "monetary", 0) or 0))
        freq = max(1.0, float(getattr(row, "frequency", 1) or 1))
        segment = str(getattr(row, "segment", ""))
        x = left + min(xv / x_max, 1.0) * plot_w
        y = top + plot_h - min(yv / y_max, 1.0) * plot_h
        radius = 2.2 + min(4.4, math.sqrt(freq) * 0.9)
        color = SEGMENT_META.get(segment, SEGMENT_META["潜力用户"])["color"]
        name = str(getattr(row, "display_name", getattr(row, "user_id", ""))) if "display_name" in rfm.columns or "user_id" in rfm.columns else ""
        title = f"{name} · {segment}；最近购买 {xv:.0f} 天；{freq:.0f} 单；累计 ¥{yv:,.0f}"
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" fill-opacity=".66" '
            f'stroke="#FFFFFF" stroke-width=".5"><title>{ui.escape(title)}</title></circle>'
        )
    legend = "".join(
        f'<span class="rfm-legend-item"><i style="background:{SEGMENT_META[segment]["color"]}"></i>{ui.escape(segment)}</span>'
        for segment in SEGMENTS
    )
    return (
        '<div class="rfm-svg-card">'
        '<div class="panel-kicker">RFM VALUE MAP</div>'
        '<div class="panel-title-row"><span class="panel-title">RFM 用户价值分布</span>'
        f'<span class="panel-note">{len(rfm):,} 位用户 · 悬停查看明细</span></div>'
        f'<div class="rfm-legend">{legend}</div>'
        f'<svg class="rfm-svg" viewBox="0 0 {width} {height}" role="img" aria-label="RFM 用户价值分布散点图">'
        f'<g>{"".join(grid)}</g>'
        f'<text x="{left+plot_w/2:.1f}" y="370" text-anchor="middle" class="rfm-axis-title">距分析截止日天数</text>'
        f'<text transform="translate(15 191) rotate(-90)" text-anchor="middle" class="rfm-axis-title">累计支付金额（元）</text>'
        f'<g>{"".join(dots)}</g>'
        '</svg></div>'
    )


def render(frames: dict[str, pd.DataFrame]) -> None:
    orders = frames.get("orders", pd.DataFrame())
    users = frames.get("users", pd.DataFrame())
    ui.page_header(
        "insights",
        "AI 用户洞察中心",
        "用 RFM 从订单明细计算用户价值，再用可解释规则与 K-Means 画像识别四类增长机会。",
    )
    if orders.empty:
        ui.empty_state("◎", "暂无可分析用户", "上传订单后，RFM 与分群将自动重新计算。")
        return

    valid = valid_orders(orders)
    if valid.empty:
        ui.empty_state("◎", "订单中缺少有效用户", "请检查 user_id、order_date 与订单状态字段。")
        return
    first_date = pd.Timestamp(valid["order_date"].min()).date()
    latest_date = pd.Timestamp(valid["order_date"].max()).date()
    default_date = st.session_state.get("analysis_date", latest_date)
    if not isinstance(default_date, date):
        default_date = pd.Timestamp(default_date).date()
    default_date = min(max(default_date, first_date), latest_date)

    c_date, c_note = st.columns([1, 2.6])
    with c_date:
        selected_date = st.date_input(
            "分析截止日期",
            min_value=first_date,
            max_value=latest_date,
            value=default_date,
            help="只使用该日及以前的有效订单计算 RFM；修改日期会立即重算 R 值。",
        )
    st.session_state.analysis_date = selected_date
    days_historical = (latest_date - selected_date).days
    data_age = (pd.Timestamp.today().normalize() - pd.Timestamp(selected_date)).days
    with c_note:
        if days_historical == 0:
            ui.info_strip(f"当前使用最新数据截面：**{selected_date}**。R 值以该日期为基准重新计算。")
        else:
            ui.info_strip(
                f"当前为历史截面分析：截止 **{selected_date}**，已排除其后的 {days_historical} 天订单。"
                "R 值以所选日期为基准，不代表最新客群状态。"
            )
    if data_age > 90:
        st.warning(f"所选数据距今约 {data_age} 天，分群反映历史时点，不能直接代表当前用户状态。")
    if days_historical > 0:
        if st.button("回到最新数据截面", use_container_width=False):
            st.session_state.analysis_date = latest_date
            st.session_state.pop("_insight_cache", None)
            st.rerun()

    rfm, summary, cluster = _cached_segmentation(orders, users, selected_date)
    if rfm.empty:
        ui.empty_state("◎", "该日期前没有有效用户", "请选择更晚的分析截止日期。")
        return

    st.caption(
        f"分析截止：{selected_date} · 使用订单 {cluster.get('orders_used', 0):,} 笔 · "
        f"最近订单日 {latest_date} · 分群标签来自可解释规则；K-Means 仅作辅助画像。"
    )
    st.write("")

    cols = st.columns(4)
    for col, row in zip(cols, summary.itertuples()):
        meta = SEGMENT_META[row.segment]
        with col:
            ui.segment_card(row.segment, int(row.users), float(row.share), meta["color"], meta["icon"], meta["desc"])

    st.write("")
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown(_rfm_scatter_html(rfm), unsafe_allow_html=True)
    with right:
        st.markdown(_segment_mix(summary), unsafe_allow_html=True)

    st.write("")
    ui.section_heading("群体选择与营销建议", "选择目标群体后，会将该群体直接带入 AI 营销策划，不再重复填写。", "#6BAE9E")
    selected = st.selectbox("当前目标群体", SEGMENTS, index=SEGMENTS.index(st.session_state.get("selected_segment", "流失风险用户")))
    st.session_state.selected_segment = selected
    row = summary[summary["segment"] == selected].iloc[0]
    detail = rfm[rfm["segment"] == selected]
    st.markdown(
        f'<div class="ai-card"><div class="ai-label">◈ AI 营销建议 · 基于实际分群特征</div>'
        f'<div class="ai-title">{SEGMENT_META[selected]["icon"]} {ui.escape(selected)} · {int(row.users):,} 人 · 占比 {row.share:.1f}%</div>'
        f'<div class="ai-copy">{ui.escape(SEGMENT_ADVICE[selected])}</div></div>',
        unsafe_allow_html=True,
    )
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        ui.metric_card("平均最近购买", f"{row.avg_recency:.0f} 天前", color=SEGMENT_META[selected]["color"])
    with m2:
        ui.metric_card("平均订单数", f"{row.avg_frequency:.1f} 笔", color=SEGMENT_META[selected]["color"])
    with m3:
        ui.metric_card("平均消费", format_money(row.avg_monetary), color=SEGMENT_META[selected]["color"])
    with m4:
        ui.metric_card("群体贡献", format_money(row.total_monetary), color=SEGMENT_META[selected]["color"])

    c1, c2 = st.columns([1.2, 1.2], gap="large")
    with c1:
        st.markdown(_source_panel(detail, selected), unsafe_allow_html=True)
    with c2:
        st.markdown(_member_panel(detail), unsafe_allow_html=True)
    if st.button("制定召回 / 增长方案 →", type="primary", use_container_width=True):
        st.session_state.target_user_ids = detail["user_id"].tolist()
        st.session_state.selected_segment = selected
        navigate("planning")

    st.write("")
    table = summary.rename(
        columns={
            "segment": "用户群体",
            "users": "人数",
            "share": "占比(%)",
            "avg_recency": "平均R(天)",
            "avg_frequency": "平均F(单)",
            "avg_monetary": "平均M(元)",
            "total_monetary": "贡献金额(元)",
        }
    )
    st.dataframe(
        table[["用户群体", "人数", "占比(%)", "平均R(天)", "平均F(单)", "平均M(元)", "贡献金额(元)"]].round(1),
        hide_index=True,
        use_container_width=True,
    )

    with st.expander("查看 K-Means 聚类画像与算法说明", expanded=False):
        st.caption(
            f"分析截止 {selected_date}，仅使用该日前的有效订单。对 R/F/M 做标准化后运行 K-Means；"
            "簇数量根据样本规模确定。聚类结果只用于发现结构，不把数学簇直接冒充业务客群，"
            "业务标签仍由可解释规则生成。为保证切页速度，K-Means 改为按需计算。"
        )
        cluster_key = f"{st.session_state.get('dataset_version', 0)}:{selected_date}:{len(orders)}:{len(users)}"
        cached_cluster = st.session_state.get("_insight_cluster_cache")
        active_cluster = cached_cluster.get("cluster") if cached_cluster and cached_cluster.get("key") == cluster_key else None
        if st.button("计算 K-Means 辅助画像", key="run_insight_kmeans", use_container_width=False):
            with st.spinner("正在计算辅助聚类…"):
                _, _, active_cluster = segment_users(orders, users, as_of=selected_date, include_cluster=True)
                st.session_state["_insight_cluster_cache"] = {"key": cluster_key, "cluster": active_cluster}
        if active_cluster and active_cluster.get("available"):
            profile = pd.DataFrame(active_cluster["profile"]).rename(
                columns={"kmeans_cluster": "簇", "users": "用户数", "avg_recency": "平均R(天)", "avg_frequency": "平均F(单)", "avg_monetary": "平均M(元)"}
            )
            st.dataframe(profile, hide_index=True, use_container_width=True)
            st.caption(f"K={active_cluster['k']}；簇内平方和 {active_cluster['inertia']:.1f}。聚类不用于替代 RFM 规则标签。")
        else:
            st.info("K-Means 仅作辅助画像，默认不参与首屏计算；点击上方按钮时按当前数据和截止日运行。")

    with st.expander("查看当前群体用户明细（脱敏显示）", expanded=False):
        columns = [c for c in ("user_id", "display_name", "recency_days", "frequency", "monetary", "city", "source_channel") if c in detail.columns]
        st.dataframe(detail[columns].head(100), hide_index=True, use_container_width=True)
        st.caption("最多展示 100 行；导出营销方案时会保留群体规模与特征口径。")