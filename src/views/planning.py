"""AI 智能营销策划：目标适配、预算分配与上轮复盘承接。"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import streamlit as st

from .. import ui
from ..ai_service import generate_plan
from ..analytics import campaign_metrics, diagnose, format_money
from ..config import PALETTE, SEGMENTS
from ..marketing import MARKETING_GOALS, allocate_budget, get_goal_strategy
from ..segmentation import segment_users
from ..storage import log_event
from . import navigate


def _historical_cpa(results: pd.DataFrame) -> float:
    if results is None or results.empty:
        return 30.0
    vals = []
    for _, row in results.iterrows():
        m = campaign_metrics(row)
        if m["orders"] > 0:
            vals.append(m["spend"] / m["orders"])
    return float(pd.Series(vals).median()) if vals else 30.0


def _forecast_effect(audience: int, budget: float, avg_order_value: float, historical_roas: float, cpa: float, days: int) -> dict:
    """执行前规则估计：明确展示假设，后续以实际上传结果检验。"""
    reach = round(audience * 0.82)
    max_orders = audience * 0.35 * min(days / 7, 1.5)
    budget_orders = budget / cpa if cpa > 0 else 0
    expected_orders = max(0, round(min(max_orders, budget_orders)))
    sales = expected_orders * avg_order_value
    roas = sales / budget if budget else 0
    return {
        "audience": audience,
        "reach": int(reach),
        "click_rate": 0.18,
        "clicks": int(reach * 0.18),
        "expected_conversion_rate": expected_orders / audience * 100 if audience else 0,
        "orders": int(expected_orders),
        "sales": round(sales, 2),
        "roas": round(roas, 2),
        "prior_roas": round(historical_roas, 2),
        "cpa": round(cpa, 2),
        "period_days": days,
        "method": "预计订单 = min(目标人群×35%×活动系数, 预算÷历史中位CPA)；预计销售 = 订单×群体平均单笔消费。",
    }


def _render_previous_review(previous: dict) -> None:
    if not previous:
        return
    actual = previous.get("actual_metrics", {})
    st.markdown(
        f"""
        <div class="info-strip">◈ 已加载上一轮完整复盘包：
        ROAS {actual.get('roas', 0):.2f} · 订单 {actual.get('orders', 0)} 笔 ·
        高效渠道 {'、'.join(previous.get('successful_channels', [])) or '未形成稳定渠道拆分'} ·
        低效渠道 {'、'.join(previous.get('inefficient_channels', [])) or '未识别'}。</div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander("查看上一轮完整复盘与预算调整依据", expanded=False):
        if previous.get("campaign"):
            st.markdown(f"**上轮活动：**{previous['campaign'].get('campaign_name', '活动')}")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ui.metric_card("上轮实际 ROAS", f"{actual.get('roas', 0):.2f}", color="#78C8B0")
        with c2:
            ui.metric_card("上轮实际订单", f"{actual.get('orders', 0)}", color="#6689D8")
        with c3:
            ui.metric_card("上轮实际销售", format_money(actual.get('sales', 0)), color="#78C8B0")
        with c4:
            ui.metric_card("复盘模式", previous.get("ai_mode", "未知"), color="#A99AE8")
        channels = previous.get("channel_performance", {}).get("channels", [])
        if channels:
            st.markdown("**已完成活动的历史渠道表现（不是本轮实际分渠道数据）**")
            st.dataframe(pd.DataFrame(channels), hide_index=True, use_container_width=True)
        report = previous.get("review", {}).get("content")
        if report:
            st.markdown("**保存的 AI 复盘报告**")
            with st.container(border=True):
                st.markdown(report)


