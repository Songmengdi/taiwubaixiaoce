# B站字幕转攻略 — 参考手册

## 多P视频字幕提取

### 问题背景

`opencli bilibili subtitle` 使用浏览器打开视频页、加载播放器、提取字幕轨道。但 B站 多P视频使用客户端 JS 切换分P，`?p=N` URL 参数对 opencli 无效——它始终加载第一P。

而 B站 AI 字幕通过 WBI 签名 API 返回（非公开上传字幕），且**需要登录态**才能访问（`need_login_subtitle: true` 时空返回）。

### 原理

```
B站 API (nav) → WBI 密钥 (img_key, sub_key)
         ↓
MD5 签名 → x/player/wbi/v2?bvid=&cid=&wts=&w_rid=
         ↓ (需要浏览器 Cookie / 登录态)
返回 subtitle_url (含 auth_key)
         ↓
curl 下载字幕 JSON → 解析 body[].content → 纯文本
```

### 步骤详解

#### Step 1: 获取分P列表

```bash
curl -s "https://api.bilibili.com/x/web-interface/view?bvid=<BVID>" | python -c "
import sys, json
d = json.load(sys.stdin)
pages = d['data']['pages']
for p in pages:
    print(f'{p[\"page\"]}|{p[\"cid\"]}|{p[\"part\"]}|{p[\"duration\"]}')
"
```

输出格式：`P#|cid|标题|时长(秒)`

#### Step 2: 获取 WBI 密钥

WBI 密钥从 nav 端点获取（无需登录）：

```python
import json, urllib.request
nav = json.loads(urllib.request.urlopen(urllib.request.Request(
    'https://api.bilibili.com/x/web-interface/nav',
    headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.bilibili.com/'}
)).read())
wbi = nav['data']['wbi_img']
img_key = wbi['img_url'].split('/')[-1].split('.')[0]
sub_key = wbi['sub_url'].split('/')[-1].split('.')[0]
mix_key = img_key[:16] + sub_key[:16]  # 各取前16字符拼接
```

⚠️ `wbi/index` 端点已失效（404），必须用 `nav` 端点。

#### Step 3: WBI 签名

```python
import hashlib, time, urllib.parse

wts = int(time.time())
params = {'bvid': BVID, 'cid': CID, 'wts': wts}
sorted_query = urllib.parse.urlencode(sorted(params.items()))
w_rid = hashlib.md5((sorted_query + mix_key).encode()).hexdigest()

api_url = f'https://api.bilibili.com/x/player/wbi/v2?{sorted_query}&w_rid={w_rid}'
```

#### Step 4: 浏览器登录态 fetch

**这是关键步骤**。curl/Python 直接调用 API 会返回空字幕（`need_login_subtitle: true`），必须在 opencli 浏览器会话中 fetch：

```bash
# 先打开任意一个分P页面建立登录态
opencli browser subs open "https://www.bilibili.com/video/<BVID>?p=2"

# 用 eval 执行 JS fetch（浏览器自动携带 Cookie）
opencli browser subs eval "
(async function() {
    var resp = await fetch('<WBI_SIGNED_URL>', {credentials: 'include'});
    var data = await resp.json();
    var sub = data.data.subtitle.subtitles[0];
    return JSON.stringify({url: sub.subtitle_url, lan: sub.lan});
})()
"
```

返回示例：
```json
{"url": "//aisubtitle.hdslb.com/bfs/ai_subtitle/prod/<aid><cid><hash>?auth_key=<ts>-<sig>-0-<sig2>", "lan": "ai-zh"}
```

#### Step 5: 批量获取（每批 5P）

单次 eval 可并发 fetch 多个 API（用 `Promise.all`）。建议每批 5P，避免 JS 过长：

```bash
opencli browser subs eval "
Promise.all([
  fetch('<P1_WBI_URL>', {credentials:'include'}).then(r=>r.json()).then(d=>({p:1,url:d.data.subtitle.subtitles[0]?.subtitle_url})),
  fetch('<P2_WBI_URL>', {credentials:'include'}).then(r=>r.json()).then(d=>({p:2,url:d.data.subtitle.subtitles[0]?.subtitle_url})),
  ...
]).then(r=>JSON.stringify(r))
"
```

#### Step 6: 下载字幕 JSON

字幕 URL 带 auth_key 可被 curl 直接下载（auth_key 有时效性，尽快下载）：

```bash
curl -s "https:<SUBTITLE_URL>" | python -c "
import sys, json
data = json.load(sys.stdin)
for item in data['body']:
    print(item['content'])
" > p02.txt
```

#### Step 7: 清理

```bash
opencli browser subs close
```

