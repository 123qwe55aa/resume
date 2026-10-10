# 主首页内容管理：部署与回滚

本文件保留迁移设计与部署准备步骤。实际已部署方式及回滚命令以 [服务器部署记录](42-服务器部署记录.md) 为准。

## 确认的范围

FastAPI + Jinja2 + SQLite；单管理员管理主首页现有文案与两个简历下载链接。98 个双语字段包含原有字典和此前未绑定字典的页脚标签；联系人链接和备案目标仍固定。支持草稿、会话内预览、发布历史与版本恢复。不能新增/删除/排序项目，不上传文件、不管理其他页面，不增加留言或统计。

原 `index.html` 保留为迁移基线，不再由 webapp 当作运行时内容来源；原页面 CSS、视频、滚动、语言切换保留在 `app/static/site.*`。`index-trade.html` 原样提供。`stl/` 通过同源静态服务原样提供，包含 vendor 与模型下载。

## 迁移口径

- 导入使用原 translations 字典中 zh/en 的内容；HTML 默认值差异不自动改写原基线。
- `footer.title` 特例：原打字动画覆盖字典，实际显示“在线等，欢迎联系” / “Online now — reach out”。初始数据保留该显示结果，动画改为读数据库文案。
- 页脚未翻译的标签新增独立 key；仅新增必要英文标签，不重写简历经历。
- `statement` 等字典中已有但无页面绑定的 key 也保留，不自动新增页面位置。
- 英文 `work.shenzhenenergy.body` 保留原 `<strong>` / `<br>`；服务端仅允许这两个标签，不允许属性。
- 下载地址与正整数版本号分开存储，输出合成 `?v=<n>`。仅允许现有 CDN `/general/` 下的 HTTPS PPTX 链接，不读 COS 凭据，不执行上传。
- 初次启动导入 seed；后续启动绝不覆盖数据库编辑。`scripts/import_content.py` 仅重新生成源码里的初始 seed/模板，不能同步现有数据库。不要在已编辑部署上用它“重置内容”。

## Coolify 部署准备（须另获授权）

1. 只读复核服务器内存/磁盘、现有应用配置、原分支提交、STL 路由及 CDN TLS 状态。交接记录中的版本、UUID、证书状态都是快照。
2. 记录原静态应用的 FQDN、build_pack、端口、环境变量与 Custom Nginx Configuration。保留旧应用和其配置，不编辑 Coolify 内部数据库。
3. 在 Coolify UI 新建应用，来源是此分支（推送也需按用户要求执行），build_pack 选 `dockerfile`，Dockerfile 路径 `/Dockerfile`，内部端口 `8000`，健康路径 `/healthz`。
4. 配置 `ADMIN_PASSWORD_HASH`（PBKDF2 编码，不是明文密码）、`COOKIE_SECURE=1`、`ALLOWED_HOSTS=tobyleons.xyz,127.0.0.1,localhost`、`DATABASE_PATH=/data/site.sqlite3`。配置持久存储挂载 `/data`，可写所有者 UID/GID 10001。Coolify 中直接填哈希，不加 shell 引号。
5. 若采用 Compose，`.env` 的哈希值必须用单引号包裹，防止 `$` 被 Compose 插值；本地 setup 脚本已处理。
6. 先在获授权的测试入口验收，再将主站域名路由从旧应用切到新应用。临时域名或新增 DNS 必须用户处理或另行确认；避免两个应用同时绑定同一域名。
7. 正常 TLS 校验下读回首页、两个语言内容、后台登录、`/stl/`、模型及 PPTX 下载。`git push` 本身不等于部署，这套环境需要手动触发。

影响面：主站动态页面和管理员入口，数据库在独立持久卷。COS、DNS、证书、Coolify 自身实例、ntfy/bark 不属于本次变更。

镜像构建时安装依赖；启动阶段不下载包、不依赖 Mac 代理。使用 Python slim 镜像避开原 static 镜像已记录的 Alpine entrypoint 问题；仍需实测 VPS 的构建出网。

`--no-proxy-headers` 避免无条件信任访客伪造的转发地址。默认登录限流按连接 IP 计；反代下可能全站共享限额。如需真实客户端 IP，先核实并仅信任实际反代的地址，不能直接信任任意 X-Forwarded-For。

## 备份与恢复

本地示例：

```sh
.venv/bin/python scripts/backup.py backup storage/site.sqlite3 /备份目录/site-YYYYMMDD.sqlite3
# 先停止应用；恢复到一个不存在的新文件，不覆盖当前数据库
.venv/bin/python scripts/backup.py restore /备份目录/site-YYYYMMDD.sqlite3 storage/restored.sqlite3
```

备份使用 SQLite backup API，可以在运行中获得一致快照，不直接复制 WAL 数据库。备份包含草稿、公开版本历史等私人数据，请存放在访问受限的目录。恢复验证完整性并清除管理员会话。

生产备份：获授权后在应用容器中使用同一 backup 脚本（或等价 SQLite backup API），备份路径独立于数据库；本地脚本默认不在运行镜像里，运维可通过 `docker cp` 临时放入或直接执行 Python backup。恢复时停止应用、保留原数据库及 WAL/SHM、写入恢复文件、检查 UID/GID，然后启动，验证健康、文案和登录。

不要使用 `docker compose down -v`：会删除持久数据卷。

## 回滚

- **仅内容错误：** 在后台恢复旧发布版本；这是一次新的发布，会同时替换草稿。
- **应用错误：** 先保留新数据库和备份，再把主域名路由恢复给旧静态应用。确认首页、`/stl/` 及下载链接读回正常；新应用数据不删除。
- **新数据库错误：** 停止新应用，将备份恢复到新文件，按上面流程检查后再切换。旧静态站不依赖该数据库。

旧静态站回滚后显示旧源码文案，不会自动包含后台的新编辑。需要时从数据库导出版本内容再人工合并。

## 外部阻塞与限制

交接包记载 CDN 证书于 2026-10-03 到期，本实现没有修改或重新实测证书。下载、视频、博客的线上成功验收必须在证书恢复后使用正常 TLS 校验。`?v=` 不能修复 TLS。

单 SQLite 实例适合当前单管理员用途；本版不支持多副本写同一文件、账号角色或并发内容合并。过期会话与失败登录记录会在登录时清理；发布历史不自动删除。
