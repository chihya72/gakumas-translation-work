# Gakumas Home Voice Translate

Windows 本地气泡语音处理仓库：收录 ACB、复用或转换 WAV、通过 OpenMOSS 转写日语，再复用既有翻译引擎生成简体中文字幕。

本项目已完整合入 `chihya72/gakumas-translation-work` 的 `home-voice/`。原语音仓库的提交历史、人工校对状态和处理资料保留；viewer 与剧情工作台共用工作仓库权限，网页可一次提交多条校对结果，每批生成一个 commit。

## 使用

在 `D:\GIT\gakumas-translation-work\home-voice` 运行 `python -B run.py`，菜单会显示本地进度。日常使用选 1，线上收录异常时选 2。两项都会调用翻译引擎，请留意待译数量。

| 编号 | 功能 | 执行内容 |
| --- | --- | --- |
| 1 | 日常补译 | 快进同步工作仓库 origin/main。读取总表和 ACB，只对缺日文或识别失败的待译条目转换 WAV 并调用 OpenMOSS，随后补译并导出 |
| 2 | 本地完整更新 | 直接从主表和 Octo 检查五类语音、下载缺失 ACB，再执行识别、补译和字幕导出。不依赖线上收录任务 |
| 3 | 高级维护 | 单独运行扫描、收录、识别、翻译、导出、校对与异常检查 |
| 4 | 环境设置 | 检测环境、修改路径和批次、管理本地热词 |
| 0 | 退出 | 关闭菜单 |

**编号已调整。** `--step 1` 和 `--step 2` 均包含翻译。旧版仅下载的命令改为 `python -B run.py --tool collect`。只识别和导出、暂不翻译时用 `python -B run.py --tool review`。

步骤 1 只从工作仓库获取已收录内容，不查询游戏 CDN，不检查游戏主表。同步只允许在 main 快进，不强制重置或暂存本地修改。发生 Git 冲突或同步失败时停止，保留本地工作。步骤 2 以本地工作副本为准，网络允许时建议先同步协作者的校对进度。两个步骤都跳过缺少 ACB、已校对或已有非空中文的记录。只有待识别记录需要 OpenMOSS。没有待翻译批次时跳过翻译 API。

本地识别、翻译、校对和字幕导出不会自动提交。按原流程将工作结果提交并推送到工作仓库 main 后，网页刷新即可看到。WAV、模型和 API 密钥不上传。

## 线上自动收录

