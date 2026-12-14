"""经营指标、商品分析、漏斗与活动效果计算。

所有 dashboard / growth 指标均从订单与行为明细实时计算；没有硬编码销售额。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import VALID_STATUSES

STATUS_GROUPS = {
    "已完成": "有效", "已支付": "有效", "交易成功": "有效", "success": "有效",
    "paid": "有效", "completed": "有效", "complete": "有效",
    "已退款": "退款", "退款成功": "退款", "refunded": "退款",
    "待支付": "待支付", "待付款": "待支付", "pending": "待支付",
    "已取消": "取消", "关闭": "取消", "cancelled": "取消", "canceled": "取消",
    "无效": "无效",
}


def status_group(value: object) -> str:
    """统一订单状态分组，供支付销售额与 GMV 两个口径使用。"""
    text = str(value or "").strip()
    if text in STATUS_GROUPS:
        return STATUS_GROUPS[text]
    lowered = text.lower()
    if lowered in VALID_STATUSES or "完成" in text or "成功" in text:
        return "有效"
    if "退款" in text:
        return "退款"
    if "待支付" in text or "待付款" in text:
        return "待支付"
    if "取消" in text or "关闭" in text:
        return "取消"
    return "有效" if not text else "无效"


def valid_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """支付销售额口径：仅已完成/已支付/交易成功订单。"""
    if orders is None or orders.empty:
        return pd.DataFrame(columns=["order_id", "user_id", "product_id", "order_date", "order_amount"])
    frame = orders.copy()
    frame["order_date"] = pd.to_datetime(frame["order_date"], errors="coerce")
    frame["status_group"] = frame.get("status", pd.Series(index=frame.index, dtype=str)).map(status_group)
    frame = frame[frame["status_group"] == "有效"]
    return frame.dropna(subset=["order_date"]).copy()


def gmv_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """下单 GMV 口径：含待支付与退款前订单，排除取消/关闭。"""
    if orders is None or orders.empty:
        return pd.DataFrame(columns=["order_id", "order_date", "order_amount", "status_group"])
    frame = orders.copy()
    frame["order_date"] = pd.to_datetime(frame["order_date"], errors="coerce")
    frame["status_group"] = frame.get("status", pd.Series(index=frame.index, dtype=str)).map(status_group)
    frame = frame[frame["status_group"].isin(["有效", "待支付", "退款"])]
    return frame.dropna(subset=["order_date"]).copy()


def period_orders(orders: pd.DataFrame, days: int | None = 30, end_date: pd.Timestamp | None = None) -> pd.DataFrame:
    frame = valid_orders(orders)
    if frame.empty or days is None:
        return frame
    end = pd.Timestamp(end_date or frame["order_date"].max()).normalize()
    start = end - pd.Timedelta(days=days - 1)
    return frame[(frame["order_date"] >= start) & (frame["order_date"] <= end + pd.Timedelta(days=1))].copy()


def summary_metrics(orders: pd.DataFrame, behavior: pd.DataFrame | None = None, days: int = 30) -> dict:
    frame = period_orders(orders, days)
    all_orders = gmv_orders(orders)
    if not all_orders.empty:
        all_end = all_orders["order_date"].max().normalize()
        all_orders = all_orders[all_orders["order_date"] >= all_end - pd.Timedelta(days=days - 1)]
    gmv = float(all_orders["order_amount"].sum()) if not all_orders.empty else 0.0
    behavior = behavior.copy() if behavior is not None else pd.DataFrame()
    if not behavior.empty and "behavior_time" in behavior.columns:
        behavior["behavior_time"] = pd.to_datetime(behavior["behavior_time"], errors="coerce")
        max_date = frame["order_date"].max() if not frame.empty else behavior["behavior_time"].max()
        start = pd.Timestamp(max_date).normalize() - pd.Timedelta(days=days - 1)
        behavior = behavior[behavior["behavior_time"] >= start]
    views = int((behavior.get("behavior_type", pd.Series(dtype=str)) == "view").sum()) if not behavior.empty else 0
    purchase_events = int((behavior.get("behavior_type", pd.Series(dtype=str)) == "purchase").sum()) if not behavior.empty else 0
    sales = float(frame["order_amount"].sum()) if not frame.empty else 0.0
    order_count = int(frame["order_id"].nunique()) if not frame.empty else 0
    users = int(frame["user_id"].nunique()) if not frame.empty else 0
    aov = sales / order_count if order_count else 0.0
    # 转化率使用行为样本口径，避免混用订单全量与行为抽样两条统计链。
    conv = purchase_events / views * 100 if views else 0.0

    # 最近 7 天与前 7 天环比，供经营诊断使用。
    all_orders = valid_orders(orders)
    if not all_orders.empty:
        end = pd.Timestamp(all_orders["order_date"].max()).normalize()
        last7 = all_orders[(all_orders["order_date"] >= end - pd.Timedelta(days=6))]
        prev7 = all_orders[
            (all_orders["order_date"] >= end - pd.Timedelta(days=13))
            & (all_orders["order_date"] < end - pd.Timedelta(days=6))
        ]
        sales7 = float(last7["order_amount"].sum())
        sales_prev7 = float(prev7["order_amount"].sum())
        change = (sales7 - sales_prev7) / sales_prev7 * 100 if sales_prev7 else 0.0
        repeat_users = 0
        if users:
            counts = frame.groupby("user_id")["order_id"].nunique()
            repeat_users = int((counts > 1).sum())
        repeat_rate = repeat_users / users * 100 if users else 0.0
    else:
        sales7 = sales_prev7 = change = repeat_rate = 0.0

    return {
        "gmv": gmv,
        "gmv_orders": int(all_orders["order_id"].nunique()) if not all_orders.empty else 0,
        "total_sales": sales,
        "orders": order_count,
        "buyers": users,
        "aov": aov,
        "views": views,
        "purchase_events": purchase_events,
        "conversion_rate": conv,
        "sales_7d": sales7,
        "sales_prev_7d": sales_prev7,
        "sales_change": change,
        "repeat_rate": repeat_rate,
        "period_days": days,
        "definitions": {
            "gmv": "下单GMV：有效、待支付与退款前订单金额之和，排除取消/关闭",
            "total_sales": "支付销售额：仅已完成/已支付/交易成功订单",
            "orders": "有效订单量：支付销售额对应的去重订单数",
            "buyers": "购买用户：有效订单中的去重 user_id",
            "aov": "客单价：支付销售额 ÷ 有效订单量",
            "repeat_rate": "复购率：期内有效订单≥2 的购买用户 ÷ 购买用户",
            "conversion_rate": "行为样本转化率：购买事件 ÷ 浏览事件",
            "roas": "ROAS：归因销售额 ÷ 实际投入，仅表示投放效率，不是利润率",
        },
    }


def daily_trend(orders: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    frame = period_orders(orders, days)
    if frame.empty:
        end = pd.Timestamp.today().normalize()
        index = pd.date_range(end - pd.Timedelta(days=days - 1), end, freq="D")
        return pd.DataFrame({"date": index, "sales": 0.0, "orders": 0, "buyers": 0})
    end = frame["order_date"].max().normalize()
    index = pd.date_range(end - pd.Timedelta(days=days - 1), end, freq="D")
    daily = (
        frame.assign(date=frame["order_date"].dt.normalize())
        .groupby("date")
        .agg(sales=("order_amount", "sum"), orders=("order_id", "nunique"), buyers=("user_id", "nunique"))
        .reindex(index, fill_value=0)
        .rename_axis("date")
        .reset_index()
    )
    return daily


def product_performance(orders: pd.DataFrame, products: pd.DataFrame, behavior: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    sales = period_orders(orders, days)
    if sales.empty:
        return pd.DataFrame(columns=["product_id", "product_name", "category", "sales", "units", "orders", "views", "conversion_rate"])
    product_sales = (
        sales.groupby("product_id")
        .agg(sales=("order_amount", "sum"), units=("quantity", "sum"), orders=("order_id", "nunique"))
        .reset_index()
    )
    behavior = behavior.copy()
    if not behavior.empty:
        behavior["behavior_time"] = pd.to_datetime(behavior["behavior_time"], errors="coerce")
        if "order_date" in sales.columns and sales["order_date"].notna().any():
            end = sales["order_date"].max().normalize()
            behavior = behavior[behavior["behavior_time"] >= end - pd.Timedelta(days=days - 1)]
    view_counts = (
        behavior[behavior["behavior_type"] == "view"].groupby("product_id").size().rename("views").reset_index()
        if not behavior.empty and "behavior_type" in behavior.columns
        else pd.DataFrame(columns=["product_id", "views"])
    )
    behavior_counts = (
        behavior[behavior["behavior_type"].isin(["view", "purchase"])]
        .groupby(["product_id", "behavior_type"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
        if not behavior.empty and "behavior_type" in behavior.columns
        else pd.DataFrame(columns=["product_id", "view", "purchase"])
    )
    for col in ("view", "purchase"):
        if col not in behavior_counts:
            behavior_counts[col] = 0
    behavior_counts = behavior_counts.rename(columns={"view": "views", "purchase": "purchase_events"})
    result = product_sales.merge(behavior_counts[["product_id", "views", "purchase_events"]], on="product_id", how="left")
    result["views"] = result["views"].fillna(0).astype(int)
    result["purchase_events"] = result["purchase_events"].fillna(0).astype(int)
    meta = products[["product_id", "product_name", "category", "price"]].drop_duplicates("product_id")
    result = result.merge(meta, on="product_id", how="left")
    result["product_name"] = result["product_name"].fillna(result["product_id"])
    result["category"] = result["category"].fillna("未分类")
    result["conversion_rate"] = np.where(result["views"] > 0, result["purchase_events"] / result["views"] * 100, 0.0)
    return result.sort_values("sales", ascending=False).reset_index(drop=True)


def category_distribution(orders: pd.DataFrame, products: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    sales = period_orders(orders, days)
    if sales.empty:
        return pd.DataFrame(columns=["category", "sales"])
    merged = sales.merge(products[["product_id", "category"]], on="product_id", how="left")
    merged["category"] = merged["category"].fillna("未分类")
    return merged.groupby("category", as_index=False)["order_amount"].sum().rename(columns={"order_amount": "sales"})


def user_value_distribution(orders: pd.DataFrame, days: int = 90) -> pd.DataFrame:
    frame = period_orders(orders, days)
    if frame.empty:
        return pd.DataFrame(columns=["spend", "user_id"])
    spend = frame.groupby("user_id")["order_amount"].sum().reset_index(name="spend")
    spend["bucket"] = pd.cut(
        spend["spend"],
        bins=[-0.01, 100, 300, 600, 1000, 2000, float("inf")],
        labels=["0-100", "100-300", "300-600", "600-1000", "1000-2000", "2000+"],
    )
    return spend


def conversion_funnel(orders: pd.DataFrame, behavior: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    frame = period_orders(orders, days)
    behavior = behavior.copy()
    if not behavior.empty:
        behavior["behavior_time"] = pd.to_datetime(behavior["behavior_time"], errors="coerce")
        end = frame["order_date"].max().normalize() if not frame.empty else behavior["behavior_time"].max()
        behavior = behavior[behavior["behavior_time"] >= end - pd.Timedelta(days=days - 1)]
    types = behavior.get("behavior_type", pd.Series(dtype=str))
    view = int((types == "view").sum())
    engage = int(types.isin(["cart", "favorite"]).sum())
    purchase_events = int((types == "purchase").sum())
    # 漏斗统一采用行为样本事件口径，单调递减，不与全量订单硬混合。
    engage = min(engage, view) if view else engage
    purchase_events = min(purchase_events, engage) if engage else purchase_events
    return pd.DataFrame(
        {
            "stage": ["商品浏览", "加购 / 收藏", "购买行为"],
            "count": [view, engage, purchase_events],
        }
    )


def diagnose(orders: pd.DataFrame, products: pd.DataFrame, behavior: pd.DataFrame, days: int = 30) -> dict:
    """规则诊断输出依据，供 UI 与 LLM 共用，避免模型凭空解释。"""
    metrics = summary_metrics(orders, behavior, days)
    perf = product_performance(orders, products, behavior, days)
    candidates = perf[(perf["views"] >= 20) & (perf["conversion_rate"] < perf["conversion_rate"].median())]
    weak = candidates.sort_values(["views", "conversion_rate"], ascending=[False, True]).head(3)
    weak_products = [
        {
            "product_id": str(row.product_id),
            "product_name": str(row.product_name),
            "views": int(row.views),
            "conversion_rate": round(float(row.conversion_rate), 2),
        }
        for row in weak.itertuples()
    ]
    issues: list[str] = []
    if metrics["sales_change"] < -5:
        issues.append(f"最近 7 天销售额较前 7 天下降 {abs(metrics['sales_change']):.1f}%，需关注转化与流量质量。")
    if metrics["conversion_rate"] < 5:
        issues.append(f"近 {days} 天整体转化率仅 {metrics['conversion_rate']:.2f}%，存在浏览到购买的断点。")
    if weak_products:
        issues.append(
            f"{len(weak_products)} 款商品呈现“较高浏览、低于中位转化”特征，其中 {weak_products[0]['product_name']} 需优先检查详情与价格表达。"
        )
    if metrics["repeat_rate"] < 30:
        issues.append(f"购买用户复购率 {metrics['repeat_rate']:.1f}%，老客价值尚未充分释放。")
    if not issues:
        issues.append("当前经营指标总体稳定，可继续关注商品结构和新客首复购。")
    return {
        "metrics": metrics,
        "issues": issues,
        "weak_products": weak_products,
        "diagnosis_basis": {
            **{k: round(v, 2) if isinstance(v, float) else v for k, v in metrics.items()},
            "weak_products": weak_products,
        },
    }


def campaign_metrics(row: pd.Series | dict) -> dict:
    get = row.get if isinstance(row, dict) else (lambda k, d=0: row.get(k, d) if hasattr(row, "get") else getattr(row, k, d))
    spend = float(get("actual_spend", 0) or 0)
    sales = float(get("attributed_sales", 0) or 0)
    orders = int(float(get("activity_orders", 0) or 0))
    exposed = int(float(get("exposed_users", 0) or 0))
    new_buyers = int(float(get("new_buyers", 0) or 0))
    roas = sales / spend if spend > 0 else 0.0
    conv = orders / exposed * 100 if exposed > 0 else 0.0
    return {
        "spend": spend,
        "sales": sales,
        "orders": orders,
        "new_buyers": new_buyers,
        "exposed_users": exposed,
        "roas": roas,
        "conversion_rate": conv,
        "aov": sales / orders if orders else 0.0,
    }


def campaign_comparison(results: pd.DataFrame) -> pd.DataFrame:
    if results is None or results.empty:
        return pd.DataFrame(columns=["campaign_id", "campaign_name", "roas", "attributed_sales", "orders", "conversion_rate"])
    rows = []
    for _, row in results.iterrows():
        m = campaign_metrics(row)
        rows.append(
            {
                "campaign_id": row.get("campaign_id", ""),
                "campaign_name": row.get("campaign_name", row.get("campaign_id", "活动")),
                "actual_spend": m["spend"],
                "attributed_sales": m["sales"],
                "orders": m["orders"],
                "roas": m["roas"],
                "conversion_rate": m["conversion_rate"],
            }
        )
    return pd.DataFrame(rows).sort_values("roas", ascending=False).reset_index(drop=True)


@dataclass
class CampaignEffect:
    actual_spend: float
    attributed_sales: float
    activity_orders: int
    new_buyers: int
    exposed_users: int
    click_users: int

    @property
    def roas(self) -> float:
        return self.attributed_sales / self.actual_spend if self.actual_spend else 0

    @property
    def conversion_rate(self) -> float:
        return self.activity_orders / self.exposed_users * 100 if self.exposed_users else 0


def compute_campaign_effect(row: pd.Series | dict) -> CampaignEffect:
    def value(key: str) -> float:
        if isinstance(row, dict):
            return float(row.get(key, 0) or 0)
        return float(getattr(row, key, 0) or row.get(key, 0) or 0)

    return CampaignEffect(
        actual_spend=value("actual_spend"),
        attributed_sales=value("attributed_sales"),
        activity_orders=int(value("activity_orders")),
        new_buyers=int(value("new_buyers")),
        exposed_users=int(value("exposed_users")),
        click_users=int(value("click_users")),
    )


def format_money(value: float) -> str:
    return f"¥{value:,.0f}"


def format_pct(value: float) -> str:
    return f"{value:.1f}%"