# DHZ-ata · Depth Hazard Zone 自动标签组装器 / automatic tag assembler

**ver0.57** · 2026-12-20 · 发布档 / release build

离线运行的提示词组装器：本地把游戏式的门 / 标签抽签组装成 e621 风格的英文 prompt，不联网、不调用模型。选好左栏的类别树，点生成，复制即可拿去图像生成器使用。

An offline prompt assembler: a local gate/tag lottery that builds e621-style English prompts — no network, no models. Pick states on the left tree, hit Generate, copy the result into your image generator.

> 使用前请阅读 [NOTICE.md](NOTICE.md) 的内容边界与免责声明；安装、移动、默认值见 [USAGE.md](USAGE.md)；更新摘要见 [CHANGELOG_ver0.57.md](CHANGELOG_ver0.57.md)。
> Read [NOTICE.md](NOTICE.md) for boundaries and disclaimer before use; see [USAGE.md](USAGE.md) for setup and defaults; see [CHANGELOG_ver0.57.md](CHANGELOG_ver0.57.md) for the change summary.

## ver0.57 更新摘要 / Highlights

**中文**
- 本版本主要是针对 NSFW 相关内容的拓展与修补，另含若干缺陷修复与数据更新；具体细项不逐条展开，详见 `CHANGELOG_ver0.57.md`。

**English**
- This release is mainly NSFW-related expansions and fixes, plus assorted bug fixes and data updates; detailed items are not listed individually here — see `CHANGELOG_ver0.57.md`.

## 下载 / Downloads

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `DHZ-ata-v0.57-win64.zip` | `BC570D0FFF9A77B3A082E13117D55C609A86D513AD2CFF4FEE50956997BC6DD4` | 18,238,511 B |
| `DHZ-ata-v0.57.exe`（包内 / inside zip） | `623F7F75E89D3A6F35F8483CAE08D1AD08E70557D9E18CEE084FE33EFA3C4AA1` | 1,484,158 B |
| `DHZ-ata-v0.57-source.zip` | `D4D1215E8D0BFA233D562DD79C1607E3CFF832BEE79CEA47CC39CF46E5D9A3A9` | 7,709,843 B |

解压 `DHZ-ata-v0.57-win64.zip` 后双击 `DHZ-ata-v0.57.exe`；整个文件夹一起移动，不要只搬 exe。

Unzip `DHZ-ata-v0.57-win64.zip` and run `DHZ-ata-v0.57.exe`; move the whole folder, never the exe alone.

## 源码 / Source

`DHZ-ata-v0.57-source.zip` 内含（30 files）：

- `src/`：`assemble_random.py`、`assemble.py`、`check_prompt.py`、`dhz_cli.py`、`dhz_gui2.py`、`dhz_i18n.py`、`dhz_leaf_zh.py`、`dhz_paths.py`、`rules_loader.py`、`tag_sources.py`
- `data/`：131 / 139 / 150 / 168 / 169 / 184 / 185、`gui_params.json`、`presets/preset_author.json`、`61_artist_index.csv`、`171_artist_gender_pool_20261212.csv`
- `corpus/lexicon/lexicon_states.txt`
- 文档：`USAGE.md`、`NOTICE.md`、`PACKAGE_INFO.txt`、`CHANGELOG_ver0.57.md`、`LICENSE`
- 构建：`DHZ-v057.spec`、`dhz.ico`、`requirements.txt`

## 包结构 / Package layout

```
DHZ-ata-ver0.57/
  DHZ-ata-v0.57.exe      启动器 / launcher
  _internal/             运行时与打包代码（不要删、不要单独搬走）/ runtime, keep together
  data/                  规则与词库 / rules & vocab data
  corpus/lexicon/lexicon_states.txt
  USAGE.md · NOTICE.md · PACKAGE_INFO.txt · CHANGELOG_ver0.57.md · LICENSE
```

## Verified data files

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `data/131_species_pool_v2.csv` | `4D9AA98EC13ADBC711C6E81A502E3EB6B8737EA0FEEECF2F35D84F80A8B822F0` | 37,001 B |
| `data/139_base_tags.csv` | `95449839F862A6043FAC391841AFDA2FA313F74785A1E70A75A418F09C8676B0` | 15,666 B |
| `data/150_rules.json` | `952AA00894C60194E6CAA2C6FEE580C66457272243894EA832DD3D8B6597347A` | 81,374 B |
| `data/168_scene_dlc.json` | `BA55EDAA397C40DACFF66135B1141C82534BAE6039424B2B2E7F538E55396F9F` | 11,342 B |
| `data/169_background_classes.json` | `CADAF432CA51F4C9FD9BA50D0915DC8E3E15F7D5F71D99FA94C4F6FA6B69A206` | 10,534 B |
| `data/184_species_taxonomy.csv` | `DC05EAC1A8E1B33C8B3651C284C7FD1063D12B6E4AA26C26239B989CB55CA602` | 41,264 B |
| `data/185_species_blank_branches.json` | `4C4BD773A03B5811F3E63B29386B07757B31187253D9525F914376EE4F21DBEF` | 1,766 B |
| `data/gui_params.json` | `DA98E12E551DA6E6AD9F00A5624929C86814D12EAA2878EEFC988394447CC000` | 99 B |
| `data/presets/preset_author.json` | `6BB0BFA2BF0AB968919085FC2A6C5C2C962B9F2E82720670B7DAF83C6C16872F` | 1,450 B |
| `data/61_artist_index.csv`（仅表头 / header only） | `1677713AE54D0EF38DEA2D1C32F1AFC439664BA435343E136EBBE2F5C311770A` | 57 B |
| `data/171_artist_gender_pool_20261212.csv`（仅表头 / header only） | `B40FCA4882E1C9A95B3B2EEA073E64F99B94F81B76D21C98CBD2BAB8B7C6A891` | 27 B |
| `corpus/lexicon/lexicon_states.txt` | `C800CE5A1E907CECE377592A73463D736811E6B641EA5906A24B51CDAB82B38A` | 17,410,584 B |

**Package total**：package = 997 files / 41,685,843 B（压缩包 18,238,511 B）；source = 30 files / 18,174,152 B（压缩包 7,709,843 B）。

## 构建 / Build

- Python 3.10+；依赖见 `requirements.txt`（仅 PyInstaller 打包所需，运行不需要 Python）。
- 从 source 根目录运行 `pyinstaller --noconfirm --clean DHZ-v057.spec`，产物在 `dist/DHZ-ata-v0.57/`。

## 测试 / Tests

- `DHZ-ata-v0.57.exe --selftest` 退出码 0。

## 许可 / License

MIT。见 [LICENSE](LICENSE)。公开版不含任何模型、图片或画师标签；用户自行添加的标签由用户负责。详见 [NOTICE.md](NOTICE.md)。

MIT. See [LICENSE](LICENSE). The public release bundles no models, images or artist tags; user-added tags are the user's responsibility. See [NOTICE.md](NOTICE.md).
