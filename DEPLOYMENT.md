# 智增引擎 V2.2.1 部署说明

## 当前演示入口

- 本地：<http://127.0.0.1:8501>（本次性能验收固定使用 8502 端口）
- 当前未配置真实 LLM Key，AI 输出明确显示为演示模式。
- 未提供固定公网域名；对外演示时按下方 Docker / VPS / Streamlit 托管方案部署。

## 1. 本地 / 局域网运行

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

- 本机：`http://localhost:8501`
- 局域网：`http://<本机内网IP>:8501`（需允许防火墙端口）。
- 公开演示前，建议移除/替换真实客户数据，并为应用增加访问控制。

## 2. Docker

```bash
docker build -t growth-engine .
docker run --rm -p 8501:8501 --env-file .env growth-engine
```

容器启动地址为 `0.0.0.0:8501`。`data/uploads` 和 SQLite 可挂载持久卷：

```bash
docker run --rm -p 8501:8501 \
  --env-file .env \
  -v "$(pwd)/data/uploads:/app/data/uploads" \
  -v "$(pwd)/data:/app/data" \
  growth-engine
```

## 3. Streamlit Community Cloud

1. 将项目推送到私有或受控仓库，确保 `.env`、`data/uploads` 和数据库未提交。
2. 在 Streamlit Community Cloud 创建应用，入口选择 `app.py`，Python 版本选择 3.11+。
3. 在 Secrets 中按以下键配置：

```toml
AI_API_KEY = "你的密钥"
AI_BASE_URL = "https://api.openai.com/v1"
AI_MODEL = "gpt-4o-mini"
AI_TIMEOUT = "60"
```

当前代码从环境变量读取；Cloud Secrets 需在启动包装层映射为环境变量，或改用 `st.secrets` 适配层。若团队不便改动，建议使用 Docker/VPS 方案。

## 4. VPS + Nginx + HTTPS

- 使用 `systemd` 或 Docker 让 Streamlit 监听 `127.0.0.1:8501`。
- Nginx 反向代理并开启 WebSocket：

```nginx
server {
    listen 80;
    server_name your-domain.example.com;

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400;
    }
}
```

- 用 Certbot 配置 HTTPS。
- 不建议未经鉴权直接把包含真实经营数据的实例公开到互联网。

## 5. AI Key 管理

- 仅使用环境变量或平台 Secret。
- 不把 Key 写入 `app.py`、README、截图、日志或 SQLite。
- 轮换密钥后重启服务。
- 公开演示站可使用无 Key 的明确演示模式，避免消耗真实额度。

## 6. 数据与持久化

- 上传文件：`data/uploads/`
- SQLite：`data/growth_engine.db`
- 生产环境需要：
  - 将上传目录放在私有持久卷；
  - 配置自动清理和备份；
  - 关闭公开目录索引；
  - 将 SQLite 替换为 PostgreSQL 等并发数据库（如多人同时使用）；
  - 增加登录、店铺租户隔离和权限控制。

## 7. 健康检查

```bash
curl -I http://127.0.0.1:8501
```

返回 HTTP 200 表示服务已启动；业务功能应再按 `TESTING.md` 的手动验收清单逐项确认。

## 8. 公开入口说明

交付时应区分：

- **本地/内网入口**：随当前机器运行，其他网络无法访问。
- **公开入口**：需实际部署到支持 Streamlit/WebSocket 的托管服务；仅在部署成功后提供链接。
- **演示模式**：无 API Key、预设活动结果、商品页预览和执行状态记录均不属于真实外部服务。

未完成公网部署前，不应把 localhost 链接描述为“可公开访问”。