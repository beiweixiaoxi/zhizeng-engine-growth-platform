"""商业增长分析：多活动效果、可审计预测与完整 AI 复盘闭环。"""
from __future__ import annotations

import copy
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import ui
from ..ai_service import generate_review
from ..analytics import campaign_comparison, campaign_metrics, diagnose, format_money
from ..config import PALETTE
from ..data_loader import clean_campaign_results, read_uploaded_file
from ..forecast import forecast_bundle
from ..marketing import build_review_package, channel_performance
from ..storage import log_event, save_state
from . import navigate


def _demo_actual() -> dict:
    """明确标识为演示的活动后数据；不由预测值自动生成。"""
    return {
        "campaign_id": "C020",
        "campaign_name": "老客户暖心召回（演示结果）",
        "actual_spend": 5000.0,
        "attributed_sales": 25000.0,
        "activity_orders": 200,
        "new_buyers": 120,
        "exposed_users": 2000,
        "click_users": 360,
        "recorded_at": datetime.now().strftime("%Y-%m-%d"),
        "_label": "演示功能 · 预设活动结果，不是真实投放",
    }


def _apply_actual_row(row: pd.Series, source: str) -> dict:
    fields = (
        "campaign_id", "campaign_name", "actual_spend", "attributed_sales",
        "activity_orders", "new_buyers", "exposed_users", "click_users", "recorded_at",
    )
    actual = {key: row[key] for key in fields if key in row.index}
    for key in ("activity_orders", "new_buyers", "exposed_users", "click_users"):
        if key in actual:
            actual[key] = int(actual[key])
    for key in ("actual_spend", "attributed_sales"):
        if key in actual:
            actual[key] = float(actual[key])
    actual["_label"] = source
    return actual


