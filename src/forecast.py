"""可审计的日级时间序列预测。

流程：
1. 严格按时间顺序切分训练集与最后 20% 测试集，任何测试期数据都不参与训练。
2. 同时评估 Ridge、7 日移动平均、星期周期均值三个候选模型。
3. 用 MAE、MAPE、WAPE、R² 记录时间外表现，以 WAPE 优先、MAE 次优选择最终模型。
4. 用被选模型的时间外残差 10%/90% 分位构造 80% 经验预测区间。
5. 当测试期短、误差过大或拟合不足时明确提示可靠性有限。
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score


def _features(dates: pd.Series, start: pd.Timestamp) -> pd.DataFrame:
    dates = pd.to_datetime(dates)
    t = (dates - start).dt.days.astype(float)
    dow = dates.dt.dayofweek.astype(float)
    return pd.DataFrame(
        {
            "t": t,
            "sin_week": np.sin(2 * np.pi * dow / 7),
            "cos_week": np.cos(2 * np.pi * dow / 7),
            "weekend": (dow >= 5).astype(float),
        }
    )


def _safe_mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    mask = actual > 1e-9
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def _safe_wape(actual: np.ndarray, predicted: np.ndarray) -> float:
    denominator = float(np.sum(np.abs(actual)))
    if denominator <= 1e-9:
        return float("nan")
    return float(np.sum(np.abs(actual - predicted)) / denominator * 100)


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    mae = float(mean_absolute_error(actual, predicted))
    mape = _safe_mape(actual, predicted)
    wape = _safe_wape(actual, predicted)
    r2 = float(r2_score(actual, predicted)) if len(actual) > 1 else float("nan")
    return {"mae": mae, "mape": mape, "wape": wape, "r2": r2}


def _moving_average_predictions(train_y: np.ndarray, test_len: int, window: int = 7) -> np.ndarray:
    """测试期不可见；基准预测只使用训练集最后 window 个观测。"""
    window = min(window, len(train_y))
    baseline = float(np.mean(train_y[-window:]))
    return np.repeat(baseline, test_len)


def _weekday_predictions(train_dates: pd.Series, train_y: np.ndarray, target_dates: pd.Series) -> np.ndarray:
    """星期周期均值：训练集中同一星期的历史均值，不使用测试期目标值。"""
    mapping = (
        pd.DataFrame({"dow": pd.to_datetime(train_dates).dt.dayofweek, "y": train_y})
        .groupby("dow")["y"]
        .mean()
    )
    global_mean = float(np.mean(train_y))
    return np.array(
        [float(mapping.get(int(pd.Timestamp(d).dayofweek), global_mean)) for d in target_dates],
        dtype=float,
    )


def _future_ridge(model: Ridge, dates: pd.Series, start: pd.Timestamp) -> np.ndarray:
    return np.clip(model.predict(_features(dates, start)), 0, None)


def forecast_metric(
    daily: pd.DataFrame,
    value_col: str,
    horizon: int = 14,
    date_col: str = "date",
) -> dict:
    if daily is None or daily.empty or value_col not in daily:
        return {"ok": False, "message": "缺少可用于预测的历史序列。"}
    data = daily[[date_col, value_col]].copy().dropna()
    data[date_col] = pd.to_datetime(data[date_col])
    data = data.sort_values(date_col).reset_index(drop=True)
    if len(data) < 14:
        return {"ok": False, "message": "有效历史数据不足 14 天，暂不生成预测。"}

    start = data[date_col].min()
    x = _features(data[date_col], start)
    y = pd.to_numeric(data[value_col], errors="coerce").fillna(0).to_numpy(float)

    # 严格时间外验证：最后 20% 作为测试集，至少 7 天，且训练集至少保留 7 天。
    test_size = max(7, int(round(len(data) * 0.2)))
    test_size = min(test_size, max(len(data) - 7, 3))
    split = len(data) - test_size
    train_y, test_y = y[:split], y[split:]
    train_dates = data[date_col].iloc[:split]
    test_dates = data[date_col].iloc[split:]

    candidates: dict[str, dict] = {}
    holdout_predictions: dict[str, np.ndarray] = {}

    ridge_eval = Ridge(alpha=2.0)
    ridge_eval.fit(x.iloc[:split], train_y)
    ridge_pred = np.clip(ridge_eval.predict(x.iloc[split:]), 0, None)
    holdout_predictions["ridge"] = ridge_pred
    candidates["Ridge 回归"] = {**_metrics(test_y, ridge_pred), "key": "ridge"}

    ma_windows = 7
    ma_pred = _moving_average_predictions(train_y, len(test_y), ma_windows)
    holdout_predictions["moving_average"] = ma_pred
    candidates["7日移动平均基准"] = {**_metrics(test_y, ma_pred), "key": "moving_average", "window": ma_windows}

    # 周期模型按星期聚合训练数据，适合存在稳定周内节奏的序列。
    weekday_pred = _weekday_predictions(train_dates, train_y, test_dates)
    holdout_predictions["seasonal_weekday"] = weekday_pred
    candidates["星期周期均值"] = {**_metrics(test_y, weekday_pred), "key": "seasonal_weekday"}

    def score(item: tuple[str, dict]) -> tuple[float, float]:
        metrics = item[1]
        wape = metrics["wape"]
        mae = metrics["mae"]
        return (
            wape if np.isfinite(wape) else float("inf"),
            mae if np.isfinite(mae) else float("inf"),
        )

    selected_name, selected_metrics = min(candidates.items(), key=score)
    selected_key = selected_metrics["key"]
    selected_holdout = np.asarray(holdout_predictions[selected_key], dtype=float)

    # 最终模型在全部历史上拟合；未来预测不使用任何未知目标。
    future_dates = pd.date_range(data[date_col].max() + pd.Timedelta(days=1), periods=horizon, freq="D")
    if selected_key == "ridge":
        final_ridge = Ridge(alpha=2.0)
        final_ridge.fit(x, y)
        pred = _future_ridge(final_ridge, pd.Series(future_dates), start)
    elif selected_key == "moving_average":
        window = min(7, len(y))
        pred = np.repeat(float(np.mean(y[-window:])), horizon)
    else:
        pred = _weekday_predictions(data[date_col], y, pd.Series(future_dates))
        pred = np.clip(pred, 0, None)

    # 80% 经验误差带：使用被选模型真正的时间外绝对残差 80% 分位，围绕预测值对称展开。
    residuals = test_y - selected_holdout
    if len(residuals) >= 7:
        radius = float(np.quantile(np.abs(residuals), 0.80))
        lower = np.clip(pred - radius, 0, None)
        upper = np.clip(pred + radius, 0, None)
        interval_method = "80% 经验误差带：时间外绝对残差 80% 分位（关于预测值对称）"
    else:
        radius = float("nan")
        lower = upper = np.full_like(pred, np.nan)
        interval_method = "测试样本不足 7 天，未生成预测区间"

    wape = selected_metrics["wape"]
    mape = selected_metrics["mape"]
    r2 = selected_metrics["r2"]
    reasons: list[str] = []
    if len(data) < 28:
        reasons.append("历史不足 28 天")
    if np.isfinite(wape) and wape > 35:
        reasons.append(f"WAPE {wape:.1f}% 较高")
    if np.isfinite(mape) and mape > 30:
        reasons.append(f"MAPE {mape:.1f}% 较高")
    if not np.isfinite(r2) or r2 < 0.2:
        reasons.append(f"R² {r2:.2f} 偏低" if np.isfinite(r2) else "R² 无法有效计算")
    reliability = "low" if reasons else ("medium" if (np.isfinite(wape) and wape > 20) else "high")
    reliability_message = (
        "；".join(reasons) + "。预测可靠性有限，请结合经营判断使用。"
        if reasons
        else "时间外误差处于可接受范围，仍仅作为趋势参考，不代表实际经营结果。"
    )

    candidate_rows = []
    for name, metrics in candidates.items():
        candidate_rows.append(
            {
                "模型": name,
                "MAE": round(metrics["mae"], 2),
                "MAPE(%)": round(metrics["mape"], 2) if np.isfinite(metrics["mape"]) else np.nan,
                "WAPE(%)": round(metrics["wape"], 2) if np.isfinite(metrics["wape"]) else np.nan,
                "R²": round(metrics["r2"], 3) if np.isfinite(metrics["r2"]) else np.nan,
                "是否选择": "✓" if name == selected_name else "",
            }
        )

    return {
        "ok": True,
        "history": data.rename(columns={value_col: "actual"}),
        "forecast": pd.DataFrame(
            {"date": future_dates, "forecast": pred, "lower": lower, "upper": upper}
        ),
        "selected_model": selected_name,
        "candidate_metrics": candidate_rows,
        "mae": float(selected_metrics["mae"]),
        "mape": float(selected_metrics["mape"]),
        "wape": float(selected_metrics["wape"]),
        "r2": float(selected_metrics["r2"]),
        "horizon": horizon,
        "train_days": int(split),
        "test_days": int(test_size),
        "test_start": str(test_dates.min().date()),
        "test_end": str(test_dates.max().date()),
        "interval_method": interval_method,
        "interval_radius": radius,
        "interval_confidence": "80%",
        "reliability": reliability,
        "reliability_message": reliability_message,
        "limitations": (
            "模型仅基于历史统计规律外推，无法预知未发生的促销、断货、竞争、天气和突发事件；"
            "预测区间来自有限时间外残差，不是业务保证。请结合经营判断使用。"
        ),
    }


def forecast_bundle(orders: pd.DataFrame, history_days: int = 90, horizon: int = 14) -> dict:
    frame = orders.copy()
    frame["order_date"] = pd.to_datetime(frame["order_date"], errors="coerce")
    frame = frame[frame["status"].astype(str) != "无效"].dropna(subset=["order_date"])
    if frame.empty:
        return {"ok": False, "message": "没有足够订单用于预测。"}
    end = frame["order_date"].max().normalize()
    frame = frame[frame["order_date"] >= end - pd.Timedelta(days=history_days - 1)]
    dates = pd.date_range(end - pd.Timedelta(days=history_days - 1), end, freq="D")
    daily = (
        frame.assign(date=frame["order_date"].dt.normalize())
        .groupby("date")
        .agg(
            sales=("order_amount", "sum"),
            orders=("order_id", "nunique"),
            buyers=("user_id", "nunique"),
        )
        .reindex(dates, fill_value=0)
        .rename_axis("date")
        .reset_index()
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return {
            "ok": True,
            "daily": daily,
            "sales": forecast_metric(daily, "sales", horizon),
            "orders": forecast_metric(daily, "orders", horizon),
            "buyers": forecast_metric(daily, "buyers", horizon),
        }