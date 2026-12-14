"""平台首页：品牌主视觉、增长轨道、经营快照与六模块入口。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import ui
from ..analytics import diagnose, format_money
from ..config import DEMO_LABEL, PAGE_COLORS, SHOP_NAME
from . import data_counts, data_manager, navigate


def _short(text: str, limit: int = 34) -> str:
    value = " ".join(str(text).split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _compact_html(markup: str) -> str:
    """移除 HTML 块内空行，避免 Markdown 将后续标签当作普通文本。"""
    return "\n".join(line for line in markup.splitlines() if line.strip())


def render(frames: dict[str, pd.DataFrame]) -> None:
    orders = frames.get("orders", pd.DataFrame())
    behavior = frames.get("behavior", pd.DataFrame())
    products = frames.get("products", pd.DataFrame())
    counts = data_counts(frames)
    total_rows = sum(counts.values())

    if orders.empty:
        metrics = {"total_sales": 0.0, "orders": 0, "repeat_rate": 0.0, "conversion_rate": 0.0, "sales_change": 0.0}
        issue = "尚未载入经营数据，上传订单后 AI 将自动诊断经营问题。"
        weak_count = 0
    else:
        diagnosis = diagnose(orders, products, behavior, 30)
        metrics = diagnosis["metrics"]
        issue = diagnosis["issues"][0] if diagnosis["issues"] else "经营指标总体稳定。"
        weak_count = len(diagnosis.get("weak_products", []))

    ai_mode = "大模型已连接" if st.session_state.get("ai_configured") else "演示生成模式"
    campaign_status = st.session_state.get("campaign_status", "未创建")

    st.markdown(
        _compact_html(
            f"""
        <section class="home-masthead">
          <div class="home-brandline">
            <div class="home-wordmark">
              <span class="mini-mark">↗</span>
              智增引擎
              <span style="color:#93a0b5;font-weight:600;letter-spacing:.10em">AI GROWTH OS</span>
            </div>
            <span class="home-edition">V2.2.1 · PERF SERIES · 单店铺演示</span>
          </div>

          <div class="home-hero-grid">
            <div class="home-copy">
              <span class="home-kicker">DATA INTELLIGENCE · 全链路增长</span>
              <h1 class="home-headline">数据汇流成势，<br><em>增长有迹可循。</em></h1>
              <p class="home-sub">
                从经营分析、用户洞察到营销策划、内容创作与 AI 复盘，
                让同一家店铺的数据在每个决策节点持续流动，形成可验证、可迭代的增长闭环。
              </p>
              <div class="home-principles">
                <span>统一店铺数据</span>
                <span>Python 真实计算</span>
                <span>AI 解释与生成</span>
                <span>预测 / 实际严格分离</span>
              </div>
            </div>

            <div class="home-orbit-wrap">
              <div class="home-orbit">
                <div class="home-orbit-core"><span>增长<br>飞轮<small>GROWTH LOOP</small></span></div>
                <div class="orbit-node n1"><b>01</b> 商业分析</div>
                <div class="orbit-node n2"><b>02</b> 用户洞察</div>
                <div class="orbit-node n3"><b>03</b> 营销策划</div>
                <div class="orbit-node n4"><b>04</b> 商品创作</div>
                <div class="orbit-node n5"><b>05</b> 效果分析</div>
                <div class="orbit-node n6"><b>06</b> AI 复盘</div>
              </div>
            </div>
          </div>

          <div class="home-snapshot">
            <div>
              <div class="home-snapshot-label">LIVE BUSINESS SNAPSHOT</div>
              <div class="home-snapshot-title">{ui.escape(SHOP_NAME)} · 近 30 天</div>
            </div>
            <div class="home-snapshot-item">
              <div class="home-snapshot-value">{format_money(metrics['total_sales'])}</div>
              <div class="home-snapshot-name">支付销售额</div>
              <div class="home-snapshot-note">环比 {metrics['sales_change']:+.1f}%</div>
            </div>
            <div class="home-snapshot-item">
              <div class="home-snapshot-value">{int(metrics['orders']):,}</div>
              <div class="home-snapshot-name">有效订单</div>
              <div class="home-snapshot-note">支付订单口径</div>
            </div>
            <div class="home-snapshot-item">
              <div class="home-snapshot-value">{metrics['repeat_rate']:.1f}%</div>
              <div class="home-snapshot-name">购买用户复购率</div>
              <div class="home-snapshot-note">期内 ≥ 2 次购买</div>
            </div>
            <div class="home-snapshot-item">
              <div class="home-snapshot-value">{counts['users']:,}</div>
              <div class="home-snapshot-name">用户样本</div>
              <div class="home-snapshot-note">全站模拟数据</div>
            </div>
          </div>
        </section>
        """
        ),
        unsafe_allow_html=True,
    )

    st.write("")
    cta1, cta2, cta3 = st.columns([1.25, 1.1, 3.2], gap="small")
    with cta1:
        if st.button("进入经营驾驶舱 →", key="home_primary", use_container_width=True):
            navigate("dashboard")
    with cta2:
        if st.button("查看增长闭环", key="home_secondary", use_container_width=True):
            navigate("growth")
    with cta3:
        st.caption(f"◈ AI 诊断：{_short(issue, 58)} · {weak_count} 款商品待优化")
        st.caption(f"{SHOP_NAME} · {DEMO_LABEL} · AI：{ai_mode} · 活动状态：{campaign_status}")

    st.markdown(
        """
        <div class="home-section-head">
          <div>
            <div class="home-section-index">01 / GROWTH WORKSPACE</div>
            <div class="home-section-title">从一个问题，走到下一轮增长</div>
            <div class="home-section-copy">六条业务路径共享经营数据、用户分群与活动状态，不做互不相关的工具孤岛。</div>
          </div>
          <div class="flow-note">分析 → 洞察 → 策划 → 创作 → 执行 → 复盘</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    modules = [
        ("商业数据驾驶舱", "看清销售额、订单、客单价与转化漏斗，找到高浏览低转化的经营断点。", "◈", "dashboard", PAGE_COLORS["dashboard"], "发现经营问题"),
        ("AI 用户洞察", "用 RFM 识别高价值、潜力、新客与流失风险群体，并把目标客群带入策划。", "◎", "insights", PAGE_COLORS["insights"], "识别目标用户"),
        ("AI 营销策划", "依据经营问题、目标客群和历史复盘生成活动主题、渠道与 100% 预算分配。", "◇", "planning", PAGE_COLORS["planning"], "形成营销策略"),
        ("AI 商品创作", "生成标题、卖点、推广文案与短视频脚本，并组装可预览的商品营销网页。", "✎", "content", PAGE_COLORS["content"], "生成推广内容"),
        ("商业增长分析", "对比执行前预测与活动后实际，计算 ROAS，完成可传递到下一轮的 AI 复盘。", "↗", "growth", PAGE_COLORS["growth"], "预测与复盘"),
        ("平台数据管理", "上传 CSV / Excel，完成字段校验与清洗，为六个模块提供同一份可追溯数据。", "⇩", "dashboard", "#6689D8", "统一数据底座"),
    ]
    for row_start, row_items in ((0, modules[:3]), (1, modules[3:])):
        cols = st.columns(3, gap="medium")
        for idx, item in enumerate(row_items):
            name, desc, icon, page, color, tag = item
            index = row_start * 3 + idx + 1
            with cols[idx]:
                ui.home_module_card(index, name, desc, icon, color, tag)
                if st.button(f"进入{name}  →", key=f"home_module_{page}_{index}", use_container_width=True):
                    navigate(page)

    st.markdown(
        """
        <div class="home-section-head">
          <div>
            <div class="home-section-index">02 / OPERATING PRINCIPLES</div>
            <div class="home-section-title">让每个结论都能回到数据</div>
            <div class="home-section-copy">平台把计算、生成和执行分开表达，避免把预测或演示结果误当成真实经营成果。</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cols = st.columns(3, gap="medium")
    with cols[0]:
        ui.home_capability("◫", "一条真实可计算的数据链", "支付销售额、GMV、RFM、ROAS 与预测均由本地 Python 计算；上传后实时刷新。", "#6689D8")
    with cols[1]:
        ui.home_capability("◈", "AI 有依据地生成", "大模型只读取已计算上下文进行解释与创作；未配置 Key 时明确显示演示模式。", "#9B8BE0")
    with cols[2]:
        ui.home_capability("↗", "闭环回到下一轮", "完整复盘包回到策划输入，保留高效与低效渠道、预算调整和用户策略。", "#58A899")

    st.markdown(
        """
        <div class="home-section-head">
          <div>
            <div class="home-section-index">03 / DATA FOUNDATION</div>
            <div class="home-section-title">数据管理入口</div>
            <div class="home-section-copy">先导入统一数据，再进入六个模块；演示阶段优先使用模拟数据。</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    data_manager(frames)
    st.caption(f"当前数据：{st.session_state.get('dataset_source', DEMO_LABEL)} · 共 {total_rows:,} 条关联记录。")