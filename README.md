# DHZ-ata · Depth Hazard Zone 自动标签组装器 / automatic tag assembler

**ver0.55** · 2026-12-18 · 发布档 / release build

离线运行的提示词组装器：本地把游戏式的门 / 标签抽签组装成 e621 风格的英文 prompt，不联网、不调用模型。选好左栏的类别树，点生成，复制即可拿去图像生成器使用。

An offline prompt assembler: a local gate/tag lottery that builds e621-style English prompts — no network, no models. Pick states on the left tree, hit Generate, copy the result into your image generator.

> 使用前请阅读 [NOTICE.md](NOTICE.md) 的内容边界与免责声明；安装、移动、默认值见 [USAGE.md](USAGE.md)；详细修复见 [修复日志_CHANGELOG_ver0.55.md](修复日志_CHANGELOG_ver0.55.md)。
> Read [NOTICE.md](NOTICE.md) for boundaries and disclaimer before use; see [USAGE.md](USAGE.md) for setup and defaults; full fix details are in [修复日志_CHANGELOG_ver0.55.md](修复日志_CHANGELOG_ver0.55.md).

## ver0.55 更新摘要 / Highlights

**中文**
- 界面：22 门，新增「辅助视角」门（9 个角度词从机位移出）；机位只保留 `front_view` / `from_side` / `rear_view`；景别加 `wide shot`；中文界面覆盖 22 门、分支、1195 个深层叶子与参数（只改显示，prompt 仍英文原 tag）；主题叶 `serpentine` 显示名改为 `Draconcopode`。
- 主题与规则：新增 `lgbt` 主题（默认开：单人 16% / 双人 22%）；`seductive` / `playful` / `shy` / `serious` / `confident` / `submissive` / `dominant` 7 个词只归动作槽，删除「性格」槽；全局槽序固定为 数量 → 物种 → 特征 → 发/眼 → 性别 → 年龄 → 体型 → 服装 → 器官 → POV → 动作 → 表情 → 视线 → 机位 → 景别 → 辅助视角 → 状态 → 气液。
- POV：POV 门并入主题门；POV 视线只留 `looking at viewer` / `looking_aside` / `eye_contact`，solo 禁 `looking_at_another`；`first_person_view` 移入 POV 开头；legless POV 不输出配对词，禁 `coiling` 与触手缠绕类。
- 形态与物种：serpentine 只允许 `snake` / `cobra` / `naga`（带 `draconcopode` 锚与 naga 的 `snake` 基础种）；写实画风禁用 legless；legless 禁全部 butt 相关、保留 hips；cloaca 角色全程禁 anus/anal 词并改用 cloaca 词；非人形态体型词去性别后缀。
- 物种数据：自动随机物种池只纳入 posts ≥ 500 的可用物种（`auto_species_min_posts: 500`，`extra_species` 豁免）并修复新类群分组（池 404 条）；物种叶「必须 / 禁止」真正接入抽取（solo/duo）；移除 13 个 IP 种族，`deathclaw` 归鳞类；猪/昆虫/节肢/软体只留 17 个分支槽位骨架；写入 `common_hippopotamus`；现 131 = 653 行、184 = 654 行。
- 效果词：手部物品动作压到约 5%（`effect_verb_prob` 0.32 → 0.05，覆盖 holding / grabbing / touching 等）；BDSM 禁止时服装配饰池排除 harness 类。

**English**
- UI: 22 gates; new auxiliary-view gate (9 angle tags moved out of camera); camera keeps only `front_view` / `from_side` / `rear_view`; `wide shot` added to shot size; Chinese UI covers all 22 gates, branches, 1,195 leaves and parameter labels (display only; prompts stay English tags); theme leaf `serpentine` displays as `Draconcopode`.
- Themes & rules: new `lgbt` theme (on by default: 16% solo / 22% duo); the seven words `seductive` / `playful` / `shy` / `serious` / `confident` / `submissive` / `dominant` appear only in the action slot and the personality slot is removed; fixed global slot order: count → species → features → hair/eyes → gender → age → build → clothing → organs → POV → actions → expression → gaze → camera → shot → auxiliary view → state → fluids/gas.
- POV: POV gate merged into the theme gate; POV gaze only `looking at viewer` / `looking_aside` / `eye_contact`, solo forbids `looking_at_another`; `first_person_view` leads POV; legless POV omits pair tags and forbids `coiling` and tentacle-wrap tags.
- Forms & species: serpentine allows only `snake` / `cobra` / `naga` (with `draconcopode` anchor and `snake` base for naga); realistic style disables legless; legless forbids every butt-related tag but keeps hips; cloaca characters forbid all anus/anal tags and use cloaca tags; non-human build tags lose gender suffixes.
- Species data: auto species pool only includes usable rows with posts ≥ 500 (`auto_species_min_posts: 500`, `extra_species` exempt) with fixed group mapping (pool = 404); species-leaf must/forbid now constrains generation (solo/duo); 13 IP species removed, `deathclaw` moved to scalie; pig/insect/arthropod/mollusk keep 17 blank branch skeletons; `common_hippopotamus` added; 131 = 653 rows, 184 = 654 rows.
- Effect verbs: hand-held item actions cut to about 5% (`effect_verb_prob` 0.32 → 0.05, covering holding / grabbing / touching etc.); clothing accessory pool excludes harness when BDSM is forbidden.

