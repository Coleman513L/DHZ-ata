# DHZ 组装器 ver0.60 使用说明

DHZ 组装器是一个**离线**的 e621 风格提示词组装工具：本地读 `data\` 里的规则和词池，
按左栏选择抽词、拼 prompt。不联网、不调用模型、不上传任何数据。

---

## 1. 启动

双击 `DHZ-ata-v0.60.exe`。首次启动会读 exe 同目录的 `data\`，不会自动联网。

命令行（不弹窗）：

```text
DHZ-ata-v0.60.exe --count 20 --seed 1
DHZ-ata-v0.60.exe --count 50 --seed 1000 --nsfw --out prompts.jsonl
DHZ-ata-v0.60.exe --count 10 --mode duo --nsfw
DHZ-ata-v0.60.exe --count 2 --seed 1 --caption
DHZ-ata-v0.60.exe --count 2 --seed 1 --no-weights --prepend
DHZ-ata-v0.60.exe --selftest
```

- `--seed -1` 表示随机起步；`--count` 默认 10；`--mode solo|duo`。
- `--out` 是 JSONL 输出路径；不写就只打印。
- `--caption` 给每条输出加一个 `caption` 字段（英文「衔接器」段落）。
- `--no-weights` 去掉光位/限时的括号权重语法；`--prepend` 把 [质量][画师][画风] 三块按原顺序前置到主体行之前。
- 整个文件夹一起搬，路径可以带空格/中文；不要只搬 exe，`_internal\` 和 `data\` 必须同行。

## 2. 界面

- **顶栏**：单人 / 双人、种子、随机、条数、NSFW 分支、BREAK 分段、生成。
  右侧：`furry`、`人类`、`caption 模式`、`权重`、`前置` 开关。
- **权重 / 前置**：`权重` 关闭后光位/限时不再输出括号权重（`(shaded, x:0.55)` → `shaded, x`，`[a, b, ::0.35]` → `a, b`）；`前置` 开启后 [质量][画师][画风] 三块按原顺序移到主体行之前（默认关）。
- **caption 模式**：勾选后每张结果卡片显示英文「衔接器」段落（把当前 spec 渲染成手写风格的完整英文句子），复制本条/复制全部/保存 JSONL 也用它（保存时多一个 `caption` 字段）；不勾则照旧是 tag 提示词。衔接器不输出质量串、权重、BREAK，同一 spec 输出恒定。
- **左栏「类别门」**：主题 / 物种 / 人类 / 性别 / 体型 / 器官 / 服装 / 动作 / 机位 / 景别 / 辅助视角 /
  眼神 / 眼部 / 嘴部 / 表情 / 气体 / 液体 / 场景 / 光 / 媒介 / 画质 / 画师。
  门 → 分类 → 叶子；单击展开/收起，叶子可点选。
- **中栏「结果」**：每条一张卡片，显示「第 N 条 · seed」、检查 / 复制本条。
- **右栏**：结构检查（按条看数量/物种/性别/各槽位）和参数页（Probability 项）。
- **底部**：全选 / 默认 / 必须 / 禁止；安全默认；保存启用 / 加载启用；说明（直接打开本文件）；
  语言、字号在状态栏右侧。

## 3. 「自动 / 默认 / 必须 / 禁止」怎么理解

- **自动（○）**：不干预。按规则表里的概率和槽位正常抽；大多数词保持这个状态。
- **默认（○）**：和自动一样，是未设置的状态；词仍按原概率出现。
- **必须（●）**：先按原概率抽；如果整次都没抽到，最多换 40 个 seed 再找一次；
  还找不到才把该词补进对应槽位。**不是把概率改成 100%**，也不是每次都硬塞。
- **禁止（✕）**：从候选池里排除；主题/主题门上的禁止还会压对应分支。

所以「必须」是**保底**，不是「每次必出」；「默认」也不是「提高触发率」。左栏底部
显示当前选中范围的状态；多选时按组操作。

启动时的「安全默认」会在主题 / 画质 / 画师三层上勾选禁止（画质门 4 词、画师门全部叶、主题门除 None 外全部叶含 POV 细支；左栏底部文字有汇总），这是默认安全边界，
可以手动改；NSFW 分支默认关闭。`furry` 默认开，`人类` 默认关；顶栏两个开关的标签
就是「一键 furry / 一键人类」，点一下即整套切换。内置预置档「安全预置档（ver0.57）」
禁画质 4 词、9 个非 POV 主题与性别 gynomorph / futa（共 15 条；male/female 与 POV/None 主题默认），载入时关闭一键人类 / 一键 furry / BREAK 分段三个开关；载入预置档会先重置再套用。

## 4. 左栏编辑

- **双击叶子**（如 `bedroom`）就地改名；生成结果立即用新名。
- **右键叶子**：重命名 / 删除此标签。
- **右键分类**（如「居住·卧室」）：添加标签、添加子分类、重命名分类、删除整个分类。
- **右键门**（如「场景」）：添加标签、添加分类、恢复本门隐藏项。
- **删除确认**：会问删单个标签还是整分支；删除只记在本机叠加层，不改包内 CSV/规则。
- **添加标签**：默认权重 25（0–100，100 = 每次都进候选）；可填备注/元信息。
- **物种门**：右键「添加物种（最小表单）」，填类群、体表、默认体色、物种标签名。
- **画师门**：发布档为空；右键「添加标签」即可自己加。添加的是你自己的选择，
  发布包不附带、也不推荐任何画师。

编辑保存在：

```text
%APPDATA%\DHZ\tag_tree.json
```

删掉这个文件就恢复包内原始词表（测试时可用环境变量 `DHZ_TAGS` 指向别处）。
`保存启用` / `加载启用` 另外存一个状态槽：

```text
%APPDATA%\DHZ\state_last.json
```

它只存非默认的必须/禁止；加载时先全部还原默认再套用；已删除/改名的标签会跳过。

## 5. 生成与检查

1. 选单人/双人，设种子（或勾随机）、条数、是否 NSFW。
2. 左栏按需要设必须/禁止；不设就走默认。
3. 点「生成」；结果卡片出现后，可点「检查」看结构，或「复制本条」。
   勾选顶栏「caption 模式」后卡片显示英文衔接器段落，复制/保存也用该段落。
4. 右栏「检查所选」检查当前卡片；「参数」页只改下一次生成的概率，不写回文件。

> **双人只适合横屏**：双人的槽位与构图按横图 **1216 × 832** 设计；强行在竖屏
> （832 × 1216）里跑双人，裁切、挤位、人物重叠、物种错配都会明显增多——
> **这是可预期的后果，自负**。

`BREAK 分段`：A1111/Forge 认 `BREAK`，默认开；ComfyUI 等不认就关掉，输出单段。
`furry` 开关：关掉后排除 taur / 史前物种 / 体表为 fur 的物种，并停掉 taur 的
furry/分类桥接；手动写进左栏的 furry 词仍保留。
`人类` 开关：打开即强制生成 human，不需要再在左栏点「必须」；左栏出现「人类」门
（人种 / 肤色 / 发型 / 人数），人数用人类专用的 1boy / 1girl / 2boys / 2girls。
人类模式禁用 anthro 与普通真实动物物种，但保留 demon / angel 等神话生物、拟态生物、
半人半兽、幽灵、机器人、IP 角色，需要时自己选。关掉时人类词、人种/肤色/发型与
人类计数词会从结果里剥掉。
正确排版示例：`solo,human,1boy,...` / `solo,human,1girl,...`，无 `anthro`、无 `furry`；
人类关闭时正常输出 `anthro,furry,dog,...`，无 `human`、无 `1boy/1girl`。

## 6. 画幅建议

- 单人竖图 **832 × 1216**；双人横图 **1216 × 832**（双人的槽位与构图按横图设计）。
- 模型、VAE、CLIP、放大算法与平台都会影响结果；本工具只负责拼 prompt。

## 7. 数据与文件

```text
DHZ-ata-v0.60.exe        启动器
_internal\              运行时（不要删、不要单独搬走）
data\                   规则与词池，可直接编辑（改完不用重打）
  150_rules.json
  131_species_pool_v2.csv
  139_base_tags.csv
  168_scene_dlc.json
  184_species_taxonomy.csv
  61_artist_index.csv             发布档只保留表头
  171_artist_gender_pool_20261212.csv   发布档只保留表头
