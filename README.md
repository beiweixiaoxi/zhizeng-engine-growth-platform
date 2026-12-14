# 智增引擎 V2.2.1 · AI 电商全链路商业增长平台

> 版本：**智增引擎_V2.2.1_性能修复版**。统一演示店铺为 **轻享生活旗舰店**。
> 默认数据全部为模拟数据，不得作为真实经营结果使用。
> 本版基于 V2.2 独立副本完成性能修复，不覆盖 V2.2；性能变更见 `V2.2.1_CHANGELOG.md`，实测记录见 `V2.2.1_PERFORMANCE_REPORT.md`，V2.2 视觉验收见 `V2.2_VISUAL_QA.md`。

## 0.1 V2.2.1 性能修复

- **AI 用户洞察减负**：移除页面内 4 个 Plotly 运行时图表，改为 1 个原生 SVG 散点图和 3 个 CSS 分布/环形面板；保留全部 RFM 数据、分群、悬停信息和 URL/CTA。
- **按数据版本缓存 RFM**：同一数据版本与截止日只计算一次分群；策划页跳过 K-Means，用户洞察的 K-Means 仅在明确点击时计算。切换群体、预算和下拉控件不再重复聚类。
- **玻璃效果降载**：把大面积重复 `backdrop-filter` 从 16 处降为 1 处（仅悬浮 AI 输入框），移除大面积持续动画和固定背景重绘。
- **可量化结果**：同一环境直开洞察页，主线程最大长任务由约 289ms 降至 59ms，长任务总量由约 392ms 降至 118ms；页面可见约 0.47s，切页实测约 0.20s。
- 完整业务功能与指标口径不变，V2.2 可视化方向保留。

## 0. V2.2 视觉升级

- **智慧增长 · 数据流动**：全站统一浅蓝紫渐变画布与细网格光影，六个页面共用同一背景和视觉语法。
- **分级玻璃材质**：数据卡与指标卡保持较高不透明度，说明卡适度磨砂，仅装饰层透明；正文与核心数字优先。
- **首页品牌主视觉**：独立增长飞轮轨道、品牌主张、经营快照、双主行动入口与六模块工作台。
- **统一导航与信息栏**：独立圆角玻璃侧栏、当前页面/店铺/数据状态/更新时间/账号信息顶部栏。
- **统一组件**：圆角、阴影、按钮、表单、标签、图表、AI 结果卡与悬浮助手使用同一设计令牌。
- **业务不变**：保留六大模块、统一店铺案例、全部计算、AI 演示标识和完整增长闭环。

## 1. 项目定位

智增引擎面向缺乏专业运营团队和数据分析能力的中小电商商家，把六个原本分散的能力串成持续循环：

**经营分析 → 发现经营问题 → 识别目标用户 → 制定营销策略 → 生成推广内容 → 记录活动执行 → 活动后效果分析 → AI 复盘 → 下一轮优化。**

其中：

- **执行前**只展示带动练假设的营销效果预测。
- **执行后**使用商家上传或手动录入的实际数据计算 ROAS、转化和活动对比。
- AI 只解释 Python 已计算指标，不自行编造销售、人数和 ROAS。
- 平台不连接真实短信或广告投放系统；执行动作仅做本地状态记录，不伪装已实际投放。

## 2. 功能与真实状态

| 模块 | 实现能力 | 状态 |
|---|---|---|
| 平台首页 | 品牌主视觉、增长飞轮、六模块入口、核心服务、数据管理 | 真实可用 |
| 商业数据驾驶舱 | CSV/XLSX 上传、字段清洗、销售/订单/客单价、商品排行、趋势、消费分布、行为漏斗、规则诊断 | 真实计算 |
| AI 用户洞察 | 可选择 RFM 截止日、四类业务分群、K-Means 辅助画像、消费特征、营销建议、群体承接 | 真实计算 |
| AI 营销策划 | 四个目标独立策略、实时预算金额、100% 预算约束、经营与分群依据、AI 方案、执行前估计 | 计算真实；方案可接 LLM |
| AI 商品创作 | 标题、详情、卖点、推广文案、广告语、短视频脚本、分群差异文案、营销网页预览与导出 | 真实表单/HTML 组装；内容可接 LLM |
| 商业增长分析 | ROAS、多活动对比、三候选模型时间外验证、80% 经验误差带、完整复盘包、下一轮反馈 | 真实计算；复盘可接 LLM |
| AI 增长助手 | 悬浮输入，结合当前指标、RFM 截止日、商品和诊断回答经营及平台使用问题 | 可接 LLM，无 Key 时明确演示 |

