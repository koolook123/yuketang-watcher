# 一键浏览器绑定（推荐路径）

## 工作原理
点 Web UI 的「打开浏览器开始绑定」后：
1. 后端启动有头 Chrome（Playwright），打开你填的雨课堂网址。
2. 抓包引擎监听该浏览器所有 XHR / fetch 请求与响应。
3. 你在弹窗里登录、点开「作业 / 习题 / 讨论」列表。
4. 程序按 URL 关键字 + 响应 JSON 结构自动识别三类接口、登录态（Authorization/token/Cookie）、字段映射、列表路径。
5. 回到页面点「刷新识别结果」核对，点「完成绑定并应用」写入配置。

登录只发生在弹出的浏览器里，token 保存在本地 data/（已 gitignore），不上传。

## 环境要求
- Chrome 或 Edge；Node.js + npm install playwright
- 页面绑定卡片实时显示环境是否就绪，未就绪按钮禁用

## 识别不全怎么办
- 确保三类列表真正点开并加载出内容（不是停在课程首页）。
- 有些平台登录态在 Cookie 而非 Authorization，会提示「登录态未识别」，但接口识别不受影响，可手动补 Token。
- 点开「看到 N 个候选请求」逐条核对；自动选错接口就用下方「鉴权与接口」手动改路径。
- 完全失败用 reverse-engineering.md 的 mitmproxy 手动方案。

## 调试端点
| 方法 | 路径 | 作用 |
|---|---|---|
| GET | /api/bind/env | 检查 Chrome / Playwright 环境 |
| POST | /api/bind/start | 启动会话 {url, timeout_ms} |
| GET | /api/bind/status/{sid} | 会话状态 + 请求预览 |
| GET | /api/bind/analyze/{sid} | 分析出接口/字段/登录态草案 |
| POST | /api/bind/stop/{sid} | 关闭浏览器会话 |
| POST | /api/bind/apply/{sid} | 写入生效配置 |
| GET | /api/bind/sessions | 历史会话列表 |
