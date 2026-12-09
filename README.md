# yuketang-watcher

监测微信小程序「雨课堂」里的**作业 / 习题 / 讨论**，一有新内容就通过可配置渠道（邮箱 / 钉钉 / Telegram / 自定义 Webhook）通知你。带本地 Web UI，可开关、调频率、设时段、换渠道、看通知历史。

> 本项目为个人学习用途的技术骨架。采集层**配置驱动**，内置「一键浏览器绑定」：在弹窗浏览器里登录一次雨课堂，程序自动识别接口和登录态，无需手动抓包。

## 特性
- **一键绑定雨课堂**（推荐）：点按钮弹出浏览器 → 登录 → 点开作业/习题/讨论 → 自动识别接口、登录态、字段映射并生成配置
- 双进程：Guardian（常驻 Web UI + 进程管理） / Watcher（可开关的业务进程）
- 三类内容全覆盖，SQLite 唯一 ID 去重；频率完全自定义（秒），附 10/30/100s 预设
- 多个自定义时间窗口（含星期）+ 时段预设；渠道可增删，每个渠道独立「发送测试」
- 配置草稿 → 保存并生效，热更新不重启；勿扰总开关、通知历史筛选、运行日志
- 异常指数退避 + 随机抖动，降低风控风险

## 快速开始
```bash
python -m venv .venv
.venv\Scripts\activate    # Windows；macOS/Linux 用 source .venv/bin/activate
pip install -e .
cp .env.example .env
npm install playwright     # 一键绑定需要，若尚未安装
python -m yuketang_watch.guardian
```
浏览器打开 http://127.0.0.1:8765 ，点「打开浏览器开始绑定」，在弹窗里登录雨课堂并分别点开「作业 / 习题 / 讨论」列表，回到页面点「完成绑定并应用」，再点底部「保存并生效」。

> 一键绑定依赖 Chrome（或 Edge）与 Node + Playwright。环境是否就绪在绑定卡片上有实时提示。若自动识别不全，可对照 docs/reverse-engineering.md 手动补填。

## 常用命令
```bash
python -m yuketang_watch.guardian            # 启动 Web UI + 守护
python -m yuketang_watch.watcher             # 单独运行业务进程（调试）
python -m yuketang_watch.guardian --status   # 查看守护状态
pytest -q                                    # 跑测试（Mock，不需真实账号）
```

## 安全
- .env、*.db、token、授权码均已 .gitignore，不会进仓库
- 一键绑定抓包数据存于本地 data/bind_sessions/，同样被 gitignore
- 服务默认只监听 127.0.0.1；如需局域网访问改 HOST=0.0.0.0 并自行做好网络安全

## 文档
- DESIGN.md — 完整设计稿
- docs/one-click-bind.md — 一键绑定说明
- docs/reverse-engineering.md — 手动抓包兜底方案
