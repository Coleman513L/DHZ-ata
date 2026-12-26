# DHZ 组装器 ver0.61 注意事项

本文件是发布档的边界与使用提醒，和 `USAGE.md` 配套。使用前请先读一遍。

## 1. 使用者与用途

- 本工具生成的是**成人向提示词**，仅限达到当地法定成年年龄、且在自己有权使用的
  模型/平台上使用的人。
- 不用于生成或传播涉及未成年人、真实人物、非自愿、违法或侵权的内容。
- 工具只做本地词条拼装，不联网、不上传、不生成图片；**是否出图、出什么图由使用者
  和所用模型/平台决定**。
- 使用者必须自行确认所用 checkpoint、LoRA、平台、素材的许可与条款；发布包不附带
  任何模型、图片或画师作品。

## 2. 发布包不内置画师标签

- `61_artist_index.csv` 与 `171_artist_gender_pool_20261212.csv` 只保留表头，画师门为空。
- 不会生成 `by xxx`；这是发布档的刻意设计，不是缺数据。
- 需要画师风格时由使用者自己添加；添加的是使用者自己的选择，由此产生的署名、
  风格模仿、许可和平台风险由使用者承担。
- 不要把本工具当作画师推荐列表、署名工具或风格授权工具。

## 3. 内容边界

- 工具树里没有 `scat` / `feces` 等排泄物词条，这是刻意保留的空位；不要为了“补全”
  自己加回来再传播。
- 工具走非 gore 路线：含 `blood_from_mouth`、`bleeding` 等血液词（来自液体槽；
  `vore` 阶段词本身不带血液），但不含明确的 `gore`、`cooking with furs`、
  `cooking with humanoids` 等。
- 液体槽：`urine` / `fart` / `cum` / `squirt` 是**动作**，不是液体或气体槽；
  液体/气体槽放的是 `clear_urine`、`urine_steam`、`glowing_cum`、`hyper_fart`、
  `fart_cloud` 这类配件/状态词。
- 有火源（fire / campfire / bonfire / torch / fireplace / candle / embers 等）、
  户外背景、或已有 fog / steam / cloud / smoke / mist / haze 时，气体槽整槽禁用，
  避免和雾汽云打架。这是自动规则，不保证模型一定听话。
- “安全默认”只覆盖工具层里“画质门 4 词 + 画师门全部 + 主题门除 None 外全部叶（含 POV 细支）”的禁用，**不是内容审核**；它挡不住模型自己
  联想出来的东西，也不能替代平台审核。

## 4. 安全默认与开关

- 启动默认：单人、随机不开、NSFW 分支不开、安全默认勾选、字号 10、界面语言英文。
- 安全默认会按当前门树套用禁止：画质门 4 词 + 画师门全部叶 + 主题门除 None 外全部叶（含 POV 细支）；其余门保持自动（发布包画师门为空）。读取样式会先重置再套用。样式库没有内置预设样式；受保护虚拟样式「安全默认（safe_default）」按当前门树实时生成。
- `furry` 默认开；`人类` 默认关。人类门关闭时，human、人种/肤色/发型以及
  1boy/1girl/2boys/2girls 会从结果里剥掉；打开后直接强制 human，并禁用 anthro
  与普通真实动物物种（保留 demon / angel 等神话、拟态、半人半兽、幽灵、机器人、IP 角色）。
- `BREAK 分段` 默认开（A1111/Forge）；ComfyUI 等不认就关掉。
- 这些默认值是为了减少误触，不是“安全认证”；使用者仍要自己检查结果。

## 5. 数据与本机状态

