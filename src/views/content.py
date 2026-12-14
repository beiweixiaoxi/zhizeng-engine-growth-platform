"""AI 商品内容创作与营销网页预览。"""
from __future__ import annotations

import html
import json
from datetime import datetime

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from .. import ui
from ..ai_service import generate_content
from ..config import SEGMENTS
from ..storage import log_event, save_content
from . import navigate


def _clean(value: object) -> str:
    return html.escape(str(value or ""))


def build_marketing_html(product: dict, content: dict, segment: str) -> str:
    """生成可离线打开、可下载的营销网页；所有用户输入均转义。"""
    name = _clean(product.get("product_name", "智能显温保温杯"))
    price = float(product.get("price", 199) or 199)
    features = _clean(product.get("features", ""))
    title = _clean(content.get("title", name))
    detail = _clean(content.get("detail", ""))
    promo = _clean(content.get("promo_copy", ""))
    slogan = _clean(content.get("slogan", ""))
    variant = _clean(content.get("segment_variant", ""))
    points = content.get("selling_points", [])
    if not isinstance(points, list):
        points = [str(points)]
    points_html = "".join(f"<li>{_clean(point)}</li>" for point in points)
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
:root{{--blue:#6689d8;--mint:#78c8b0;--amber:#f2de7c;--ink:#30394d;--muted:#77839b}}
*{{box-sizing:border-box}}body{{margin:0;background:#edf3fa;color:var(--ink);font-family:"MiSans","HarmonyOS Sans SC","Microsoft YaHei",sans-serif}}
.page{{max-width:1080px;margin:28px auto;background:#fff;border:1px solid #e6eaf4;border-radius:28px;overflow:hidden;box-shadow:0 24px 70px rgba(64,80,125,.12)}}
.nav{{display:flex;justify-content:space-between;align-items:center;padding:20px 34px;border-bottom:1px solid #edf0f7;font-size:13px;color:var(--muted)}}
.logo{{font-weight:800;color:#344057}}.logo b{{color:var(--blue)}}
.hero{{display:grid;grid-template-columns:1.15fr .85fr;gap:22px;padding:46px 42px 38px;background:linear-gradient(135deg,#fdfdff,#eef2ff 55%,#edf8f5)}}
.kicker{{display:inline-block;background:#e9edff;color:#566ccf;border-radius:99px;padding:5px 11px;font-size:12px;font-weight:700}}
h1{{font-size:38px;line-height:1.3;letter-spacing:-.04em;margin:15px 0 12px}}
.lead{{color:#67758d;font-size:15px;line-height:1.8}}.price{{font-size:34px;font-weight:850;color:var(--blue);margin-top:22px}}
.buy{{display:inline-block;margin-top:15px;background:linear-gradient(135deg,#6689d8,#9689df);color:#fff;text-decoration:none;border-radius:11px;padding:12px 23px;font-weight:700}}
.art{{height:255px;border-radius:24px;background:conic-gradient(from 210deg,#dbe3ff,#e8f6f2,#f8ecd9,#dbe3ff);position:relative;display:grid;place-items:center}}
.cup{{width:104px;height:174px;border-radius:16px 16px 36px 36px;background:linear-gradient(100deg,#fff,#dfe5f3);border:4px solid #fff;box-shadow:0 20px 35px rgba(65,85,140,.2);position:relative}}
.cup:before{{content:"";position:absolute;left:15px;right:15px;top:18px;height:50px;border-radius:7px;background:linear-gradient(160deg,#526ad8,#7d90ee);color:#fff;font-size:13px;display:grid;place-items:center;content:"°C";font-weight:800}}
.cup:after{{content:"";position:absolute;right:-28px;top:35px;width:38px;height:77px;border:9px solid #dfe5f3;border-left:0;border-radius:0 40px 40px 0}}
.content{{padding:35px 42px}}.labels{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}}
.badge{{background:#edf8f5;color:#318273;border-radius:99px;padding:5px 10px;font-size:12px}}.badge.v{{background:#f0ebff;color:#7663cf}}
h2{{font-size:24px;margin:28px 0 12px}}.points{{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:0;list-style:none}}
.points li{{background:#f8faff;border:1px solid #e8ecf8;border-radius:12px;padding:13px 15px;font-size:14px;line-height:1.6}}
.detail,.promo,.variant{{font-size:15px;line-height:1.9;color:#65728a}}.slogan{{font-size:25px;font-weight:800;color:#46537a;text-align:center;padding:28px 20px;margin:26px 0;background:linear-gradient(135deg,#f4f6ff,#effaf7);border-radius:18px}}
.footer{{margin-top:30px;padding:19px 22px;background:#f7f9ff;border-radius:14px;color:#76829a;font-size:12px;line-height:1.7}}
@media(max-width:760px){{.hero{{grid-template-columns:1fr;padding:28px}}.content{{padding:26px}}h1{{font-size:30px}}.art{{height:210px}}.page{{margin:0;border-radius:0}}.points{{grid-template-columns:1fr}}}}
</style></head>
<body><div class="page">
<div class="nav"><div class="logo">轻享生活 <b>轻享</b>旗舰店</div><div>AI 生成营销页 · 模拟预览</div></div>
<section class="hero"><div><span class="kicker">{_clean(segment)} · 专属推荐</span><h1>{title}</h1><p class="lead">{promo}</p><div class="price">¥{price:,.0f}</div><a class="buy" href="#">查看活动权益</a></div>
<div class="art"><div class="cup"></div></div></section>
<main class="content"><div class="labels"><span class="badge">模拟数据</span><span class="badge v">AI 生成内容</span></div><h2>为什么值得选择</h2><ul class="points">{points_html}</ul>
<h2>商品详情</h2><p class="detail">{detail}</p><p class="detail"><strong>产品特点：</strong>{features}</p>
<div class="slogan">{slogan}</div><h2>写给你的专属说明</h2><p class="variant">{variant}</p>
<div class="footer">本页面由智增引擎演示环境生成，用于展示内容组织与网页预览，不代表真实商品页或实际促销承诺。活动权益、库存与售后信息需商家上线前核实。</div></main></div></body></html>"""


def _content_as_dict(content: object) -> dict:
    return content if isinstance(content, dict) else {"detail": str(content), "title": "AI 商品营销内容"}


def render(frames: dict[str, pd.DataFrame]) -> None:
    products = frames.get("products", pd.DataFrame())
    orders = frames.get("orders", pd.DataFrame())
    ui.page_header(
        "content",
        "AI 商品内容创作中心",
        "从商品参数与目标用户生成全套推广内容，并组合成可直接预览和下载的商品营销页。",
    )
    plan_basis = st.session_state.get("plan_basis") or {}
    selected_segment = st.session_state.get("selected_segment") or plan_basis.get("target_segment") or "流失风险用户"
    default_product = plan_basis.get("product_name") or "智能显温保温杯"
    product_names = products["product_name"].tolist() if not products.empty else [default_product]

    left, right = st.columns([0.86, 1.55], gap="large")
    with left:
        st.markdown('<div class="surface-card">', unsafe_allow_html=True)
        st.markdown("#### 商品与人群")
        st.caption("这些信息会作为生成依据；不会上传 API Key，也不会把内容当作已上线广告。")
        with st.form("content_form"):
            chosen = st.selectbox("商品", product_names, index=product_names.index(default_product) if default_product in product_names else 0)
            c1, c2 = st.columns([1.2, .8])
            with c1:
                name = st.text_input("商品标题名称", value=chosen)
            with c2:
                price = st.number_input("价格（元）", 1.0, 100000.0, float(plan_basis.get("price", 199)), 10.0)
            features = st.text_area("商品特点", value=plan_basis.get("features", "长效保温；轻量随行；可拆洗杯口；适合通勤办公"))
            audience = st.selectbox("目标用户", SEGMENTS, index=SEGMENTS.index(selected_segment) if selected_segment in SEGMENTS else 3)
            extra = st.text_input("补充要求（可选）", placeholder="例如：语气温暖，不夸张，不承诺功效")
            submitted = st.form_submit_button("AI 生成全套内容", type="primary", use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)
        st.caption(f"AI 模式：{st.session_state.get('ai_label', '演示模式')}")
        if st.button("返回营销方案 →", use_container_width=True):
            navigate("planning")

        if submitted:
            product = {
                "product_name": name,
                "price": float(price),
                "features": features + ("；" + extra if extra else ""),
            }
            with st.status("AI 正在生成内容资产…", expanded=True) as status:
                st.write("读取商品参数与目标群体…")
                st.write("生成标题、卖点和详情表达…")
                st.write("生成分群文案与短视频脚本…")
                result = generate_content(product, audience)
                content = _content_as_dict(result.content)
                st.session_state.content_result = result
                st.session_state.current_content = {
                    "product": product,
                    "segment": audience,
                    "content": content,
                    "html": build_marketing_html(product, content, audience),
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                save_content(name, audience, content)
                log_event("content_generated", {"product": name, "segment": audience, "ai_mode": result.mode})
                status.update(label="内容资产生成完成", state="complete")

    with right:
        saved = st.session_state.get("current_content")
        if not saved:
            ui.empty_state("✎", "等待创建内容", "在左侧填写商品与目标用户，AI 将生成标题、详情、卖点、推广文案、广告语、短视频脚本和分群差异文案。")
        else:
            content = saved["content"]
            result = st.session_state.content_result
            ui.show_ai_result(result, "AI 内容结果", "content_pack", allow_download=False)
            st.markdown("##### 内容预览")
            tab1, tab2, tab3 = st.tabs(["核心文案", "短视频脚本", "营销网页"])
            with tab1:
                st.markdown(f"**商品标题**  \n{content.get('title', '')}")
                st.code(str(content.get("title", "")), language="text")
                points = content.get("selling_points", [])
                if isinstance(points, list):
                    st.markdown("**商品卖点**\n" + "\n".join(f"- {p}" for p in points))
                else:
                    st.markdown("**商品卖点**  \n" + str(points))
                st.markdown("**商品详情**  \n" + str(content.get("detail", "")))
                st.markdown("**推广文案**  \n" + str(content.get("promo_copy", "")))
                st.code(str(content.get("promo_copy", "")), language="text")
                st.markdown("**广告宣传语**  \n" + str(content.get("slogan", "")))
                st.markdown(f"**{saved['segment']}差异化文案**  \n{content.get('segment_variant', '')}")
            with tab2:
                st.markdown("**短视频推广脚本**")
                st.text(str(content.get("video_script", "")))
            with tab3:
                st.caption("这是一个可交互的静态网页预览；下载的 HTML 可脱离本平台打开。")
                components.html(saved["html"], height=590, scrolling=True)

            st.write("")
            c1, c2, c3 = st.columns(3)
            md = f"# {content.get('title', '')}\n\n## 卖点\n" + "\n".join(f"- {p}" for p in points if isinstance(points, list)) if isinstance(points, list) else ""
            md += f"\n\n## 详情\n{content.get('detail', '')}\n\n## 推广文案\n{content.get('promo_copy', '')}\n\n## 广告语\n{content.get('slogan', '')}\n\n## 短视频脚本\n{content.get('video_script', '')}\n\n## {saved['segment']}文案\n{content.get('segment_variant', '')}"
            with c1:
                ui.text_download(md, "marketing_content.md", "导出全部文案", "download_content_md")
            with c2:
                st.download_button("下载营销网页 HTML", saved["html"].encode("utf-8"), file_name="product_marketing_preview.html", mime="text/html", key="download_preview_html")
            with c3:
                ui.json_download(content, "marketing_content.json", "导出结构化 JSON", "download_content_json")

            if st.button("将内容带入增长分析 →", type="primary", use_container_width=True):
                navigate("growth")

    st.write("")
    info_cols = st.columns(3)
    with info_cols[0]:
        ui.surface("真实功能", "表单、内容组织、网页组装、复制与文件导出均在本地完成。", "#6689D8")
    with info_cols[1]:
        ui.surface("AI 功能", "有 API Key 时由大模型生成；未配置时显示本地演示模板。", "#A99AE8")
    with info_cols[2]:
        ui.surface("演示功能", "营销网页为预览，不代表已发布或已投放的真实商品页。", "#F2DE7C")