"""营销目标策略、预算分配与渠道效果。

四个目标在主题、策略、优惠、渠道和预算权重上均不同。
预算百分比始终合计 100%，测试预算位于总预算之内。
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .analytics import campaign_metrics

MARKETING_GOALS = [
    "提升活动订单与归因销售",
    "召回流失用户",
    "提高客单价",
    "拉动新客首复购",
]

GOAL_STRATEGIES: dict[str, dict[str, Any]] = {
    "提升活动订单与归因销售": {
        "theme": "限时焕新 · 爆款组合增长季",
        "strategy": "以热销保温杯组合和限时阶梯满减拉动下单，配合短视频场景种草与信息流精准触达。",
        "offers": ["满 199 元减 30 元", "两件组合立减 50 元", "活动期会员积分双倍"],
        "content_angle": "突出真实使用场景、组合性价比和限时活动，不虚构稀缺或功效。",
        "default_channels": [
            ("信息流广告", 35), ("短视频种草", 30), ("短信+私域", 20),
            ("会员邮件", 5), ("测试预算（投放内）", 10),
        ],
    },
    "召回流失用户": {
        "theme": "老朋友专属 · 温暖回归礼",
        "strategy": "针对较长时间未购买的已购用户，通过短信与私域发送老客专属召回券，配合熟悉商品复购引导。",
        "offers": ["老客专属满 159 元减 35 元", "回归首单赠杯刷套装", "14 天有效期，过期不自动续发"],
        "content_angle": "强调熟悉的使用体验与低门槛回归权益，避免制造焦虑或虚假库存。",
        "default_channels": [
            ("短信+私域", 45), ("会员邮件", 20), ("短视频种草", 20),
            ("信息流广告", 5), ("测试预算（投放内）", 10),
        ],
    },
    "提高客单价": {
        "theme": "一杯一场景 · 组合套装升级",
        "strategy": "围绕通勤、办公、户外场景做关联推荐与套装组合，使用阶梯满减引导一次购买多件。",
        "offers": ["满 299 元减 50 元", "保温杯 + 清洁礼盒组合减 30 元", "第二件会员价"],
        "content_angle": "通过场景搭配与组合清单提升客单，不夸大容量、保温时长等参数。",
        "default_channels": [
            ("短信+私域", 25), ("会员邮件", 25), ("信息流广告", 15),
            ("短视频种草", 15), ("站内组合推荐", 10), ("测试预算（投放内）", 10),
        ],
    },
    "拉动新客首复购": {
        "theme": "第一杯刚刚好 · 新客两次权益",
        "strategy": "以首购低门槛权益降低首次决策成本，首单后自动发放 7 天复购券，形成新客两次购买路径。",
        "offers": ["新客首单减 20 元", "首购后 7 天内复购券 15 元", "会员积分与饮水指南"],
        "content_angle": "先解释产品参数与售后，再用首复购权益降低尝试风险，避免夸张承诺。",
        "default_channels": [
            ("短视频种草", 35), ("信息流广告", 30), ("短信+私域", 15),
            ("会员邮件", 5), ("站内首购页", 10), ("测试预算（投放内）", 5),
        ],
    },
}


def get_goal_strategy(goal: str) -> dict[str, Any]:
    return GOAL_STRATEGIES.get(goal, GOAL_STRATEGIES[MARKETING_GOALS[0]])


def _balanced_percentages(base: list[tuple[str, int]], previous_review: dict | None) -> tuple[list[dict], list[str]]:
    """在保持测试预算比例的前提下，按上一轮渠道表现微调非测试预算。

    百分比先使用整数，再用最大余数法保证严格 100%。没有上一轮复盘时使用基础分配。
    """
    percentages = {name: int(percent) for name, percent in base}
    notes: list[str] = []
    if previous_review:
        success = set(previous_review.get("successful_channels", []))
        inefficient = set(previous_review.get("inefficient_channels", []))
        adjustable = [name for name in percentages if not name.startswith("测试预算")]
        for name in adjustable:
            if name in success:
                percentages[name] += 4
                notes.append(f"增加「{name}」预算：上一轮渠道 ROAS 表现较好。")
            elif name in inefficient:
                percentages[name] = max(5, percentages[name] - 4)
                notes.append(f"下调「{name}」预算：上一轮渠道 ROAS 表现较弱。")

    test_total = sum(v for k, v in percentages.items() if k.startswith("测试预算"))
    non_test_total = sum(v for k, v in percentages.items() if not k.startswith("测试预算"))
    if non_test_total <= 0:
        percentages = {name: max(1, int(percent)) for name, percent in base}
        non_test_total = 100 - test_total
    target_non_test = 100 - test_total
    # 按比例缩放，保持相对策略与测试预算，最后将舍入差额补到最高权重渠道。
    scaled = {
        name: (value / non_test_total * target_non_test if not name.startswith("测试预算") else value)
        for name, value in percentages.items()
    }
    rounded = {name: int(value) for name, value in scaled.items()}
    remainder = 100 - sum(rounded.values())
    if remainder:
        candidates = [name for name in rounded if not name.startswith("测试预算")]
        if candidates:
            rounded[max(candidates, key=lambda name: scaled[name])] += remainder
        else:
            rounded[next(iter(rounded))] += remainder
    result = [{"channel": name, "percent": int(value), "is_test": name.startswith("测试预算")} for name, value in rounded.items()]
    assert sum(item["percent"] for item in result) == 100
    return result, notes


def allocate_budget(goal: str, total_budget: float, previous_review: dict | None = None) -> dict:
    strategy = get_goal_strategy(goal)
    allocations, adjustment_notes = _balanced_percentages(strategy["default_channels"], previous_review)
    amounts = []
    used = 0.0
    for idx, item in enumerate(allocations):
        if idx == len(allocations) - 1:
            amount = round(float(total_budget) - used, 2)
        else:
            amount = round(float(total_budget) * item["percent"] / 100, 2)
            used += amount
        amounts.append({**item, "amount": max(amount, 0.0)})
    if abs(sum(item["amount"] for item in amounts) - float(total_budget)) > 0.01:
        amounts[-1]["amount"] = round(float(total_budget) - sum(item["amount"] for item in amounts[:-1]), 2)
    return {
        "goal": goal,
        "theme": strategy["theme"],
        "strategy": strategy["strategy"],
        "offers": strategy["offers"],
        "content_angle": strategy["content_angle"],
        "total_budget": float(total_budget),
        "allocations": amounts,
        "total_percent": sum(item["percent"] for item in amounts),
        "total_amount": round(sum(item["amount"] for item in amounts), 2),
        "test_budget": round(sum(item["amount"] for item in amounts if item["is_test"]), 2),
        "adjustment_notes": adjustment_notes,
        "within_total_budget": True,
    }


def channel_performance(campaigns: pd.DataFrame, results: pd.DataFrame) -> dict:
    """按历史已完成活动计算渠道 ROAS，用于复盘与下一轮预算调整。"""
    if campaigns is None or campaigns.empty or results is None or results.empty:
        return {"available": False, "channels": [], "successful_channels": [], "inefficient_channels": []}
    merged = results.merge(campaigns[["campaign_id", "channel"]], on="campaign_id", how="left")
    merged = merged[merged["channel"].notna()].copy()
    rows = []
    for channel, group in merged.groupby("channel", dropna=False):
        spend = float(group["actual_spend"].sum())
        sales = float(group["attributed_sales"].sum())
        orders = int(group["activity_orders"].sum())
        rows.append(
            {
                "channel": str(channel),
                "spend": round(spend, 2),
                "sales": round(sales, 2),
                "orders": orders,
                "roas": round(sales / spend, 2) if spend else 0.0,
            }
        )
    rows.sort(key=lambda x: x["roas"], reverse=True)
    if not rows:
        return {"available": False, "channels": [], "successful_channels": [], "inefficient_channels": []}
    threshold = float(pd.Series([r["roas"] for r in rows]).median())
    return {
        "available": True,
        "channels": rows,
        "successful_channels": [r["channel"] for r in rows if r["roas"] >= threshold and r["roas"] > 0][:2],
        "inefficient_channels": [r["channel"] for r in rows if r["roas"] < threshold][-2:],
        "median_roas": round(threshold, 2),
    }


def build_review_package(
    *,
    actual: dict,
    expected: dict,
    actual_metrics: dict,
    diagnosis: dict,
    review_result,
    campaign: dict,
    budget_plan: dict,
    channel_stats: dict,
    plan_context: dict | None = None,
) -> dict:
    """完整复盘包：所有对象可 JSON 序列化，用于持久化和下一轮策划。"""
    return {
        "version": "2.1",
        "campaign": campaign,
        "expected": expected,
        "actual": {k: v for k, v in actual.items() if not k.startswith("_")},
        "actual_metrics": actual_metrics,
        "diagnosis": diagnosis,
        "budget_plan": budget_plan,
        "plan_context": plan_context or {},
        "channel_performance": channel_stats,
        "successful_channels": channel_stats.get("successful_channels", []),
        "inefficient_channels": channel_stats.get("inefficient_channels", []),
        "review": {
            "content": review_result.content,
            "mode": review_result.mode,
            "label": review_result.label,
        },
        "ai_mode": review_result.mode,
    }


def goal_strategy_text(goal: str) -> str:
    strategy = get_goal_strategy(goal)
    return f"主题：{strategy['theme']}\n策略：{strategy['strategy']}\n优惠：{'；'.join(strategy['offers'])}"