- 包内 `data\` 是只读参考数据；左栏编辑写在本机：
  `%APPDATA%\DHZ\tag_tree.json`。
- 启用状态、自定义标签、生成开关、应用偏好与参数面板快照统一存为「样式」：`%APPDATA%\DHZ\presets\*.json`（参数面板快照另存 `%APPDATA%\DHZ\gui_params.json`）；旧版 `state_last.json` 首次启动自动迁移为样式库条目（原文件保留）。
- 界面设置/字号/BREAK：`%APPDATA%\DHZ\settings.json`。
- 删 `tag_tree.json` 会丢掉你自己加/改/删的全部词条；删前先备份。
- 启动/崩溃日志在 `%LOCALAPPDATA%\DHZ\`。
- 搬目录只搬程序不够：`_internal\`、`data\`、`corpus\` 必须一起；本机状态不随文件夹走。

## 6. 版本与备份

- **ver0.61** 是发布档：画师清空、保留空槽位，附使用说明/注意事项。
- **ver0.4 个人档**（含 30 个画师标签、个人状态）只作本地备份，不随发布包分发；
  路径见 `版本备份\ver0.4_个人档_20261213`。
- 不要把个人档的 `data` 或 `%APPDATA%\DHZ` 状态混进发布包；发布前用干净目录重打包。
- 版本号在标题栏和 `PACKAGE_INFO.txt` 里；出问题时先确认自己开的是 v0.61 而不是旧包。

## 7. 出图边界

- 模型、VAE、CLIP、放大算法和平台都会改变结果；工具只负责 prompt，不保证画面。

## 8. 已知限制

- 标签覆盖取决于 `data\` 词表；没有的词不会凭空出现，需要自己加。
- “必须”是保底（最多 40 seed 重抽后补位），不是 100% 每次出现；主题/门禁/槽位
  仍可能把它挤掉。
- 双人模式的新增词目前主要走文本层改名/删除，不自动进双人随机池；复杂双人结构
  仍以引擎原有逻辑为准。
- 中英翻译只覆盖已录入词典的界面/参数/标签名；未录入的保留原文，不联网翻译。
- GUI 自适应按屏幕尺寸收口；极小屏/高缩放仍可能需要手动拉窗口。
- 工具不校验模型输出；提示词合规不等于图片合规。

## 9. 免责

本工具是本地提示词分类/拼装器，不提供模型、图片、画师作品或平台账号。
使用者自行添加的词、生成的 prompt、使用的模型和发布的图片，其合法性、许可、
署名和平台合规由使用者负责。作者不对使用本工具产生的任何内容或后果负责。

---

# DHZ Assembler v0.61 — Notices (English)

This file states the release boundaries and reminders; read it with `USAGE.md`.

## 1. Users and purpose

- The tool generates **adult prompts** and is only for people of legal adult age in their
  jurisdiction, using models/platforms they are entitled to use.
- Do not use it for content involving minors, real people, non-consent, illegality, or
  infringement.
- The tool only assembles local tags: no network, no upload, no image generation.
  **Whether and what you generate is decided by you and your model/platform.**
- You must verify the licenses and terms of your checkpoint, LoRA, platform, and assets.
  The package contains no models, images, or artist works.

## 2. No built-in artist tags

- `61_artist_index.csv` and `171_artist_gender_pool_20261212.csv` contain only headers; the artist
  gate is empty.
- No `by xxx` is generated. This is intentional, not missing data.
- Add artist styles yourself if needed; attribution, style imitation, licensing, and
  platform risk are yours.
- Do not treat this tool as an artist recommendation, attribution, or style-licensing tool.

## 3. Content boundaries

- The tree deliberately has no `scat` / `feces` entries. Do not “complete” it and
  redistribute them.
- The tool follows a non-gore route: it includes blood tags such as `blood_from_mouth` and
  `bleeding` (from the liquid slot; vore stage tags themselves add no blood), but it does
  not include explicit `gore`, `cooking with furs`, `cooking with humanoids`, etc.
- Liquid slot: `urine` / `fart` / `cum` / `squirt` are **actions**, not liquid/gas tags;
  the liquid/gas slots hold accessory/state tags such as `clear_urine`, `urine_steam`,
  `glowing_cum`, `hyper_fart`, `fart_cloud`.
- When there is a fire source (fire / campfire / bonfire / torch / fireplace / candle /
  embers, etc.), an outdoor background, or existing fog / steam / cloud / smoke / mist /
  haze, the gas slot is disabled to avoid conflicts. This is an automatic rule, not a
  guarantee the model will comply.
- “Safe defaults” covers only the tool-level bans (quality gate 4 words, all artist words, and every Theme leaf except None including POV sub-branches). It is **not content
  moderation**; it cannot stop model associations or replace platform review.

## 4. Defaults and switches

- Startup: solo, random off, NSFW branch off, Safe defaults checked, font 10, UI language English.
- Safe defaults applies input-dependent bans from the current gate tree: quality gate 4 words + every artist leaf + every Theme leaf except None (including POV sub-branches); all other gates stay auto (the release package has an empty artist gate). Loading a style resets first then applies. The style library has no bundled safety preset; the protected virtual "Safe default (safe_default)" is generated from the current gate tree at runtime.
- `furry` on; `Human` off. With Human off, `human`, race/skin/hair, and
  `1boy/1girl/2boys/2girls` are stripped from results. With Human on, generation is forced
  to `human`, and `anthro` plus ordinary real animals are blocked (demon/angel and other
  mythic, mimic, half-beast, ghost, robot, and IP characters remain available).
- `BREAK split` on by default (A1111/Forge); turn off for ComfyUI etc.
- These defaults reduce accidental output; they are not a “safety certification.”

## 5. Data and local state

- Package `data\` is read-only reference data; edits go to
  `%APPDATA%\DHZ\tag_tree.json`.
- Enabled states, custom tags, generation switches, app preferences, and the Parameters snapshot are stored together as "styles": `%APPDATA%\DHZ\presets\*.json` (Parameters snapshot also in `%APPDATA%\DHZ\gui_params.json`); the legacy `state_last.json` is auto-migrated into the style library on first launch (original kept).
- UI settings/font/BREAK: `%APPDATA%\DHZ\settings.json`.
- Deleting `tag_tree.json` loses all your added/renamed/deleted tags; back it up first.
- Startup/crash logs: `%LOCALAPPDATA%\DHZ\`.
- Moving only the exe is not enough: `_internal\`, `data\`, `corpus\` must move together;
  local state does not travel with the folder.

## 6. Versions and backup

- **ver0.61** is the release: artist tags cleared, empty slots kept, with these docs.
- **ver0.4 personal build** (30 artist tags and personal state) is a local backup only,
  not distributed with the release; see `版本备份\ver0.4_个人档_20261213`.
- Do not mix personal `data` or `%APPDATA%\DHZ` state into the release; rebuild from a
  clean directory before publishing.
- The version is in the title bar and `PACKAGE_INFO.txt`; confirm you opened v0.61, not an old build.

## 7. Generation boundaries

- Models, VAE, CLIP, upscalers, and platforms change results; the tool only builds prompts.

## 8. Known limitations

- Coverage depends on `data\`; missing tags do not appear by magic—add them yourself.
- “Must” is a fallback (up to 40 seeds, then injection), not 100%; themes/gates/slots can
  still squeeze it out.
- Duo mode’s added words mostly go through text-level rename/delete, not the duo random
  pool; complex duo structure follows the engine’s existing logic.
- Translation covers only the built-in dictionary; unknown labels stay original, no online
  translation.
- GUI adapts to screen size, but very small/high-DPI screens may need manual resizing.
- The tool does not validate model output; prompt compliance is not image compliance.

## 9. Disclaimer

This is a local prompt categorizer/assembler. It provides no models, images, artist works,
or platform accounts. You are responsible for the legality, licensing, attribution, and
platform compliance of tags you add, prompts you generate, models you use, and images you
publish. The author is not responsible for any content or consequences arising from use.
