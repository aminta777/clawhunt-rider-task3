# 招聘工作台（任务 3/5 MVP）前端

React 18 + Vite 5 + Ant Design 5（均为 MIT 协议），仅用 `fetch` 调用后端，无 axios。

三页：我的候选人（掩码列表 + 详情抽屉：AI 建档可改+留痕、资格初筛、对话摘要、确认面试/转人工/标记不合适）、面试日程（日/周视图）、站点与名额管理；全站叠加个人水印（姓名 · 工号 · 日期，取自 `GET /api/v1/me/watermark`）。

## 运行

```bash
cp .env.example .env   # 按需修改 VITE_API_BASE_URL / VITE_STAFF_TOKEN
npm install
npm run dev            # http://localhost:5173
npm run build          # 产物在 dist/
npm run preview        # http://localhost:4173
```

## API

- 后端地址：`VITE_API_BASE_URL`，默认 `http://localhost:8000`（绝对地址，**不走 dev proxy**，
  因此 `vite preview` 与 Docker 镜像同样可用）。
- 每个请求带 `Authorization: Bearer <VITE_STAFF_TOKEN>`（默认 `demo-staff-token`）。

## 隐私规则

- 列表与详情只显示掩码（`138****8000`、`王**`），绝不缓存完整手机号。
- 查看完整号码须在弹窗里填理由，调 `POST /api/v1/vault/detokenize`（mock 保险箱），
  号码只在弹窗内显示一次，关闭即清除。
- 标记不合适不填理由无法提交（前端拦截 + 后端 400 双重校验）。