def render(frames: dict[str, pd.DataFrame]) -> None:
    orders = frames.get("orders", pd.DataFrame())
    products = frames.get("products", pd.DataFrame())
    behavior = frames.get("behavior", pd.DataFrame())
    users = frames.get("users", pd.DataFrame())
    results = frames.get("campaign_results", pd.DataFrame())
    ui.page_header(
        "planning",
        "AI 智能营销策划中心",
        "先选目标，再按目标生成策略、优惠与预算；四个目标产生不同打法，并承接上一轮完整复盘。",
    )
    if orders.empty:
        ui.empty_state("◇", "暂无营销依据", "请先在驾驶舱上传经营数据，再进行策划。")
        return

    diagnosis = diagnose(orders, products, behavior, 30)
    analysis_date = st.session_state.get("analysis_date")
    # 策划页只需要规则分群，不需要为 K-Means 辅助画像付出每次 rerun 的聚类成本。
    rfm, summary, analysis_meta = segment_users(orders, users, as_of=analysis_date, include_cluster=False)
    if rfm.empty:
        ui.empty_state("◇", "暂无可用用户群", "有效订单不足，或所选 RFM 日期没有有效订单。")
        return
    analysis_date_text = analysis_meta.get("as_of", "最新数据日")

    selected = st.session_state.get("selected_segment", "流失风险用户")
    if selected not in SEGMENTS:
        selected = "流失风险用户"
    previous_review = st.session_state.get("next_round_context") or {}
    if previous_review:
        _render_previous_review(previous_review)

    col1, col2, col3 = st.columns(3)
    with col1:
        ui.surface("经营依据已带入", diagnosis["issues"][0], PALETTE)
    with col2:
        srow = summary[summary["segment"] == selected].iloc[0]
        ui.surface("用户依据已带入", f"{selected} {int(srow.users)} 人，平均消费 {format_money(srow.avg_monetary)} · 截止 {analysis_date_text}", "#78C8B0")
    with col3:
        ui.surface("活动状态", st.session_state.get("campaign_status", "未创建"), "#F2DE7C")

    st.write("")
    ui.section_heading(
        "营销目标与预算分配",
        "目标决定策略，预算权重随目标变化；修改预算后各渠道金额自动重算，测试预算已包含在总预算内。",
        "#9B8BE0",
    )
    goal = st.selectbox(
        "营销目标",
        MARKETING_GOALS,
        index=MARKETING_GOALS.index(st.session_state.get("plan_goal", MARKETING_GOALS[0]))
        if st.session_state.get("plan_goal", MARKETING_GOALS[0]) in MARKETING_GOALS
        else 0,
        key="plan_goal",
    )
    st.session_state.setdefault("plan_budget", 5000.0)
    budget = st.number_input("营销预算（元）", min_value=100.0, max_value=1_000_000.0, step=100.0, key="plan_budget")
    budget_plan = allocate_budget(goal, float(budget), previous_review)
    strategy = get_goal_strategy(goal)
    st.markdown(
        f'<div class="ai-card"><div class="ai-label">◈ 目标适配策略</div>'
        f'<div class="ai-title">{ui.escape(strategy["theme"])}</div>'
        f'<div class="ai-copy">{ui.escape(strategy["strategy"])}</div></div>',
        unsafe_allow_html=True,
    )
    budget_table = pd.DataFrame(
        [
            {
                "渠道 / 用途": item["channel"],
                "占比": f"{item['percent']}%",
                "预算金额": f"¥{item['amount']:,.0f}",
                "类型": "测试预算（总预算内）" if item["is_test"] else "投放",
            }
            for item in budget_plan["allocations"]
        ]
    )
    st.dataframe(budget_table, hide_index=True, use_container_width=True)
    b1, b2, b3 = st.columns(3)
    with b1:
        ui.metric_card("分配比例合计", f"{budget_plan['total_percent']}%", "必须等于 100%", color="#78C8B0")
    with b2:
        ui.metric_card("预算金额合计", format_money(budget_plan["total_amount"]), "与总预算一致", color="#6689D8")
    with b3:
        ui.metric_card("其中测试预算", format_money(budget_plan["test_budget"]), "包含在总预算内", color="#F2DE7C")
    if budget_plan["adjustment_notes"]:
        st.caption("上轮复盘驱动的预算调整： " + " ".join(budget_plan["adjustment_notes"]))
    else:
        st.caption("当前未加载可调整的历史渠道表现，使用该营销目标的基础预算权重。")

    st.write("")
    ui.section_heading("创建营销方案", "商品与周期用于方案和内容创作；AI 会读取经营问题、RFM 群体、目标策略、预算和历史复盘。", "#9B8BE0")
    product_options = products["product_name"].tolist() if not products.empty else ["智能显温保温杯"]
    default_product = "智能显温保温杯" if "智能显温保温杯" in product_options else product_options[0]
    with st.form("planning_form"):
        c1, c2 = st.columns(2)
        with c1:
            product_name = st.selectbox("商品名称", product_options, index=product_options.index(default_product), key="plan_product")
            price = st.number_input("商品价格（元）", min_value=1.0, max_value=100000.0, value=199.0, step=10.0)
            features = st.text_area(
                "商品特点",
                value="长效保温；轻量随行；可拆洗杯口；适合通勤与办公；会员组合优惠",
                height=96,
            )
        with c2:
            target_segment = st.selectbox("目标用户", SEGMENTS, index=SEGMENTS.index(selected), key="plan_segment")
            days = st.slider("活动周期（天）", 3, 30, 7)
            st.caption(f"RFM 分析截止：{analysis_date_text}。修改分析日期请前往 AI 用户洞察。")
        submitted = st.form_submit_button("AI 生成营销方案", type="primary", use_container_width=True)

    if submitted:
        seg_row = summary[summary["segment"] == target_segment].iloc[0]
        aov = float(seg_row.avg_monetary / max(seg_row.avg_frequency, 1))
        audience = int(seg_row.users)
        completed = frames.get("campaign_results", pd.DataFrame())
        hist_roas = (
            float(completed["attributed_sales"].sum() / completed["actual_spend"].sum())
            if not completed.empty and completed["actual_spend"].sum()
            else 0
        )
        cpa = _historical_cpa(completed)
        forecast = _forecast_effect(audience, float(budget), aov, hist_roas, cpa, int(days))
        context = {
            "shop_name": "轻享生活旗舰店",
            "product_name": product_name,
            "price": float(price),
            "features": features,
            "target_segment": target_segment,
            "budget": float(budget),
            "budget_plan": budget_plan,
            "goal": goal,
            "goal_strategy": strategy,
            "period_days": int(days),
            "audience_users": audience,
            "analysis_date": analysis_date_text,
            "segment_profile": {
                "avg_recency": round(float(seg_row.avg_recency), 1),
                "avg_frequency": round(float(seg_row.avg_frequency), 1),
                "avg_monetary": round(float(seg_row.avg_monetary), 2),
                "share": round(float(seg_row.share), 1),
            },
            "dashboard": {
                k: round(v, 2) if isinstance(v, float) else v
                for k, v in diagnosis["metrics"].items()
                if k != "definitions"
            },
            "issue_summary": "；".join(diagnosis["issues"]),
            "effect_forecast": forecast,
            "previous_review": previous_review,
        }
        with st.status("AI 正在完成营销决策链…", expanded=True) as status:
            st.write("读取经营指标与 RFM 目标群体…")
            st.write("应用营销目标和上一轮复盘预算调整…")
            st.write("生成目标匹配的主题、优惠和渠道方案…")
            result = generate_plan(context)
            st.session_state.current_plan = result
            st.session_state.plan_basis = context
            st.session_state.effect_forecast = forecast
            st.session_state.selected_segment = target_segment
            st.session_state.target_user_ids = rfm[rfm["segment"] == target_segment]["user_id"].tolist()
            st.session_state.campaign_status = "方案已生成"
            st.session_state.pop("review_result", None)
            st.session_state.pop("actual_result", None)
            active_channels = [item["channel"] for item in budget_plan["allocations"] if not item["is_test"]]
            st.session_state.active_campaign = {
                "campaign_id": "C020",
                "campaign_name": f"{goal}｜{strategy['theme']}",
                "product_name": product_name,
                "budget": float(budget),
                "budget_plan": budget_plan,
                "primary_channel": active_channels[0] if active_channels else "私域",
                "goal": goal,
                "period_days": int(days),
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            log_event("plan_generated", {
                "goal": goal,
                "segment": target_segment,
                "budget": budget,
                "budget_percent_sum": budget_plan["total_percent"],
                "ai_mode": result.mode,
                "previous_review_loaded": bool(previous_review),
            })
            status.update(label="营销方案生成完成", state="complete")

    plan = st.session_state.get("current_plan")
    basis = st.session_state.get("plan_basis")
    forecast = st.session_state.get("effect_forecast")
    if plan and basis:
        st.write("")
        ui.section_heading("执行前效果预估", "这是活动开始前的规则估计，不是活动结果；活动结束后将用实际上传数据复核。", "#F2DE7C")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ui.metric_card("目标人群", f"{forecast['audience']:,} 人", "预计触达 82%", color="#A99AE8")
        with c2:
            ui.metric_card("预计订单", f"{forecast['orders']:,} 笔", f"历史中位 CPA ¥{forecast['cpa']:.0f}", color="#F2DE7C")
        with c3:
            ui.metric_card("预计归因销售", format_money(forecast["sales"]), "估计值", color="#78C8B0")
        with c4:
            ui.metric_card("预计 ROAS", f"{forecast['roas']:.2f}", "执行前预估，非利润率", color="#6689D8")
        ui.info_strip(f"预测口径：{forecast['method']} 历史活动 ROAS 基线 {forecast['prior_roas']:.2f}。请将预计值与实际值分开验收。")

        if basis.get("previous_review"):
            st.caption("本方案已读取上一轮完整复盘包，预算权重根据成功/低效渠道调整：")
            if budget_plan.get("adjustment_notes"):
                for note in budget_plan["adjustment_notes"]:
                    st.markdown(f"- {note}")
            else:
                st.caption("上一轮复盘存在，但当前目标渠道没有可匹配的历史渠道拆分。")

        st.write("")
        ui.show_ai_result(plan, "AI 营销方案", "marketing_plan")

        st.write("")
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("进入 AI 商品创作 →", type="primary", use_container_width=True):
                navigate("content")
        with c2:
            if st.button("查看商业增长分析 →", use_container_width=True):
                navigate("growth")
        with c3:
            ui.text_download(
                plan.content if isinstance(plan.content, str) else json.dumps(plan.content, ensure_ascii=False),
                "marketing_plan.md",
                "下载方案",
                "download_plan",
            )
    else:
        st.write("")
        ui.empty_state("◇", "尚未生成营销方案", "选择营销目标并调整预算，再点击“AI 生成营销方案”。不同目标将生成不同策略结构。")
        st.caption(f"AI 模式：{st.session_state.get('ai_label', '演示模式')}。密钥仅从环境变量读取。")

    st.write("")
    ui.section_heading("活动执行记录", "平台不连接真实短信或广告平台，不会伪装已投放。这里只记录商家的执行状态，后续可回传实际数据。", "#6BAE9E")
    status = st.session_state.get("campaign_status", "未创建")
    if status == "未创建":
        ui.empty_state("◷", "活动尚未创建", "生成方案并确认后，可以记录为“已执行”，再上传活动结果。")
    elif status == "方案已生成":
        confirm = st.checkbox("我确认：仅将活动标记为已执行，平台不会真实发送短信或投放广告。")
        if st.button("记录活动执行为已执行", type="primary", disabled=not confirm):
            st.session_state.campaign_status = "已执行（待回传实际数据）"
            st.session_state.campaign_executed_at = datetime.now().isoformat(timespec="seconds")
            log_event("campaign_marked_executed", st.session_state.get("active_campaign", {}))
            st.success("已记录活动执行状态。下一步请上传或填写活动结束后的实际数据。")
            st.rerun()
    elif status.startswith("已执行"):
        st.success(f"活动状态：{status} · {st.session_state.get('campaign_executed_at', '')}")
        if st.button("去上传活动实际数据 →", type="primary"):
            navigate("growth")
    else:
        st.info(f"活动状态：{status}。如已回传数据，可前往增长分析查看结果。")