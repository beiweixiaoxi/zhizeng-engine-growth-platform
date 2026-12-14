"""LLM 接入层与可审计的演示回退。

- 有 AI_API_KEY：调用 OpenAI 兼容的 Chat Completions API。
- 无 Key：使用本地模板生成，并明确标注“演示模式”。
- API 调用失败：保留业务数据，返回演示回退与错误原因，不伪装成在线模型结果。
- 每类 Prompt 均要求只解释传入的“已计算指标”，禁止编造销售、人数、ROAS。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import requests

from .config import AI_CONFIG
from .marketing import get_goal_strategy


@dataclass
class AIResult:
    content: str
    mode: str  # live / demo / fallback
    label: str
    error: str | None = None


def config_status() -> dict:
    configured = bool(AI_CONFIG["api_key"])
    return {
        "configured": configured,
        "model": AI_CONFIG["model"] if configured else "未配置",
        "base_url": AI_CONFIG["base_url"] if configured else "未配置",
        "mode": "live" if configured else "demo",
        "label": "真实大模型" if configured else "演示模式（未配置 API Key）",
    }


def _chat(system: str, user: str, temperature: float = 0.35) -> str:
    if not AI_CONFIG["api_key"]:
        raise RuntimeError("未配置 AI_API_KEY")
    url = f"{AI_CONFIG['base_url']}/chat/completions"
    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {AI_CONFIG['api_key']}",
            "Content-Type": "application/json",
        },
        json={
            "model": AI_CONFIG["model"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        },
        timeout=AI_CONFIG["timeout"],
    )
    if response.status_code >= 400:
        detail = response.text[:500]
        raise RuntimeError(f"LLM 接口返回 {response.status_code}: {detail}")
    data = response.json()
    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("LLM 返回结构无法解析。") from exc


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("AI 未返回 JSON 对象")
    return json.loads(cleaned[start : end + 1])


def _demo_or_call(system: str, user: str, demo_content: str | dict, label: str) -> AIResult:
    status = config_status()
    if not status["configured"]:
        return AIResult(content=demo_content, mode="demo", label="演示模式 · 本地规则生成")
    try:
        text = _chat(system, user)
        if isinstance(demo_content, dict):
            parsed = _extract_json(text)
            return AIResult(content=parsed, mode="live", label=f"AI · {status['model']}")
        return AIResult(content=text, mode="live", label=f"AI · {status['model']}")
    except Exception as exc:  # 网络错误、配额、格式问题均显式降级
        return AIResult(
            content=demo_content,
            mode="fallback",
            label="演示回退 · API 调用失败",
            error=str(exc),
        )


SYSTEM_RULES = """你是智增引擎的电商增长分析师。只能解释用户提供的已计算数据，禁止编造销售额、
用户数量、转化率、ROAS 或活动结果。用中文输出，结构清晰、具体可执行。金额单位是人民币。
如需估计，必须明确写“估计”并给出计算口径，不得把估计值写成已发生事实。"""


def generate_diagnosis(diagnosis_basis: dict, issues: list[str]) -> AIResult:
    demo = "\n".join(f"- {x}" for x in issues)
    demo = (
        "### 经营诊断结论\n"
        f"{demo}\n\n"
        "### 建议动作\n"
        "1. 先定位高浏览、低转化商品的详情与价格表达，做小流量 A/B 验证。\n"
        "2. 结合 RFM 优先对流失风险用户发起低门槛召回，避免全量低价促销。\n"
        "3. 用 7 天为观察窗口，执行后以实际 ROAS 与转化率复盘。"
    )
    prompt = (
        f"以下是系统已计算好的经营指标：{json.dumps(diagnosis_basis, ensure_ascii=False)}\n"
        f"规则诊断问题：{json.dumps(issues, ensure_ascii=False)}\n"
        "请输出 Markdown：1) 经营诊断 2) 证据 3) 优先动作。只引用上述数据。"
    )
    return _demo_or_call(SYSTEM_RULES, prompt, demo, "AI 经营诊断")


def generate_plan(context: dict) -> AIResult:
    segment = context.get("target_segment", "流失风险用户")
    product = context.get("product_name", "智能显温保温杯")
    goal = context.get("goal", "提升活动订单与归因销售")
    budget = float(context.get("budget", 5000))
    audience = int(context.get("audience_users", 0))
    forecast = context.get("effect_forecast", {})
    strategy = get_goal_strategy(goal)
    budget_plan = context.get("budget_plan", {})
    allocations = budget_plan.get("allocations", [])
    allocation_lines = "\n".join(
        f"- {item.get('channel')}：{item.get('percent')}% / ¥{item.get('amount', 0):,.0f}"
        + ("（测试池，已包含在总预算中）" if item.get("is_test") else "")
        for item in allocations
    )
    offer_lines = "\n".join(f"- {offer}" for offer in strategy["offers"])
    previous = context.get("previous_review") or {}
    previous_section = ""
    if previous:
        prev_metrics = previous.get("actual_metrics", {})
        notes = budget_plan.get("adjustment_notes", [])
        previous_section = f"""### 上一轮复盘承接
