# DHZ-ata · Depth Hazard Zone 自动标签组装器 / automatic tag assembler

**ver0.56** · 2026-12-19 · 发布档 / release build

离线运行的提示词组装器：本地把游戏式的门 / 标签抽签组装成 e621 风格的英文 prompt，不联网、不调用模型。选好左栏的类别树，点生成，复制即可拿去图像生成器使用。

An offline prompt assembler: a local gate/tag lottery that builds e621-style English prompts — no network, no models. Pick states on the left tree, hit Generate, copy the result into your image generator.

> 使用前请阅读 [NOTICE.md](NOTICE.md) 的内容边界与免责声明；安装、移动、默认值见 [USAGE.md](USAGE.md)；更新摘要见 [CHANGELOG_ver0.56.md](CHANGELOG_ver0.56.md)。
> Read [NOTICE.md](NOTICE.md) for boundaries and disclaimer before use; see [USAGE.md](USAGE.md) for setup and defaults; see [CHANGELOG_ver0.56.md](CHANGELOG_ver0.56.md) for the change summary.

## ver0.56 更新摘要 / Highlights

**中文**
- **视角与机位**：辅助视角池精简、机位权重归一；视角词按族互斥、别名归一、禁项连带同族，缺失视角词补回对应槽位。
- **界面槽位**：新增独立「眼向」槽；双人关系块移入互动段。
- **主题与规则**：必须组语义改为组内至少一个；全局超级词最多 1 个；`nude` 槽统一规则；静态姿态优先于位移动作；`serpentine` 与 `lgbt` 主题收窄。
- **安全默认与预置档**：启动即套用安全默认（画质、画师、主题禁用）；内置「安全预置档（ver0.56）」（性别仅 male）；载入预置档先重置再套用。
- **画师与服装**：公开版不内置画师标签；画师全池等概率、保持 2–3 个；删除 `keyhole_turtleneck`，新增 `cutout`、`furgonomics` 入服装效果池。
- **物种与数据**：物种表整理；新增 SCP / 地狱客栈 / 星际火狐 条目；IP 角色跳过部分外观槽位；新增 4 个室内背景；数据集为 `131 = 593` 行、`184 = 594` 行。

**English**
- **Views & camera**: slimmer auxiliary-view pool and normalised camera weights; view families are exclusive, aliases normalised, forbids closed over families, and missing view words are inserted into their proper slot.
- **UI slots**: new standalone eye-direction slot; duo relationship block moved into the interaction area.
- **Themes & rules**: must groups mean at least one; at most one huge/hyper word per prompt; unified nude-slot rule; static pose wins over movement; `serpentine` and `lgbt` themes narrowed.
- **Safe defaults & preset**: safe defaults applied on startup (quality, artists, themes forbidden); bundled "Safe preset (ver0.56)" (male only); loading a preset resets selections first.
- **Artists & clothing**: no artist tags bundled in the public build; uniform full-pool sampling, 2–3 artists; `keyhole_turtleneck` removed, `cutout` and `furgonomics` added to the clothing effect pool.
- **Species & data**: species tables cleaned; SCP / Hazbin Hotel / Star Fox entries added; IP characters skip some appearance slots; 4 indoor backgrounds added; datasets are `131 = 593` rows and `184 = 594` rows.

## 下载 / Downloads

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `DHZ-ata-v0.56-win64.zip` | `3ED93B591D5FD3EF737E35A0D6DEE6837ECC21FA98F85715B3B27DBAE5C733E7` | 18,228,731 B |
| `DHZ-ata-v0.56.exe`（包内 / inside zip） | `D3DFCCEB42A655FED56738D2DC644ECE0D8F609ED44F82538AFF0DBB481A316C` | 1,474,302 B |
| `DHZ-ata-v0.56-source.zip` | `18ED49C2D9C6D5EDCBC0D75FEBE463EE85DF8766D4DEB8DA972455A0356A1D0F` | 7,701,958 B |

解压 `DHZ-ata-v0.56-win64.zip` 后双击 `DHZ-ata-v0.56.exe`；整个文件夹一起移动，不要只搬 exe。

Unzip `DHZ-ata-v0.56-win64.zip` and run `DHZ-ata-v0.56.exe`; move the whole folder, never the exe alone.

## 源码 / Source

`DHZ-ata-v0.56-source.zip` 内含（30 files）：

