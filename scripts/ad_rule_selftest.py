#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开屏广告目录识别规则自检 / Ad-folder classifier self-test.

为什么需要它：`classifyAdFolder` 在 Swift 里，改完只能靠真机验证；这里用 Python
复刻同一套逻辑，并直接从 `AdCacheBlockerView.swift` 里解析出规则表，
所以规则改了、这里没改，测试会立刻失败。

样本来自 24 个真机解密 IPA 的二进制字符串反查 + 一批容易误判的对抗样本。

用法: python3 scripts/ad_rule_selftest.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "Erosion" / "Tweaks" / "CacheCleaner" / "AdCacheBlockerView.swift"

# 不能碰的目录（与 Swift 里 neverTouchOrDescend 保持一致的子集，仅测试用）
NEVER_TOUCH = {
    "splashboard", "webkit", "fscacheddata", "cookies", "httpstorages",
    "preferences", "saved application state", "cloudkit", "snapshots",
    "flutter_assets", "downloads", "download", "uploads", "upload",
    "preload", "databases", "system", "bundle", "documents", "library",
    "caches", "tmp",
}

OLD_MODIFIERS = {"sdk", "splash", "launch", "cache", "banner", "interstitial", "mob"}


def load_tables(text):
    exact = {}
    block = re.search(r"exactAdSDKMap: \[String: \(zh: String, en: String\)\] = \[(.*?)\n    \]",
                      text, re.S)
    for key, zh in re.findall(r'"([^"]+)": \("([^"]*)"', block.group(1)):
        exact[key] = zh

    families = []
    fam_block = re.search(r"adSDKFamilies: \[\(needles.*?\] = \[(.*?)\n    \]", text, re.S)
    for line in fam_block.group(1).splitlines():
        m = re.search(r"\(\[(.*?)\], \"([^\"]+)\"", line)
        if not m:
            continue
        needles = re.findall(r'"([^"]+)"', m.group(1))
        families.append((needles, m.group(2)))
    return exact, families


def split_boundary_tokens(raw):
    tokens, current = [], []
    scalars = list(raw)
    for i, s in enumerate(scalars):
        if s in "_-./ ":
            if current:
                tokens.append("".join(current).lower())
                current = []
            continue
        if s.isupper() and current:
            prev = scalars[i - 1]
            nxt = scalars[i + 1] if i + 1 < len(scalars) else ""
            if prev.islower() or (nxt and nxt.islower()):
                tokens.append("".join(current).lower())
                current = []
        current.append(s)
    if current:
        tokens.append("".join(current).lower())
    return tokens


def compact_key(lower):
    return "".join(ch for ch in lower if ch.isalnum())


def version_stripped(key):
    return key.rstrip("0123456789")


def classify_new(name, exact, families):
    lower = name.lower()
    if lower in NEVER_TOUCH:
        return None
    if lower in exact:
        return exact[lower]
    compact = compact_key(lower)
    if compact:
        if compact in exact:
            return exact[compact]
        if version_stripped(compact) in exact:
            return exact[version_stripped(compact)]
        if len(compact) >= 5:
            for needles, zh in families:
                if any(n in compact for n in needles):
                    return zh + " 缓存目录"
    tokens = split_boundary_tokens(name)
    if "ad" not in tokens and "ads" not in tokens:
        return None
    mods = OLD_MODIFIERS | {
        "native", "reward", "video", "dir", "folder", "store", "res", "img", "image",
        "material", "assets", "config", "advert", "adverts", "advertising",
        "documents", "document", "files", "file", "data", "media", "json", "plist",
        "zip", "temp", "tmp", "offline", "log", "logs", "warehouse",
    }
    if any(t in mods for t in tokens):
        return "广告缓存目录"
    return None


def classify_old(name, exact):
    lower = name.lower()
    if lower in NEVER_TOUCH:
        return None
    if lower in exact:
        return exact[lower]
    tokens = split_boundary_tokens(name)
    if "ad" not in tokens and "ads" not in tokens:
        return None
    if any(t in OLD_MODIFIERS for t in tokens):
        return "广告缓存目录"
    return None


