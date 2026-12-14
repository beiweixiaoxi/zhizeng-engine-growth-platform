"""数据加载、格式识别与清洗。

上传入口允许 CSV/XLSX。清洗结果只进入当前会话；原始文件副本另存到
data/uploads，便于团队复现演示。所有默认文件均为模拟数据。
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from .config import DATA_DIR, INVALID_STATUSES, UPLOAD_DIR, VALID_STATUSES

DATA_FILES = ["users", "products", "orders", "behavior", "campaigns", "campaign_results"]

ORDER_ALIASES = {
    "order_id": ["order_id", "订单编号", "订单号", "订单id", "订单ID"],
    "user_id": ["user_id", "用户id", "用户ID", "买家id", "买家ID", "客户id"],
    "product_id": ["product_id", "商品id", "商品ID", "商品编号", "货号"],
    "product_name": ["product_name", "商品名称", "商品名", "产品名称"],
    "order_date": ["order_date", "下单日期", "下单时间", "订单日期", "成交时间", "日期"],
    "quantity": ["quantity", "数量", "购买数量", "件数"],
    "unit_price": ["unit_price", "单价", "商品单价", "售价"],
    "discount": ["discount", "折扣", "优惠比例"],
    "order_amount": ["order_amount", "订单金额", "实付金额", "销售额", "成交金额", "金额"],
    "status": ["status", "订单状态", "状态"],
    "channel": ["channel", "渠道", "销售渠道"],
    "campaign_id": ["campaign_id", "活动id", "活动ID"],
}

RESULT_ALIASES = {
    "campaign_id": ["campaign_id", "活动id", "活动ID"],
    "campaign_name": ["campaign_name", "活动名称"],
    "actual_spend": ["actual_spend", "广告投入", "实际投入", "投入金额"],
    "attributed_sales": ["attributed_sales", "归因销售额", "归因销售", "活动销售额"],
    "activity_orders": ["activity_orders", "活动订单量", "活动订单数", "订单量"],
    "new_buyers": ["new_buyers", "新增购买用户", "新增用户"],
    "exposed_users": ["exposed_users", "曝光人数", "触达人数"],
    "click_users": ["click_users", "点击人数"],
}

REQUIRED_SIGNATURES = {
    "orders": {"order_id", "user_id", "order_date"},
    "products": {"product_id", "price"},
    "users": {"user_id", "register_date"},
    "behavior": {"user_id", "behavior_type"},
    "campaigns": {"campaign_id", "budget"},
    "campaign_results": {"campaign_id", "attributed_sales"},
}


def _normalize_column(name: str) -> str:
    return re.sub(r"\s+", "", str(name)).lower()


def _rename_aliases(df: pd.DataFrame, aliases: dict[str, list[str]]) -> pd.DataFrame:
    normalized = {_normalize_column(c): c for c in df.columns}
    rename: dict[str, str] = {}
    for canonical, candidates in aliases.items():
        for candidate in candidates:
            found = normalized.get(_normalize_column(candidate))
            if found is not None:
                rename[found] = canonical
                break
    return df.rename(columns=rename)


def load_demo_data(data_dir: Path = DATA_DIR) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    for name in DATA_FILES:
        path = data_dir / f"{name}.csv"
        if path.exists():
            frames[name] = pd.read_csv(path, encoding="utf-8-sig")
        else:
            frames[name] = pd.DataFrame()
    return frames


def debug_format(frame: pd.DataFrame, filename: str) -> None:
    """预留的调试钩子，生产环境不输出用户数据。"""
    _ = (frame, filename)


def read_uploaded_file(file_name: str, payload: bytes) -> dict[str, pd.DataFrame]:
    """读取 CSV 或多工作表 Excel，返回表名到 DataFrame 的映射。"""
    suffix = Path(file_name).suffix.lower()
    if suffix == ".csv":
        last_error: Exception | None = None
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return {Path(file_name).stem: pd.read_csv(io.BytesIO(payload), encoding=encoding)}
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别 CSV 编码：{last_error}")
    if suffix in {".xlsx", ".xls"}:
        book = pd.read_excel(io.BytesIO(payload), sheet_name=None)
        return {str(name): frame for name, frame in book.items() if not frame.empty}
    raise ValueError("仅支持 .csv、.xlsx 和 .xls 文件。")


def identify_dataset(df: pd.DataFrame, sheet_name: str = "") -> str | None:
    hint = sheet_name.lower()
    for name in DATA_FILES:
        if name in hint:
            return name
    cols = {_normalize_column(c) for c in df.columns}
    if "orders" in hint or any(a in hint for a in ("订单", "销售明细")):
        return "orders"
    if "behavior" in hint or any(a in hint for a in ("行为", "浏览")):
        return "behavior"
    # 优先按独有字段识别，再按最小签名判断。
    if {"attributed_sales"} & cols or {"归因销售额"} & cols:
        return "campaign_results"
    if {"behavior_type", "behavior_time"} & cols or {"behavior_type"} & cols:
        return "behavior"
    if {"order_date", "order_amount"} <= cols or {"下单日期", "订单金额"} & cols:
        return "orders"
    if {"campaign_id", "budget"} <= cols:
        return "campaigns"
    if {"product_id", "price"} <= cols and "order_id" not in cols:
        return "products"
    if {"user_id", "register_date"} <= cols and "order_id" not in cols:
        return "users"
    return None


def _normalize_status(value: object) -> str:
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none"}:
        return "已完成"
    lowered = text.lower()
    if lowered in VALID_STATUSES:
        return "已完成"
    if lowered in INVALID_STATUSES or any(
        word in text for word in ("退款", "取消", "待支付", "待付款", "关闭")
    ):
        return "无效"
    return "已完成" if "完成" in text or "成功" in text else text


def clean_orders(raw: pd.DataFrame, products: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[str]]:
    """标准化订单字段并给出可操作的清洗提示。"""
    if raw is None or raw.empty:
        raise ValueError("订单文件为空。")
    df = _rename_aliases(raw.copy(), ORDER_ALIASES)
    warnings: list[str] = []
    required = {"user_id", "order_date"}
    missing = required - set(df.columns)
    if missing:
        names = "、".join(sorted(missing))
        raise ValueError(f"订单数据缺少必要字段：{names}。可下载模板后重试。")

    if "order_id" not in df.columns:
        df["order_id"] = [f"UP{idx + 1:09d}" for idx in range(len(df))]
        warnings.append("未提供订单编号，已生成临时订单编号。")
    if "product_id" not in df.columns:
        if "product_name" in df.columns:
            df["product_id"] = "UNMAPPED"
            warnings.append("缺少商品编号，将按商品名称聚合，无法关联商品库。")
        else:
            raise ValueError("订单数据缺少商品编号或商品名称。")

    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    invalid_dates = int(df["order_date"].isna().sum())
    if invalid_dates:
        warnings.append(f"已剔除 {invalid_dates} 行日期无法识别的订单。")
        df = df[df["order_date"].notna()].copy()

    for col in ("quantity", "unit_price", "discount", "order_amount"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "quantity" not in df.columns:
        df["quantity"] = 1
    df["quantity"] = df["quantity"].fillna(1).clip(lower=1)
    if "discount" not in df.columns:
        df["discount"] = 0.0
    df["discount"] = df["discount"].fillna(0).clip(lower=0, upper=1)

    if "order_amount" not in df.columns:
        if "unit_price" not in df.columns:
            raise ValueError("订单数据需提供订单金额，或同时提供单价与数量。")
        df["order_amount"] = df["unit_price"] * df["quantity"] * (1 - df["discount"])
        warnings.append("未提供订单金额，已按单价 × 数量 ×（1 − 折扣）计算。")
    if "unit_price" not in df.columns:
        df["unit_price"] = df["order_amount"] / df["quantity"].replace(0, 1)

    df["order_amount"] = df["order_amount"].fillna(0).clip(lower=0)
    if "status" not in df.columns:
        df["status"] = "已完成"
        warnings.append("未提供订单状态，默认按有效订单处理。")
    df["raw_status"] = df["status"].astype(str)
    df["status"] = df["status"].map(_normalize_status)
    if "channel" not in df.columns:
        df["channel"] = "未标注"
    if "campaign_id" not in df.columns:
        df["campaign_id"] = ""
    df["campaign_id"] = df["campaign_id"].fillna("").astype(str)

    if products is not None and not products.empty and "product_name" not in df.columns:
        lookup = products.set_index("product_id").get("product_name", pd.Series(dtype=str))
        df["product_name"] = df["product_id"].map(lookup).fillna("未关联商品")

    df = df.drop_duplicates(subset=["order_id"]).sort_values("order_date").reset_index(drop=True)
    if df.empty:
        raise ValueError("清洗后没有可用的订单记录。")
    return df, warnings


def clean_products(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    if "price" in df.columns:
        df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0).clip(lower=0)
    if "product_id" not in df.columns:
        raise ValueError("商品数据缺少 product_id。")
    if "product_name" not in df.columns:
        df["product_name"] = df["product_id"].astype(str)
    if "category" not in df.columns:
        df["category"] = "未分类"
    return df.drop_duplicates("product_id")


def clean_campaign_results(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = _rename_aliases(raw.copy(), RESULT_ALIASES)
    warnings: list[str] = []
    if "campaign_id" not in df.columns:
        df["campaign_id"] = "UPLOADED"
    for col in ("actual_spend", "attributed_sales", "activity_orders", "new_buyers", "exposed_users", "click_users"):
        if col not in df.columns:
            df[col] = 0
            warnings.append(f"缺少 {col}，按 0 处理。")
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).clip(lower=0)
    if "campaign_name" not in df.columns:
        df["campaign_name"] = "上传活动"
    if "recorded_at" not in df.columns:
        df["recorded_at"] = pd.Timestamp.today().strftime("%Y-%m-%d")
    if df["attributed_sales"].sum() <= 0:
        warnings.append("归因销售额为 0，请确认文件字段是否匹配。")
    return df, warnings


def save_upload(file_name: str, payload: bytes) -> Path:
    """保存原始上传副本，文件名净化并加时间戳，避免覆盖。"""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "_", Path(file_name).stem)[:60]
    suffix = Path(file_name).suffix.lower()
    target = UPLOAD_DIR / f"{pd.Timestamp.now():%Y%m%d%H%M%S}_{stem}{suffix}"
    target.write_bytes(payload)
    return target


def parse_uploads(
    files,
    current: dict[str, pd.DataFrame],
    saved_paths: list[Path] | None = None,
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """读取多个上传文件，返回覆盖后的数据与清洗提示。

    saved_paths 可由调用方传入，用于记录本会话写入的上传副本，支持按会话清除。
    """
    from streamlit.runtime.uploaded_file_manager import UploadedFile  # noqa: F401

    updated = {key: value.copy() for key, value in current.items()}
    messages: list[str] = []
    for uploaded in files:
        payload = uploaded.getvalue()
        saved_path = save_upload(uploaded.name, payload)
        if saved_paths is not None:
            saved_paths.append(saved_path)
        try:
            sheets = read_uploaded_file(uploaded.name, payload)
        except Exception as exc:
            messages.append(f"⚠️ {uploaded.name}：{exc}")
            continue

        recognized = 0
        for sheet_name, raw in sheets.items():
            kind = identify_dataset(raw, sheet_name)
            if kind is None:
                messages.append(f"⚠️ {uploaded.name}/{sheet_name}：无法识别数据表类型。")
                continue
            if kind == "orders":
                try:
                    cleaned, warnings = clean_orders(raw, updated.get("products"))
                    updated["orders"] = cleaned
                    messages.extend(f"{uploaded.name}/{sheet_name}：{w}" for w in warnings)
                    messages.append(f"✅ 已应用订单 {len(cleaned):,} 行，驾驶舱与洞察已重新计算。")
                    recognized += 1
                except ValueError as exc:
                    messages.append(f"⚠️ {uploaded.name}/{sheet_name}：{exc}")
            elif kind == "products":
                try:
                    updated["products"] = clean_products(raw)
                    messages.append(f"✅ 已更新商品库 {len(updated['products']):,} 行。")
                    recognized += 1
                except ValueError as exc:
                    messages.append(f"⚠️ {uploaded.name}/{sheet_name}：{exc}")
            elif kind == "campaign_results":
                cleaned, warnings = clean_campaign_results(raw)
                updated.setdefault("uploaded_results", cleaned)
                updated["uploaded_results"] = cleaned
                messages.extend(f"{uploaded.name}/{sheet_name}：{w}" for w in warnings)
                messages.append(f"✅ 已读取活动结果 {len(cleaned)} 行，可在增长分析中查看。")
                recognized += 1
            else:
                updated[kind] = raw.copy()
                messages.append(f"✅ 已更新 {kind} 数据：{len(raw):,} 行。")
                recognized += 1
        if recognized == 0:
            messages.append(f"⚠️ {uploaded.name} 未产生可用数据更新。")
    return updated, messages


def download_bundle(frames: dict[str, pd.DataFrame]) -> bytes:
    """把当前模拟/清洗后数据打包为 zip，供复现与团队交接。"""
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, frame in frames.items():
            if name in DATA_FILES and frame is not None and not frame.empty:
                zf.writestr(f"{name}.csv", frame.to_csv(index=False).encode("utf-8-sig"))
    return buffer.getvalue()