- `src/`：`assemble_random.py`、`assemble.py`、`check_prompt.py`、`dhz_cli.py`、`dhz_gui2.py`、`dhz_i18n.py`、`dhz_leaf_zh.py`、`dhz_paths.py`、`rules_loader.py`、`tag_sources.py`
- `data/`：131 / 139 / 150 / 168 / 169 / 184 / 185、`gui_params.json`、`presets/preset_author.json`、`61_artist_index.csv`、`171_artist_gender_pool_20261212.csv`
- `corpus/lexicon/lexicon_states.txt`
- 文档：`USAGE.md`、`NOTICE.md`、`PACKAGE_INFO.txt`、`CHANGELOG_ver0.56.md`、`LICENSE`
- 构建：`DHZ-v056.spec`、`dhz.ico`、`requirements.txt`

## 包结构 / Package layout

```
DHZ-ata-ver0.56/
  DHZ-ata-v0.56.exe      启动器 / launcher
  _internal/             运行时与打包代码（不要删、不要单独搬走）/ runtime, keep together
  data/                  规则与词库 / rules & vocab data
  corpus/lexicon/lexicon_states.txt
  USAGE.md · NOTICE.md · PACKAGE_INFO.txt · CHANGELOG_ver0.56.md · LICENSE
```

## Verified data files

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `data/131_species_pool_v2.csv` | `0ACD5329058AD04987012B963555C4F432E2872C1A50B5861C590FB9ECB93452` | 37,117 B |
| `data/139_base_tags.csv` | `95449839F862A6043FAC391841AFDA2FA313F74785A1E70A75A418F09C8676B0` | 15,666 B |
| `data/150_rules.json` | `9969325C647C3B0E5A6F21A42DDB018F4164C4A1622B567AF6AB63F98F241885` | 88,240 B |
| `data/168_scene_dlc.json` | `BA55EDAA397C40DACFF66135B1141C82534BAE6039424B2B2E7F538E55396F9F` | 11,342 B |
| `data/169_background_classes.json` | `CADAF432CA51F4C9FD9BA50D0915DC8E3E15F7D5F71D99FA94C4F6FA6B69A206` | 10,534 B |
| `data/184_species_taxonomy.csv` | `22F2911B1A111CEF5C3926007AADA0A4BD8413DA791244F0937CA3EA1FE6ED40` | 41,397 B |
| `data/185_species_blank_branches.json` | `4C4BD773A03B5811F3E63B29386B07757B31187253D9525F914376EE4F21DBEF` | 1,766 B |
| `data/gui_params.json` | `DA98E12E551DA6E6AD9F00A5624929C86814D12EAA2878EEFC988394447CC000` | 99 B |
| `data/presets/preset_author.json` | `55B5A9B54988B9DA495552BDEF444882FAD14BAC781FABB2653AA721F2DE380A` | 2,255 B |
| `data/61_artist_index.csv`（仅表头 / header only） | `1677713AE54D0EF38DEA2D1C32F1AFC439664BA435343E136EBBE2F5C311770A` | 57 B |
| `data/171_artist_gender_pool_20261212.csv`（仅表头 / header only） | `B40FCA4882E1C9A95B3B2EEA073E64F99B94F81B76D21C98CBD2BAB8B7C6A891` | 27 B |
| `corpus/lexicon/lexicon_states.txt` | `C800CE5A1E907CECE377592A73463D736811E6B641EA5906A24B51CDAB82B38A` | 17,410,584 B |

**Package total**：package = 997 files / 41,685,810 B（压缩包 18,228,731 B）；source = 30 files / 18,152,476 B（压缩包 7,701,958 B）。

## 构建 / Build

- Python 3.10+；依赖见 `requirements.txt`（仅 PyInstaller 打包所需，运行不需要 Python）。
- 从 source 根目录运行 `pyinstaller --noconfirm --clean DHZ-v056.spec`，产物在 `dist/DHZ-ata-v0.56/`。

## 测试 / Tests

- `DHZ-ata-v0.56.exe --selftest` 退出码 0。

## 许可 / License

MIT。见 [LICENSE](LICENSE)。公开版不含任何模型、图片或画师标签；用户自行添加的标签由用户负责。详见 [NOTICE.md](NOTICE.md)。

MIT. See [LICENSE](LICENSE). The public release bundles no models, images or artist tags; user-added tags are the user's responsibility. See [NOTICE.md](NOTICE.md).