### 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| 所有 P 返回相同字幕 | opencli 始终加载 P1 | 使用 WBI+浏览器方法 |
| API 返回空字幕 | 未登录（need_login_subtitle=true） | 通过浏览器 eval fetch |
| wbi/index 404 | 端点已废弃 | 改用 nav 端点获取密钥 |
| JS eval 报 syntax error | 含 `return` 在顶层 | 用 IIFE 包裹：`(function(){...})()` |
| 字幕 URL 403 | auth_key 过期 | 重新获取（约 10 分钟有效期） |

## 文件命名规范

攻略文件放在 `玩家攻略/` 下，扁平结构无子目录：
- 命名: `<主题>.md`，简明描述内容
- 每个文件中必须有: 来源标注(BV号+UP主)、百晓册参考节

## 术语纠正速查表

| 视频俗名 | 百科正式名 | 验证路径 |
|---------|-----------|---------|
| 王宫 | **王公** | `游历/志向/王公/` |
| 蛰灵 | **蛰龄** | `游历/促织/促织属性/` |
| 牙前 | **牙钳** | `游历/促织/促织属性/` |
| 遮饰/遮翅 | **蛰室** | `产业/特殊建筑/太吾村/` |
| 看诊试药 | **看诊施药** | `游历/志向/大夫/` |
| 朱会宝号 | **诸会宝号** | `游历/志向/富商/` |
| 进院库房 | **禁院库房** | `世界/势力/库房/` |
| 恩人布施 | **施仁布泽** | `世界/势力/库房/` |
| 真元阁 | **争妍阁** | `产业/产业/建筑/` |
| 验堂 | **宴堂** | `产业/特殊建筑/宴堂/` |
| 灶王玄顶 | **灶王玄鼎** | `产业/产业/建筑/` |
| 伏牛帮 | **服牛帮** | `世界/商会/商会/` |
| 水火不厌炭 | **水火无烟炭** | `词条/杂物/` |
| 格式塔 | **隔世塔** | `产业/产业/建筑/` |
| 凌云街 | **凌云阶** | `产业/产业/建筑/` |
| 护种 | **护冢** | `产业/太吾村民/` |
| 手心 | **守心** | 玄女相关 |
| 梅花针 | **绣花针** | `游历/促织/促织/` |
| 九世轮回 | ✓ 正确 | `人物/人物信息/轮回/` |
| 了悟轮回 | ✓ 正确 | `游历/志向/高僧/`（不同于九世轮回） |

## 常见需要验证的数值类型

对于视频中提到的任何数值，搜索百晓册确认：
- 威望/银钱消耗 → 查 `产业/特殊建筑/太吾村/`、相关志向页
- 战斗数值 → 查 `战斗/` 下对应条目
- 促织属性 → 查 `游历/促织/促织/` 表格
- 建筑效果 → 查 `产业/产业/建筑/` 表格
- 名誉等级 → 查 `人物/人物信息/名誉/`

## 百晓册相对路径参考

攻略文件在 `玩家攻略/` 下，引用百科用 `../` 前缀：
```
../游历/志向/志向/游历-志向-志向.md
../游历/促织/促织/游历-促织-促织.md
../世界/势力/库房/世界-势力-库房.md
../人物/人物信息/名誉/人物-人物信息-名誉.md
../战斗/标记与状态/战败标记/战斗-标记与状态-战败标记.md
../产业/产业/建筑/产业-产业-建筑.md
../修习/武学/运功/修习-武学-运功.md
../修习/内力/内力/修习-内力-内力.md
```

路径格式：`../<顶层>/<二级>/<三级>/<顶层>-<二级>-<三级>.md`

## 已有攻略主题速查

避免重复创建已有内容：

| 攻略文件 | 覆盖范围 |
|---------|---------|
| 真必死难度开局全流程指南 | P1+P2: 角色创建→出谷 |
| 武当派暗器全流程指南 | 武当暗器流全流程 |
| 太吾村建设与产业经营 | 基础建设 |
| 太吾村建设进阶指南 | P3: 拆家/布局/村民管理 |
| 厨艺体系与神一品菜 | 厨艺制造 |
| 医术体系完全指南 | P6: 医术制造 |
| 促织系统完全指南 | 蛐蛐全系统 |
| 志向系统与富商刷法 | 志向+聚宝纳福跑商 |
| 地区恩义与库房换资源 | NE系统 |
| 功法强弱判断与伤害计算入门 | 战斗基础 |
| 战斗系统深度详解 | 战败标记/命中/威力/移动 |
| 刷名誉与威望指南 | 声望系统 |
| 中期发展规划与门派攻略 | P6: 中后期路线 |
| 术语对照表 | 纯参考文件 |

## 攻略文件模板

```markdown
# <标题>

> 来源: B站「<UP主>」<系列名> P<序号> (<BV号>)
> 难度: <难度设置>

## <章节1>

正文...

---

## <章节2>

正文...

---

## 百晓册参考

- [条目名](../相对路径.md) — 简要说明
```