- 上轮活动：{previous.get('campaign', {}).get('campaign_name', '上一轮活动')}
- 上轮实际 ROAS：{prev_metrics.get('roas', 0):.2f}；订单：{prev_metrics.get('orders', 0)} 笔。
- 历史渠道表现较好：{'、'.join(previous.get('successful_channels', [])) or '暂无足够渠道拆分'}。
- 历史渠道表现较弱：{'、'.join(previous.get('inefficient_channels', [])) or '暂无足够渠道拆分'}。
- 本轮预算调整：{'；'.join(notes) if notes else '本次按目标基础权重分配。'}。
"""
    demo = f"""### 活动主题
**「{strategy['theme']}」{product} · {segment}定向方案**

### 数据依据
- 营销目标：**{goal}**。
- 目标客群：{segment}，可触达 **{audience:,}** 人；近 30 天店铺支付销售额 ¥{context.get('dashboard', {}).get('total_sales', 0):,.0f}。
- 当前经营问题：{context.get('issue_summary', '需结合经营数据确认优先问题')}。
- 营销预算：**¥{budget:,.0f}**，活动周期 {context.get('period_days', 7)} 天。

{previous_section}
### 目标用户分析
- 当前分群特征：平均最近购买 {context.get('segment_profile', {}).get('avg_recency', 0)} 天前，平均复购 {context.get('segment_profile', {}).get('avg_frequency', 0)} 单。
- 目标适配：{strategy['strategy']}

### 营销方式
1. **核心打法**：{strategy['strategy']}
2. **场景内容**：围绕该商品在通勤、办公或礼赠中的真实使用场景组织素材。
3. **承接路径**：内容触达 → 活动落地页 → 领取权益 → 下单 → 7 天效果观察。
4. **目标匹配**：不把“召回”套用于新客目标，也不把“低价促销”作为客单价目标的唯一手段。

### 推广渠道与预算（合计 {budget_plan.get('total_percent', 100)}%）
{allocation_lines}
- 测试预算：¥{budget_plan.get('test_budget', 0):,.0f}，已包含在总预算 ¥{budget:,.0f} 内，不额外追加。

### 优惠设计
{offer_lines}

### 内容表达
{strategy['content_angle']}

### 预期效果（执行前估计）
- 预计触达：{forecast.get('reach', 0):,} 人
- 预计活动订单：{forecast.get('orders', 0):,} 笔
- 预计归因销售：¥{forecast.get('sales', 0):,.0f}
- 预计 ROAS：{forecast.get('roas', 0):.2f}
- 口径：基于目标人群规模、历史中位 CPA、客单价与预算的规则估计，不是活动实际结果。