corpus\lexicon\lexicon_states.txt
```

界面设置/字号/BREAK 开关：`%APPDATA%\DHZ\settings.json`。
启动/崩溃日志：`%LOCALAPPDATA%\DHZ\`。

## 8. 常见问题

- **画师门是空的**：发布档设计如此；自己右键添加即可。没有 `by` 是正常的。
- **某个词设了必须还是没出**：检查是否被主题/主题门禁止、是否在已被删除的分类里；
  再看结构检查里的槽位是否被其它约束挤掉。
- **生成很慢**：先缩小条数；GUI 参数页只影响下一次；不要同时开多个实例。
- **界面文字是英文**：语言按钮切回中文；生成 prompt 始终是英文标签。
- **想回到原始词表**：退出程序，删 `%APPDATA%\DHZ\tag_tree.json`，再启动。
- **换电脑/搬目录**：整个文件夹搬走；叠加层和设置不随文件夹走，需要另行备份。

---

发布包不附带画师标签、图片或模型。使用者自行添加的词、生成的提示词和图片，
以及所用模型/平台的许可与合规，由使用者自己负责。

---

# DHZ Assembler v0.60 — User Guide (English)

DHZ Assembler is an offline e621-style prompt builder. It reads the local rules and tag
pools in `data\` and assembles prompts from your left-tree choices. It does not connect to
the internet, call a model, or upload data.

The package contains no images or models.

## 1. Launch

Double-click `DHZ-ata-v0.60.exe`. On first launch it reads `data\` next to the exe.

CLI examples:

```text
DHZ-ata-v0.60.exe --count 20 --seed 1
DHZ-ata-v0.60.exe --count 50 --seed 1000 --nsfw --out prompts.jsonl
DHZ-ata-v0.60.exe --count 10 --mode duo --nsfw
DHZ-ata-v0.60.exe --count 2 --seed 1 --caption
DHZ-ata-v0.60.exe --count 2 --seed 1 --no-weights --prepend
DHZ-ata-v0.60.exe --selftest
```

`--seed -1` starts randomly; `--count` defaults to 10; `--mode solo|duo`.
`--caption` adds a `caption` field (English caption-renderer paragraph) to each output.
`--no-weights` drops bracket weight syntax for light position and timed effects; `--prepend` moves the [quality][artist][style] blocks (original order) before the subject line.
`--out` writes JSONL; without it, results are printed. Keep the whole folder together:
`_internal\` and `data\` must stay next to the exe.

## 2. Interface

- **Top bar**: solo/duo, seed, random, count, NSFW branch, BREAK split, Generate.
  Right side: `furry`, `Human`, `caption mode`, `Weights`, `Prepend` switches.
- **Weights / Prepend**: turning `Weights` off removes bracket weight syntax from light position and timed effects (`(shaded, x:0.55)` → `shaded, x`, `[a, b, ::0.35]` → `a, b`); turning `Prepend` on moves the [quality][artist][style] blocks (original order) before the subject line (off by default).
- **Caption mode**: when on, each result card shows an English caption-renderer paragraph (the current spec rendered as full handwritten-style English sentences); Copy / Copy all / Save JSONL use it too (saved rows gain a `caption` field). When off, the original tag prompt is used. The renderer emits no quality tokens, weights, or BREAK, and is deterministic per spec.
- **Left “category gates”**: theme / species / human / gender / body / genitals / clothing /
  action / camera / shot / auxiliary view / gaze / eyes / mouth / expression / gas / liquid /
  scene / light / medium / quality / artist.
- **Center “Results”**: one card per prompt with “#N · seed”, Check, Copy.
- **Right column**: structure check (counts, species, gender, slots) and Parameters.
- **Bottom**: Select all / Default / Must / Forbid; Safe defaults; Save enabled /
  Load enabled; Guide (opens this file). Language and font size are at the right of
  the status bar.

## 3. Auto / Default / Must / Forbid

- **Auto (○)**: no intervention; the rule-table probability applies.
- **Default (○)**: the same unset state; the word keeps its original probability.
- **Must (●)**: try the original probability first; if it never appears, retry up to
  40 seeds; only then inject it into its slot. It is a safety net, **not a 100% override**.
- **Forbid (✕)**: remove from the candidate pool; on themes it also suppresses the branch.

“Must” is therefore a fallback, not “always appears”; “Default” does not raise the rate.
The bottom bar shows the state of the current selection; multi-select acts on groups.

At startup, “Safe defaults” checks bans at three gates (quality gate 4 words, every artist
leaf, and every Theme leaf except None including POV sub-branches; summarised above the
buttons). This is a default safety boundary, editable by the user; the NSFW branch is off
by default. `furry` is on by default, `Human` is off by default; the two top-bar switches
are labelled “One-click furry / One-click human” and flip the whole mode in one click.
The bundled preset “安全预置档（ver0.57）” forbids the 4 quality words, the 9 non-POV themes and
genders gynomorph / futa (15 forbids; male / female and POV / None themes stay auto), and switches off the One-click human / One-click furry / BREAK segments toggles on load; loading a preset resets everything first.

## 4. Editing the left tree

- **Double-click a leaf** (e.g. `bedroom`) to rename in place; the next result uses the new name.
- **Right-click a leaf**: rename / delete this tag.
- **Right-click a category** (e.g. “Living · Bedroom”): add tag, add subcategory, rename
  category, delete the whole category.
- **Right-click a gate** (e.g. “Scene”): add tag, add category, restore hidden items.
- **Delete confirmation** asks whether to delete one tag or the whole branch. Changes are
  stored only in the local overlay; package CSV/rules are not modified.
- **Add tag**: default weight 25 (0–100; 100 = always in the candidate pool); notes/metadata
  are optional.
- **Species gate**: right-click “Add species (minimal form)”; fill group, body surface,
  default body color, and tag name.
- **Artist gate**: empty in the release; right-click “Add tag” to add your own. Your
  additions are your choice; the package recommends no artist.

Edits are saved to:

```text
%APPDATA%\DHZ\tag_tree.json
```

Delete that file to restore the package’s original tree. For tests, `DHZ_TAGS` can point
elsewhere. `Save enabled` / `Load enabled` use a separate single-slot state:

```text
%APPDATA%\DHZ\state_last.json
```

It stores only non-default Must/Forbid states; loading resets to defaults first, then
applies the saved state and skips deleted/renamed tags.

## 5. Generate and check

1. Choose solo/duo, seed (or random), count, and NSFW.
2. Set Must/Forbid in the left tree as needed; otherwise use defaults.
3. Click Generate; use Check or Copy on a result card. With `caption mode` on, the card shows the English caption-renderer paragraph and Copy/Save use it.
4. “Check selected” inspects the current card; “Parameters” only changes probabilities
   for the next run and does not write back to files.

> **Duo is landscape-only**: duo slots and composition assume a landscape frame
> (**1216 × 832**). Running duo in portrait (832 × 1216) will produce noticeably more
> cropping, crowding, overlapping figures, and species mismatches — **an expected
> consequence, at your own risk**.

`BREAK split`: A1111/Forge understands `BREAK`; on by default. ComfyUI etc. do not, so
turn it off for a single segment.

`furry` switch: when off, taur / prehistoric species / fur-bodied species are excluded,
and taur’s furry/class bridge is disabled. Manually added `furry` words are kept.

`Human` switch: when on, generation is forced to `human`; you do not need to click
“Must” in the tree. The left tree gains a Human gate (race / skin / hair / count); count
uses the human-only `1boy` / `1girl` / `2boys` / `2girls`. Human mode blocks `anthro`
and ordinary real animals, but keeps demon / angel and other mythic, mimic, half-beast,
ghost, robot, and IP characters available for manual selection. When off, human words,
race/skin/hair, and human count tags are stripped from results.

Correct order examples: `solo,human,1boy,...` / `solo,human,1girl,...`, with no `anthro`
and no `furry`; human off gives normal `anthro,furry,dog,...`, with no `human` and no
`1boy/1girl`.

## 6. Canvas suggestion

- Solo portrait **832 × 1216**; duo landscape **1216 × 832** (duo slots and composition are designed for landscape).
- Models, VAE, CLIP, upscalers, and platforms change results; the tool only builds prompts.

## 7. Files

```text
DHZ-ata-v0.60.exe        launcher
_internal\              runtime (do not delete or move separately)
data\                   rules and pools, editable without rebuilding
corpus\lexicon\lexicon_states.txt
```

UI settings, font size, BREAK: `%APPDATA%\DHZ\settings.json`.
Startup/crash logs: `%LOCALAPPDATA%\DHZ\`.

## 8. FAQ

- **Artist gate is empty**: by design in the release; right-click to add your own.
- **A Must tag still does not appear**: check theme/gate bans, deleted categories, and
  whether another slot constraint squeezed it out.
- **Generation is slow**: reduce count first; Parameters affects only the next run; do not
  run multiple instances.
- **UI is English**: switch language back; generated prompts are always English tags.
- **Reset to original tree**: exit, delete `%APPDATA%\DHZ\tag_tree.json`, relaunch.
- **Move to another PC**: move the whole folder; overlay/settings do not travel with it.

---

The release contains no artist tags, images, or models. You are responsible for tags you
add, prompts/images you generate, and the licenses/terms of the models and platforms you use.
