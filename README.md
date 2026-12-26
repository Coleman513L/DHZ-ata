# DHZ-ata · Depth Hazard Zone 自动标签组装器 / automatic tag assembler

**ver0.61** · 2026-12-26 · 发布档 / release build

离线运行的提示词组装器：本地把游戏式的门 / 标签抽签组装成 e621 风格的英文 prompt，不联网、不调用模型。选好左栏的类别树，点生成，复制即可拿去图像生成器使用。

An offline prompt assembler: a local gate/tag lottery that builds e621-style English prompts — no network, no models. Pick states on the left tree, hit Generate, copy the result into your image generator.

> 使用前请阅读 [NOTICE.md](NOTICE.md) 的内容边界与免责声明；安装、移动、默认值见 [USAGE.md](USAGE.md)；更新摘要见 [CHANGELOG_ver0.61.md](CHANGELOG_ver0.61.md)。
> Read [NOTICE.md](NOTICE.md) for boundaries and disclaimer before use; see [USAGE.md](USAGE.md) for setup and defaults; see [CHANGELOG_ver0.61.md](CHANGELOG_ver0.61.md) for the change summary.

## ver0.61 更新摘要 / Highlights

**中文**
- GUI 大改，修复了一些小错误。
- 提示词组装：机位槽调整。
- 新增 HOT 热度加权（测试版）。
- 存档机制更新，更方便用户自定义样式。
- 文件读写全链路显式使用 UTF-8。

**English**
- Major GUI overhaul; fixed a few minor bugs.
- Prompt assembly: camera slot adjustments.
- Added HOT popularity weighting (beta).
- Style storage updated for easier custom styles.
- Explicit UTF-8 throughout file reads and writes.

## 下载 / Downloads

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `DHZ-ata-ver0.61-win64.zip` | `D2BA5142DAF4B8B8C8B0D0FF52A8264168B3B59637D216A9D385DD6B6229C3CB` | 18,455,504 B |
| `DHZ-ata-v0.61.exe`（包内 / inside zip） | `04493F6B01A8553005ABA16179EBC0B59772DFEFA4E53F057A6099EF5190B9F8` | 1,613,256 B |
| `DHZ-ata-v0.61-source.zip` | `4F1E6DCAB6437AE5ECED45FC1A38F20B03CCDAB25B0ACD99B9C49E6F6A02AB98` | 7,845,500 B |

解压 `DHZ-ata-ver0.61-win64.zip` 后双击 `DHZ-ata-v0.61.exe`；整个文件夹一起移动，不要只搬 exe。

Unzip `DHZ-ata-ver0.61-win64.zip` and run `DHZ-ata-v0.61.exe`; move the whole folder, never the exe alone.

## 源码 / Source

`DHZ-ata-v0.61-source.zip` 内含（33 files）：

- `src/`：`assemble.py`、`assemble_caption.py`、`assemble_random.py`、`check_prompt.py`、`dhz_cli.py`、`dhz_gui2.py`、`dhz_i18n.py`、`dhz_leaf_zh.py`、`dhz_paths.py`、`dhz_widgets.py`、`preset_store.py`、`rules_loader.py`、`tag_sources.py`
- `data/`：131 / 139 / 150 / 168 / 169 / 184 / 185 / 186_hot_20261211 / `gui_params.json`、`61_artist_index.csv`、`171_artist_gender_pool_20261212.csv`（画师两张仅表头）
- `corpus/lexicon/lexicon_states.txt`
- 文档：`USAGE.md`、`NOTICE.md`、`PACKAGE_INFO.txt`、`CHANGELOG_ver0.61.md`、`LICENSE`
- 构建：`DHZ-v061.spec`、`dhz.ico`、`requirements.txt`

## 包结构 / Package layout

```
DHZ-ata-ver0.61/
  DHZ-ata-v0.61.exe      启动器 / launcher
  _internal/             运行时与打包代码（不要删、不要单独搬走）/ runtime, keep together
  data/                  规则与词库 / rules & vocab data
  corpus/lexicon/lexicon_states.txt
  USAGE.md · NOTICE.md · PACKAGE_INFO.txt · CHANGELOG_ver0.61.md · LICENSE
```

## Verified data files

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `data/131_species_pool_v2.csv` | `4D9AA98EC13ADBC711C6E81A502E3EB6B8737EA0FEEECF2F35D84F80A8B822F0` | 37,001 B |
| `data/139_base_tags.csv` | `4EA30A19339C4AD388EE49BACBB89CC3F82F3C67FAD68E62B15D6FCCDFD634E1` | 17,911 B |
| `data/150_rules.json` | `D3D593246B538D4E7458315F82E8C12EB80618CB8406C3F9309F73585BB54FE9` | 98,518 B |
| `data/168_scene_dlc.json` | `BA55EDAA397C40DACFF66135B1141C82534BAE6039424B2B2E7F538E55396F9F` | 11,342 B |
| `data/169_background_classes.json` | `42600C14D3D59FFA40ECE739FF3AE93D120B7C12CF7B6A0D9384F98E67E81E14` | 10,612 B |
| `data/184_species_taxonomy.csv` | `DC05EAC1A8E1B33C8B3651C284C7FD1063D12B6E4AA26C26239B989CB55CA602` | 41,264 B |
| `data/185_species_blank_branches.json` | `AA810B47F989056463FFBBF5F9B2EA3CBA48EC69D991176650952E131D8C97AD` | 1,677 B |
| `data/186_hot_20261211.json` | `F425789631AD6B8BE465634942064B678E102647BB2592DAE6B92280C66B78FB` | 39,981 B |
| `data/gui_params.json` | `DA98E12E551DA6E6AD9F00A5624929C86814D12EAA2878EEFC988394447CC000` | 99 B |
| `data/61_artist_index.csv`（仅表头 / header only） | `1677713AE54D0EF38DEA2D1C32F1AFC439664BA435343E136EBBE2F5C311770A` | 57 B |
| `data/171_artist_gender_pool_20261212.csv`（仅表头 / header only） | `B40FCA4882E1C9A95B3B2EEA073E64F99B94F81B76D21C98CBD2BAB8B7C6A891` | 27 B |
| `corpus/lexicon/lexicon_states.txt` | `C800CE5A1E907CECE377592A73463D736811E6B641EA5906A24B51CDAB82B38A` | 17,410,584 B |

**Package total**：package = 998 files / 41,921,378 B（压缩包 18,455,504 B）；source = 33 files / 18,530,492 B（压缩包 7,845,500 B）。

## 构建 / Build

- Python 3.10+；依赖见 `requirements.txt`（仅 PyInstaller 打包所需，运行不需要 Python）。
- 从 source 根目录运行 `pyinstaller --noconfirm --clean DHZ-v061.spec`，产物在 `dist/DHZ-ata-v0.61/`。

## 测试 / Tests

- `DHZ-ata-v0.61.exe --selftest` 退出码 0。
- 公开版无内置画师标签、无内置预置样式；画师门默认为空，需用户自行添加。

## 许可 / License

MIT。见 [LICENSE](LICENSE)。公开版不含任何模型、图片或画师标签；用户自行添加的标签由用户负责。详见 [NOTICE.md](NOTICE.md)。

MIT. See [LICENSE](LICENSE). The public release bundles no models, images or artist tags; user-added tags are the user's responsibility. See [NOTICE.md](NOTICE.md).