# (目录名, 是否广告, 说明)
SAMPLES = [
    # —— 真机实拍 / 二进制反查得到的真实目录名（必须识别） ——
    ("GDTAdCache", True, "优量汇广告缓存"),
    ("GDTSplashAd", True, "优量汇开屏"),
    ("gdt_splash", True, "优量汇开屏(下划线)"),
    ("GDTAdCache_2", True, "带序号版本尾巴"),
    ("tencent_gdtmob", True, "优量汇缓存根目录(萤石云实拍)"),
    ("BUAdSDK", True, "穿山甲"),
    ("com.bytedance.buadsdk.root", True, "穿山甲根目录(萤石云实拍)"),
    ("TTAdSplashSimpleCache", True, "穿山甲开屏(番茄/头条实拍)"),
    ("bytedanceadsdk", True, "穿山甲全小写连写"),
    ("KSAdSDK", True, "快手联盟"),
    ("KSAdSDK_2024", True, "快手联盟带年份尾巴"),
    ("ksad_cache", True, "快手联盟缓存"),
    ("SigmobAdSDK", True, "Sigmob"),
    ("Sigmob", True, "Sigmob 裸名"),
    ("windad", True, "WindAd"),
    ("AnyThinkSDK", True, "TopOn 聚合"),
    ("TradPlusAdSDK", True, "TradPlus 聚合"),
    ("TradPlus", True, "TradPlus 裸名"),
    ("UnityAds", True, "Unity Ads"),
    ("VungleCache", True, "Vungle"),
    ("ironSource", True, "ironSource"),
    ("AppLovin", True, "AppLovin"),
    ("IMAdCache", True, "InMobi"),
    ("Tapjoy", True, "Tapjoy"),
    ("Chartboost", True, "Chartboost"),
    ("GoogleMobileAds", True, "AdMob"),
    ("MoPub", True, "MoPub"),
    ("com.facebook.ads", True, "Meta 广告"),
    ("ADDocuments", True, "摩托邦广告目录(实拍)"),
    ("Ad_Documents", True, "快手极速版广告目录(实拍)"),
    ("ADM_JS", True, "摩托邦广告 JS(实拍)"),
    ("MGLaunchAdCache", True, "摩托邦开屏(实拍)"),
    ("MGLaunchAdZipCache", True, "摩托邦开屏素材包(实拍)"),
    ("XHLaunchAdCache", True, "XHLaunchAd 开屏"),
    ("YSAdvSDKCacheImages", True, "萤石自研广告图(实拍)"),
    ("YSAdvSDKCacheInfo", True, "萤石自研广告配置(实拍)"),
    ("HugeAdCreativeCache", True, "爱奇艺大尺寸广告素材(实拍)"),
    ("SplashAd", True, "通用开屏"),
    ("LaunchAdCache", True, "通用启动广告"),
    ("ZHAdCache", True, "知乎广告缓存"),
    ("AdCache", True, "通用广告缓存"),
    ("Ad", False, "裸 Ad 语义太模糊（可能是 Address/Admin），保守放过"),
    ("Ads", False, "裸 Ads 同理，保守放过"),
    ("AdsBanner", True, "广告位目录"),

    # —— 对抗样本：绝不能误判（误判会锁死正常目录，甚至导致闪退） ——
    ("LoadCache", False, "极易误判：包含 adcache 子串"),
    ("LoadSDK", False, "极易误判：包含 adsdk 子串"),
    ("ThreadCache", False, "包含 adcache 子串"),
    ("Adapter", False, "适配器目录"),
    ("ADAdapter", False, "广告适配器代码目录，不是缓存"),
    ("Bytedance", False, "字节内容缓存，不是广告"),
    ("kuaishou", False, "快手内容缓存，不是广告"),
    ("gadget", False, "普通目录"),
    ("Video", False, "视频缓存"),
    ("Music", False, "音乐缓存"),
    ("PhotoCache", False, "图片缓存"),
    ("WebKit", False, "系统目录"),
    ("Snapshots", False, "系统目录"),
    ("Sharing", False, "正常目录"),
    ("Database", False, "数据库目录"),
    ("Share", False, "正常目录"),
    ("Message", False, "正常目录"),
    ("ReadCache", False, "阅读缓存"),
    ("Badge", False, "角标目录"),
    ("Radar", False, "普通目录"),
]


def main():
    text = SRC.read_text(encoding="utf-8")
    exact, families = load_tables(text)
    if len(exact) < 80:
        print("规则表解析异常，只读到 %d 条 exactAdSDKMap" % len(exact))
        return 2

    old_miss = new_miss = false_pos = 0
    lines = []
    for name, want, note in SAMPLES:
        old = classify_old(name, exact) is not None
        new = classify_new(name, exact, families) is not None
        if want and not old:
            old_miss += 1
        if want and not new:
            new_miss += 1
        if not want and new:
            false_pos += 1
        flag = "ok " if new == want else "FAIL"
        lines.append("  %s  %-28s 期望=%-5s 旧=%-5s 新=%-5s  %s"
                     % (flag, name, want, old, new, note))

    print("\n".join(lines))
    total_ad = sum(1 for _, w, _ in SAMPLES if w)
    print("\n广告样本 %d 个：旧规则漏 %d，新规则漏 %d" % (total_ad, old_miss, new_miss))
    print("非广告样本 %d 个：新规则误判 %d" % (len(SAMPLES) - total_ad, false_pos))
    print("规则表：exactAdSDKMap %d 条，SDK 家族 %d 组" % (len(exact), len(families)))
    ok = new_miss == 0 and false_pos == 0
    print("结果：" + ("全部通过" if ok else "存在失败项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
