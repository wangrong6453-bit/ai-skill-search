"""
AI Skill 搜索引擎 — 封装版
搜索 → 自动分类 → 保存 → 下载导出
三引擎自动切换：DuckDuckGo → Bing → SearXNG，无需任何 API Key
部署到 Render/Railway 后浏览器打开即用
"""

import json
import sqlite3
import time
import csv
import io
import random
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_file
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)

# ── 时区 ──
TZ = timezone(timedelta(hours=8))

# ── 数据库 ──
DB_PATH = Path(__file__).parent / "skills.db"

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS saved_skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            snippet TEXT,
            category TEXT,
            difficulty TEXT,
            tools TEXT,
            source TEXT,
            saved_at TEXT NOT NULL,
            notes TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS search_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            result_count INTEGER,
            searched_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_saved_category ON saved_skills(category);
        CREATE INDEX IF NOT EXISTS idx_saved_difficulty ON saved_skills(difficulty);
    """)
    conn.commit()
    conn.close()

init_db()

# ── 分类引擎（关键词匹配，无需AI API，零成本） ──

CATEGORY_RULES = {
    "职场办公": ["周报", "会议", "PPT", "邮件", "简历", "汇报", "Excel", "word", "文档", "日报", "工作总结", "述职", "打卡", "考勤"],
    "自媒体创作": ["小红书", "抖音", "标题", "文案", "脚本", "公众号", "爆款", "涨粉", "短视频", "直播", "口播", "选题", "封面"],
    "电商运营": ["选品", "产品图", "转化率", "listing", "客服", "亚马逊", "淘宝", "shopee", "跨境", "铺货", "1688", "主图", "详情页", "sku"],
    "编程开发": ["代码", "python", "前端", "API", "调试", "cursor", "copilot", "部署", "github", "程序员", "后端", "组件", "debug"],
    "设计创意": ["海报", "logo", "midjourney", "配色", "UI", "排版", "修图", "插画", "stablediffusion", "dalle", "配色方案", "字体", "品牌设计"],
    "生活效率": ["旅行", "菜谱", "健身", "理财", "阅读", "笔记", "日程", "提醒", "记账", "食谱", "穿搭", "家居"],
    "学习辅助": ["翻译", "总结", "记忆", "考试", "论文", "读书笔记", "知识点", "背单词", "学英语", "网课", "思维导图"],
    "营销推广": ["广告", "投放", "SEO", "sem", "私域", "获客", "裂变", "社群", "引流", "转化", "漏斗", "ROI"],
}

DIFFICULTY_RULES = {
    "入门": ["零基础", "新手", "小白", "一键", "不用", "简单", "免费", "无需", "一分钟", "3步", "秒", "直接"],
    "进阶": ["配置", "参数", "调整", "设置", "模板", "套路", "技巧", "公式"],
    "专业": ["API", "部署", "开发", "代码", "编程", "服务器", "域名", "数据库"],
}

TOOL_KEYWORDS = [
    "ChatGPT", "Claude", "DeepSeek", "豆包", "Kimi", "文心一言", "通义千问",
    "Midjourney", "StableDiffusion", "DALL-E", "即梦", "可灵", "剪映",
    "Cursor", "Copilot", "Bolt", "v0", "Replit",
    "Canva", "Figma", "Notion", "飞书", "钉钉",
    "n8n", "Make", "Zapier", "Dify", "Coze",
    "Perplexity", "天工", "秘塔",
    "HeyGen", "ElevenLabs", "Suno", "Runway", "Pika",
    "Photoshop", "Illustrator", "Premiere",
    "Python", "JavaScript", "React", "Vue",
]

def classify(text: str) -> dict:
    """对文本进行多维度分类，返回 category / difficulty / tools"""
    combined = (text or "").lower()
    orig = text or ""

    # 场景分类
    scores = {}
    for cat, keywords in CATEGORY_RULES.items():
        score = sum(1 for kw in keywords if kw.lower() in combined)
        if score > 0:
            scores[cat] = score
    category = max(scores, key=scores.get) if scores else "其他"

    # 难度
    diff_scores = {}
    for diff, keywords in DIFFICULTY_RULES.items():
        score = sum(1 for kw in keywords if kw.lower() in combined)
        if score > 0:
            diff_scores[diff] = score
    difficulty = max(diff_scores, key=diff_scores.get) if diff_scores else "进阶"

    # 工具
    tools = []
    for tool in TOOL_KEYWORDS:
        if tool.lower() in combined:
            tools.append(tool)

    return {"category": category, "difficulty": difficulty, "tools": tools[:5]}


# ── 搜索引擎（三层备用，无需 API Key） ──

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
]


def _search_duckduckgo_html(query: str, max_results: int) -> list:
    """直接请求 DuckDuckGo HTML 版，不走 API，不会被封"""
    url = "https://html.duckduckgo.com/html/"
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Content-Type": "application/x-www-form-urlencoded",
    }
    try:
        resp = requests.post(url, data={"q": query}, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select(".result")[:max_results]:
            title_el = item.select_one(".result__title a")
            snippet_el = item.select_one(".result__snippet")
            if title_el:
                href = title_el.get("href", "")
                # DuckDuckGo 用重定向链接，从 uddg 参数中提取真实 URL
                if "uddg=" in href:
                    parsed = urllib.parse.urlparse(href)
                    qs = urllib.parse.parse_qs(parsed.query)
                    href = qs.get("uddg", [href])[0]
                results.append({
                    "title": title_el.get_text(strip=True),
                    "href": href,
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                })
        return results
    except Exception:
        return []


def _search_bing(query: str, max_results: int) -> list:
    """Bing 搜索备用"""
    url = "https://www.bing.com/search"
    headers = {"User-Agent": random.choice(USER_AGENTS)}
    try:
        resp = requests.get(url, params={"q": query}, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select("li.b_algo")[:max_results]:
            title_el = item.select_one("h2 a")
            snippet_el = item.select_one(".b_caption p")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "href": title_el.get("href", ""),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                })
        return results
    except Exception:
        return []


def _search_google(query: str, max_results: int) -> list:
    """Google 搜索备用"""
    url = "https://www.google.com/search"
    headers = {"User-Agent": random.choice(USER_AGENTS)}
    try:
        resp = requests.get(url, params={"q": query, "hl": "zh-CN"}, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select("div.g")[:max_results]:
            title_el = item.select_one("h3")
            link_el = item.select_one("a")
            snippet_els = item.select("div.VwiC3b span, span.aCOpRe span")
            snippet = ""
            for s in snippet_els:
                text = s.get_text(strip=True)
                if len(text) > 20:
                    snippet = text
                    break
            if title_el and link_el:
                href = link_el.get("href", "")
                if href.startswith("/url?q="):
                    href = href.split("/url?q=")[1].split("&")[0]
                    href = urllib.parse.unquote(href)
                results.append({
                    "title": title_el.get_text(strip=True),
                    "href": href,
                    "snippet": snippet,
                })
        return results
    except Exception:
        return []


def do_search(query: str, max_results: int = 15) -> list:
    """三引擎依次尝试，哪个先返回结果用哪个"""
    engines = [
        ("DuckDuckGo", lambda: _search_duckduckgo_html(query, max_results)),
        ("Bing", lambda: _search_bing(query, max_results)),
        ("Google", lambda: _search_google(query, max_results)),
    ]
    for name, fn in engines:
        try:
            results = fn()
            if results:
                print(f"[搜索] {name} 返回 {len(results)} 条")
                return results
        except Exception as e:
            print(f"[搜索] {name} 失败: {e}")
            continue
    return []


# ── 搜索 API ──

@app.route("/api/search", methods=["POST"])
def search():
    data = request.get_json()
    query = (data.get("query") or "").strip()
    max_results = min(data.get("max_results", 15), 30)

    if not query:
        return jsonify({"error": "请输入搜索关键词"}), 400

    full_query = f"{query} AI教程 AI技巧"

    raw_results = do_search(full_query, max_results)
    if not raw_results:
        return jsonify({"error": "所有搜索引擎均无响应，请稍后重试"}), 500

    results = []
    for r in raw_results:
        title = r.get("title", "")
        snippet = r.get("snippet", "")
        href = r.get("href", "")
        combined = f"{title} {snippet}"
        meta = classify(combined)

        results.append({
            "title": title,
            "url": href,
            "snippet": snippet[:300] if snippet else "",
            "category": meta["category"],
            "difficulty": meta["difficulty"],
            "tools": meta["tools"],
            "source": _extract_domain(href),
        })

    conn = get_db()
    conn.execute(
        "INSERT INTO search_history (query, result_count, searched_at) VALUES (?, ?, ?)",
        (query, len(results), datetime.now(TZ).isoformat())
    )
    conn.commit()
    conn.close()

    return jsonify({"query": query, "count": len(results), "results": results})


def _extract_domain(url: str) -> str:
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.netloc.replace("www.", "")
    except Exception:
        return url


# ── 保存 / 取消保存 ──

@app.route("/api/save", methods=["POST"])
def save():
    data = request.get_json()
    title = data.get("title", "")
    url = data.get("url", "")
    snippet = data.get("snippet", "")
    category = data.get("category", "其他")
    difficulty = data.get("difficulty", "进阶")
    tools = json.dumps(data.get("tools", []), ensure_ascii=False)
    source = data.get("source", "")
    notes = data.get("notes", "")

    if not title or not url:
        return jsonify({"error": "title 和 url 不能为空"}), 400

    conn = get_db()
    # 检查是否已保存（按 URL 去重）
    existing = conn.execute("SELECT id FROM saved_skills WHERE url = ?", (url,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"status": "duplicate", "message": "已保存过"}), 200

    conn.execute(
        """INSERT INTO saved_skills (title, url, snippet, category, difficulty, tools, source, saved_at, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (title, url, snippet, category, difficulty, tools, source,
         datetime.now(TZ).isoformat(), notes)
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "message": "保存成功"})


