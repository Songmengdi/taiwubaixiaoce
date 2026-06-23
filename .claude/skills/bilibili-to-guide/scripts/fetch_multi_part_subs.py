#!/usr/bin/env python3
"""
B站多P视频 AI 字幕批量提取辅助脚本。

用法:
    python fetch_multi_part_subs.py <bvid> [--outdir <dir>]

输出:
    1. 获取分P列表和 cid
    2. 获取 WBI 密钥并生成签名 URL
    3. 输出浏览器 eval 用的 JS 代码（分批，每批 5P）
    4. 下载字幕 JSON 转为纯文本

示例:
    python fetch_multi_part_subs.py BV1FHE96YEu8
    python fetch_multi_part_subs.py BV1FHE96YEu8 --outdir ./subs
"""

import json
import hashlib
import time
import urllib.request
import urllib.parse
import sys
import os
import argparse


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com/",
}


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def http_get(url, extra_headers=None):
    """GET request returning decoded bytes."""
    headers = dict(HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def get_pages(bvid):
    """Return list of {page, cid, part, duration} for a multi-part video."""
    raw = http_get(
        f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    )
    data = json.loads(raw)
    pages = data["data"]["pages"]
    result = []
    for p in pages:
        result.append({
            "page": p["page"],
            "cid": str(p["cid"]),
            "part": p["part"],
            "duration": p["duration"],
        })
    return result


def get_wbi_keys():
    """Return (img_key, sub_key) from /x/web-interface/nav."""
    raw = http_get("https://api.bilibili.com/x/web-interface/nav")
    data = json.loads(raw)
    wbi = data["data"]["wbi_img"]
    img_key = wbi["img_url"].split("/")[-1].split(".")[0]
    sub_key = wbi["sub_url"].split("/")[-1].split(".")[0]
    return img_key, sub_key


def wbi_sign(params, img_key, sub_key):
    """Return w_rid MD5 hex string for the given params dict."""
    mix_key = img_key[:16] + sub_key[:16]
    sorted_query = urllib.parse.urlencode(
        sorted(params.items(), key=lambda x: x[0])
    )
    return hashlib.md5((sorted_query + mix_key).encode()).hexdigest()


def build_wbi_url(bvid, cid, img_key, sub_key, wts=None):
    """Build a fully-signed x/player/wbi/v2 URL."""
    if wts is None:
        wts = int(time.time())
    params = {"bvid": bvid, "cid": cid, "wts": wts}
    w_rid = wbi_sign(params, img_key, sub_key)
    params["w_rid"] = w_rid
    return (
        "https://api.bilibili.com/x/player/wbi/v2?"
        + urllib.parse.urlencode(params)
    )


# ---------------------------------------------------------------------------
# Output generators
# ---------------------------------------------------------------------------

def generate_eval_js(wbi_urls, batch_size=5):
    """
    Generate JS code for opencli browser eval.
    Returns a list of (batch_label, js_string) tuples.
    """
    batches = []
    pages = sorted(wbi_urls.items(), key=lambda x: int(x[0]))

    for i in range(0, len(pages), batch_size):
        batch = pages[i : i + batch_size]
        label = f"P{batch[0][0]}-P{batch[-1][0]}"

        parts = []
        for pnum, url in batch:
            parts.append(
                f'fetch("{url}",{{credentials:"include"}})'
                f".then(r=>r.json())"
                f".then(d=>{{"
                f"var s=d.data.subtitle.subtitles[0];"
                f"return{{p:{pnum},url:s?s.subtitle_url:'NONE',lan:s?s.lan:'NONE'}};"
                f"}})"
            )

        js = "Promise.all([" + ",".join(parts) + "]).then(r=>JSON.stringify(r))"
        batches.append((label, js))

    return batches


def download_subtitle(sub_url, outpath):
    """Download a single subtitle JSON and convert to plain text."""
    if sub_url.startswith("//"):
        sub_url = "https:" + sub_url

    raw = http_get(sub_url, {"Referer": "https://www.bilibili.com/"})
    data = json.loads(raw)

    lines = []
    for item in data.get("body", []):
        content = item.get("content", "").strip()
        if content:
            lines.append(content)

    with open(outpath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return len(lines), len("\n".join(lines))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="B站多P视频 AI 字幕批量提取"
    )
    parser.add_argument("bvid", help="B站视频 BV ID（如 BV1FHE96YEu8）")
    parser.add_argument(
        "--outdir",
        default="./temp_subs",
        help="字幕输出目录（默认 ./temp_subs）",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="同时尝试下载字幕（可能需要登录态 Cookie，通常用浏览器 eval 获取 URL 后再下）",
    )
    args = parser.parse_args()

    bvid = args.bvid
    outdir = args.outdir
    os.makedirs(outdir, exist_ok=True)

    # ── Step 1: page list ──────────────────────────────────────────
    print("=" * 60)
    print(f"获取分P列表: {bvid}")
    pages = get_pages(bvid)
    print(f"共 {len(pages)} 个分P:\n")
    for p in pages:
        print(f"  P{p['page']:02d}  cid={p['cid']}  {p['part']}  ({p['duration']}s)")

    # ── Step 2: WBI keys & signed URLs ─────────────────────────────
    print(f"\n获取 WBI 密钥...")
    img_key, sub_key = get_wbi_keys()
    print(f"  img_key[:16] = {img_key[:16]}...")
    print(f"  sub_key[:16] = {sub_key[:16]}...")

    wts = int(time.time())
    wbi_urls = {}
    for p in pages:
        pnum = p["page"]
        cid = p["cid"]
        wbi_urls[str(pnum)] = build_wbi_url(bvid, cid, img_key, sub_key, wts)

    # Save URLs
    urls_file = os.path.join(outdir, "wbi_urls.json")
    with open(urls_file, "w") as f:
        json.dump(wbi_urls, f, indent=2, ensure_ascii=False)
    print(f"  WBI URL 已保存到 {urls_file}")

    # ── Step 3: generate eval JS batches ───────────────────────────
    batches = generate_eval_js(wbi_urls, batch_size=5)

    print(f"\n{'=' * 60}")
    print("浏览器 eval JS 代码（每批 5P）")
    print(f"{'=' * 60}\n")
    print("使用方法:")
    print(f"  1. opencli browser subs open \"https://www.bilibili.com/video/{bvid}?p=2\"")
    print(f"  2. opencli browser subs eval \"<下面对应批次的 JS>\"")
    print(f"  3. 将返回的 subtitle_url 保存供下载\n")

    for label, js in batches:
        print(f"--- {label} ---")
        print(js)
        print()

    # ── Step 4: collect and save subtitle URLs ─────────────────────
    print(f"{'=' * 60}")
    print("收集字幕 URL")
    print(f"{'=' * 60}")
    print()
    print("将浏览器 eval 返回的 JSON 数组内容粘贴到下方文件:")
    print(f"  {os.path.join(outdir, 'subtitle_urls.json')}")
    print()
    print("格式示例:")
    print('  [{"p":1,"url":"//aisubtitle.hdslb.com/...","lan":"ai-zh"}, ...]')
    print()
    print("粘贴完成后，重新运行本脚本并指定 --download 下载字幕:")
    print(f"  python {__file__} {bvid} --outdir {outdir} --download")
    print()
    print("或者直接用 curl 手动下载每个字幕 URL:")
    print('  curl -s "https:<URL>" | python -c "import sys,json; ..." > p01.txt')

    # ── Option: download ───────────────────────────────────────────
    urls_json = os.path.join(outdir, "subtitle_urls.json")
    if args.download and os.path.exists(urls_json):
        print(f"\n{'=' * 60}")
        print("下载字幕")
        print(f"{'=' * 60}\n")
        with open(urls_json, "r") as f:
            sub_urls = json.load(f)

        success = 0
        fail = 0
        for item in sub_urls:
            pnum = item["p"]
            sub_url = item.get("url", "")
            if sub_url == "NONE" or not sub_url:
                print(f"  P{pnum:02d}: 无字幕")
                fail += 1
                continue

            outfile = os.path.join(outdir, f"p{pnum:02d}.txt")
            try:
                lines, chars = download_subtitle(sub_url, outfile)
                print(f"  P{pnum:02d}: OK ({lines} lines, {chars} chars)")
                success += 1
                time.sleep(0.2)
            except Exception as e:
                print(f"  P{pnum:02d}: FAIL ({e})")
                fail += 1

        print(f"\n  完成: {success} OK, {fail} FAIL")
    elif args.download:
        print(f"\n请先创建 {urls_json} 文件（将浏览器 eval 返回的内容保存进去）")


if __name__ == "__main__":
    main()