### 风险控制与执行检查
- 尊重用户授权，不购买或导出未经许可的联系方式。
- 优惠库存、落地页、埋点与售后说明上线前校验。
- 活动实际结束后再回传曝光、订单、归因销售和新增用户，用实际数据复盘。"""
    prompt = (
        "请基于以下已计算上下文生成完整营销方案。输出 Markdown，必须包含活动主题、目标用户分析、"
        "营销方式、推广渠道、优惠设计、预算分配、执行前预期效果与风险控制。必须严格遵循目标策略，"
        "不同营销目标的主题、策略和优惠不得相同；预算各行来自 context，合计必须 100%，不得额外添加预算。"
        "若有上一轮复盘，必须明确说明如何调整高效/低效渠道和留存策略。明确区分估计值和事实。\n"
        f"目标策略：{json.dumps(strategy, ensure_ascii=False)}\n上下文：{json.dumps(context, ensure_ascii=False)}"
    )
    return _demo_or_call(SYSTEM_RULES, prompt, demo, "AI 营销方案")


def demo_content(product_name: str, audience: str, price: float, features: str) -> dict:
    return {
        "title": f"{product_name}｜长效保温 · 轻享每一口温度",
        "detail": (
            f"{product_name}面向注重日常饮水品质的用户。围绕{features or '保温、便携与易清洁'}设计，"
            "适合通勤、办公与短途出行。商品页以真实参数、使用场景和清洁保养说明为核心，"
            "不夸大功能；建议结合七天无理由与售后说明降低决策顾虑。"
        ),
        "selling_points": [
            "长效保温，早晚通勤都能喝到合适温度",
            "圆润杯口与轻量杯身，日常携带更省心",
            "可拆洗结构，减少茶渍与异味残留",
            f"面向{audience}的限时组合权益，提升首次或复购性价比",
        ],
        "promo_copy": (
            f"给忙碌生活留一口温热。{product_name}为{audience}准备了限时专属权益，"
            "从清晨通勤到深夜加班，随时补充一杯刚刚好的温度。活动期内下单，享组合优惠与会员积分。"
        ),
        "slogan": "把温度留在手里，把从容带在路上。",
        "video_script": (
            "【0-3秒】清晨窗边，热水注入杯中，字幕：一杯热水能陪你多久？\n"
            f"【3-8秒】通勤地铁与办公室场景切换，展示{product_name}的开盖、饮水与密封细节。\n"
            "【8-15秒】旁白：长效保温，轻巧随行；可拆洗杯口，日常清洁更省心。\n"
            f"【15-20秒】屏幕出现{audience}专属优惠与活动日期，字幕：限时权益，按需选购。\n"
            "【20-25秒】产品与品牌标识定格，口播：轻享生活旗舰店，让每一口都刚刚好。"
        ),
        "segment_variant": f"写给{audience}：熟悉的温度值得再次带回日常。专属权益已备好，按需选择，不制造焦虑。",
    }


def generate_content(product: dict, audience: str) -> AIResult:
    demo = demo_content(
        str(product.get("product_name", "智能显温保温杯")),
        audience,
        float(product.get("price", 199)),
        str(product.get("features", "")),
    )
    prompt = (
        "请为以下商品生成营销内容，严格返回一个 JSON 对象，键为 title、detail、selling_points（字符串数组）、"
        "promo_copy、slogan、video_script、segment_variant。目标人群要影响措辞，但不得虚构材质、认证、销量或功效。\n"
        f"商品：{json.dumps(product, ensure_ascii=False)}\n目标用户：{audience}"
    )
    return _demo_or_call(SYSTEM_RULES, prompt, demo, "AI 商品内容")


def generate_review(context: dict) -> AIResult:
    actual = context.get("actual", {})
    expected = context.get("expected", {})
    campaign = context.get("campaign", {})
    diagnosis = context.get("diagnosis", {})
    channel_stats = context.get("channel_performance", {})
    channels = channel_stats.get("channels", [])
    success = channel_stats.get("successful_channels", [])
    inefficient = channel_stats.get("inefficient_channels", [])
    channel_lines = "\n".join(
        f"- {row['channel']}：ROAS {row['roas']:.2f}，归因销售 ¥{row['sales']:,.0f}，订单 {row['orders']} 笔"
        for row in channels
    ) or "- 当前数据未形成可分渠道的归因结果，下一轮不应虚构渠道优劣。"
    issue_lines = "\n".join(f"- {issue}" for issue in diagnosis.get("issues", [])) or "- 未发现显著经营异常。"
    order_attainment = (
        actual.get("activity_orders", 0) / expected.get("orders", 1) * 100
        if expected.get("orders")
        else 0
    )
    sales_attainment = (
        actual.get("attributed_sales", 0) / expected.get("sales", 1) * 100
        if expected.get("sales")
        else 0
    )
    budget_plan = context.get("budget_plan", {})
    budget_lines = "\n".join(
        f"- {item.get('channel')}：{item.get('percent')}% / ¥{item.get('amount', 0):,.0f}"
        for item in budget_plan.get("allocations", [])
    ) or "- 本轮无完整预算结构记录。"
    demo = f"""### 一、目标完成情况