@app.route("/api/unsave", methods=["POST"])
def unsave():
    data = request.get_json()
    skill_id = data.get("id")
    url = data.get("url")
    conn = get_db()
    if skill_id:
        conn.execute("DELETE FROM saved_skills WHERE id = ?", (skill_id,))
    elif url:
        conn.execute("DELETE FROM saved_skills WHERE url = ?", (url,))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


# ── 已保存列表 ──

@app.route("/api/saved", methods=["GET"])
def saved_list():
    category = request.args.get("category", "")
    difficulty = request.args.get("difficulty", "")
    search_term = request.args.get("search", "")
    page = int(request.args.get("page", 1))
    per_page = 50

    conn = get_db()
    where = []
    params = []

    if category:
        where.append("category = ?")
        params.append(category)
    if difficulty:
        where.append("difficulty = ?")
        params.append(difficulty)
    if search_term:
        where.append("(title LIKE ? OR snippet LIKE ?)")
        params.extend([f"%{search_term}%", f"%{search_term}%"])

    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    # 总数
    total = conn.execute(f"SELECT COUNT(*) FROM saved_skills {where_clause}", params).fetchone()[0]

    # 分页
    offset = (page - 1) * per_page
    rows = conn.execute(
        f"SELECT * FROM saved_skills {where_clause} ORDER BY saved_at DESC LIMIT ? OFFSET ?",
        params + [per_page, offset]
    ).fetchall()

    results = []
    for row in rows:
        results.append({
            "id": row["id"],
            "title": row["title"],
            "url": row["url"],
            "snippet": row["snippet"],
            "category": row["category"],
            "difficulty": row["difficulty"],
            "tools": json.loads(row["tools"]) if row["tools"] else [],
            "source": row["source"],
            "saved_at": row["saved_at"],
            "notes": row["notes"],
        })

    # 分类统计
    stats = {}
    stat_rows = conn.execute(
        "SELECT category, COUNT(*) as cnt FROM saved_skills GROUP BY category ORDER BY cnt DESC"
    ).fetchall()
    for sr in stat_rows:
        stats[sr["category"]] = sr["cnt"]

    conn.close()
    return jsonify({
        "total": total,
        "page": page,
        "per_page": per_page,
        "results": results,
        "stats": stats,
    })


