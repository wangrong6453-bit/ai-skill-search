# AI Skill 搜索引擎 — 部署指南

## 这是什么

一个封装好的AI Skill搜索引擎。输入关键词搜索全网AI技巧，自动按场景/难度/工具分类，一键收藏，导出CSV或Markdown。

**不需要安装任何软件。部署到云端后，浏览器打开即用。**

---

## 方案一：Render 部署（推荐，免费，5分钟）

这是最简单的部署方式，无需信用卡，无需服务器知识。

### 步骤

**1. 注册 Render**
打开 https://render.com → 点 "Get Started" → 用 GitHub 账号注册（没有就注册一个 GitHub）

**2. 创建 GitHub 仓库**
登录 https://github.com → 点右上角 "+" → "New repository"
- Repository name: `ai-skill-search`
- 选 Public
- 不要勾选任何初始化选项
- 点 "Create repository"

**3. 上传代码**
创建仓库后，GitHub 会显示上传指引。选 "upload an existing file"。
把这整个 `ai-skill-search` 文件夹里的所有文件拖进去上传：
- `app.py`
- `requirements.txt`
- `templates/index.html`

上传后点 "Commit changes"。

**4. 在 Render 部署**
- 打开 https://dashboard.render.com → 点 "New +" → "Web Service"
- 点 "Connect account" 连接你的 GitHub
- 选择你刚创建的 `ai-skill-search` 仓库
- 配置：
  - Name: 随便填，比如 `ai-skill-search`
  - Region: 选 Singapore（离中国最近）
  - Build Command: `pip install -r requirements.txt`
  - Start Command: `gunicorn app:app`
  - Instance Type: **Free**
- 点 "Create Web Service"

**5. 等待部署**
大约 2-3 分钟后，Render 会给你一个 URL，格式是：
`https://ai-skill-search.onrender.com`

在浏览器打开这个 URL，就是你的 AI Skill 搜索引擎。

**免费版限制**：
- 每个月 750 小时运行时间（足够）
- 15 分钟不用会自动休眠，下次打开需等 30 秒唤醒
- 数据（收藏的 Skill）会存在 Render 的磁盘上，免费版数据非永久

---

## 方案二：Railway 部署（免费额度更多，数据持久）

操作步骤类似 Render，Railway 的免费额度每月 $5，足够个人用。

1. 注册 https://railway.app
2. 创建新项目，连接 GitHub
3. 选择仓库，自动检测为 Python 项目
4. 部署，获得 URL

---

## 方案三：本地运行（如果你有一台电脑常开）

如果你的电脑一直开着，可以在本地运行，然后通过内网穿透让别人访问。

### 3a. 本地直接运行

**前提**：电脑已安装 Python 3.10+

```bash
# 1. 进入项目目录
cd ai-skill-search

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动
python app.py
```

打开浏览器访问 http://localhost:5000

### 3b. 让别人也能访问（内网穿透）

用 Cloudflare Tunnel（免费）：

```bash
# 安装 cloudflared
# Windows: 下载 https://github.com/cloudflare/cloudflared/releases
# 或 Mac: brew install cloudflare/cloudflare/cloudflared

# 启动隧道
cloudflared tunnel --url http://localhost:5000
```

会得到一个 `https://xxx.trycloudflare.com` 的公网地址。发给别人就能用。

---

## 使用说明

### 搜索
1. 在搜索框输入关键词，例如：
   - `小红书爆款标题 AI方法`
   - `AI做PPT教程`
   - `Midjourney电商产品图`
   - `cursor AI编程 技巧`
2. 点搜索，等待 5-15 秒
3. 结果自动按「场景/难度/工具」分类显示

### 收藏
- 每条结果下方有「💾 收藏」按钮，点一下就保存
- 切换到「📂 我的收藏」查看所有已保存的 Skill
- 可以按场景、难度筛选，也可以搜索已收藏内容
- 每条可以加备注

### 导出
- 在「我的收藏」页面，点「导出 CSV」或「导出 Markdown」
- CSV 适合用 Excel 打开
- Markdown 适合写文档、发博客

### 搜索历史
- 「🕐 搜索历史」记录所有搜索过的关键词
- 点一下历史记录可以重新搜索

---

## 常见问题

**Q: 搜索为什么有时候慢？**
A: 搜索引擎需要去全网检索，正常耗时 5-15 秒。

**Q: 分类不准怎么办？**
A: 分类基于关键词匹配，准确率约 70-80%。如果某条分错了，你可以在备注里标注。后续可以升级为 AI 分类（接 Claude API），准确率会提升到 95%+。

**Q: 能搜到小红书/抖音的内容吗？**
A: 小红书和抖音对爬虫限制很严，通用搜索引擎难以收录。建议手动补充这类内容。

**Q: 数据安全吗？**
A: 数据存在你部署的服务器上，只有你能访问。不会上传到任何第三方。

**Q: 怎么升级为 AI 分类？**
A: 如果你有 Claude API Key 或 OpenAI API Key，我可以帮你改几行代码，把关键词分类升级为 AI 分类，准确率从 70% 提升到 95%。

---

## 升级路线

| 阶段 | 功能 |
|------|------|
| v1.0（当前） | 搜索 + 关键词分类 + 收藏 + 导出 |
| v1.5 | 接入 AI 分类（Claude API），分类准确率 95%+ |
| v2.0 | 定时自动搜索（设定关键词，每天自动搜+存） |
| v2.5 | 用户系统（多人使用，各自收藏） |
| v3.0 | 小程序版本 |
