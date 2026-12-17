"""Compare game master references, Octo metadata and the translation catalog. No audio I/O."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline import ROOT, load_octo_client, project_path, read_json

CUE = re.compile(r"(?<![\w-])sud_vo_[a-zA-Z0-9_-]+")
VOICE_FIELD = re.compile(r"voice_?asset_?ids?\d*$", re.I)
SCENES = {
    "HomeMotion": "主页互动", "DearnessMotion": "亲密度", "WorkMotion": "工作",
    "PvpRateMotion": "竞技场", "CostumeMotion": "换装互动", "TitleVoice": "标题",
    "TutorialCharacterVoice": "新手教学", "LoginBonusMotion": "登录奖励",
    "PhotoLookTargetVoiceCharacter": "摄影", "PhotoWaitVoiceCharacter": "摄影",
    "PhotoWaitVoiceGroup": "摄影", "PhotoReactionVoiceGroup": "摄影",
    "ExamMotion": "考试", "ExamOutGameMotion": "考试（培育外）",
    "ProduceResultMotion": "培育结果", "ProduceScheduleMotion": "培育日程",
    "ProduceStartMotion": "培育开始", "ProduceWeekMotion": "培育周次",
    "ProduceStepTransition": "培育行动切换", "ProduceStepAuditionMotion": "试镜",
    "ProduceStepAuditionCharacterUnitMotion": "组合试镜", "ProduceStepFanPresentMotion": "粉丝礼物",
    "ProduceStepOpenLessonMotion": "公开课", "ProduceStepSelfLessonMotion": "自主练习",
    "RefineStartMotion": "强化开始", "RefineStepAuditionMotion": "强化试镜",
    "TourMotion": "巡演", "Character": "角色", "IdolCard": "偶像卡",
    "IdolCardSkin": "偶像卡外观", "ProduceCard": "技能卡", "ProduceCardSkin": "技能卡外观",
}
PAGES = {"RosterIdolDetail": "名册详情", "StoryIdol": "偶像剧情", "AchievementIdolList": "偶像成就"}
GROUPS = {
    ("IdolCardSkin", "homeVoiceGroupId"): "卡牌主页",
    ("IdolCardSkin", "detailVoiceGroupId"): "卡牌详情",
    ("IdolCardSkin", "produceScheduleVoiceGroupId"): "培育日程",
    ("IdolCard", "produceScheduleFrontVoiceGroupId"): "培育日程",
    ("IdolCard", "produceScheduleBackVoiceGroupId"): "培育日程",
    ("Costume", "voiceGroupId"): "服装专属",
}
BUBBLE_SCENES = {
    "home": ("主页互动", "卡牌主页"),
    "dearness": ("亲密度",),
    "costume": ("换装互动", "服装专属"),
    "schedule": ("培育日程",),
    "login": ("登录奖励",),
}
FIRST = tuple(scene for group in BUBBLE_SCENES.values() for scene in group)
ADV = "sud_vo_adv_"


def bubble_scenes(ref):
    scenes = ref.get("scenes", ())
    return [key for key, labels in BUBBLE_SCENES.items() if any(label in scenes for label in labels)]


def master_folder(config, root):
    return project_path(config.get("voice_master_dir") or
                        root.parent.parent / "gakumas-master-translation-pm" / "gakumasu-diff" / "orig", root)


def collection_tables(folder, repo):
    """Use a single upstream revision when the local master is out of date."""
    if not repo:
        return None
    import requests
    tables = {table for table, scene in SCENES.items() if scene in FIRST}
    tables.update(table for (table, _), scene in GROUPS.items() if scene in FIRST)
    tables.update(("VoiceGroup", "Character"))
    local = folder.parent / "master-version.txt"
    try:
        with requests.Session() as http:
            def fetch(url):
                response = http.get(url, timeout=(10, 45))
                response.raise_for_status()
                return response

            revision = fetch(f"https://api.github.com/repos/{repo}/commits/main").json()["sha"]
            base = f"https://raw.githubusercontent.com/{repo}/{revision}/gakumasu-diff"
            version = fetch(f"{base}/master-version.txt").content.decode("utf-8-sig").strip()
            if (local.is_file() and local.read_text(encoding="utf-8-sig").strip() == version
                    and all((folder / f"{name}.yaml").is_file() for name in tables)):
                print("本地主表与线上版本一致。", flush=True)
                return None
            print("读取线上五类语音所需主表，保留本地工作区。", flush=True)
            return {folder / f"{name}.yaml": fetch(f"{base}/orig/{name}.yaml").content
                    for name in sorted(tables)}
    except requests.RequestException as error:
        if not all((folder / f"{name}.yaml").is_file() for name in tables):
            raise
        print(f"线上主表读取失败，本次改用本地主表，可能缺少新引用。{error}", flush=True)
        return None


def master_rows(path, content=None):
    # The master exporter writes a top-level list. Skip unrelated records in
    # large tables (ProduceCard alone is tens of MB) before parsing their YAML.
    raw = (path.read_bytes() if content is None else content).removeprefix(b"\xef\xbb\xbf")
    if not any(marker in raw for marker in (b"sud_vo_", b"voice_group-", b"Voice", b"voice")):
        return
    if raw.startswith(b"- "):
        nonempty = re.compile(rb"(?i)voice_?asset_?ids?\d*:[ \t]*(?:\r?\n[ \t]+- |(?![ \t]|\"\"|''|\[\])[^\r\n])")
        raw = b"".join(b"- " + chunk + b"\n" for chunk in raw[2:].split(b"\n- ")
                       if b"sud_vo_" in chunk or b"voice_group-" in chunk or nonempty.search(chunk))
    try:
        rows = yaml.load(raw, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except yaml.YAMLError as error:
        raise ValueError(f"无法解析语音主表 {path.name}，{error}") from error
    if isinstance(rows, dict):
        rows = [rows]
    for row in rows or ():
        if isinstance(row, dict):
            yield row


def scalars(value, key=""):
    if isinstance(value, dict):
        for field, child in value.items():
            yield from scalars(child, str(field))
    elif isinstance(value, list):
        for child in value:
            yield from scalars(child, key)
    elif isinstance(value, str) and value:
        yield key, value


def read_master(folder, contents=None):
    files = sorted(contents if contents is not None else [*folder.glob("*.yaml"), *folder.glob("*.yml")])
    if not files:
        raise FileNotFoundError(f"找不到原始主表 YAML，请检查 --master-dir 或 voice_master_dir（{folder}）")
    refs = defaultdict(lambda: defaultdict(set))
    consumers = defaultdict(set)
    unusual = Counter()
    for path in files:
        table = path.stem
        for row in master_rows(path, contents[path] if contents is not None else None):
            for field, value in scalars(row):
                origin = f"{table}.{field}"
                if value.startswith("voice_group-") and field != "id":
                    consumers[value].add((origin, GROUPS.get((table, field), "")))
                ids = CUE.findall(value)
                if not ids and VOICE_FIELD.search(field):
                    unusual[origin] += 1
                for cue in ids:
                    if cue.startswith(ADV):
                        continue
                    ref = refs[cue]
                    ref["sources"].add(origin)
                    if row.get("characterId"):
                        ref["characters"].add(row["characterId"])
                    if table in {"VoiceGroup", "VoiceRoster"} and row.get("title"):
                        ref["titles"].add(row["title"])
                    if table == "VoiceGroup":
                        ref["groups"].add(row["id"])
                    elif table == "Voice":
                        page = row.get("page", "")
                        if page in PAGES:
                            ref["scenes"].add(PAGES[page])
                        else:
                            ref["unknown"].add(f"Voice.page={page}")
                    elif table == "SupportCardFlavor":
                        ref["native"].add(origin)
                    elif table in SCENES:
                        ref["scenes"].add(SCENES[table])
                    elif table not in {"AssetDownload", "VoiceRoster"}:
                        ref["unknown"].add(origin)

    for ref in refs.values():
        for group in ref.pop("groups", ()):
            if group not in consumers:
                ref["unknown"].add("VoiceGroup 未找到引用")
            for source, scene in consumers[group]:
                ref["sources"].add(source)
                if scene:
                    ref["scenes"].add(scene)
                else:
                    ref["unknown"].add(source)
    if not refs:
        raise ValueError("主表中未识别到语音引用，保留原有报告")
    return refs, len(files), dict(unusual)


def voice_resources(manifest):
    resources = {}
    adv = 0
    for item in manifest["resources"]:
        name = item["name"]
        if not name.startswith("sud_vo_") or not name.endswith(".acb"):
            continue
        if name.startswith(ADV):
            adv += 1
            continue
        cue = name[:-4]
        meta = {"size": item["size"], "object": item["object_name"]}
        if cue in resources and resources[cue] != meta:
            raise ValueError(f"Octo 返回冲突的同名资源 {name}")
        resources[cue] = meta
    if not resources:
        raise ValueError("Octo 清单中没有非剧情语音，保留原有报告")
    return resources, adv


def compare(refs, catalog, resources, characters):
    known = {r["voiceAssetId"]: r for r in catalog}
    if len(known) != len(catalog):
        raise ValueError("voices.json 存在重复 voiceAssetId")
    result = {}
    for cue in sorted(refs.keys() | resources.keys() | known.keys()):
        if cue.startswith(ADV):
            continue
        ref = refs.get(cue, {})
        scenes = sorted(ref.get("scenes", ()))
        row = known.get(cue, {})
        codes = set(ref.get("characters", ()))
        if row.get("characterCode"):
            codes.add(row["characterCode"])
        if not codes:
            codes.update(part for part in re.split(r"[-_]", cue[7:]) if part in characters)
        if row.get("audio_missing"):
            status = "待下载" if cue in resources else "待音源"
        elif cue in known:
            status = "有中文" if row.get("zh", "").strip() else "待翻译" if row.get("ja", "").strip() else "待识别"
        else:
            status = "未收录"
        if any(scene in FIRST for scene in scenes):
            scope = "首批"
        elif scenes:
            scope = "其他场景"
        elif ref.get("native"):
            scope = "原生文本候选"
        elif ref.get("unknown"):
            scope = "主表待分类"
        elif ref:
            scope = "仅索引"
        elif cue in known:
            scope = "已收录无主表引用"
        else:
            scope = "仅清单待分类"
        result[cue] = {
            "scope": scope, "status": status, "reviewed": bool(row.get("reviewed")),
            "resource": resources.get(cue), "scenes": scenes, "characters": sorted(codes),
            "sources": sorted(ref.get("sources", ())), "titles": sorted(ref.get("titles", ())),
            "unknown": sorted(ref.get("unknown", ())),
        }
    return result


def changes_since(previous, current):
    changes = {}
    for cue in sorted(previous.keys() | current.keys()):
        if cue not in previous:
            changes[cue] = ["首次出现"]
        elif cue not in current:
            changes[cue] = ["不再出现"]
        else:
            before, after = previous[cue], current[cue]
            flags = []
            if before["resource"] != after["resource"]:
                flags.append("清单新增" if not before["resource"] else
                             "清单移除" if not after["resource"] else "资源元数据变化")
            if before["scenes"] != after["scenes"]:
                flags.append("场景变化")
            if before["sources"] != after["sources"] or before["unknown"] != after["unknown"]:
                flags.append("主表引用变化")
            if before["characters"] != after["characters"] or before["titles"] != after["titles"]:
                flags.append("角色或标题变化")
            if before["status"] != after["status"] or before["reviewed"] != after["reviewed"]:
                flags.append("收录或校对状态变化")
            if flags:
                changes[cue] = flags
    return changes


def stats(rows):
    rows = list(rows)
    pending = [r for r in rows if r["status"] in ("未收录", "待音源", "待下载")]
    found = [r for r in pending if r["resource"]]
    return [len(rows), sum(r["status"] == "有中文" for r in rows),
            sum(r["status"] in ("待翻译", "待识别") for r in rows), len(found),
            len(pending) - len(found), sum(r["resource"]["size"] for r in found)]


def summary(report):
    rows = report["voices"]
    values = list(rows.values())
    lines = ["# 游戏语音扫描报告", "",
             f"扫描时间 {report['time']}　|　主表 {report['tableCount']} 个　|　Octo {report['version']}　|　revision {report['revision']}",
             "", f"主表版本 `{report['masterVersion']}`", "",
             "按完整语音 ID 去重。清单命中只表示存在同名 ACB，不代表已验证音频或确认缺少原生字幕。"
             "未下载音频，未识别、翻译或改动校对记录。", "",
             "## 与上一次报告的差异", ""]
    changes = report["changes"]
    if changes is None:
        lines.append("首次扫描，没有上次报告。下方未收录数量包含历史缺口。")
    else:
        lines.append(f"对比 {report['previousTime']}，共 {len(changes):,} 个 ID 发生变化。")
        counts = Counter(flag for flags in changes.values() for flag in flags)
        lines.extend(f"- {flag} {count:,} 条" for flag, count in sorted(counts.items()))
        if changes:
            lines.append("")
            lines.extend(f"- `{cue}`　{'、'.join(flags)}" for cue, flags in list(changes.items())[:15])

    header = ["| 范围 | 去重 ID | 有中文 | 已收录待处理 | 未收录有同名 ACB | 未收录无同名 ACB | 同名文件估计 MiB |",
              "|---|---:|---:|---:|---:|---:|---:|"]

    def table_line(label, group):
        total, ready, pending, found, absent, size = stats(group)
        return f"| {label} | {total:,} | {ready:,} | {pending:,} | {found:,} | {absent:,} | {size / 1048576:.1f} |"

    lines.extend(["", "## 语音库覆盖情况", "",
                  f"主表直接或间接引用 {sum(bool(r['sources']) for r in values):,} 个 ID，"
                  f"清单含 {sum(bool(r['resource']) for r in values):,} 个非剧情语音文件，"
                  f"排除 {report['advCount']:,} 个剧情文件。", "", *header])
    for scope in ("首批", "其他场景", "原生文本候选", "主表待分类", "仅索引", "已收录无主表引用", "仅清单待分类"):
        group = [r for r in values if r["scope"] == scope]
        if group:
            lines.append(table_line(scope, group))
    lines.extend(["", "各行互斥。首批为主表可定位的五类气泡语音。仅索引包括仅出现在名册或资源下载表的历史语音。"
                  "原生文本候选单列，不计入场景补录量。"])
    for label, scenes in (("首批场景", FIRST), ("其他场景", sorted({s for r in values for s in r["scenes"]} - set(FIRST)))):
        note = "同一条语音可以属于多个页面，分行数字不能直接相加。"
        if label == "其他场景":
            note += "此处包含与首批共用的语音，顶部覆盖表已将这些 ID 归入首批。"
        lines.extend(["", f"## {label}", "", note, "", *header])
        if label == "首批场景":
            for group in BUBBLE_SCENES.values():
                lines.append(table_line("、".join(group), (r for r in values if set(group).intersection(r["scenes"]))))
        else:
            for scene in scenes:
                lines.append(table_line(scene, (r for r in values if scene in r["scenes"])))
        lines.append(table_line("合并去重", (r for r in values if set(scenes).intersection(r["scenes"]))))
    lines.extend(["", "## 首批未匹配到同名文件的语音", ""])
    unmatched = [cue for cue, r in rows.items() if r["scope"] == "首批" and r["status"] in ("未收录", "待音源") and not r["resource"]]
    if not unmatched:
        lines.append("无。")
    else:
        lines.append(f"共 {len(unmatched):,} 条，可能尚未开放或使用不同的打包方式。最多展示 15 条。")
        lines.extend(f"- `{cue}`　{'、'.join(rows[cue]['scenes'])}" for cue in unmatched[:15])
    unknown = Counter(source for r in values for source in r["unknown"])
    lines.extend(["", "## 待确认的主表来源", ""])
    lines.extend(f"- `{key}`　{count:,} 个 ID" for key, count in unknown.most_common())
    lines.extend(f"- `{key}`　{count:,} 个非标准语音字段值" for key, count in report["unusualFields"].items())
    if not unknown and not report["unusualFields"]:
        lines.append("无。")
    lines.extend(["", "完整清单见同目录的 voice_scan.csv，机器可读数据和变化列表见 voice_scan.json。", ""])
    return "\n".join(lines)


def csv_report(report, previous):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["voiceAssetId", "范围", "场景", "角色码", "收录状态", "已校对", "同名ACB", "字节数",
                     "标题", "主表来源", "待分类来源", "与上次差异"])
    changes = report["changes"] or {}
    rows = report["voices"]
    for cue in sorted(rows.keys() | changes.keys(), key=lambda c: (
            c not in changes, rows.get(c, {}).get("scope") != "首批",
            rows.get(c, {}).get("status") != "未收录", c)):
        row = rows.get(cue)
        if row is None:
            writer.writerow([cue, "不再出现", "、".join(previous[cue]["scenes"]), *[""] * 8, "不再出现"])
            continue
        resource = row["resource"]
        writer.writerow([cue, row["scope"], "、".join(row["scenes"]), "、".join(row["characters"]),
                         row["status"], "是" if row["reviewed"] else "否", "有" if resource else "无",
                         resource["size"] if resource else "", "、".join(row["titles"]), "、".join(row["sources"]),
                         "、".join(row["unknown"]), "、".join(changes.get(cue, []))])
    return out.getvalue()


def scan(root=ROOT, master_dir=None, output_dir=None):
    config = read_json(root / "config.json", {})
    folder = master_dir or master_folder(config, root)
    output = output_dir or root / "exports"
    if not output.is_dir():
        raise FileNotFoundError(f"报告目录不存在 {output}")
    prior = read_json(output / "voice_scan.json")
    catalog = read_json(root / "data" / "voices.json")
    if not isinstance(catalog, list):
        raise ValueError("缺少有效的 data\\voices.json")
    print(f"扫描主表 {folder}", flush=True)
    refs, count, unusual = read_master(folder)
    master_version = folder.parent / "master-version.txt"
    version = master_version.read_text(encoding="utf-8-sig").strip() if master_version.is_file() else "未知"
    characters = {r["characterCode"] for r in catalog if r.get("characterCode")}
    characters.update(code for ref in refs.values() for code in ref.get("characters", ()))
    # A scan uses only the manifest. It deliberately never calls Pipeline.collect or save.
    client = load_octo_client(config, root)
    if prior:
        # Advance the probe window without rewriting the user's config.json.
        client.version = max(client.version, int(prior["version"]))
    manifest = client.manifest()
    resources, adv = voice_resources(manifest)
    current = compare(refs, catalog, resources, characters)
    previous = prior["voices"] if prior else {}
    report = {"time": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "masterVersion": version, "tableCount": count, "version": manifest["version"],
              "revision": manifest["revision"], "advCount": adv, "unusualFields": unusual,
              "previousTime": prior["time"] if prior else None,
              "changes": changes_since(previous, current) if prior else None, "voices": current}
    md = summary(report)
    for suffix, content in (("md", md), ("csv", "\ufeff" + csv_report(report, previous)),
                            ("json", json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n")):
        path = output / f"voice_scan.{suffix}"
        tmp = path.with_suffix(f".{suffix}.tmp")
        tmp.write_bytes(content.encode("utf-8"))
        tmp.replace(path)
    print(md.partition("## 首批场景")[0])
    print(f"报告已保存到 {output}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master-dir", type=Path, help="本地原始 YAML 主表目录")
    parser.add_argument("--output-dir", type=Path, help="已有报告目录，默认 exports")
    args = parser.parse_args()
    scan(master_dir=args.master_dir, output_dir=args.output_dir)