三种功能状态在界面中均有标识：

- **真实功能**：上传、清洗、指标、RFM、ROAS、预测、网页组装、文件导出。
- **AI 功能**：LLM 读取已计算 JSON 上下文生成诊断、方案、内容和复盘。
- **演示功能**：活动执行只做本地记录；预设活动结果与商品营销网页均为演示，不代表真实投放或上线商品页。

## 3. 技术栈

- Python 3.11+（当前验证：Python 3.13）
- Streamlit
- Pandas / NumPy
- Plotly
- Scikit-learn：RFM 辅助 K-Means、Ridge 预测；Ridge / 移动平均 / 周期均值三候选时间外择优
- SQLite：工作流日志、生成内容留档
- LLM API：OpenAI-compatible Chat Completions
- Pytest / Streamlit AppTest

## 4. 项目结构

```text
growth-engine-v2.2/
├── app.py                       # 应用入口、侧栏导航、悬浮 AI 助手、页面路由
├── requirements.txt
├── .env.example                 # AI 环境变量示例，不含真实密钥
├── .streamlit/config.toml       # 主题与上传大小
├── assets/styles.css            # 统一品牌视觉与响应式样式
├── data/
│   ├── users.csv                # 1,000 名模拟用户
│   ├── products.csv             # 50 个模拟商品
│   ├── orders.csv               # 5,000 笔模拟订单
│   ├── behavior.csv             # 10,000 条浏览/加购/购买行为
│   ├── campaigns.csv            # 20 场模拟活动
│   ├── campaign_results.csv     # 19 场已完成活动结果
│   ├── orders_upload_template.csv
│   └── uploads/                 # 运行时上传副本（不提交）
├── scripts/generate_demo_data.py
├── src/
│   ├── config.py                # 常量、颜色、分群定义、环境变量
│   ├── data_loader.py           # 多格式上传、字段识别、清洗与提示
│   ├── analytics.py             # 指标、商品、漏斗、诊断、ROAS
│   ├── segmentation.py          # 指定截止日 RFM + K-Means
│   ├── forecast.py              # 时间外验证、三候选、WAPE 择优、经验误差带
│   ├── marketing.py             # 四目标策略、100% 预算、渠道表现与复盘包
│   ├── ai_service.py            # LLM 调用与显式演示回退
│   ├── storage.py               # SQLite 日志与内容留档
│   ├── ui.py                    # 品牌组件与图表主题
│   └── views/                   # 首页与六大模块页面
├── tests/
│   ├── test_core.py
│   └── test_app_flow.py
├── TESTING.md
├── TEST_REPORT.md
├── V2.1_CHANGELOG.md          # 上一版算法与业务修复记录
├── V2.2_CHANGELOG.md          # 本次视觉升级清单
├── V2.2_VISUAL_QA.md          # 六页面截图验收记录
├── DEPLOYMENT.md
├── Dockerfile
├── run.sh / run.bat
└── README.md
```

## 5. 启动

### Windows

```bat
cd growth-engine-v2.2
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

或双击/执行 `run.bat`。

### macOS / Linux

```bash
cd growth-engine-v2.2
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

浏览器打开 `http://localhost:8501`。

演示数据已随项目提供；也可重新生成：

```bash
python scripts/generate_demo_data.py
```

随机种子固定为 `20261213`，但日期以运行当天为基准，便于趋势预测与当前业务时间一致。

## 6. 数据体系

数据集通过 `user_id`、`product_id`、`order_id`、`campaign_id` 关联：

| 文件 | 关键字段 | 规模 |
|---|---|---:|
| `users.csv` | `user_id, register_date, source_channel, member_level` | 1,000 |
| `products.csv` | `product_id, product_name, category, price, cost` | 50 |
| `orders.csv` | `order_id, user_id, product_id, order_date, quantity, order_amount, status, campaign_id` | 5,000 |
| `behavior.csv` | `behavior_id, user_id, product_id, behavior_type, behavior_time` | 10,000 |
| `campaigns.csv` | `campaign_id, channel, budget, target_segment, start_date, end_date, status` | 20 |
| `campaign_results.csv` | `campaign_id, actual_spend, attributed_sales, activity_orders, new_buyers` | 19 |

