"""Exercise voice discovery offline, without touching the catalog or real reports."""
import csv
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import voice_scan as scanner


def parse_files(files):
    paths = [Path(name) for name in files]
    with patch.object(Path, "glob", lambda p, pattern: (f for f in paths if f.match(pattern))), \
         patch.object(Path, "read_bytes", lambda p: files[p.name].encode("utf-8")):
        return scanner.read_master(Path("."))


class VoiceScanTests(unittest.TestCase):
    def test_outdated_local_master_reads_referenced_tables_from_one_revision(self):
        with patch("requests.Session") as session, patch.object(Path, "is_file", return_value=False):
            get = session.return_value.__enter__.return_value.get
            get.return_value.json.return_value = {"sha": "current"}
            get.return_value.content = b"new"
            online = scanner.collection_tables(Path("orig"), "owner/repo")
            self.assertEqual({p.stem for p in online}, {"HomeMotion", "DearnessMotion", "CostumeMotion",
                             "ProduceScheduleMotion", "LoginBonusMotion", "Costume", "IdolCard", "IdolCardSkin",
                             "VoiceGroup", "Character"})
            self.assertTrue(all("/current/gakumasu-diff/" in c.args[0] for c in get.call_args_list[1:]))
            online[Path("orig") / "HomeMotion.yaml"] = b"- voiceAssetId: sud_vo_home_test\n"
            refs, _, _ = scanner.read_master(Path("orig"), online)
            self.assertEqual(scanner.bubble_scenes(refs["sud_vo_home_test"]), ["home"])

    def test_five_scene_mapping_excludes_other_pages(self):
        self.assertEqual(scanner.bubble_scenes({"scenes": ["卡牌主页", "主页互动", "亲密度", "服装专属",
                                                           "换装互动", "培育日程", "登录奖励"]}),
                         ["home", "dearness", "costume", "schedule", "login"])
        self.assertEqual(scanner.bubble_scenes({"scenes": ["名册详情", "偶像剧情", "偶像成就", "工作", "竞技场",
                                                           "培育周次", "培育行动切换", "公开课", "摄影"]}), [])

    def test_daily_sync_precedes_selection_and_never_collects(self):
        app = run.MenuApp()
        with patch.object(app, "sync_work") as sync, patch.object(app, "job") as job, \
             patch.object(app, "stage") as stage, patch.object(run, "read_json", return_value=["batch.csv"]):
            def queue():
                sync.assert_called_once()
                return {"new", "asr_done"}, {"new"}
            job.return_value.pending_audio.side_effect = queue
            app.step(1)
            self.assertEqual([c.args[0] for c in stage.call_args_list],
                             ["convert", "asr", "prepare", "translate", "export"])
            self.assertTrue(all(c.kwargs.get("pending_audio") for c in stage.call_args_list[:3]))

    def test_no_recognition_or_api_when_already_done(self):
        app = run.MenuApp()
        with patch.object(app, "sync_work"), patch.object(app, "job") as job, \
             patch.object(app, "stage") as stage, patch.object(run, "read_json", return_value=["batch.csv"]):
            job.return_value.pending_audio.return_value = ({"ready"}, set())
            app.step(1)
            self.assertEqual([c.args[0] for c in stage.call_args_list], ["prepare", "translate", "export"])
            stage.reset_mock()
            job.return_value.pending_audio.return_value = (set(), set())
            app.step(1)
            stage.assert_called_once_with("export")

    def test_failed_sync_never_starts_local_full_update_or_translation(self):
        app = run.MenuApp()
        with patch.object(run.subprocess, "run") as git, patch.object(app, "stage") as stage:
            git.side_effect = [run.subprocess.CompletedProcess([], 0, "main\n"),
                               run.subprocess.CalledProcessError(1, "git")]
            with self.assertRaisesRegex(RuntimeError, "同步失败"):
                app.step(1)
            self.assertIn("--ff-only", git.call_args.args[0])
            stage.assert_not_called()

    def test_full_update_and_review_tool(self):
        app = run.MenuApp()
        with patch.object(app, "sync_work") as sync, patch.object(app, "job") as job, \
             patch.object(app, "stage") as stage, patch.object(run, "read_json", return_value=["batch.csv"]):
            job.return_value.pending_audio.return_value = ({"new"}, {"new"})
            app.tool("review")
            self.assertEqual([c.args[0] for c in stage.call_args_list], ["collect", "convert", "asr", "export"])
            stage.reset_mock()
            app.step(2)
            self.assertEqual([c.args[0] for c in stage.call_args_list],
                             ["collect", "convert", "asr", "prepare", "translate", "export"])
            sync.assert_not_called()

    def test_references_resolve_groups_deduplicate_and_keep_unknowns(self):
        files = {
            "VoiceGroup.yaml": "- id: voice_group-a\n  voiceAssetId: sud_vo_one\n  title: Test\n",
            "IdolCardSkin.yaml": "- homeVoiceGroupId: voice_group-a\n  detailVoiceGroupId: voice_group-a\n",
            "Costume.yaml": "- voiceGroupId: voice_group-a\n",
            "HomeMotion.yaml": "- characterId: amao\n  voiceAssetId: sud_vo_one\n",
            "Voice.yaml": "- page: StoryIdol\n  voiceAssetId: sud_vo_one\n"
                          "- page: FuturePage\n  voiceAssetId: sud_vo_future\n",
            "NewMotion.yml": "\ufeff- nested:\r\n    voiceAssetIds:\r\n    - sud_vo_future\r\n    - sud_vo_adv_skip\r\n"
                             "- voiceAssetIds:\r\n  - unexpected_value\r\n",
            "SupportCardFlavor.yaml": "- voiceAssetId: sud_vo_native\n",
            "VoiceRoster.yaml": "- voiceAssetId: sud_vo_index\n",
            "AssetDownload.yaml": "- name: sud_vo_one.acb\n- name: sud_vo_adv_scene.acb\n",
            "NoVoice.yaml": '- note: "\x10"\n  voiceAssetId: ""\n',
        }
        refs, count, unusual = parse_files(files)
        self.assertEqual(count, len(files))
        self.assertEqual(unusual, {"NewMotion.voiceAssetIds": 1})
        self.assertEqual(set(refs), {"sud_vo_one", "sud_vo_future", "sud_vo_native", "sud_vo_index"})
        rows = scanner.compare(refs, [], {}, set())
        self.assertEqual(rows["sud_vo_one"]["scope"], "首批")
        self.assertEqual(rows["sud_vo_one"]["characters"], ["amao"])
        self.assertEqual(set(rows["sud_vo_one"]["scenes"]), {"卡牌主页", "卡牌详情", "服装专属", "主页互动", "偶像剧情"})
        self.assertEqual(set(rows["sud_vo_future"]["unknown"]), {"Voice.page=FuturePage", "NewMotion.voiceAssetIds"})
        self.assertEqual(rows["sud_vo_native"]["scope"], "原生文本候选")
        self.assertEqual(rows["sud_vo_index"]["scope"], "仅索引")

    def test_manifest_matches_complete_ids_and_separates_catalog_status(self):
        items = [{"name": name, "size": 5, "object_name": "a"} for name in
                 ("sud_vo_a-12.acb", "sud_vo_adv_intro.acb", "sud_vo_a-1.txt", "bgm.acb")]
        resources, adv = scanner.voice_resources({"resources": items})
        self.assertEqual(adv, 1)
        catalog = [{"voiceAssetId": "sud_vo_b", "zh": "中文", "reviewed": True},
                   {"voiceAssetId": "sud_vo_c", "ja": "原文"}, {"voiceAssetId": "sud_vo_d"}]
        rows = scanner.compare({"sud_vo_a-1": {"scenes": {"亲密度"}}}, catalog, resources, set())
        self.assertIsNone(rows["sud_vo_a-1"]["resource"])
        self.assertEqual(rows["sud_vo_a-12"]["scope"], "仅清单待分类")
        self.assertEqual(scanner.stats(rows.values()), [5, 1, 2, 1, 1, 5])
        self.assertEqual(rows["sud_vo_c"]["status"], "待翻译")
        self.assertEqual(rows["sud_vo_d"]["status"], "待识别")
        self.assertTrue(rows["sud_vo_b"]["reviewed"])
        with self.assertRaisesRegex(ValueError, "冲突"):
            scanner.voice_resources({"resources": items + [dict(items[0], object_name="changed")]})

    def test_update_distinguishes_reuse_waiting_replacement_and_removal(self):
        meta = {"size": 5, "object": "a"}
        prior = scanner.compare({"wait": {"scenes": {"摄影"}}}, [{"voiceAssetId": "review", "zh": "好"}],
                                dict.fromkeys(["reuse", "replace", "remove", "same", "gone"], meta), set())
        current = scanner.compare({"wait": {"scenes": {"摄影"}},
                                   "reuse": {"scenes": {"竞技场"}, "sources": {"PvpRateMotion.voiceAssetId"}},
                                   "remove": {"scenes": {"考试"}}},
                                  [{"voiceAssetId": "review", "zh": "好", "reviewed": True}],
                                  {"wait": meta, "reuse": meta, "replace": dict(meta, object="b"),
                                   "new": meta, "same": meta}, set())
        self.assertEqual(scanner.changes_since(prior, prior), {})
        diff = scanner.changes_since(prior, current)
        self.assertEqual(diff, {"new": ["首次出现"], "gone": ["不再出现"], "wait": ["清单新增"],
                                "replace": ["资源元数据变化"], "review": ["收录或校对状态变化"],
                                "reuse": ["场景变化", "主表引用变化"], "remove": ["清单移除", "场景变化"]})
        csv_text = scanner.csv_report({"changes": diff, "voices": current}, prior)
        records = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(records[-1]["voiceAssetId"], "same")
        self.assertEqual(len(records), len(current) + 1)
        self.assertEqual(next(r for r in records if r["voiceAssetId"] == "gone")["与上次差异"], "不再出现")

    def test_menu_scan_does_not_start_pipeline(self):
        with patch.object(run, "Pipeline") as pipeline, patch.object(run, "run_child") as child, \
             patch.object(scanner, "scan") as scan:
            run.MenuApp().tool("scan")
            scan.assert_called_once_with(scanner.ROOT)
            pipeline.assert_not_called()
            child.assert_not_called()

    def test_scan_only_writes_reports_and_preserves_previous_on_failure(self):
        prior = None
        refs = {"sud_vo_one": {"scenes": {"主页互动"}, "sources": {"HomeMotion.voiceAssetId"}}}
        item = {"name": "sud_vo_one.acb", "size": 6, "object_name": "a"}
        with patch.object(scanner, "read_master", return_value=(refs, 1, {})), \
             patch.object(scanner, "read_json", side_effect=lambda p, default=None:
                          {"voices.json": [], "voice_scan.json": prior}.get(p.name, default)), \
             patch.object(scanner, "load_octo_client") as factory, patch.object(Path, "is_file", return_value=False), \
             patch.object(Path, "write_bytes") as write, patch.object(Path, "replace") as replace, \
             patch("builtins.print"):
            client = factory.return_value
            client.manifest.return_value = {"version": 210100, "revision": 2, "resources": [item]}
            prior = scanner.scan(output_dir=scanner.ROOT)
            self.assertIsNone(prior["changes"])
            self.assertEqual([call.args[0].name for call in replace.call_args_list],
                             ["voice_scan.md", "voice_scan.csv", "voice_scan.json"])
            self.assertTrue(write.call_args_list[1].args[0].startswith(b"\xef\xbb\xbf"))
            client.version = 205100
            client.manifest.return_value["revision"] += 1
            current = scanner.scan(output_dir=scanner.ROOT)
            self.assertEqual(client.version, 210100)
            self.assertEqual(current["changes"], {})
            write.reset_mock()
            replace.reset_mock()
            client.manifest.return_value["resources"] = []
            with self.assertRaisesRegex(ValueError, "Octo"):
                scanner.scan(output_dir=scanner.ROOT)
            client.manifest.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                scanner.scan(output_dir=scanner.ROOT)
            client.download.assert_not_called()
            write.assert_not_called()
            replace.assert_not_called()


if __name__ == "__main__":
    unittest.main()
