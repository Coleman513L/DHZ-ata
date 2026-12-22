# DHZ-ata · Depth Hazard Zone 自动标签组装器 / automatic tag assembler

**ver0.58** · 2026-12-23 · 发布档 / release build

离线运行的提示词组装器：本地把游戏式的门 / 标签抽签组装成 e621 风格的英文 prompt，不联网、不调用模型。选好左栏的类别树，点生成，复制即可拿去图像生成器使用。

An offline prompt assembler: a local gate/tag lottery that builds e621-style English prompts — no network, no models. Pick states on the left tree, hit Generate, copy the result into your image generator.

> 使用前请阅读 [NOTICE.md](NOTICE.md) 的内容边界与免责声明；安装、移动、默认值见 [USAGE.md](USAGE.md)；更新摘要见 [CHANGELOG_ver0.58.md](CHANGELOG_ver0.58.md)。
> Read [NOTICE.md](NOTICE.md) for boundaries and disclaimer before use; see [USAGE.md](USAGE.md) for setup and defaults; see [CHANGELOG_ver0.58.md](CHANGELOG_ver0.58.md) for the change summary.

## ver0.58 更新摘要 / Highlights

**中文**
- 在 ver0.57 基础上：整理并扩充词池与门类（含状态、液体、胸肌/男性乳房等组），调整若干动作词的归类与出现频率（如降低 stretching 的出场率），移除不宜再出现的相关标签；另含少量修复与措辞调整。详见 `CHANGELOG_ver0.58.md`。

**English**
- Building on ver0.57: pools and gate groups are expanded and tidied (including status, fluids, pecs/moobs and related groups); some action tags are reclassified or made less frequent (e.g. stretching appears less often), and certain tags are removed; plus minor fixes and wording clean-up. See `CHANGELOG_ver0.58.md`.

## 下载 / Downloads

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `DHZ-ata-ver0.58-win64.zip` | `6B98D0211FD74976B1F332E72ADE20BEC0F3CA962642167E47CA2A5F920DE48E` | 18,243,533 B |
| `DHZ-ata-v0.58.exe`（包内 / inside zip） | `2899740705EA6D97C8D9E5764A183472FB8DCE4CE16DDE7A1DFC9E298C52D1E0` | 1,486,881 B |
| `DHZ-ata-v0.58-source.zip` | `F31E2E96C5371BB6DBF78AD910050BA961FCA3D401445041A922999E3E4A866B` | 7,713,228 B |

解压 `DHZ-ata-ver0.58-win64.zip` 后双击 `DHZ-ata-v0.58.exe`；整个文件夹一起移动，不要只搬 exe。

Unzip `DHZ-ata-ver0.58-win64.zip` and run `DHZ-ata-v0.58.exe`; move the whole folder, never the exe alone.

## 源码 / Source

`DHZ-ata-v0.58-source.zip` 内含（30 files）：

- `src/`：`assemble_random.py`、`assemble.py`、`check_prompt.py`、`dhz_cli.py`、`dhz_gui2.py`、`dhz_i18n.py`、`dhz_leaf_zh.py`、`dhz_paths.py`、`rules_loader.py`、`tag_sources.py`
- `data/`：131 / 139 / 150 / 168 / 169 / 184 / 185、`gui_params.json`、`presets/preset_author.json`、`61_artist_index.csv`、`171_artist_gender_pool_20261212.csv`
- `corpus/lexicon/lexicon_states.txt`
- 文档：`USAGE.md`、`NOTICE.md`、`PACKAGE_INFO.txt`、`CHANGELOG_ver0.58.md`、`LICENSE`
- 构建：`DHZ-v058.spec`、`dhz.ico`、`requirements.txt`

## 包结构 / Package layout

```
DHZ-ata-ver0.58/
  DHZ-ata-v0.58.exe      启动器 / launcher
  _internal/             运行时与打包代码（不要删、不要单独搬走）/ runtime, keep together
  data/                  规则与词库 / rules & vocab data
  corpus/lexicon/lexicon_states.txt
  USAGE.md · NOTICE.md · PACKAGE_INFO.txt · CHANGELOG_ver0.58.md · LICENSE
```

## Verified data files

| 文件 / File | SHA-256 | 大小 / Size |
|---|---|---:|
| `data/131_species_pool_v2.csv` | `4D9AA98EC13ADBC711C6E81A502E3EB6B8737EA0FEEECF2F35D84F80A8B822F0` | 37,001 B |
| `data/139_base_tags.csv` | `4EA30A19339C4AD388EE49BACBB89CC3F82F3C67FAD68E62B15D6FCCDFD634E1` | 17,911 B |
| `data/150_rules.json` | `80CE32EDD034D3A66E907322168C80997A31F933147A2A386D0573FD7AD6EEBB` | 98,037 B |
| `data/168_scene_dlc.json` | `BA55EDAA397C40DACFF66135B1141C82534BAE6039424B2B2E7F538E55396F9F` | 11,342 B |
| `data/169_background_classes.json` | `CADAF432CA51F4C9FD9BA50D0915DC8E3E15F7D5F71D99FA94C4F6FA6B69A206` | 10,534 B |
| `data/184_species_taxonomy.csv` | `DC05EAC1A8E1B33C8B3651C284C7FD1063D12B6E4AA26C26239B989CB55CA602` | 41,264 B |
| `data/185_species_blank_branches.json` | `4C4BD773A03B5811F3E63B29386B07757B31187253D9525F914376EE4F21DBEF` | 1,766 B |
| `data/gui_params.json` | `DA98E12E551DA6E6AD9F00A5624929C86814D12EAA2878EEFC988394447CC000` | 99 B |
| `data/presets/preset_author.json` | `0619253851C0DADC4CB9ED43C65367865B395C09EC90406C919BECC9A2699B93` | 1,450 B |
| `data/61_artist_index.csv`（仅表头 / header only） | `1677713AE54D0EF38DEA2D1C32F1AFC439664BA435343E136EBBE2F5C311770A` | 57 B |
| `data/171_artist_gender_pool_20261212.csv`（仅表头 / header only） | `B40FCA4882E1C9A95B3B2EEA073E64F99B94F81B76D21C98CBD2BAB8B7C6A891` | 27 B |
| `corpus/lexicon/lexicon_states.txt` | `C800CE5A1E907CECE377592A73463D736811E6B641EA5906A24B51CDAB82B38A` | 17,410,584 B |

**Package total**：package = 997 files / 41,708,151 B（压缩包 18,243,533 B）；source = 30 files / 18,198,823 B（压缩包 7,713,228 B）。

## 构建 / Build

- Python 3.10+；依赖见 `requirements.txt`（仅 PyInstaller 打包所需，运行不需要 Python）。
- 从 source 根目录运行 `pyinstaller --noconfirm --clean DHZ-v058.spec`，产物在 `dist/DHZ-ata-v0.58/`。

## 测试 / Tests

- `DHZ-ata-v0.58.exe --selftest` 退出码 0。

## 许可 / License

MIT。见 [LICENSE](LICENSE)。公开版不含任何模型、图片或画师标签；用户自行添加的标签由用户负责。详见 [NOTICE.md](NOTICE.md)。

MIT. See [LICENSE](LICENSE). The public release bundles no models, images or artist tags; user-added tags are the user's responsibility. See [NOTICE.md](NOTICE.md).
