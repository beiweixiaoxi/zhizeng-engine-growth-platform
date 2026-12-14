"""共享 UI 组件：统一品牌、卡片、AI 状态和图表样式。"""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .ai_service import AIResult
from .config import APP_SUBTITLE, DEMO_LABEL, PAGE_COLORS, PAGE_ICONS, PALETTE, SHOP_NAME


def load_css() -> None:
    css_path = Path(__file__).resolve().parents[1] / "assets" / "styles.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def brand_block() -> None:
    st.markdown(
        f"""
        <div class="brand">
          <div class="brand-mark">↗</div>
          <div><div class="brand-title">智增引擎</div>
          <div class="brand-sub">AI 电商增长 · 数据驱动</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def shop_chip(shop_name: str) -> None:
    st.markdown(
        f'<div class="shop-chip"><span class="shop-dot"></span><span>{html.escape(shop_name)}</span></div>',
        unsafe_allow_html=True,
    )


def topbar(
    source: str,
    rows: int,
    ai_label: str = "",
    extra: str = "",
    demo_label: str = DEMO_LABEL,
    page_name: str = "平台首页",
    updated_at: str = "",
) -> None:
    ai_html = f'<span class="online-pill">◈ {html.escape(ai_label)}</span>' if ai_label else ""
    dataset_pill = f'<span class="demo-pill">● {html.escape(demo_label)}</span>' if demo_label else '<span class="status-pill">● 商家上传</span>'
    source_title = html.escape(source)
    st.markdown(
        f"""
        <div class="topbar">
          <div class="topbar-left">
            <span class="topbar-context" title="{source_title}">
              <span class="topbar-shop">{html.escape(SHOP_NAME)}</span>
              <span class="topbar-sep">/</span>
              <span class="topbar-page">{html.escape(page_name)}</span>
            </span>
            {dataset_pill}
            <span class="status-pill">数据行 {rows:,}</span>
            <span class="topbar-meta">{html.escape(extra or '统一演示案例')}</span>
          </div>
          <div class="topbar-right">
            <span class="topbar-version">V2.2.1</span>
            <span class="topbar-meta">更新于 {html.escape(updated_at or '当前会话')}</span>
            {ai_html}
            <span class="topbar-avatar" title="单店铺演示账号">店</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(page: str, title: str, subtitle: str) -> None:
    color = PAGE_COLORS.get(page, PALETTE["primary"])
    st.markdown(
        f"""
<div class="page-head">
          <div>
            <div class="eyebrow" style="color:{color}">{PAGE_ICONS.get(page, '✦')} {page.upper() if page.isascii() else '智增引擎'} · DATA INTELLIGENCE</div>
            <h1 class="page-title">{html.escape(title)}</h1>
            <div class="page-sub">{html.escape(subtitle)}</div>
          </div>
          <div class="page-glyph" aria-hidden="true">{PAGE_ICONS.get(page, '✦')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_heading(title: str, caption: str = "", color: str = PALETTE["primary"]) -> None:
    st.markdown(
        f"""
        <div style="margin:.25rem 0 .75rem">
          <div class="eyebrow" style="color:{color}">● 数据模块</div>
          <div class="card-heading">{html.escape(title)}</div>
          <div class="card-copy">{html.escape(caption)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(label: str, value: str, hint: str = "", delta: str = "", tone: str = "neutral", color: str = PALETTE["primary"]) -> None:
    st.markdown(
        f"""
<div class="metric-card" style="--metric-soft:{color}22;--metric-color:{color}">
          <div class="metric-label">{html.escape(label)}</div>
          <div class="metric-value">{html.escape(value)}</div>
          <div class="metric-hint"><span class="metric-delta {tone}">{html.escape(delta)}</span> {html.escape(hint)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def module_card(name: str, description: str, icon: str, color: str) -> None:
    st.markdown(
        f"""
        <div class="module-card">
          <div class="module-icon" style="background:{color}1f;color:{color}">{icon}</div>
          <div class="module-name">{html.escape(name)}</div>
          <div class="module-desc">{html.escape(description)}</div>
          <div class="module-meta">统一店铺数据 · 可进入</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def home_module_card(index: int, name: str, description: str, icon: str, color: str, tag: str) -> None:
    st.markdown(
        f"""
        <div class="module-card home-module" data-index="{index:02d}">
          <div class="module-icon" style="background:{color}1f;color:{color}">{icon}</div>
          <div class="module-name">{html.escape(name)}</div>
          <div class="module-desc">{html.escape(description)}</div>
          <div class="home-module-bottom">
            <span class="module-tag">{html.escape(tag)}</span>
            <span class="module-arrow">↗</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def home_capability(icon: str, title: str, copy: str, color: str = PALETTE["primary"]) -> None:
    st.markdown(
        f"""
        <div class="surface-card home-capability">
          <div class="capability-icon" style="color:{color};background:{color}1b">{icon}</div>
          <div><div class="card-heading">{html.escape(title)}</div><div class="card-copy">{html.escape(copy)}</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def surface(title: str, copy: str = "", accent: str = PALETTE["primary"]) -> None:
    st.markdown(
        f"""
        <div class="surface-card">
          <div class="card-accent" style="background:{accent}"></div>
          <div class="card-eyebrow">INSIGHT</div>
          <div class="card-heading">{html.escape(title)}</div>
          <div class="card-copy">{html.escape(copy)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def empty_state(icon: str, title: str, copy: str) -> None:
    st.markdown(
        f"""
        <div class="empty-state">
          <div class="empty-icon">{icon}</div>
          <div class="empty-title">{html.escape(title)}</div>
          <div class="empty-copy">{html.escape(copy)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def ai_badge(mode: str, label: str) -> str:
    css = {"live": "badge-mint", "demo": "badge-purple", "fallback": "badge-amber"}.get(mode, "badge")
    return f'<span class="badge {css}">◈ {html.escape(label)}</span>'


def show_ai_result(result: AIResult, title: str, key: str, allow_download: bool = True) -> None:
    st.markdown(
        f"""
        <div class="ai-card">
          <div class="ai-label">◈ AI 结果卡</div>
          <div class="ai-title">{html.escape(title)}</div>
          <div style="margin:.35rem 0 .6rem">{ai_badge(result.mode, result.label)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        st.markdown(result.content)
    if result.error:
        with st.expander("查看 AI 降级原因", expanded=False):
            st.warning(result.error)
            st.caption("已展示业务规则生成的演示结果，所有数值仍来自 Python 计算。")
    if allow_download and isinstance(result.content, str):
        st.download_button(
            "下载结果（Markdown）",
            result.content.encode("utf-8"),
            file_name=f"{key}_result.md",
            mime="text/markdown",
            key=f"dl_{key}",
        )


def style_fig(fig: go.Figure, height: int = 330, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=12, r=12, t=28, b=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="MiSans, HarmonyOS Sans SC, Microsoft YaHei, sans-serif", color="#59667F", size=12),
        hoverlabel=dict(bgcolor="white", font_color="#30394D", bordercolor="#E7EAF3"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=11)),
        showlegend=legend,
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor="#E9ECF5", tickfont=dict(color="#8B95A8"))
    fig.update_yaxes(gridcolor="#EDF0F7", zeroline=False, tickfont=dict(color="#8B95A8"))
    return fig


def flow_steps(active: int | None = None) -> None:
    steps = ["经营分析", "用户洞察", "营销策划", "内容创作", "活动执行", "效果复盘"]
    parts = []
    for idx, step in enumerate(steps, start=1):
        done = active is not None and idx < active
        cls = "pipeline-step done" if done else "pipeline-step"
        parts.append(f'<div class="{cls}"><div class="num">{idx}</div><div class="name">{html.escape(step)}</div></div>')
    st.markdown(f'<div class="pipeline">{"".join(parts)}</div>', unsafe_allow_html=True)


def segment_card(name: str, count: int, share: float, color: str, icon: str, desc: str) -> None:
    st.markdown(
        f"""
        <div class="segment-card" style="border-top:3px solid {color}">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span class="segment-name" style="color:{color}">{icon} {html.escape(name)}</span>
            <span class="badge" style="background:{color}13;color:{color}">{share:.1f}%</span>
          </div>
          <div class="segment-count">{count:,}<span style="font-size:12px;font-weight:500;color:#8993A6"> 人</span></div>
          <div class="segment-desc">{html.escape(desc)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def alert(text: str) -> None:
    st.markdown(f'<div class="alert-amber">{html.escape(text)}</div>', unsafe_allow_html=True)


def info_strip(text: str) -> None:
    st.markdown(f'<div class="info-strip">{text}</div>', unsafe_allow_html=True)


def to_markdown_table(df: pd.DataFrame, columns: dict[str, str] | None = None, max_rows: int = 20) -> str:
    view = df.head(max_rows).copy()
    if columns:
        view = view[[c for c in columns if c in view.columns]].rename(columns=columns)
    return view.to_markdown(index=False)


def text_download(content: str, filename: str, label: str, key: str) -> None:
    st.download_button(
        label,
        content.encode("utf-8-sig"),
        file_name=filename,
        mime="text/plain",
        key=key,
    )


def json_download(data: dict, filename: str, label: str, key: str) -> None:
    st.download_button(
        label,
        json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name=filename,
        mime="application/json",
        key=key,
    )


def money(value: float) -> str:
    return f"¥{value:,.0f}"


def pct(value: float) -> str:
    return f"{value:.1f}%"


def escape(value: object) -> str:
    return html.escape(str(value))