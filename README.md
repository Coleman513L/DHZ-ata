# DHZ assembler

**ver 0.54** · Windows x64 · 离线提示词组装器 / offline prompt assembler

DHZ 组装器为兽人 / furry 角色画拼装随机或半受控的 SDXL 提示词。本地工具：不需要账号、不上传数据、不联网。

适配通用的 Illustrious 与 NoobAI 系底模。光线、机位、场景这些变量是受控的——换同一份提示词到不同底模，能相对清楚地看出各底模自己的优势区间。

公开包不内置画师标签：画师门保留为空槽，需要时可在左侧树里自行添加。

DHZ assembler builds random or semi-controlled SDXL prompts for furry / anthro character art. Local tool: no account, no telemetry, no network service.

Works with general Illustrious and NoobAI checkpoints. Light, camera and scene variables are controlled, so the same prompt across different base models shows fairly clearly where each model is strong.

The public package ships with **no built-in artist tags**. The artist gate exists as an empty slot; add your own tags through the GUI tree if you want.

## 0.54

**中文**
- 性别门：禁 `female`/`gynomorph`/`futa` 时性别在抽签前就过滤（单人性别权重、物种性别提示、双人关系池三处）；`forbid futa` 连带 `herm`/`futanari`/`dickgirl`，`forbid gynomorph` 连带 `gynomorph`；剩余性别全为 female 系时 breast 族与 pussy/vulva/vagina 族一并进禁区。
- 男男场景：male receiving POV 固定 `anal_penetration`，观者固定 `male pov`，新增配对矩阵同时写 `male_penetrating_male` 等配对标签；POV 配对方向按角色取（receiving = `anthro_penetrating_human`）。
- 动作词、触手缠绕、液体词都按「场上有没有胸/外阴」过滤；cloaca 物种的男性改 `humanoid_penis`。
- 画师门：tree 里禁止的画师在 2D / 厚涂下不再漏出（画师锚 `by <name>` 不再绕过 forbid；画师门列出全部画师）。
- 画风门：tree 里画风（2D 动画 / 厚涂 / 3D / 写实）的「必须 / 禁止」现在生效——选档只在允许池里抽，必须画风优先；四档全禁时省略画风段。
- 文档：修正 `NOTICE.md` 内容边界表述——含 `blood_from_mouth`、`bleeding` 等血液词（来自液体槽），不含明确的 `gore`、`cooking with furs`、`cooking with humanoids` 等。
- 补充：女体型门补 `top_heavy`；媒介门去掉重复的 rain/snow/fog 叶子；英文界面补齐 6 个场景分支与 3 个画质叶子的英文；作者配置改为只禁用 97 个物种。
- 新增规则键 `pov_pair_by_role`。公开版默认：界面语言英文、默认字号 10。回归：ver0.51 探针 PASS，门禁 300 seed 违禁词 0。

**English** — Gender gate now filters before sampling (solo gender weights, species gender hints, duo relation pool); forbidding futa also blocks herm/futanari/dickgirl, forbidding gynomorph also blocks gynomorph, and when only female-class genders remain, breast and pussy/vulva/vagina words are gated too. Male receiving POV now always writes `anal_penetration` + `male_penetrating_male` with `male pov`; POV pair tags follow the role (`pov_pair_by_role`). Action, tentacle-wrap and fluid pools are filtered by anatomy; cloaca-species males use `humanoid_penis`. Artist gate: forbidden artists no longer leak under 2D / 厚涂 (the `by <name>` anchor no longer bypasses forbid; the artist gate lists all artists). Style gate: must / forbid on styles (2D 动画 / 厚涂 / 3D / 写实) in the tree now work — style is drawn from the allowed pool, must styles take priority, and with all four forbidden the style section is omitted. Docs: corrected the content-boundary wording in NOTICE.md (blood tags are included via the liquid slot; explicit gore / cooking with furs / cooking with humanoids etc. are not). Also: female-body gate includes `top_heavy`, duplicate media leaves removed, English labels completed for 6 scene branches and 3 quality leaves, author preset now only bans 97 species. Public build defaults: English UI, default font size 10. Full notes: `CHANGELOG_ver0.54.md`.

## 下载 / Download

- `DHZ-ata-v0.54-win64.zip` · `18,587,435` B · SHA-256 `1D54EEFF5AF9AE61A64F315D9A5B017F686E8107FE7D35A8B50DBEA3BDA50793`
- Executable: `DHZ-ata-v0.54.exe` (1,413,887 B) · SHA-256 `A4E25150216EC5AB3AF54B87A944C6EF4D6A204EB304FCB765C3E3CA8E85BBF7`

Unzip and run `DHZ-ata-v0.54.exe`. No Python installation required.

## 源码 / Source

- `DHZ-ata-v0.54-source.zip` · `7,821,908` B · SHA-256 `0580B8A540C8C0AAE1C51EBA4E2898A58EF9D5FD53EB459BCDC61840CF401573`
- Contains `src/`, `data/`, `corpus/`, `DHZ-v054.spec`, `requirements.txt`, `dhz.ico`, `LICENSE`, `NOTICE.md`, `USAGE.md`, `PACKAGE_INFO.txt`, `CHANGELOG_ver0.54.md`, `修复日志_CHANGELOG_ver0.54.md`, `测试说明_TESTING_ver0.54.txt`.

## 包结构 / Package layout

```text
DHZ-ata-ver0.54/
  DHZ-ata-v0.54.exe
  _internal/
  data/
  corpus/lexicon/lexicon_states.txt
  USAGE.md
  NOTICE.md
  PACKAGE_INFO.txt
  LICENSE
  测试说明_TESTING_ver0.54.txt
  修复日志_CHANGELOG_ver0.54.md
```

Verified data files:

- `data/150_rules.json` — 80,582 B · SHA-256 `7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
- `data/168_scene_dlc.json` — 11,606 B · SHA-256 `0A892D407629156F5C9E486F75C5BDB1B718D10F9CC4277A4C6E9F98382CFB6C`

Package total: `996` files · `41,640,425` B.

## 构建 / Build

```text
python -m PyInstaller --noconfirm --clean DHZ-v054.spec
```

Python 3.10 + PyInstaller 6.22.3. PyInstaller on Python 3.14 does not ship tcl/Tk data and the frozen GUI fails to start — use 3.10.

## 测试 / Test

```text
DHZ-ata-v0.54.exe --selftest
```

Exit code `0`. Source tree is also covered by 200–3000 seed probes for layout, theme and scene distributions.

## 许可与免责 / License and disclaimer

MIT. 本工具按「现状」提供，不附带任何明示或默示担保；不承诺技术支持或维护。生成结果、以及使用结果是否符合你所在地区与平台的内容政策，由使用者自行检查、自行负责。

MIT. Provided **AS IS**, without warranty of any kind, express or implied. No support or maintenance is promised. Users are responsible for checking generated output and for whether it complies with local laws and content policies.