def _all_results(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    base = frames.get("campaign_results", pd.DataFrame()).copy()
    uploaded = st.session_state.get("actual_records")
    if uploaded is not None and not uploaded.empty:
        base = pd.concat([base, uploaded], ignore_index=True, sort=False)
        base = base.drop_duplicates("campaign_id", keep="last")
    return base.reset_index(drop=True)


def _actual_loader(frames: dict[str, pd.DataFrame]) -> None:
    st.markdown("#### 回传活动实际数据")
    st.caption("支持 CSV/Excel 多场活动。先在预览中核对，再选择一场应用到当前分析。")
    up = st.file_uploader("活动结果 CSV / Excel", type=["csv", "xlsx", "xls"], key="activity_upload")
    if st.button("解析文件并识别活动", key="parse_activity", use_container_width=True):
        if not up:
            st.warning("请先选择文件。")
        else:
            try:
                sheets = read_uploaded_file(up.name, up.getvalue())
                cleaned, warnings = clean_campaign_results(next(iter(sheets.values())))
                if cleaned.empty:
                    raise ValueError("文件中没有可识别活动记录。")
                st.session_state.actual_records = cleaned
                st.session_state.activity_messages = warnings
                st.session_state.pop("review_result", None)
                st.session_state.pop("review_package", None)
                save_state("uploaded_activity_results", {
                    "source_file": up.name,
                    "rows": cleaned.to_dict("records"),
                })
                log_event("campaign_actual_uploaded", {"rows": len(cleaned), "file": up.name})
                st.rerun()
            except Exception as exc:
                st.error(f"活动结果解析失败：{exc}")

    messages = st.session_state.get("activity_messages", [])
    if messages:
        for warning in messages:
            st.warning(warning)

    records = st.session_state.get("actual_records")
    if records is not None and not records.empty:
        st.success(f"已识别 {len(records)} 场活动，选择一场查看和应用。")
        preview_columns = [c for c in ("campaign_id", "campaign_name", "actual_spend", "attributed_sales", "activity_orders", "new_buyers") if c in records.columns]
        st.dataframe(records[preview_columns], hide_index=True, use_container_width=True)
        labels = [
            f"{row.get('campaign_name', '活动')} · {row.get('campaign_id', '未编号')}"
            for _, row in records.iterrows()
        ]
        selected_idx = st.selectbox("选择要分析的活动", range(len(labels)), format_func=lambda index: labels[index], key="activity_record_choice")
        if st.button("应用所选活动实际数据", type="primary", use_container_width=True):
            selected = _apply_actual_row(records.iloc[selected_idx], "商家上传活动结果 · 多活动文件中的选定记录")
            st.session_state.actual_result = selected
            st.session_state.campaign_status = "已回传实际数据"
            st.session_state.pop("review_result", None)
            st.session_state.pop("review_package", None)
            save_state("selected_actual_result", selected)
            st.rerun()

    c1, c2 = st.columns(2)
    with c1:
        if st.button("加载演示活动结果（5000 / 25000 / 200 单）", use_container_width=True):
            st.session_state.actual_result = _demo_actual()
            st.session_state.campaign_status = "已回传实际数据"
            st.session_state.pop("review_result", None)
            st.session_state.pop("review_package", None)
            log_event("campaign_demo_actual_loaded", "C020")
            st.rerun()
    with c2:
        st.caption("演示数据有明确标识，不代表真实投放；删掉后同链接即可恢复。")

    st.markdown("---")
    st.markdown("**手动录入实际数据（默认值为 0，需要主动填写）**")
    confirmed = st.checkbox("我确认以下数据来自活动结束后的实际结果，不是预测值。", key="manual_confirm")
    with st.form("manual_actual_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            spend = st.number_input("实际投入（元，必填）", 0.0, 10_000_000.0, 0.0, 100.0)
            sales = st.number_input("归因销售额（元，必填）", 0.0, 100_000_000.0, 0.0, 100.0)
        with c2:
            orders = st.number_input("活动订单量（必填）", 0, 1_000_000, 0, 1)
            new_buyers = st.number_input("新增购买用户", 0, 1_000_000, 0, 1)
        with c3:
            exposed = st.number_input("触达人数", 0, 100_000_000, 0, 100)
            clicks = st.number_input("点击人数", 0, 100_000_000, 0, 10)
        submitted = st.form_submit_button("应用手动录入数据", use_container_width=True)
    if submitted:
        if not confirmed:
            st.warning("请先勾选“数据来自活动结束后的实际结果”。")
        elif spend <= 0 or sales <= 0 or orders <= 0 or exposed <= 0:
            st.warning("实际投入、归因销售额、活动订单和触达人数都必须大于 0。")
        else:
            st.session_state.actual_result = {
                "campaign_id": "CUR-MANUAL",
                "campaign_name": "手动录入的当前活动",
                "actual_spend": float(spend),
                "attributed_sales": float(sales),
                "activity_orders": int(orders),
                "new_buyers": int(new_buyers),
                "exposed_users": int(exposed),
                "click_users": int(clicks),
                "recorded_at": datetime.now().strftime("%Y-%m-%d"),
                "_label": "手动录入 · 活动后实际数据",
            }
            st.session_state.campaign_status = "已回传实际数据"
            st.session_state.pop("review_result", None)
            st.session_state.pop("review_package", None)
            log_event("campaign_actual_manual", st.session_state.actual_result)
            st.rerun()


def _effect_panel(frames: dict[str, pd.DataFrame]) -> None:
    actual = st.session_state.get("actual_result")
    active = st.session_state.get("active_campaign", {})
    forecast = st.session_state.get("effect_forecast")
    # 历史活动或手录活动不属于当前方案时，不拿当前预测与其对比。
    comparable = bool(
        actual
        and forecast
        and active
        and actual.get("campaign_id") in {active.get("campaign_id"), "C020", "CUR-MANUAL"}
    )
    if not comparable:
        forecast_for_actual = None
    else:
        forecast_for_actual = forecast
    status = st.session_state.get("campaign_status", "未创建")
    if not actual:
        st.markdown(
            f"""
            <div class="empty-state" style="text-align:left;padding:24px 22px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:12px">
                <div class="empty-title">活动尚未回传实际数据</div>
                <span class="badge badge-amber">状态：{ui.escape(status)}</span>
              </div>
              <div class="empty-copy">这不是空白页：活动状态、执行前预测和下一步入口仍保留。回传活动结束后的曝光、订单、归因销售额后，系统才会计算实际 ROAS。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if forecast:
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                ui.metric_card("执行前预计订单", f"{forecast.get('orders', 0):,} 笔", "仅为估计", color="#A99AE8")
            with c2:
                ui.metric_card("执行前预计销售", format_money(forecast.get("sales", 0)), "仅为估计", color="#78C8B0")
            with c3:
                ui.metric_card("执行前预计 ROAS", f"{forecast.get('roas', 0):.2f}", "待实际复核", color="#F2DE7C")
            with c4:
                ui.metric_card("活动状态", status, "下一步：回传数据", color="#6689D8")
        st.write("")
        _actual_loader(frames)
        return

    m = campaign_metrics(actual)
    ui.info_strip(f"数据来源：{actual.get('_label', '活动后实际数据')}。ROAS = 归因销售额 ÷ 实际投入，仅表示投放效率，不是利润率。")
    cols = st.columns(6)
    with cols[0]:
        ui.metric_card("实际投入", format_money(m["spend"]), color="#6689D8")
    with cols[1]:
        ui.metric_card("归因销售额", format_money(m["sales"]), color="#78C8B0")
    with cols[2]:
        ui.metric_card("ROAS", f"{m['roas']:.2f}", "非利润率", color="#F2DE7C")
    with cols[3]:
        ui.metric_card("活动订单", f"{m['orders']:,} 笔", color="#A99AE8")
    with cols[4]:
        ui.metric_card("活动订单转化率", f"{m['conversion_rate']:.2f}%", "订单 / 触达", color="#6BAE9E")
    with cols[5]:
        ui.metric_card("新增购买用户", f"{m['new_buyers']:,} 人", color="#6689D8")

    st.write("")
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        comparison = campaign_comparison(_all_results(frames))
        current_id = actual.get("campaign_id", "CUR")
        current = pd.DataFrame([{
            "campaign_id": current_id, "campaign_name": "当前活动",
            "actual_spend": m["spend"], "attributed_sales": m["sales"],
            "orders": m["orders"], "roas": m["roas"], "conversion_rate": m["conversion_rate"],
        }])
        if not comparison.empty:
            comparison = comparison[comparison["campaign_id"] != current_id]
        combined = pd.concat([comparison, current], ignore_index=True).sort_values("roas", ascending=True).tail(10)
        fig = go.Figure(
            go.Bar(
                x=combined["roas"], y=combined["campaign_name"], orientation="h",
                marker_color=["#F2DE7C" if cid == current_id else "#AEB9E8" for cid in combined["campaign_id"]],
                text=combined["roas"].map(lambda value: f"{value:.2f}"), textposition="outside",
                hovertemplate="%{y}<br>ROAS %{x:.2f}<extra></extra>",
            )
        )
        fig.update_layout(title=dict(text="活动 ROAS 对比", font=dict(size=17, color="#344057")), xaxis_title="ROAS", yaxis_title="")
        st.plotly_chart(ui.style_fig(fig, 350, False), use_container_width=True, config={"displayModeBar": False})
    with right:
        if forecast_for_actual:
            achieved_orders = m["orders"] / forecast_for_actual["orders"] * 100 if forecast_for_actual.get("orders") else 0
            achieved_sales = m["sales"] / forecast_for_actual["sales"] * 100 if forecast_for_actual.get("sales") else 0
            with st.container(border=True):
                st.markdown("##### 预测 vs 实际")
                st.metric("订单完成率", f"{achieved_orders:.1f}%", f"预计 {forecast_for_actual.get('orders', 0)} 笔")
                st.metric("销售完成率", f"{achieved_sales:.1f}%", f"预计 {format_money(forecast_for_actual.get('sales', 0))}")
                st.metric("ROAS 差异", f"{m['roas'] - forecast_for_actual.get('roas', 0):+.2f}", f"预计 {forecast_for_actual.get('roas', 0):.2f}")
                st.caption("差异用于复盘预测质量，不把预测值改写为实际值。")
        else:
            ui.empty_state("↗", "该活动无匹配的执行前预测", "仍可分析实际 ROAS 和历史活动对比；系统不会把当前方案预测套用到另一场活动。")

    st.write("")
    with st.expander("重新上传、选择多场活动或手动录入", expanded=False):
        _actual_loader(frames)

    comparison = campaign_comparison(_all_results(frames))
    if not comparison.empty:
        st.markdown("#### 活动实际数据预览与历史对比")
        st.dataframe(
            comparison.rename(columns={
                "campaign_id": "活动ID", "campaign_name": "活动名称", "actual_spend": "投入",
                "attributed_sales": "归因销售", "orders": "订单", "roas": "ROAS", "conversion_rate": "转化率(%)",
            }).round(2),
            hide_index=True,
            use_container_width=True,
        )


def _format_metric(value: float, suffix: str = "") -> str:
    if value is None or not pd.notna(value):
        return "—"
    return f"{value:.1f}{suffix}"


def _forecast_panel(orders: pd.DataFrame) -> None:
    if orders.empty:
        ui.empty_state("↗", "没有可用于预测的订单", "上传至少 14 天有效订单后再使用趋势预测。")
        return
    st.caption(
        "候选模型：Ridge、7 日移动平均、星期周期均值。严格使用最后 20% 时间窗口做测试，"
        "按 WAPE 优先、MAE 次优选择模型。预测是模型估计，不是实际经营数据。"
    )
    c1, c2 = st.columns([1, 3])
    with c1:
        horizon = st.slider("预测天数", 7, 30, 14, 7, key="forecast_horizon")
    with c2:
        metric_label = st.segmented_control(
            "预测指标", ["销售额", "订单量", "购买用户"], default="销售额", key="forecast_metric"
        ) or "销售额"
    bundle = forecast_bundle(orders, 90, horizon)
    if not bundle.get("ok"):
        ui.empty_state("↗", "历史数据不足", bundle.get("message", "请上传更多订单。"))
        return
    key = {"销售额": "sales", "订单量": "orders", "购买用户": "buyers"}[metric_label]
    result = bundle[key]
    if not result.get("ok"):
        ui.empty_state("↗", "预测不可用", result.get("message", "历史数据不足"))
        return

    history = result["history"].tail(30)
    fc = result["forecast"]
    fig = go.Figure()
    if fc["lower"].notna().any():
        fig.add_trace(go.Scatter(x=fc["date"], y=fc["upper"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=fc["date"], y=fc["lower"], fill="tonexty", fillcolor="rgba(112,185,173,.14)",
            line=dict(width=0), name="80% 经验区间", hoverinfo="skip",
        ))
    fig.add_trace(go.Scatter(x=history["date"], y=history["actual"], name="历史实际", line=dict(color=PALETTE["primary"], width=3)))
    fig.add_trace(go.Scatter(x=fc["date"], y=fc["forecast"], name="模型预测", line=dict(color=PALETTE["mint"], width=3, dash="dot")))
    fig.update_layout(title=dict(text=f"{metric_label}趋势与外推（{result['selected_model']}）", font=dict(size=17, color="#344057")))
    st.plotly_chart(ui.style_fig(fig, 390), use_container_width=True, config={"displayModeBar": False})

    reliability_html = (
        f'<div class="badge badge-amber">预测可靠性：低</div>'
        if result["reliability"] == "low"
        else f'<div class="badge badge-mint">预测可靠性：{result["reliability"]}</div>'
    )
    st.markdown(reliability_html, unsafe_allow_html=True)
    st.caption(f"选择模型：{result['selected_model']} · 训练 {result['train_days']} 天 / 测试 {result['test_days']} 天（{result['test_start']} 至 {result['test_end']}）")
    if result["reliability"] == "low":
        st.warning(result["reliability_message"])
    else:
        ui.info_strip(result["reliability_message"])

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        total = float(fc["forecast"].sum())
        ui.metric_card(f"{horizon} 天预测合计", format_money(total) if key == "sales" else f"{total:,.0f}", "模型估计", color="#78C8B0")
    with k2:
        ui.metric_card("WAPE", _format_metric(result["wape"], "%"), "越低越好", color="#6689D8")
    with k3:
        ui.metric_card("MAE", _format_metric(result["mae"]), "越低越好", color="#6689D8")
    with k4:
        ui.metric_card("MAPE", _format_metric(result["mape"], "%"), "相对误差", color="#F2DE7C")
    with k5:
        ui.metric_card("R²", _format_metric(result["r2"]), "可能为负", color="#A99AE8")

    st.markdown("#### 候选模型时间外验证")
    metrics_table = pd.DataFrame(result["candidate_metrics"])
    st.dataframe(metrics_table, hide_index=True, use_container_width=True)
    st.caption(f"区间口径：{result['interval_method']}。页面阴影带与计算字段一致，并非固定正态倍率。")
    ui.info_strip(f"预测局限：{result['limitations']}")


def _review_panel(frames: dict[str, pd.DataFrame]) -> None:
    actual = st.session_state.get("actual_result")
    active = st.session_state.get("active_campaign", {})
    raw_forecast = st.session_state.get("effect_forecast") or {}
    forecast = (
        raw_forecast
        if actual
        and active
        and actual.get("campaign_id") in {active.get("campaign_id"), "C020", "CUR-MANUAL"}
        else {}
    )
    if not actual:
        ui.empty_state("◎", "复盘需要活动后实际数据", "请先在“营销效果分析”上传或选择活动实际结果。系统不会用预测结果伪造复盘。")
        return
    m = campaign_metrics(actual)
    ui.info_strip(f"实际数据：{actual.get('_label', '活动后实际数据')}；预计口径：仅当活动ID与当前活动匹配时使用执行前估计。")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        ui.metric_card("实际订单", f"{m['orders']:,}", f"预计 {forecast.get('orders', 0)}", color="#6689D8")
    with c2:
        ui.metric_card("实际销售", format_money(m["sales"]), f"预计 {format_money(forecast.get('sales', 0))}", color="#78C8B0")
    with c3:
        ui.metric_card("实际 ROAS", f"{m['roas']:.2f}", f"预计 {forecast.get('roas', 0):.2f}", color="#F2DE7C")
    with c4:
        ui.metric_card("活动订单转化率", f"{m['conversion_rate']:.2f}%", "订单 / 触达", color="#A99AE8")

    if st.button("AI 生成营销复盘", type="primary", use_container_width=True):
        products = frames.get("products", pd.DataFrame())
        behavior = frames.get("behavior", pd.DataFrame())
        orders = frames.get("orders", pd.DataFrame())
        campaigns = frames.get("campaigns", pd.DataFrame())
        all_results = _all_results(frames)
        channel_stats = channel_performance(campaigns, all_results)
        diag = diagnose(orders, products, behavior, 30)
        actual_metrics = {
            "spend": round(m["spend"], 2),
            "sales": round(m["sales"], 2),
            "orders": m["orders"],
            "new_buyers": m["new_buyers"],
            "roas": round(m["roas"], 2),
            "conversion_rate": round(m["conversion_rate"], 2),
            "aov": round(m["aov"], 2),
        }
        context = {
            "campaign": st.session_state.get("active_campaign", {}),
            "expected": forecast,
            "actual": {**{k: v for k, v in actual.items() if not k.startswith("_")}, **actual_metrics},
            "diagnosis": diag,
            "channel_performance": channel_stats,
            "campaign_comparison": campaign_comparison(all_results).head(10).to_dict("records"),
            "budget_plan": (st.session_state.get("plan_basis") or {}).get("budget_plan", {}),
        }
        with st.status("AI 正在对照目标与实际…", expanded=True) as status_box:
            st.write("计算 ROAS、目标完成率与活动订单转化…")
            st.write("识别历史高效渠道与低效渠道…")
            st.write("读取活动前经营诊断并生成下一轮建议…")
            st.write("保存完整复盘包、实际数据与执行前预测…")
            result = generate_review(context)
            package = build_review_package(
                actual=actual,
                expected=forecast,
                actual_metrics=actual_metrics,
                diagnosis=diag,
                review_result=result,
                campaign=st.session_state.get("active_campaign", {}),
                budget_plan=context["budget_plan"],
                channel_stats=channel_stats,
                plan_context={k: v for k, v in (st.session_state.get("plan_basis") or {}).items() if k != "previous_review"},
            )
            st.session_state.review_result = result
            st.session_state.review_package = package
            st.session_state.campaign_status = "已完成复盘"
            save_state("last_review_package", package)
            save_state("last_actual_result", actual)
            save_state("last_forecast", forecast)
            log_event("review_generated", {"campaign_id": actual.get("campaign_id"), "ai_mode": result.mode})
            status_box.update(label="复盘与完整数据包已保存", state="complete")

    review = st.session_state.get("review_result")
    package = st.session_state.get("review_package")
    if review:
        ui.show_ai_result(review, "AI 营销复盘报告", "marketing_review")
        if package:
            with st.expander("查看并导出完整复盘数据包（实际、预测、诊断、渠道、报告）", expanded=False):
                st.json(package, expanded=False)
                ui.json_download(package, "review_package_v2.1.json", "下载完整复盘包", "download_review_package")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("将完整复盘应用到下一轮策划 →", type="primary", use_container_width=True):
                    package = copy.deepcopy(package)
                    package["source"] = "AI 营销复盘 V2.1"
                    st.session_state.next_round_context = package
                    save_state("last_review_package", package)
                    log_event("review_applied_next_round", {"campaign": actual.get("campaign_name")})
                    navigate("planning")
            with c2:
                if st.button("重新生成复盘", use_container_width=True):
                    st.session_state.pop("review_result", None)
                    st.session_state.pop("review_package", None)
                    st.rerun()
    else:
        st.caption("点击上方按钮，AI 将读取实际指标、执行前预测、经营诊断和历史渠道表现，生成可持久化的完整复盘包。")


def render(frames: dict[str, pd.DataFrame]) -> None:
    orders = frames.get("orders", pd.DataFrame())
    ui.page_header(
        "growth",
        "商业增长分析中心",
        "把执行前预测、活动后实际数据、渠道表现和下一轮策略放在同一条时间线，避免预测与结果混用。",
    )
    if not st.session_state.get("current_plan") and not st.session_state.get("actual_result"):
        st.info("当前尚未生成营销方案。可先回到 AI 营销策划创建活动，也可以直接上传历史活动结果做分析。")
        if st.button("去创建营销方案 →", type="primary"):
            navigate("planning")

    effect_tab, forecast_tab, review_tab = st.tabs(["① 营销效果分析", "② 增长趋势预测", "③ AI 营销复盘"])
    with effect_tab:
        _effect_panel(frames)
    with forecast_tab:
        _forecast_panel(orders)
    with review_tab:
        _review_panel(frames)

    st.write("")
    ui.section_heading("功能状态说明", "平台明确区分真实计算、AI 生成和暂未接入外部平台的演示动作。", "#6BAE9E")
    st.markdown(
        """
| 功能状态 | 本平台实现 |
|---|---|
| 真实功能 | CSV/Excel 清洗、支付销售额/GMV、RFM、ROAS、活动对比与时间外模型验证均由本地 Python 计算 |
| AI 功能 | LLM 读取已计算上下文生成诊断、营销方案、商品内容与复盘；密钥只走环境变量 |
| 演示功能 | 活动执行只做本地状态记录；未连接短信、广告投放平台；演示活动结果有明确标识 |
"""
    )
    st.caption("所有默认经营数据为模拟数据，不应被解读为轻享生活旗舰店真实经营结果。")