工作仓库的 [Collect bubble voices](https://github.com/chihya72/gakumas-translation-work/actions/workflows/voice-collect.yml) 每天北京时间 04:47、10:47、16:47、22:47 定时执行，也可在 Actions 手动运行。它与主表仓库的全量差异报告独立运行，定时任务有可能延迟。每次直接检出最新主表 main 并比对 Octo 清单，即使主表版本不变也会重查缺少的音源。

线上只执行收录，更新五类语音的场景标签、ACB、`data\voices.json` 和可用的 Octo 版本。出现变化时一起提交并推送到 main。已有日文、中文和人工校对状态保留。没有变化时不产生提交。如果有人同时在网页完成校对导致推送冲突，工作流不会强制覆盖，可重新运行或等待下一次定时收录。新音频可在[待识别列表](https://chihya72.github.io/gakumas-viewer/home-voice?status=asr)直接试听，线上不运行识别、翻译或字幕导出。

| 网页分类 | 数据标签 | 主表范围 |
| --- | --- | --- |
| 主页 | `home` | 主页互动、卡牌主页及既有主页记录 |
| 亲密度主页 | `dearness` | 亲密度 |
| 换装 | `costume` | 换装互动、服装专属 |
| 培育日程 | `schedule` | 日程候选，游戏端只在玩家点按角色后显示 |
| 登录奖励 | `login` | 登录奖励 |

同一 `voiceAssetId` 只收录一次，在 `data\voices.json` 的 `scenes` 数组保留所有适用标签。共用语音只需校对一次。尚无音频的主表 ID 标为 `audio_missing`，不转换或识别，后续收录自动补齐。

默认 Octo 模式下，`voice_master_repo` 指向主表仓库。本地收录时核对线上 main 和 `voice_master_dir` 的版本。版本不一致或缺少本地文件时，在内存里读取同一次提交的相关主表，不改动主表工作区。若网络请求失败且本地主表完整，会提示并回退到本地版本。只读本地主表可将 `voice_master_repo` 留空。旧版独立项目未配置 `voice_master_dir` 时仍仅收录主页。

## 高级维护与配置

单独执行时使用 `python -B run.py --tool 名称`。使用 `python -B run.py --check` 可直接检测环境。

| 名称 | 操作 |
| --- | --- |
| `scan` | 只生成全量扫描及差异报告 |
| `review` | 从游戏收录并识别、导出，供网页人工校对，不翻译 |
| `collect` | 检查主表、分类并补齐 ACB |
| `convert` | 复用或转换 WAV |
| `asr` | 补齐缺失或失败的日语识别 |
| `translate` | 翻译已有日文、缺少中文的条目 |
| `export` | 导出日中对照和正式中文字幕 |
| `corrections` | 指定范围重新识别、重新翻译或导入导出校对 CSV |
| `status` | 查看本地缺失音源、待处理和异常 ID 明细 |

收录使用内置 `octo_source.py` 和 `data\Character.yaml`，无需启动游戏。下载到本项目 `audio\acb`，音频无需 AssetBundle 解密。配置中的 `octo_client`、`character_master` 和 `voice_master_dir` 均支持以本项目为基准的相对路径。

在本目录为普通 Python 安装下载依赖：

```powershell
python -m pip install -r resource-requirements.txt
```

`Character.yaml` 只用于将角色编号映射为日语名字，识别热词仍读取本项目的 `data\hotwords.json`。识别与翻译需分别准备并配置 OpenMOSS 模型环境和翻译引擎。

`source_mode: "octo"` 为默认来源，设为 `"local"` 可使用原有 `source_acb` 解包目录。`octo_version` 为起始版本，每次按 `+100` 探测 `octo_version_probes` 个后续候选并记住可用版本；`download_workers` 控制下载并发。启动菜单和查看进度不会请求网络。本地收录时读取完整清单，只下载五类语音缺少的 ACB，保留已有音频和人工校对。部分下载失败时先收录成功文件，下次收录时只补缺失文件。

识别时自动启动专用识别子进程，结束后自动关闭并释放模型内存和显存，不启动 OpenMOSS 网页服务。每次启动的进程树归属独立 Windows Job Object，Ctrl+C 只停止本次任务及其子进程，已完成批次保留；不会查找或结束其他程序。

仍保留原来的 PowerShell 阶段入口，在 PowerShell 7 中运行：

```powershell
& (Join-Path 'D:\GIT\gakumas-translation-work\home-voice' 'run.ps1')
```

默认依次执行 collect、convert、asr、prepare、translate、export、status。再次运行仅收录尚未存在的 voiceAssetId，并补齐缺失 WAV、日语和中文。已有 ID 的源 ACB 更新不自动覆盖；需要重处理时由用户明确指定并维护相应数据。

也可以只运行一个阶段，例如：

```powershell
& (Join-Path 'D:\GIT\gakumas-translation-work\home-voice' 'run.ps1') -Stage status
& (Join-Path 'D:\GIT\gakumas-translation-work\home-voice' 'run.ps1') -Stage asr -Only @('sud_vo_system_amao_home_cmmn-03')
```

## 只扫描语音更新

安装 `resource-requirements.txt` 中的依赖后，在本目录运行 `python -B run.py --tool scan`。这一步联网读取 Octo 清单，只读本地原始主表和 `data\voices.json`。不会拉取仓库、下载音频、识别或翻译，也不会修改收录库、配置或正式字幕。日常补译和本地完整更新都不需要先执行扫描。

默认主表路径为 `..\..\gakumas-master-translation-pm\gakumasu-diff\orig`，可在 `config.json` 设置 `voice_master_dir`。独立入口 `voice_scan.py` 支持 `--master-dir` 和 `--output-dir`，传入已有目录。主表版本取自原始主表目录上一级的 `master-version.txt`。

- `exports\voice_scan.md` 汇总场景覆盖量、未收录条目和同名文件大小。首批按五类气泡场景汇总。只出现在资源索引中的历史主页语音仍保留在工作台。按完整 ID 去重，跨场景的同一条语音只在覆盖表计一次。跳过 `sud_vo_adv_` 剧情资源。
- `exports\voice_scan.csv` 可按场景、收录状态、同名 ACB 和来源筛选。变化项排在最前。清单匹配仅说明有同名 ACB，无法据此确认游戏是否已有字幕。原生文本候选和无法判断场景的语音另列。
- `exports\voice_scan.json` 保存本次结果和差异。首次运行或没有上次报告时只统计现有缺口。保留此文件，下次在同一目录运行即可区分首次出现、场景复用、清单增减、对象标识或大小变化、校对状态变化等。清单版本号单独变化不会将语音标成新增。清单请求或主表解析失败时保留上次报告。

自动扫描由主表仓库的 `.github\workflows\voice-scan.yml` 执行。每次主表同步成功后会运行一次，也可手动触发。结果在 Actions 摘要和 `voice-scan` 附件中，前次 JSON 由 Actions 缓存，与本地报告相互独立。缓存失效时按首次运行处理。

## 数据和依赖

- `tools\vgmstream-win64`：完整本地转换工具及许可证，纳入 Git。
- `audio\acb`：原始气泡语音副本，纳入 Git；源文件不移动或删除。
- `audio\wav`：识别输入，保存在本地，Git 忽略。
- `data\hotwords.json`：独立维护的本地日语热词表，分为人名、昵称、歌曲/作品标题、专有词。精简掉客人、学生等通用标签，补齐当前主要角色全名及常用名字。ASR 使用所有分类并去重，不按角色筛选、不注入角色卡或人物背景、不混入中文译法，也不机械替换识别稿。
- `data\name_dictionary.json`：首次收录时复制的旧词典，仅作历史资料；运行时不读取它，也不读取外部 name_dictionary.json。更新本地热词不会自动重识别旧条目；需要时使用高级维护中的“指定语音重跑、导入导出校对 CSV”指定范围。
- `data\asr_hotwords.json`、`asr_prompt.txt`：实际使用的热词与提示。
- `data\asr_results.jsonl`：全新识别的原始输出、时间段和异常重识别记录，按尝试追加保存；早期调试记录也保留，当前采用的文本以 `voices.json` 为准。首次全量处理的最终 1549 条识别全部使用完整的 302 个字典热词。
- `data\voices.json`：按 voiceAssetId 关联音频、说话人、日语、中文和模型来源。可人工校对 ja、zh；已有非空值不会在普通增量运行中覆盖。
- `data\previous_user_subtitles.json`：单独保留旧任务的四条用户已有文本；新项目仍对全部音频重新识别。游戏中的现有字幕不修改。
- `translation\input`、`output`：现有引擎兼容的 CSV，保留完整语音 ID。
- `exports\home_voice_bilingual.json`、`.csv`：日中对照数据。CSV 每条语音占一行，日中字段使用字面量 `\n`，不含字段内部的实际换行；导入时还原换行。JSON 保留实际换行的语义。
- `exports\home_voice_subtitles.json`：新版气泡布局和 `subtitles` 数组，text 为简体中文。布局使用 `leftOffset: 40`、`minBubbleWidth: 296`、`bubbleWidth: 520`、`textPadding: [40, 40]`，移除旧 `screenRect`；enabled、showCueWhenMissing、fontSize 保留本地 UI 配置，缺失时默认 true、false、32。viewer 单条和批量提交均与 `run.py --tool export` 使用相同格式。

外部依赖路径在 `config.json` 中配置。OpenMOSS 复用已有独立 Python、CUDA/BF16 模型和缓存，不复制模型。翻译直接加载 GakumasPreTranslation 的 `.env`、API 实现、模型、角色卡、术语表和只读翻译记忆，不复制密钥，不修改该仓库。按主表角色码读取说话人，主页语音使用独立 home_voice 分类，不注入连续剧情上下文。

ASR 默认每批 8 条，显存不足时自动拆分。翻译每批最多 250 条，同一批只包含一个角色；默认并行处理 3 个独立批次，可通过 `translation_concurrency` 调整。任一请求失败后停止分派新批次，让已经发出的请求保存成功结果。后续生成的 CSV 使用新的批次编号，保留此前输入与输出。

导出时将中文译文中机翻遗留的连续日语笑声 `ふふ` 规范为对应的 `呵呵`，将已发现的繁体字“傭”规范为“佣”，并在总表记录处理标记；日语识别原文和原始机翻 CSV 保留不变。角色名沿用既有配置，包括“手毬／小毬”的写法。

原始 ASR 与机翻均为自动稿，热词只能辅助模型，不保证姓名完全正确。解析失败、截断、整句重复或疑似输出中文的识别会使用更明确的转写提示单条重试，并以 1.1 的重复惩罚避免贪心解码陷入字符循环；重试仍使用全部本地热词，原始记录保留。使用高级维护中的“指定语音重跑、导入导出校对 CSV”或 `-Stage asr -RedoAsr` 可明确重识别选中范围；原文发生变化时清空对应机翻，防止错误复用旧译文。翻译成功逐批保存，再次运行跳过已翻译行；失败请求不在外层原样重复。日中对照包含全部条目。正式字幕只包含非空中文，新加入的待译语音不会阻断已译内容更新。若旧字幕中的 ID 丢失或原译文被清空，会保留原正式文件。仅笑声的识别结果保留 `（笑）` 并标记待复核。

ASR 在生成的完整片段结束时间达到 WAV 实测时长时停止，允许 0.12 秒的末尾时间戳误差；也会停止在剩余音频时长内明显不可能说完的未闭合尾段，只保留此前完整的转写片段，避免声音结束后继续凭热词生成内容。缺说话人标签但保留时间戳的输出也可解析。只清理与前段全文相同、至少 12 个日语字符却落在不超过 0.2 秒内的伪重复尾段，保留正常时长的重复发言。原始输出和完整分段均保留。

若第一次重试仍发生截断或整句循环，再进行一次有限的解码恢复：重复惩罚 1.2、禁止重复 8-token 片段，并要求用 `[laughs]` 标记笑声。正常识别不启用这项限制，所有尝试都保留本地热词和实际解码参数。

## 校对与 viewer

高级维护中的“指定语音重跑、导入导出校对 CSV”可按完整 voiceAssetId、角色码、`@ID列表文件` 或 `*` 选择范围。导出 `exports\home_voice_review.csv`，修改 ja/zh 后再导入。修改日文而不修改中文时，清空对应旧中文；同时填写的新中文会保留。导入先检查所有 ID 和字段，再整体应用。之后可用 `--tool translate` 补齐中文，`--tool export` 导出。

`D:\GIT\gakumas-viewer` 已接入“气泡语音”页，上线后自动从 `chihya72/gakumas-translation-work` 的 `main` 分支下 `home-voice/` 读取数据，用 vgmstream WebAssembly 在浏览器中按需解码 ACB。默认显示未翻译队列，包含仍待音源、待识别或待复核的缺中文记录。可按场景、角色、状态、ID 或台词组合筛选。场景统计基于仓库数据，浏览器草稿不计入已翻译进度。气泡示意优先显示中文，无中文时使用日文，可切换共用场景及日程星标。实际布局由插件读取游戏控件计算。原稿区与仓库内 CSV 显示字面量 `\n`，输入框显示实际换行。页面没有目录选择和导入导出按钮；本地 CSV 维护仍使用 run.py 高级维护中的“指定语音重跑、导入导出校对 CSV”。WAV 只在浏览器内存或本地识别目录中存在，不进 GitHub。

连续校对时，填好日文和中文，点击“加入待提交并下一条”或在文本框按 `Ctrl + Enter`。草稿和待提交清单保存在当前浏览器，切换筛选、翻页和刷新后仍可继续。登录 GitHub 后点“批量提交”，一次提交清单中所有可提交的语音。普通草稿不会提交。编辑已加入的语音会把它改回草稿，需要重新加入。也可点“仅提交本条”。

提交期间可以继续编辑其他语音。新加入的条目留给下一批。同一条语音的日文或中文已被他人改动时，本次提交会停止并保留草稿。可在清单中核对仓库版本，也可以先点“批量提交”保存其余无冲突条目。

viewer 保存的人工日文标记为 `manual_viewer`，CSV 导入标记为 `manual_csv`，普通增量流程保留人工稿。识别期间总表若发生外部校对，保留该修改，原始识别结果仍写入日志供复核。

公开项目：[chihya72/gakumas-translation-work/home-voice](https://github.com/chihya72/gakumas-translation-work/tree/main/home-voice)。在线校对入口：[气泡语音](https://chihya72.github.io/gakumas-viewer/home-voice?status=untranslated)。本地更新完成后将文本与 ACB 同步到工作仓库 main；WAV、模型和 API 密钥不上传。本项目不部署游戏文件，也不会启动或重启游戏。