- 营销目标：{campaign.get('goal', '未记录')}
- 实际投入：¥{actual.get('actual_spend', 0):,.0f}；归因销售额：¥{actual.get('attributed_sales', 0):,.0f}
- 活动订单：{actual.get('activity_orders', 0):,} 笔；ROAS：**{actual.get('roas', 0):.2f}**
- 相对执行前估计：订单完成 {order_attainment:.1f}%，销售完成 {sales_attainment:.1f}%。预计不是实际承诺，差异本身是复盘输入。

### 二、实际效果与渠道
{channel_lines}

- 表现较好渠道：{'、'.join(success) if success else '暂无稳定优势渠道'}。
- 需谨慎渠道：{'、'.join(inefficient) if inefficient else '当前未识别明显低效渠道'}。
- ROAS 只表示归因销售 / 投入，不是利润率；未连接广告平台，归因需按商家口径复核。

### 三、用户转化
活动订单 {actual.get('activity_orders', 0):,} 笔，活动订单转化率 {actual.get('conversion_rate', 0):.2f}%，新增购买用户 {actual.get('new_buyers', 0):,} 人。建议继续观察活动后 7–30 天复购，而不能只看活动期订单。

### 四、经营问题与复盘诊断
{issue_lines}
- 与营销活动相关：若预计与实际差异较大，应优先核对归因范围、曝光质量、优惠门槛和落地页一致性。

### 五、下一轮优化建议
- 提高「{'、'.join(success) if success else '表现较好渠道'}」的可控预算，保持素材与人群一致。
- 下调「{'、'.join(inefficient) if inefficient else '暂未识别低效渠道'}」的边际预算，先做小流量 A/B，不直接放量。
- 保留有效优惠组合，减少对全量用户的统一低价；按目标设置订单、客单价、新客复购和 ROAS 的分层验收。
- 将本轮未转化人群、成功渠道和完整报告带入下一轮策划，预算调整需继续保持合计 100%。

### 六、本轮预算记录
{budget_lines}

