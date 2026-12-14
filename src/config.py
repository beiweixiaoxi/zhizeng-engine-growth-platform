"""应用级配置与统一的品牌设计令牌。"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "growth_engine.db"
load_dotenv(ROOT / ".env")

APP_NAME = "智增引擎"
APP_SUBTITLE = "基于 AI 与数据智能的电商全链路商业增长平台"
SHOP_NAME = "轻享生活旗舰店"
DEMO_LABEL = "模拟数据"

PALETTE = {
    "bg": "#EDF3FA",
    "surface": "#FFFFFF",
    "primary": "#6689D8",
    "mint": "#78C8B0",
    "amber": "#F2DE7C",
    "violet": "#A99AE8",
    "ink": "#30394D",
    "muted": "#8993A6",
    "red": "#CB6A58",
    "blue_soft": "#EEF2FF",
    "mint_soft": "#EAF8F4",
    "violet_soft": "#F1ECFF",
    "amber_soft": "#FFF3E4",
}

PAGE_LABELS = {
    "home": "平台首页",
    "dashboard": "商业数据驾驶舱",
    "insights": "AI 用户洞察",
    "planning": "AI 营销策划",
    "content": "AI 商品创作",
    "growth": "商业增长分析",
}

PAGE_ICONS = {
    "home": "✦",
    "dashboard": "◈",
    "insights": "◎",
    "planning": "◇",
    "content": "✎",
    "growth": "↗",
}

PAGE_COLORS = {
    "home": "#6689D8",
    "dashboard": "#6689D8",
    "insights": "#6BAE9E",
    "planning": "#9B8BE0",
    "content": "#C99A64",
    "growth": "#58A899",
}

VALID_STATUSES = {"已完成", "已支付", "交易成功", "paid", "completed", "complete", "success"}
INVALID_STATUSES = {"已退款", "退款成功", "已取消", "待支付", "待付款", "关闭", "refunded", "cancelled", "pending"}

AI_CONFIG = {
    "api_key": os.getenv("AI_API_KEY", "").strip(),
    "base_url": os.getenv("AI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
    "model": os.getenv("AI_MODEL", "gpt-4o-mini").strip(),
    "timeout": int(os.getenv("AI_TIMEOUT", "60") or 60),
}

SEGMENTS = ["高价值用户", "潜力用户", "新用户", "流失风险用户"]
SEGMENT_META = {
    "高价值用户": {"color": "#6689D8", "soft": "#EEF2FF", "icon": "◆", "desc": "近期活跃、购买频繁且贡献高，是稳定收入核心。"},
    "潜力用户": {"color": "#78C8B0", "soft": "#EAF8F4", "icon": "◇", "desc": "有一定消费基础，提升复购可释放更高价值。"},
    "新用户": {"color": "#F2DE7C", "soft": "#FFF3E4", "icon": "✦", "desc": "近期首次购买，需通过首复购建立消费习惯。"},
    "流失风险用户": {"color": "#CB6A58", "soft": "#FFF0ED", "icon": "△", "desc": "较长时间未购买，需及时召回并降低流失。"},
}
SEGMENT_ADVICE = {
    "高价值用户": "提供会员专享新品、积分加倍与套装升级，重点维护忠诚度；避免只做低价促销稀释价值。",
    "潜力用户": "围绕高频使用场景推荐第二件组合优惠，以满减和复购券推动客单价与购买频次提升。",
    "新用户": "用首单后 7 天复购券和简明产品教育建立信任，配合真实评价降低首次决策顾虑。",
    "流失风险用户": "采用“老客专属召回价 + 限时权益 + 一对一触点”，以熟悉商品和低门槛优惠唤回。",
}