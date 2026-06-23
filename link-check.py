#!/usr/bin/env python3
"""link-check.py — 校验项目中所有 md 文件中的相对链接是否有效

用法：
  python3 link-check.py                    # 扫描全项目
  python3 link-check.py 功法bd/            # 指定目录或文件
  python3 link-check.py 功法bd/ 词条/      # 多个目标
  python3 link-check.py --verbose          # 显示所有链接（含通过和跳过的）
  python3 link-check.py --ci               # CI 模式：有坏链则 exit 1
"""

import re
import sys
from pathlib import Path

LINK_RE = re.compile(r"\[([^]]*)\]\(([^)]*)\)")


def extract_links(text: str) -> list[tuple[str, str]]:
    return LINK_RE.findall(text)


def resolve_target(src_dir: Path, target: str) -> Path | None:
    """将相对链接解析为绝对文件路径。外部链接和纯锚点返回 None。"""
    if target.startswith(("http://", "https://", "#")) or not target:
        return None
    return (src_dir / target).resolve()


def find_anchors(filepath: Path) -> set[str]:
    """提取文件中所有 #标题 文本作为锚点集合。"""
    anchors: set[str] = set()
    try:
        for line in filepath.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^#{1,6}\s+(.+)", line)
            if m:
                anchors.add(m.group(1).strip())
    except Exception:
        pass
    return anchors


def main() -> int:
    verbose = "--verbose" in sys.argv
    ci = "--ci" in sys.argv

    # link-check.py 放在项目根目录，__file__ 所在目录即项目根
    project_root = Path(__file__).resolve().parent

    # 收集目标：用户指定的目录/文件，或默认全项目
    targets: list[str] = []
    for arg in sys.argv[1:]:
        if not arg.startswith("-"):
            targets.append(arg)

    if not targets:
        targets.append(".")  # 默认扫描项目根

    # 展开为 .md 文件列表
    md_files: list[Path] = []
    for target in targets:
        p = (project_root / target).resolve()
        # 安全检查：确保目标在项目根下
        try:
            p.relative_to(project_root)
        except ValueError:
            print(f"⚠️  跳过项目外的路径: {target}")
            continue

        if p.is_file():
            if p.suffix == ".md":
                md_files.append(p)
        elif p.is_dir():
            md_files.extend(sorted(p.rglob("*.md")))
        else:
            print(f"⚠️  路径不存在: {target}")

    if not md_files:
        print("❌ 没有找到 .md 文件")
        return 1

    # 去重 + 排序
    md_files = sorted(set(md_files))

    print(f"🔍 扫描目标: {', '.join(targets)}")
    print(f"📁 项目根:   {project_root}")
    print(f"📑 文件数:   {len(md_files)}")
    print("━" * 48)

    total = 0
    broken = 0
    broken_details: list[str] = []
    anchor_warnings: list[str] = []

    for md_file in md_files:
        rel = md_file.relative_to(project_root)
        try:
            text = md_file.read_text(encoding="utf-8")
        except Exception as e:
            print(f"  ⚠️  {rel} — 无法读取: {e}")
            continue

        all_links = extract_links(text)
        if not all_links:
            continue

        # 收集此文件的内部链接
        has_internal = any(
            not t.startswith(("http://", "https://", "#")) and t
            for _, t in all_links
        )
        if not has_internal:
            continue

        print(f"📄 {rel}")

        for line_no, line in enumerate(text.splitlines(), start=1):
            for _, target in extract_links(line):
                # 跳过外部链接和纯锚点
                if target.startswith(("http://", "https://")):
                    if verbose:
                        print(f"   🌐 L{line_no}: {target}")
                    continue
                if target.startswith("#"):
                    if verbose:
                        print(f"   ⚓ L{line_no}: {target}")
                    continue
                if not target:
                    continue

                total += 1

                # 分离 #anchor
                anchor = ""
                if "#" in target:
                    target_path, anchor = target.rsplit("#", 1)
                else:
                    target_path = target

                resolved = resolve_target(md_file.parent, target_path)

                if resolved is None or not resolved.is_file():
                    broken += 1
                    broken_details.append(f"  ❌ {rel}:{line_no} → {target}")
                    continue

                # 锚点校验
                if anchor:
                    headings = find_anchors(resolved)
                    if anchor in headings or any(anchor in h for h in headings):
                        if verbose:
                            resolved_rel = resolved.relative_to(project_root)
                            print(f"   ✅ L{line_no}: {target} → {resolved_rel}#{anchor}")
                    else:
                        anchor_warnings.append(
                            f"   ⚠️  {rel}:{line_no} → {target} (锚点 #{anchor} 未找到)"
                        )
                elif verbose:
                    resolved_rel = resolved.relative_to(project_root)
                    print(f"   ✅ L{line_no}: {target} → {resolved_rel}")

    # 汇总
    print("━" * 48)
    print(f"📊 内部链接: {total}  坏链: {broken}")

    if anchor_warnings:
        print()
        print("⚠️  锚点警告:")
        for w in anchor_warnings:
            print(w)

    if broken > 0:
        print()
        print("❌ 坏链明细:")
        for detail in broken_details:
            print(detail)
        return 1 if ci else 0
    else:
        print("✅ 所有链接有效")
        return 0


if __name__ == "__main__":
    sys.exit(main())