注意事项：

- 用户姓名使用“用户0001”等脱敏展示名，不含真实个人信息。
- 转化率按**行为样本购买事件 ÷ 浏览事件**计算，界面显示该口径，避免把行为样本与全量订单混合。
- 订单清洗默认剔除无效日期；未提供金额时按 `数量 × 单价 × (1 − 折扣)` 计算；退款/取消/待支付归为无效。
- 上传的原始副本保存在 `data/uploads`，当前会话内使用，不应上传真实敏感数据到公开演示站。

## 7. 六大模块联动

| 上游结果 | 传递到下游 |
|---|---|
| 驾驶舱诊断问题、实际指标 | 营销策划作为 AI 数据依据 |
| RFM 目标群体与成员 | 策划自动带入目标群体 |
| 营销方案与执行前预测 | 内容创作沿用商品、价格、特点和人群体 |
| 生成内容和营销 HTML | 可导出、可带入增长分析 |
| 活动实际结果 | 增长分析计算 ROAS、转化、对比 |
| AI 复盘建议 | 一键应用到下一轮策划，显示“已承接上一轮复盘” |

平台不会要求重复填写同一店铺、群体或活动信息；预测与实际始终分开显示。

## 8. AI 配置

复制 `.env.example` 为 `.env`，填入真实服务：

```env
AI_API_KEY=你的密钥
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
AI_TIMEOUT=60
```

支持任何兼容 `POST {AI_BASE_URL}/chat/completions` 的服务。密钥仅通过环境变量读取，不写入源码、页面或 SQLite。

- 未配置 Key：界面显示“演示模式 · 本地规则生成”。
- API 调用失败：显示“演示回退 · API 调用失败”和错误原因，数值继续来自 Python 计算。
- Prompt 包含结构化指标，并要求“只引用传入数据，禁止编造”。

## 9. 协作分工建议（3 人）

- **成员 A（数据与算法）**：`data_loader.py`、`analytics.py`、`segmentation.py`、`forecast.py` 及对应测试。
- **成员 B（前端与交互）**：`app.py`、`ui.py`、`assets/styles.css`、首页、驾驶舱和内容页。
- **成员 C（AI、业务闭环与交付）**：`ai_service.py`、`storage.py`、策划页、增长页、文档和部署。

共享约定：数据列名以 README 第 6 节为准；核心计算不得依赖页面状态；新增 AI 输出必须先拿到 Python 计算上下文；所有金额使用元、日期使用 ISO 格式。

## 10. 测试与部署

- 测试说明：[TESTING.md](TESTING.md)
- V2.2.1 性能修复清单：[V2.2.1_CHANGELOG.md](V2.2.1_CHANGELOG.md)
- V2.2.1 性能实测报告：[V2.2.1_PERFORMANCE_REPORT.md](V2.2.1_PERFORMANCE_REPORT.md)
- V2.1 核心功能逐项测试报告：[TEST_REPORT.md](TEST_REPORT.md)
- V2.2 视觉升级清单：[V2.2_CHANGELOG.md](V2.2_CHANGELOG.md)
- V2.2 六页面截图验收：[V2.2_VISUAL_QA.md](V2.2_VISUAL_QA.md)
- 部署说明：[DEPLOYMENT.md](DEPLOYMENT.md)
- 自动化结果：22 passed
- 本地入口：`http://localhost:8501`
- 当前环境未配置真实 LLM Key，AI 结果卡会明确显示“演示模式”；配置 `.env` 并重启后自动切换为真实 API。
- 平台未连接真实广告/短信服务；活动执行只做本地状态记录。

## 11. 已知边界

1. 平台是单店铺工作台，尚未实现多租户鉴权与账号隔离。
2. SQLite 与本地上传目录适合同一实例演示；生产需改为受控数据库与对象存储。
3. 活动归因采用商家上传口径，未接入广告平台；无法自动排除自然订单和跨渠道重复归因。
4. 预测是历史统计外推，促销、断货、竞争变化不在模型内。
5. 未配置 LLM API 时，AI 内容由规则模板生成并明确标注，不冒充在线模型。
6. 默认商品营销页为预览，不代表已发布商品页；执行记录不代表真实短信/广告投放。