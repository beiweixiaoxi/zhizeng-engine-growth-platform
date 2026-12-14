"""基于 RFM 的可解释用户分群，辅以 K-Means 聚类画像。"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from .analytics import valid_orders
from .config import SEGMENT_ADVICE, SEGMENTS


def _score_quintile(series: pd.Series, reverse: bool = False) -> pd.Series:
    """使用平均秩生成 1-5 分，避免大量相同值导致 qcut 边界失败。"""
    if series.empty:
        return pd.Series(dtype=float)
    rank = series.rank(method="average", pct=True)
    score = np.ceil(rank * 5).clip(1, 5).astype(int)
    return 6 - score if reverse else score


def segment_users(
    orders: pd.DataFrame,
    users: pd.DataFrame | None = None,
    as_of: str | pd.Timestamp | None = None,
    include_cluster: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """计算指定截止日的 RFM，并返回用户表、群体汇总和 K-Means 画像。

    - R：距分析截止日的天数，越近得分越高；不使用截止日之后的订单。
    - F：截止日前有效订单数。
    - M：截止日前累计支付金额。
    规则标签优先保证四个业务客群可解释，K-Means 仅用于发现额外结构。
    include_cluster=False 时跳过 K-Means，适用于策划页等只需要规则分群的 fast path。
    """
    frame = valid_orders(orders)
    if frame.empty:
        return pd.DataFrame(), pd.DataFrame(), {"available": False, "reason": "没有有效订单"}
    latest_date = pd.Timestamp(frame["order_date"].max()).normalize()
    cutoff = pd.Timestamp(as_of).normalize() if as_of is not None else latest_date
    cutoff = min(cutoff, latest_date)
    first_date = pd.Timestamp(frame["order_date"].min()).normalize()
    frame = frame[frame["order_date"].dt.normalize() <= cutoff].copy()
    analysis_meta = {
        "as_of": str(cutoff.date()),
        "latest_order_date": str(latest_date.date()),
        "first_order_date": str(first_date.date()),
        "orders_used": int(len(frame)),
        "data_age_days": max(int((pd.Timestamp.today().normalize() - cutoff).days), 0),
        "historical_cut": cutoff < latest_date,
    }
    if frame.empty:
        return pd.DataFrame(), pd.DataFrame(), {
            "available": False,
            "reason": "所选截止日前没有有效订单",
            **analysis_meta,
        }

    ref_date = cutoff
    rfm = (
        frame.groupby("user_id")
        .agg(
            recency_days=("order_date", lambda s: max((ref_date - pd.Timestamp(s.max()).normalize()).days, 0)),
            frequency=("order_id", "nunique"),
            monetary=("order_amount", "sum"),
            first_order=("order_date", "min"),
            last_order=("order_date", "max"),
            avg_order_value=("order_amount", "mean"),
        )
        .reset_index()
    )
    rfm["r_score"] = _score_quintile(rfm["recency_days"], reverse=True)
    rfm["f_score"] = _score_quintile(rfm["frequency"])
    rfm["m_score"] = _score_quintile(rfm["monetary"])

    def classify(row: pd.Series) -> str:
        if row["frequency"] == 1 and row["recency_days"] <= 30:
            return "新用户"
        if row["recency_days"] >= 60 and (row["frequency"] >= 2 or row["monetary"] >= 100):
            return "流失风险用户"
        if row["r_score"] >= 4 and row["f_score"] >= 4 and row["m_score"] >= 4:
            return "高价值用户"
        return "潜力用户"

    rfm["segment"] = rfm.apply(classify, axis=1)
    if users is not None and not users.empty:
        meta_cols = [c for c in ("display_name", "gender", "age", "city", "source_channel", "member_level") if c in users.columns]
        rfm = rfm.merge(users[["user_id", *meta_cols]].drop_duplicates("user_id"), on="user_id", how="left")

    # K-Means 对标准化后的 R/F/M 聚类；簇只作为辅助画像，不替代业务规则。
    cluster_profile: dict = {"available": False, "reason": "未运行 K-Means 辅助画像", **analysis_meta}
    if include_cluster and len(rfm) >= 8:
        k = min(4, max(2, len(rfm) // 10))
        features = rfm[["recency_days", "frequency", "monetary"]].to_numpy(dtype=float)
        scaled = StandardScaler().fit_transform(features)
        model = KMeans(n_clusters=k, random_state=42, n_init=20)
        rfm["kmeans_cluster"] = model.fit_predict(scaled) + 1
        profile = (
            rfm.groupby("kmeans_cluster")
            .agg(
                users=("user_id", "nunique"),
                avg_recency=("recency_days", "mean"),
                avg_frequency=("frequency", "mean"),
                avg_monetary=("monetary", "mean"),
            )
            .reset_index()
        )
        cluster_profile = {
            "available": True,
            "k": k,
            "profile": profile.round(1).to_dict("records"),
            "inertia": round(float(model.inertia_), 2),
            **analysis_meta,
        }

    summary = (
        rfm.groupby("segment")
        .agg(
            users=("user_id", "nunique"),
            avg_recency=("recency_days", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_monetary=("monetary", "mean"),
            total_monetary=("monetary", "sum"),
        )
        .reindex(SEGMENTS)
        .fillna(0)
        .reset_index()
    )
    summary["share"] = np.where(summary["users"].sum() > 0, summary["users"] / summary["users"].sum() * 100, 0)
    summary["advice"] = summary["segment"].map(SEGMENT_ADVICE)
    return rfm.sort_values("monetary", ascending=False).reset_index(drop=True), summary, cluster_profile


def segment_summary_dict(summary: pd.DataFrame) -> list[dict]:
    if summary.empty:
        return []
    return [
        {
            "segment": str(r.segment),
            "users": int(r.users),
            "share": round(float(r.share), 1),
            "avg_recency": round(float(r.avg_recency), 1),
            "avg_frequency": round(float(r.avg_frequency), 1),
            "avg_monetary": round(float(r.avg_monetary), 2),
        }
        for r in summary.itertuples()
    ]