> 以上结论来自上传的活动结果与系统计算，未虚构投放平台实时数据。AI 建议需要下一轮小规模实验验证。"""
    prompt = (
        "请基于系统计算好的活动目标、实际数据、经营诊断和渠道表现生成营销复盘。"
        "输出 Markdown，包含目标完成情况、实际效果、用户转化、问题诊断、优化建议、下一轮策略。"
        "必须点名成功渠道和低效渠道（若数据支持），并说明如何调整预算；不要声称已连接广告平台，"
        "不要把预测写成实际，不要把 ROAS 描述为利润率。\n"
        f"上下文：{json.dumps(context, ensure_ascii=False)}"
    )
    return _demo_or_call(SYSTEM_RULES, prompt, demo, "AI 营销复盘")


def answer_assistant(
    question: str,
    dashboard: dict,
    segments: list[dict],
    campaign: dict | None,
    extra: dict | None = None,
) -> AIResult:
    """悬浮助手：经营问题读取真实指标，平台使用问题给出操作路径。"""
    label = "AI 增长助手"
    extra = extra or {}
    top_products = extra.get("top_products", [])
    issues = extra.get("issues", [])
    analysis_date = extra.get("analysis_date", "最新数据日")
    q = question.lower()

    if any(word in question for word in ("怎么用", "如何使用", "上传", "在哪", "操作")):
        demo = (
            "### 平台使用路径\n"
            "1. 在「商业数据驾驶舱 → 数据管理」上传订单 CSV/XLSX，系统会清洗并重算指标。\n"
            "2. 在「AI 用户洞察」选择 RFM 分析截止日期和目标群体。\n"
            "3. 在「AI 营销策划」选择营销目标与预算，生成方案并记录执行。\n"
            "4. 在「AI 商品创作」生成文案和营销网页。\n"
            "5. 在「商业增长分析」回传活动实际数据、运行预测并生成复盘。\n\n"
            "所有演示数据、预测值和 AI 生成结果都有明确标签。"
        )
    elif any(word in question for word in ("商品", "推广", "爆款")):
        if top_products:
            lines = "\n".join(
                f"{idx + 1}. {item.get('product_name')}：支付销售额 ¥{item.get('sales', 0):,.0f}，"
                f"浏览 {item.get('views', 0):,}，行为转化 {item.get('conversion_rate', 0):.2f}%"
                for idx, item in enumerate(top_products[:5])
            )
            demo = (
                f"### 优先关注商品（截至 {analysis_date}）\n{lines}\n\n"
                "建议优先推广销售额与转化表现兼具的商品；高浏览低转化商品先排查详情、价格和评价，不直接加大投放。"
            )
        else:
            demo = "当前没有完整商品数据，请先在驾驶舱上传商品和订单明细。"
    elif any(word in question for word in ("下降", "问题", "原因")):
        issue_lines = "\n".join(f"- {issue}" for issue in issues) or "- 当前指标未出现显著异常。"
        demo = (
            f"### 经营诊断\n近 7 天支付销售额环比 **{dashboard.get('sales_change', 0):+.1f}%**。\n\n"
            f"**主要问题：**\n{issue_lines}\n\n"
            "下一步：先在用户洞察确认流失风险与潜力群体，再选择对应营销目标；不要对所有用户统一降价。"
        )
    elif any(word in question for word in ("用户", "复购", "流失", "客群")):
        if segments:
            lines = "\n".join(
                f"- {item.get('segment')}：{item.get('users', 0):,} 人，占比 {item.get('share', 0):.1f}%，"
                f"平均 {item.get('avg_frequency', 0):.1f} 单"
                for item in segments
            )
            risk = next((s for s in segments if s.get("segment") == "流失风险用户"), None)
            demo = (
                f"### 用户分群（RFM 截止 {analysis_date}）\n{lines}\n\n"
                f"流失风险用户 {risk.get('users', 0):,} 人。建议选择“召回流失用户”目标，"
                "用短信/私域专属券和 7 天复购观察，不把全量用户纳入低价促销。"
                if risk
                else f"### 用户分群（RFM 截止 {analysis_date}）\n{lines}\n\n建议先复核数据覆盖范围。"
            )
        else:
            demo = "当前没有形成可用分群，请检查有效订单和分析截止日期。"
    elif any(word in question for word in ("活动", "营销", "策略", "预算")):
        recommended = "召回流失用户" if segments else "提升活动订单与归因销售"
        demo = (
            f"### 营销建议（截至 {analysis_date}）\n"
            f"- 当前支付销售额 ¥{dashboard.get('total_sales', 0):,.0f}，有效订单 {dashboard.get('orders', 0):,} 笔。\n"
            f"- 建议先围绕 **{recommended}** 做 7 天小规模验证，预算从 3,000–5,000 元开始。\n"
            "- 按目标拆分渠道与测试预算，测试金额必须包含在总预算内。\n"
            "- 活动结束后用实际上传数据计算 ROAS；ROAS 是投放效率，不是利润率。"
        )
    else:
        largest = max(segments, key=lambda item: item.get("users", 0)) if segments else None
        insight = f"最大客群为{largest.get('segment')}（{largest.get('users', 0):,} 人）。" if largest else ""
        demo = (
            f"### 店铺概况（截至 {analysis_date}）\n"
            f"近 30 天支付销售额 ¥{dashboard.get('total_sales', 0):,.0f}，有效订单 {dashboard.get('orders', 0):,} 笔，"
            f"客单价 ¥{dashboard.get('aov', 0):,.0f}，销售环比 {dashboard.get('sales_change', 0):+.1f}%。"
            f"{insight}\n\n如需继续，可询问“店铺当前最大问题”“哪些商品值得推广”“如何提高复购”或“平台怎么用”。"
        )
    prompt = (
        f"商家问题：{question}\n经营指标：{json.dumps(dashboard, ensure_ascii=False)}\n"
        f"RFM汇总：{json.dumps(segments, ensure_ascii=False)}\n"
        f"商品与诊断：{json.dumps(extra, ensure_ascii=False)}\n"
        f"活动：{json.dumps(campaign or {}, ensure_ascii=False, default=str)}\n"
        "请用简洁中文回答，先给结论，再给数据依据和下一步动作。平台使用问题按现有六模块路径回答。"
        "禁止编造未提供的数据；ROAS 不得描述为利润率。"
    )
    return _demo_or_call(SYSTEM_RULES, prompt, demo, label)