# ── 导出 ──

@app.route("/api/export", methods=["GET"])
def export_data():
    fmt = request.args.get("format", "csv")
    conn = get_db()
    rows = conn.execute("SELECT * FROM saved_skills ORDER BY category, difficulty, saved_at DESC").fetchall()
    conn.close()

    if fmt == "markdown":
        output = io.StringIO()
        output.write("# AI Skill 收藏库\n\n")
        output.write(f"导出时间：{datetime.now(TZ).strftime('%Y-%m-%d %H:%M')}\n\n")
        output.write("---\n\n")

        current_cat = None
        for row in rows:
            cat = row["category"]
            if cat != current_cat:
                current_cat = cat
                output.write(f"## {cat}\n\n")
            tools = json.loads(row["tools"]) if row["tools"] else []
            tools_str = "、".join(tools) if tools else "无"
            output.write(f"### {row['title']}\n\n")
            output.write(f"- **难度**：{row['difficulty']}\n")
            output.write(f"- **工具**：{tools_str}\n")
            output.write(f"- **来源**：{row['source']}\n")
            output.write(f"- **链接**：[{row['url']}]({row['url']})\n")
            if row['snippet']:
                output.write(f"- **摘要**：{row['snippet'][:200]}\n")
            output.write("\n")

        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8")),
            mimetype="text/markdown; charset=utf-8",
            as_attachment=True,
            download_name=f"ai-skills-{datetime.now(TZ).strftime('%Y%m%d')}.md"
        )
    else:
        # CSV
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["标题", "链接", "摘要", "场景分类", "难度", "工具", "来源", "保存时间", "备注"])
        for row in rows:
            tools = json.loads(row["tools"]) if row["tools"] else []
            writer.writerow([
                row["title"], row["url"], row["snippet"],
                row["category"], row["difficulty"],
                "、".join(tools), row["source"],
                row["saved_at"], row["notes"]
            ])
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8-sig")),
            mimetype="text/csv; charset=utf-8-sig",
            as_attachment=True,
            download_name=f"ai-skills-{datetime.now(TZ).strftime('%Y%m%d')}.csv"
        )


# ── 搜索历史 ──

@app.route("/api/history", methods=["GET"])
def history():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM search_history ORDER BY searched_at DESC LIMIT 50"
    ).fetchall()
    conn.close()
    return jsonify([{
        "id": r["id"],
        "query": r["query"],
        "result_count": r["result_count"],
        "searched_at": r["searched_at"],
    } for r in rows])


# ── 更新备注 ──

@app.route("/api/notes", methods=["POST"])
def update_notes():
    data = request.get_json()
    skill_id = data.get("id")
    notes = data.get("notes", "")
    conn = get_db()
    conn.execute("UPDATE saved_skills SET notes = ? WHERE id = ?", (notes, skill_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


# ── 首页 ──

@app.route("/")
def index():
    return render_template("index.html")


# ── 健康检查 ──

@app.route("/health")
def health():
    conn = get_db()
    saved_count = conn.execute("SELECT COUNT(*) FROM saved_skills").fetchone()[0]
    conn.close()
    return jsonify({"status": "ok", "saved_count": saved_count})


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