## 下载 / Downloads

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `DHZ-ata-v0.55-win64.zip` | `EA10E2C9FF3F554982B5A1F156B099E3DD83A9264C0F6A94B64898BBF010EE70` | 18,257,374 B |
| `DHZ-ata-v0.55.exe`（包内 / inside zip） | `5108B90965D968BB280FDD1923D00211014EBF1A1CBF6682880646C65872AD70` | 1,466,789 B |
| `DHZ-ata-v0.55-source.zip` | `3A2C2AC83CA22DBAC67E4928B1D8CDE1E938D13820D768C7AB1A2E0C14C55B9A` | 7,922,973 B |

解压 `DHZ-ata-v0.55-win64.zip` 后双击 `DHZ-ata-v0.55.exe`；整个文件夹一起移动，不要只搬 exe。

Unzip `DHZ-ata-v0.55-win64.zip` and run `DHZ-ata-v0.55.exe`; move the whole folder, never the exe alone.

## 源码 / Source

`DHZ-ata-v0.55-source.zip` 内含（41 files）：

- `src/`：`assemble_random.py`、`assemble.py`、`check_prompt.py`、`dhz_cli.py`、`dhz_gui2.py`、`dhz_i18n.py`、`dhz_leaf_zh.py`、`dhz_paths.py`、`rules_loader.py`、`tag_sources.py`
- `data/`：131 / 139 / 150 / 168 / 169 / 184 / 185、`gui_params.json`、`presets/preset_author.json`、`61_artist_index.csv`、`171_artist_gender_pool_20261212.csv`
- `corpus/lexicon/lexicon_states.txt`
- 文档：`USAGE.md`、`NOTICE.md`、`PACKAGE_INFO.txt`、`测试说明_TESTING_ver0.55.txt`、`CHANGELOG_ver0.55.md`、`修复日志_CHANGELOG_ver0.55.md`、`LICENSE`
- 构建：`DHZ-v055.spec`、`dhz.ico`、`requirements.txt`

## 包结构 / Package layout

```
DHZ-ata-ver0.55/
  DHZ-ata-v0.55.exe      启动器 / launcher
  _internal/             运行时与打包代码（不要删、不要单独搬走）/ runtime, keep together
  data/                  规则与词库 / rules & vocab data
  corpus/lexicon/lexicon_states.txt
  USAGE.md · NOTICE.md · PACKAGE_INFO.txt · LICENSE
  测试说明_TESTING_ver0.55.txt · CHANGELOG_ver0.55.md · 修复日志_CHANGELOG_ver0.55.md
```

## Verified data files

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `data/131_species_pool_v2.csv` | `840115059F90A456526BA626579A47B6AB8B1738E9BEA9B7DB84F0156440027D` | 40,975 B |
| `data/150_rules.json` | `B645402672A6E129FAE7F0F931291CFEC8A600719359049510FFE199FDDFFC45` | 93,309 B |
| `data/168_scene_dlc.json` | `BB784B4F7923889E42C333716FBBFD51E65336508E299B9F8F42D187F1E2565D` | 11,583 B |
| `data/169_background_classes.json` | `67D410FA1113310130BD5DBC70B85ABC8FE6825789E7497098026B8E3747C1E5` | 10,989 B |
| `data/184_species_taxonomy.csv` | `CDC3DDF9B3AFB5D53A8BBD93821B80147D5E5003B27CAA51775639D9D45E950B` | 45,830 B |
| `data/185_species_blank_branches.json` | `5DDCA86358309D7DE3536828FA5F5CF33C848307132D736C49073CE26BF904FA` | 1,788 B |
| `data/presets/preset_author.json` | `194399631DD7BEF60E2F95A47743CD0F254A2980F3E4EB04B49319ED71049802` | 6,945 B |
| `data/61_artist_index.csv`（仅表头 / header only） | `1677713AE54D0EF38DEA2D1C32F1AFC439664BA435343E136EBBE2F5C311770A` | 57 B |
| `data/171_artist_gender_pool_20261212.csv`（仅表头 / header only） | `B40FCA4882E1C9A95B3B2EEA073E64F99B94F81B76D21C98CBD2BAB8B7C6A891` | 27 B |
| `corpus/lexicon/lexicon_states.txt` | `C800CE5A1E907CECE377592A73463D736811E6B641EA5906A24B51CDAB82B38A` | 17,410,584 B |

**Package total**：package = 999 files / 41,783,901 B（压缩包 18,257,374 B）；source = 41 files / 18,644,963 B（压缩包 7,922,973 B）。

## 构建 / Build

- Python 3.10+；依赖见 `requirements.txt`（仅 PyInstaller 打包所需，运行不需要 Python）。
- 从 source 根目录运行 `pyinstaller --noconfirm --clean DHZ-v055.spec`，产物在 `dist/DHZ-ata-v0.55/`。

## 测试 / Tests

- `DHZ-ata-v0.55.exe --selftest` 退出码 0；GUI 启动冒烟正常，标题 `DHZ Assembler · ver0.55`。
- 源码默认自测：PASS 86 / FAIL 0 / WARN 0 / SKIP 0；扩展 `--full`（隔离本机画师 overlay）：PASS 87 / FAIL 0 / WARN 0 / SKIP 0；门套件：PASS 27 / FAIL 0。
- 回归：SFW 1200 + NSFW 1200（0 ERROR / 1 WARN）、双人 SFW+NSFW 各 400。
- 详见 `测试说明_TESTING_ver0.55.txt`。

## 许可 / License

MIT。见 [LICENSE](LICENSE)。公开版不含任何模型、图片或画师标签；用户自行添加的标签由用户负责。详见 [NOTICE.md](NOTICE.md)。

MIT. See [LICENSE](LICENSE). The public release bundles no models, images or artist tags; user-added tags are the user's responsibility. See [NOTICE.md](NOTICE.md).
