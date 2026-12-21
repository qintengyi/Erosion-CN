#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 IPA 主二进制里挖广告缓存目录/配置文件的真实特征字符串。
用法: python extract_cache_paths.py <ipa目录> <report.json> <out.json>
只读主可执行文件（广告 SDK 都是静态链接进去的），提取:
  1. 路径型字符串 (Library/... Documents/... tmp/...)
  2. *AdCache / *AdSDK / *SplashAd / *AdFolder 这类目录名
  3. 含 SDK 家族 token 且含 cache/dir/folder/path 的字符串
"""
import json
import os
import re
import sys
import zipfile

# 广告 SDK 家族 token（小写）
FAMILY = [
    "gdt", "ylh", "buad", "csj", "pangle", "pangolin", "gromore", "ttad", "bytedancead",
    "ksad", "kwad", "kuaishouad", "sigmob", "windad", "anythink", "topon", "tradplus",
    "mintegral", "mtgad", "applovin", "alsdk", "unityads", "ironsource", "levelplay",
    "vungle", "liftoff", "admob", "googlemobileads", "gadmob", "fbaudience", "fan",
    "inmobi", "chartboost", "tapjoy", "mopub", "yomob", "beizi", "octopus", "jadyun",
    "tanx", "meishu", "msad", "umengad", "miad", "hiad", "hwads", "sakura", "ubix",
]

PATH_RE = re.compile(r"^(?:Library|Documents|tmp|Library/Caches)/[A-Za-z0-9_. /-]{2,80}$")
NAMED_RE = re.compile(
    r"[A-Za-z0-9_.\-]{2,45}(?:AdCache|AdsCache|AdSDK|AdsSDK|SplashAd|SplashCache|"
    r"AdFolder|AdDir|AdStore|AdImages?|AdRes|AdAssets|LaunchAd|StartupAd)[A-Za-z0-9_.\-]{0,20}"
)
STR_RE = re.compile(rb"[\x20-\x7e]{5,180}")
SKIP_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ttf", ".otf", ".mp4", ".mp3",
            ".js", ".css", ".html", ".json.orig")


def main_exe(zf, names):
    apps = {}
    for n in names:
        parts = n.split("/")
        if len(parts) == 3 and parts[0] == "Payload" and parts[1].endswith(".app") and parts[2]:
            apps.setdefault(parts[1], []).append(n)
    best = None
    for app, files in apps.items():
        exe = app[:-4]
        cand = "Payload/%s/%s" % (app, exe)
        if cand in files:
            return cand
        best = best or sorted(files, key=lambda s: -len(s))[0] if files else best
    return best


def extract(path):
    out = {"cache_paths": set(), "sdk_names": set(), "sdk_paths": set()}
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        exe = main_exe(zf, names)
        if not exe:
            return out, "no-exe"
        blob = zf.read(exe)
    for m in STR_RE.finditer(blob):
        s = m.group().decode("ascii", "ignore").strip()
        low = s.lower()
        if low.endswith(SKIP_EXT) or "://" in s or " " in s[:1]:
            continue
        hit = False
        if PATH_RE.match(s):
            # 只要像缓存/资源目录的，不要一堆无意义路径
            if not re.search(r"\.(plist|json|db|sqlite|png|jpg)$", low):
                tail = s.rsplit("/", 1)[-1]
                if len(tail) >= 2:
                    out["cache_paths"].add(s)
                    hit = True
        if not hit:
            for nm in NAMED_RE.findall(s):
                if 6 <= len(nm) <= 70:
                    out["sdk_names"].add(nm)
        for fam in FAMILY:
            if fam in low and re.search(r"cache|dir|folder|path|store|\.plist|\.json", low):
                if 6 <= len(s) <= 120:
                    out["sdk_paths"].add(s)
                break
    return out, None


def main():
    src, rep_json, out_json = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(rep_json, encoding="utf-8") as fh:
        rep = json.load(fh)
    targets = [e for e in rep if e.get("ad_hit_labels") or e.get("weak_hits")]
    extra = ("夸克", "WPS", "阿里云盘", "猫眼")
    targets += [e for e in rep if any(k in e["file"] for k in extra)]
    seen, uniq = set(), []
    for e in targets:
        if e["file"] in seen:
            continue
        seen.add(e["file"])
        if any(c.get("cryptid", 0) for c in e.get("cryptids") or []):
            continue
        uniq.append(e)

    result = {}
    for e in uniq:
        p = os.path.join(src, e["file"])
        try:
            data, err = extract(p)
        except Exception as ex:                                    # noqa: BLE001
            data, err = {"cache_paths": set(), "sdk_names": set(), "sdk_paths": set()}, str(ex)
        name = pretend(e["file"])
        result[name] = {
            "bundle_id": e.get("bundle_id"),
            "version": e.get("version"),
            "error": err,
            "cache_paths": sorted(data["cache_paths"])[:400],
            "sdk_names": sorted(data["sdk_names"])[:400],
            "sdk_paths": sorted(data["sdk_paths"])[:400],
        }
        print("[%s] paths=%d names=%d sdkpaths=%d" % (
            name, len(result[name]["cache_paths"]), len(result[name]["sdk_names"]),
            len(result[name]["sdk_paths"])), flush=True)

    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    print("written", out_json, len(result))


def pretend(fname):
    n = fname
    if len(n) > 37 and n[8] == "-" and n[13] == "-":
        n = n[37:]
    for suf in ("_decrypted.ipa", "-PARTIAL.ipa", ".ipa"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    return n


if __name__ == "__main__":
    main()
