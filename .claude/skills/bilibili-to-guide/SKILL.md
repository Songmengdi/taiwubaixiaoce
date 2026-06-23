---
name: bilibili-to-guide
description: Extract subtitles from B站 (Bilibili) game guide videos and convert them into structured 玩家攻略 markdown files. Cross-reference with 百晓册 encyclopedia to correct terminology and mechanics. Use when user shares a B站 video URL and asks to extract/convert it into a guide, or mentions "提取字幕", "转为攻略", "沉淀攻略", "bilibili video guide". Handles both single-part and multi-part (分P) videos with AI-generated subtitles.
---

# B站视频转攻略

## 核心流程

### 1. 获取视频信息

```bash
opencli bilibili video "<url或bvid>" -f yaml    # 标题/UP主/时长/分P数
opencli bilibili video "<url或bvid>" -f json    # JSON格式含分P详情
```

### 2. 提取字幕

#### 单P视频（或确认只有1P）

```bash
opencli bilibili subtitle "<url>" -f plain 2>&1 | grep "^content:" | sed 's/^content: //' > temp.txt
```

#### 多P视频（分P合集）

⚠️ **`opencli bilibili subtitle` 不支持分P切换** — `?p=` 参数无效，始终只返回第一P字幕。

多P视频必须使用 **WBI 签名 + 浏览器登录态 API** 方法。完整技术细节见 [REFERENCE.md](REFERENCE.md#多p视频字幕提取)。

操作步骤：

1. **获取分P列表**（cid）：`curl -s "https://api.bilibili.com/x/web-interface/view?bvid=<bvid>" | python -c "..."`  提取每个分P的 page、cid、part（标题）、duration

2. **运行辅助脚本**生成 WBI 签名 URL：`python scripts/fetch_multi_part_subs.py <bvid>`

3. **打开浏览器会话**并逐批 fetch 字幕 URL：
   ```bash
   opencli browser subs open "https://www.bilibili.com/video/<bvid>?p=2"
   opencli browser subs eval "<脚本输出的JS>"
   ```
   浏览器必须打开**任意一个分P页面**以建立登录态（cookie），否则 B站 WBI API 返回 `need_login_subtitle: true` 且空字幕。

4. **下载字幕 JSON**：将 eval 返回的字幕 URL（含 auth_key）喂给 curl 下载，解析 `body[].content` 为纯文本。

5. **重复**步骤 3-4 直到所有分P字幕下载完成（每批 5P，避免 JS 过长）。

#### 辅助脚本

`scripts/fetch_multi_part_subs.py` — 输入 bvid，输出：
- 所有分P的 WBI 签名 URL（写入 `wbi_urls.json`）
- 浏览器 eval 用的批量 fetch JS 代码（分批输出）

### 3. 分析内容

读字幕，识别攻略主题，对照已有攻略判断重复度：
- `Grep: pattern="关键词" path="玩家攻略"` 查已有内容
- 新主题 → 创建新文件；补充 → 更新已有文件

### 4. 术语纠正（必须）

**每引用一个游戏术语，都要用百晓册验证：**
```bash
Grep: pattern="^# .*关键词" glob="**/*.md"
```
对照 `玩家攻略/术语对照表.md` 中的高频错误：
- 王宫→王公 | 蛰灵→蛰龄 | 牙前→牙钳 | 遮饰→蛰室
- 看诊试药→看诊施药 | 朱会宝号→诸会宝号
- 进院→禁院 | 恩人布施→施仁布泽 | 伏牛帮→服牛帮
- 真元阁→争妍阁 | 验堂→宴堂 | 灶王玄顶→灶王玄鼎

### 5. 事实核查（必须）

**每写入一条数值/公式/机制，先查百晓册确认：**
- 有百科条目支撑 → 写入并注明来源
- 百科无对应 → 以 `⚠️ 视频经验，百科未收录` 标注
- 百科矛盾 → 以百科为准，标注视频旧版差异

### 6. 添加引用与更新索引

- 每篇攻略末尾添加 `## 百晓册参考` 节，链接到具体百科条目
- 更新 `玩家攻略/README.md` 目录表
- 更新 `CLAUDE.md` 攻略速查表和文件数

## 旧版视频处理

1. 用百晓册验证每个核心机制是否仍有效
2. 已变更的 → 说明"旧版X，当前为Y"
3. 已移除的 → 标注 ⚠️ 并跳过
4. 特定功法名、具体数值优先以百科为准
