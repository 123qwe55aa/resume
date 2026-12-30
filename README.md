# Resume content webapp

本地实现分支：`codex/resume-content-admin`。主首页现有文案与下载链接管理，FastAPI + Jinja2 + SQLite。已部署生产，详见下方服务器部署记录；原静态页面仍作为迁移基线保留，`stl/` 与 `index-trade.html` 原样提供。

## 本地启动

Python 3.9 或以上（Docker 使用 3.13）。首次准备：

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/setup_local.py
```

setup 会交互读取并确认至少 12 位管理员密码，写入权限为 600 的本地 `.env`；文件不入库，密码不打印，配置保存密码哈希。随后一条命令运行：

```sh
.venv/bin/python scripts/run.py
```

首页：http://127.0.0.1:8770/ · 后台：http://127.0.0.1:8770/admin

首次启动导入初始数据；数据库位于 `storage/site.sqlite3`。保存草稿不改变公开首页，预览仅管理员可见；发布和恢复版本会立即改变本地首页。双语一同保存、发布，不自动翻译。语言选择仍记在 `resume-locale`。

支持固定字段文字编辑和两个 PPTX 链接，不支持新增卡片或上传文件。修改联系显示文字不会修改固定的 mailto/GitHub/备案目标。富文本仅允许 `strong` 和 `br`，普通字段作为文字显示。每个草稿操作校验修订号，避免多标签页互相覆盖。

首页只向访客输出模板实际使用的字段；已停用的条目仍保留在数据库和后台。界面固定文案（菜单、对话框等）在 `app/content.py` 的 `UI` 中，不进入 schema，避免旧版本内容无法恢复。项目正文按句子、分号或换行自动显示为要点。

首屏下载按钮直接使用后台「下载链接」里配置的文件：配置为 `.pdf` 时显示「下载 PDF 简历」，否则显示「下载简历」。

首次启动新版本时会一次性替换三处未改动过的英文默认文案（`app/db.py` 的 `COPY_CHANGES`），并生成历史版本 `Copy polish`；旧版本可在后台恢复。

## 环境变量

`.env.example` 仅为占位符，不可用作凭据。

| 变量 | 说明 |
|---|---|
| `ADMIN_PASSWORD_HASH` | 必填；setup 生成 PBKDF2 编码。修改后下次启动清除旧会话 |
| `DATABASE_PATH` | 本地 `storage/site.sqlite3`；Docker `/data/site.sqlite3` |
| `COOKIE_SECURE` | 本地 HTTP 为 `0`；生产 HTTPS 必须 `1` |
| `ALLOWED_HOSTS` | 逗号分隔显式域名；生产包括主域名与健康检查 localhost |
| `PORT` | 本地默认 `8770`；容器端口固定 `8000` |

生产使用 Coolify 注入环境变量，不使用本地配置。凭据不放在代码、聊天或日志；`.env` 不提交，不静态提供。会话 Cookie 为 HttpOnly、SameSite=Strict，有效期 8 小时，写入操作要求 CSRF token。每连接 IP 五分钟内最多 10 次失败登录；没有匿名写入接口。

## 可重跑检查

```sh
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
node --test tests/*.test.mjs
node --check app/static/admin.js
node --check app/static/site.js
.venv/bin/python scripts/check_site.py http://127.0.0.1:8770
```

Python 检查均使用临时数据库，不改正式内容；HTTP 自检只读。STL 原有检查保持不变。

## Docker 与部署

配置凭据后 `docker compose up --build`；本地 Compose 通过 `127.0.0.1:8770` 访问，HTTP 演示需 `COOKIE_SECURE=0`。持久卷 `resume-data` 保存内容，容器重建不会覆盖编辑。

详见 [部署、迁移口径、备份与回滚](docs/40-Webapp部署与回滚.md)。生产部署需要另获明确授权，不能直接修改现有 Coolify static 应用。CDN 证书问题需独立解决，版本号不能修复证书。

技术参考：[FastAPI 模板](https://fastapi.tiangolo.com/advanced/templates/)。

---

## 已部署的服务

主站 https://tobyleons.xyz / 后台 https://tobyleons.xyz/admin；健身站 https://fitness.tobyleons.xyz。服务器使用 /opt/toby-webapps 中的 Docker Compose 和独立 Traefik 动态路由，原 Coolify 静态应用保留供回滚。详见 [服务器部署记录](docs/42-服务器部署记录.md)。

## 原静态站与 STL 说明

# Personal website

Coolify serves the `cdn` branch as a static website at https://tobyleons.xyz.

## STL viewer

`/stl/` loads up to two local ASCII or binary STL files (100 MB each). Files stay in the browser. Side-by-side display preserves scale and recenters the models; overlay display preserves the original coordinates. STL has no unit metadata: use the same export unit for both models.

Three.js 0.180.0 and its STLLoader / OrbitControls addons are vendored in `stl/vendor/`, with their MIT license. No external runtime CDN or package installation is required for deployment.

Run locally: `python3 -m http.server 8765`

Run checks: `node --test tests/*.test.mjs`

Deployment is triggered through Coolify after pushing `cdn`; this application has no push webhook. Previous version before the STL viewer: `e6cc92bce1ca2064da4fcf05faf014240f61c18e`.

Public Lekiwi models are published under `https://cdn.tobyleons.xyz/models/lekiwi/`. The viewer uses identical copies in `stl/models/` because the CDN has no Access-Control-Allow-Origin header and the available key cannot read bucket CORS settings (403). The files remain publicly available on the CDN. Download links in the viewer use same-origin copies with the HTML download attribute to reliably save files in the browser.
