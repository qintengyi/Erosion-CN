#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Swift 字典字面量重复键检测（防「进页面瞬间闪退」）。

背景：Swift 编译器不会因为字典字面量里重复键而报错，但 `Dictionary(dictionaryLiteral:)`
遇到重复键会直接 `Fatal error: Dictionary literal contains duplicate keys`（运行时 trap）。
而这种静态表通常要等用户点进某页面、第一次读取时才初始化 → 表现就是「一点就闪退」，
编译和单元测试都发现不了。本脚本在提交前扫全仓库把它拦住。

跑法：python scripts/swift_dict_dup_check.py [仓库根目录]
退出码 1 = 发现问题。
"""
import os
import re
import sys

KEY_RE = re.compile(r'^"([^"]+)"\s*:')
ROOT_DEFAULT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def strip_literals_scan(lines, start_line, start_col):
    """从 `[` 位置开始做括号配平，跳过字符串与注释。返回结束行号。"""
    depth = 0
    i = start_line
    col = start_col
    in_str = False
    escape = False
    while i < len(lines):
        line = lines[i]
        while col < len(line):
            c = line[col]
            if in_str:
                if escape:
                    escape = False
                elif c == "\\":
                    escape = True
                elif c == '"':
                    in_str = False
                col += 1
                continue
            if c == "/" and col + 1 < len(line) and line[col + 1] == "/":
                break
            if c == '"':
                in_str = True
                col += 1
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if depth == 0:
                    return i
            col += 1
        i += 1
        col = 0
    return len(lines) - 1


def check_file(path):
    problems = []
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    for idx, line in enumerate(lines):
        m = re.search(r"=\s*\[\s*$", line) or re.search(r"=\s*\[\s*\w", line)
        if not m:
            continue
        bracket = line.find("[", m.start())
        end_line = strip_literals_scan(lines, idx, bracket)
        body = lines[idx:end_line + 1]
        # 顶层键 = 缩进等于最小 `"key":` 缩进的那批
        keys = []
        for ln in body:
            s = ln.strip()
            km = KEY_RE.match(s)
            if km:
                keys.append((km.group(1), len(ln) - len(ln.lstrip())))
        if len(keys) < 2:
            continue
        min_indent = min(i for _, i in keys)
        top = [k for k, i in keys if i == min_indent]
        if len(top) < 2:
            continue
        seen, dup = set(), []
        for k in top:
            if k in seen and k not in dup:
                dup.append(k)
            seen.add(k)
        if dup:
            problems.append((idx + 1, dup))
    return problems


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else ROOT_DEFAULT
    total = 0
    files = 0
    for dirpath, _dirnames, filenames in os.walk(root):
        if ".git" in dirpath or "build" in dirpath.lower():
            continue
        for fn in filenames:
            if not fn.endswith(".swift"):
                continue
            files += 1
            p = os.path.join(dirpath, fn)
            probs = check_file(p)
            for line_no, dups in probs:
                total += 1
                rel = os.path.relpath(p, root)
                print("FAIL %s:%d 重复键 %s" % (rel, line_no, ", ".join(dups)))
    print("\n扫描 %d 个 .swift 文件，发现 %d 处重复键" % (files, total))
    if total:
        print("结论：字典字面量有重复键，运行时会 trap（一点就闪退），必须修")
        raise SystemExit(1)
    print("结论：全部通过")


if __name__ == "__main__":
    main()
