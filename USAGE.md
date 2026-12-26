# DHZ 组装器 ver0.61 使用说明

DHZ 组装器是一个**离线、本地运行**的 e621 风格提示词组装工具：读取 `data\` 里的规则和词池，按左栏的门状态随机抽取标签，拼成英文 prompt。

- 不联网、不调用模型、不生成图片、不上传数据。
- 成品 prompt 永远是英文标签；界面语言（中文 / English）只影响界面文字。
- 拼好的 prompt 交给 A1111 / Forge / ComfyUI 等前端使用。

---

## 目录

1. [启动与命令行](#1-启动与命令行)
2. [界面](#2-界面)
3. [门与状态](#3-门与状态)
4. [左栏编辑与样式](#4-左栏编辑与样式)
5. [生成开关与提示词](#5-生成开关与提示词)
6. [齿轮菜单：主题、颜色、背景](#6-齿轮菜单主题颜色背景)
7. [画幅建议](#7-画幅建议)
8. [数据、设置与文件](#8-数据设置与文件)
9. [常见问题](#9-常见问题)

---

## 1. 启动与命令行

双击同目录的 `DHZ-ata-v0.61.exe`。首次启动读取 exe 同目录的 `data\`，不会自动联网。

把整个文件夹一起移动：`_internal\`、`data\`、`corpus\` 必须和 exe 放在同一目录，不要只拷 exe。路径可以带空格或中文。

命令行（不弹窗）：

```text
DHZ-ata-v0.61.exe --count 20 --seed 1
DHZ-ata-v0.61.exe --count 50 --seed 1000 --nsfw --out prompts.jsonl
DHZ-ata-v0.61.exe --count 10 --mode duo --nsfw
DHZ-ata-v0.61.exe --count 2 --seed 1 --out prompts.jsonl
DHZ-ata-v0.61.exe --selftest
```

| 参数 | 说明 |
|---|---|
| `--seed N` | 从 N 开始；`--seed -1` 随机起步 |
| `--count N` | 条数，默认 10 |
| `--mode solo\|duo` | 单人 / 双人 |
| `--nsfw` | 打开 NSFW 分支 |
| `--out FILE` | 写 JSONL 文件；省略时写到当前目录的 dhz_prompts.jsonl |
| `--selftest` | 跑内置自检后退出 |

---

## 2. 界面

```text
[齿轮] 标题 · ●单人 ○双人 · 种子 [   ] □随机 · 条数 [ 10 ]     [清除本次生成] [生成]
☑NSFW分支  ☐BREAK分段  ☑一键 furry  ☐一键人类  ☐衔接器  ☑权重  ☑前置
┌─ 左栏：门（Gates） ─┐ ┌─ 中栏：结果（Results） ─┐ ┌─ 右栏：结构检查 ─┐
│ 搜索标签…           │ │ 结果 N     [复制全部][保存] │ │ 检查所选          │
│ ▸ 主题   ▸ 物种 …   │ │ 第 1 条 seed … [检查][复制本条] │ │ 结构 | 参数       │
│                     │ │ …                     │ │                   │
└─────────────────────┘ └───────────────────────┘ └───────────────────┘
[全选][默认][必须][禁止] [安全默认] [HOT：关] [读取][保存]    [左栏][中栏][右栏] [EN] [A-][A+]
```

（示意图，不按实际比例。）

- **顶栏**：左上角齿轮菜单（样式管理器 / 安全默认 / 主题 / 界面颜色 / 背景与虚化 / 使用说明）；单人 / 双人；种子；随机；条数；右侧是「清除本次生成」和「生成」。
- **第二行开关**：NSFW 分支、BREAK 分段、一键 furry、一键人类、衔接器、权重、前置。详见第 5 节。
- **左栏**：标题「门（Gates）」和「全部收起」按钮；搜索框（回车过滤）；门 → 分类 → 叶子的树；底部是选择与状态按钮、安全默认、HOT、读取、保存。
- **中栏**：结果卡片列表。每张卡片有「第 N 条 · seed」、检查、复制本条；正文可以用鼠标拖选部分文字（Ctrl+C 复制选段）。顶部右侧是「复制全部」「保存」。
  「清除本次生成」只清掉当前结果和检查区，不动左栏状态、开关和参数。
- **右栏**：结构检查（下拉选条目 →「检查所选」，看数量、物种、性别和各槽位）与参数页（概率项）。
- **右下角**：左栏 / 中栏 / 右栏 开关（收起或展开任意一栏）；界面语言切换（`EN` / `中`）；字号 `A-` / `A+`。
- 左栏底部的状态行显示当前选中范围 / 全部标签；结果区底部还有一行摘要：`Generated … · must … / forbid … / natural … / repaired …`。

---

## 3. 门与状态

一共 22 门：

```text
主题 · 物种 · 人类 · 性别 · 体型 · 器官 · 服装 · 动作
机位 · 景别 · 眼神 · 眼部 · 嘴部 · 表情
气体 · 液体 · 场景 · 光位 · 光 · 媒介 · 画质 · 画师
```

结构是 **门 → 分类 → 叶子**。点箭头展开 / 收起；叶子可以单选，也可以 Ctrl/Shift 多选。搜索框输入文字后回车，只留下匹配的词。

**三种状态：**

- **自动 / 默认（○）**：不干预。按规则表里的概率和槽位正常抽，大部分词都是这个状态。
- **必须（●）**：先按原概率抽；如果整次都没抽到，最多换 40 个 seed 再找一次；还找不到才把该词补进对应槽位。**它是保底，不是 100% 必出**，也不是每次硬塞。
- **禁止（✕）**：从候选池排除；写在主题门 / 主题上的禁止还会压掉对应分支。

左栏底部的「全选 / 默认 / 必须 / 禁止」作用于当前选中的范围（门、分类或标签）；多选时按组批量改。

**安全默认：**

- 启动时的默认安全边界：画质门全部词、主题门除「无（不加特殊主题）」外的全部叶子（含 POV 细支）、画师门全部叶子设为禁止；NSFW 分支关；一键 furry 开；一键人类 关。左栏底部状态行会给出汇总（按当前词树计算，数量随版本变化）。
- 这些设置可以手动改；想回到边界，点左栏「安全默认」或齿轮菜单里的「↺ 安全默认」。
- **safe_default（安全默认（safe_default））** 是样式库里的受保护虚拟样式：始终置顶，不可修改 / 改名 / 删除，可读取 / 导出；内容按当前门树实时生成，其余为默认。读取它时会先重置再套用。想留一份自己的基础档，读取后「另存样式…」即可。

---

## 4. 左栏编辑与样式

### 4.1 编辑词树

- **双击叶子**（例如 `bedroom`）：就地改名，之后生成立即用新名。
- **右键叶子**：重命名 / 删除此标签。
- **右键分类**（例如「居住·卧室」）：添加标签 / 添加子分类 / 重命名分类 / 删除整个分类。
- **右键门**（例如「场景」）：添加标签 / 添加分类 / 恢复本门隐藏项。
- 删除前会确认；删除只记在本机叠加层，不改包内 CSV / 规则文件。删掉的词可以在对应门上「恢复本门隐藏项」找回。
- **添加标签**：默认权重 25（0–100，100 = 每次都进候选），可填备注 / 元信息。
- **物种门**：右键「添加物种（最小表单）」，填类群、体表、默认体色、物种标签名。
- **画师门**：发布档为空，右键添加自己的词即可。发布包不附带、也不推荐任何画师标签。

自定义编辑存在：

```text
%APPDATA%\DHZ\tag_tree.json
```

退出程序后删掉这个文件，就回到包内原始词表（测试时可用环境变量 `DHZ_TAGS` 指向其它位置）。

### 4.2 样式（保存 / 读取）

一套「样式」包含：**启用状态**（哪些词是必须 / 禁止 / 默认）、**自定义标签**、**生成开关**（含 HOT）、**应用偏好**（主题 / 语言 / 字号 / 窗口位置与大小 / 分栏宽）、**参数面板快照**。

入口有三处：

- 左栏底部「读取」：打开读取样式对话框。
- 左栏底部「保存」：打开保存样式对话框。
- 齿轮菜单「样式管理器…」：完整列表，支持读取样式 / 保存样式 / 另存样式… / 重命名 / 删除 / 导入… / 导出… / 刷新 / 撤销读取 / 关闭；在空白处右键还能「新建样式（保存当前）…」。

在左栏底部点「读取」时，先选中样式，再选 **替换（默认）** 或 **合并（不清空现有）**，按该样式里保存的内容节整体套用。

在样式管理器里点「读取样式」会弹出确认框，列出该样式包含的内容节，可勾选要套用的节（启用状态必含；自定义标签 / 生成开关 / 应用偏好 / 参数面板可选），再选替换或合并。如果样式里有当前词树中不存在的条目，会提示跳过多少项。样式文件里不认识的旧字段会保留。

保存样式时：名称必填，备注可选；目标可选新建样式或已有用户样式（覆盖保存）；勾选要包含的内容节（启用状态必含；自定义标签 / 生成开关 / 应用偏好默认勾选；参数面板默认不勾）。

```text
%APPDATA%\DHZ\presets\*.json    样式库（用户样式；虚拟 safe_default 只读）
%APPDATA%\DHZ\gui_params.json   参数面板快照
```

- 发布包里**没有内置样式文件**，样式库一开始只有虚拟的 `safe_default`；其它样式都是你自己保存的。
- 旧版 `%APPDATA%\DHZ\state_last.json` 首次启动时会自动迁移成样式库条目，原文件保留。
- 受保护样式不可覆盖 / 改名 / 删除；要保存成自己的，请用「另存样式…」。

---

## 5. 生成开关与提示词

### 5.1 第二行开关

- **NSFW 分支**：默认关。打开后，动作 / 服装 / 表情等门里的 NSFW 分支才进入随机池；关掉时只从 SFW 分支抽。这个开关永远由你自己点——**HOT 不会替你改 NSFW**。
- **BREAK 分段**：默认开。A1111 / Forge 认识 `BREAK`，会把提示词分成几段；ComfyUI 等不认 `BREAK` 的前端请关掉，输出就是单段文本。
- **一键 furry**：默认开。关掉后，随机池排除 taur、史前物种和体表为 fur 的物种，并停用 taur 的 furry / 分类桥接；你手动设为「必须」的 furry 词仍然保留。
- **一键人类**：默认关。打开即强制 `human`（不必再在左栏点必须）；左栏会多出「人类」门（人种 / 肤色 / 发型 / 人数），人数用 `1boy` / `1girl` / `2boys` / `2girls`。人类模式禁用 anthro 与普通真实动物，但保留 demon / angel 等神话生物、拟态生物、半人半兽、幽灵、机器人、IP 角色，需要时自己选。关闭时人类词、人种 / 肤色 / 发型与人类计数词会从结果里剥掉。
  正确排版示例：`solo,human,1boy,...` / `solo,human,1girl,...`（无 `anthro`、无 `furry`）；不打开人类时正常是 `anthro,furry,dog,...`（无 `human`、无 `1boy/1girl`）。
- **衔接器（Caption）**：打开后，结果卡片显示英文「衔接器」段落（把当前结构渲染成手写风格的完整英文句子）；「复制本条 / 复制全部 / 保存」也用它，保存 JSONL 时多一个 `caption` 字段。关闭时照旧显示标签 prompt。衔接器不输出质量串、权重、BREAK，同一结构每次输出恒定。
- **权重**：开（默认）时，光位 / 限时 / 媒介等块带 A1111 风格的括号权重语法；关掉后去掉括号和权重，只输出纯标签。
- **前置**：打开时，质量 / 画师 / 画风这三块按原顺序移到主体之前；关闭时它们留在提示词末尾。

### 5.2 HOT（热度加权）

左栏底部的 **HOT** 是单独的一门热度开关，默认关。它只作用于五门：**物种、性别、服装、动作、表情**。

- 热度来自本地的 e621 标签数据快照（2026-12-11 的 post 数，已随包放在 `data\186_hot_20261211.json`）。
- 每门按本门的热度分布取 25% 分位作门槛：**低于门槛或查不到热度的词，不进入 HOT 的随机池**；保留下来的词在原有权重上再按 post 数的平方根相对值加权（做了压缩，避免榜首几个词吞掉全部概率）。
- 只影响这五门的随机抽取；主题、场景、机位、景别、光位、媒介、画质、画师等门不受影响。你设的必须 / 禁止仍按门规则执行。
- 例子：性别门 4 个词里，`gynomorph` 的热度低于门槛，HOT 开着时随机池里只剩 `female` / `male` / `futa`。
- 热度高不等于画面好：HOT 会让分布明显偏向高频通用词（例如 `smile`），想要更多冷门组合就把它关掉。
- **NSFW 分支开关不受 HOT 影响**，开不开永远由你决定。

### 5.3 提示词里常见的硬规则

- **只有 1 个机位 + 1 个景别**：机位（原「辅助视角」已并入）一门 10 个词——`front_view`、`from_side`、`rear_view`、`low-angle_view`、`high-angle_view`、`worm's-eye_view`、`bird's-eye_view`、`dutch_angle`、`foreshortening`、`dynamic_angle`，每张最多出 1 个。景别 5 词（`close up`、`full body`、`wide shot`、`upper body`、`cowboy shot`）单槽单选；`full body` 与 `close up` 不会同时出现。
- **粒子特效**：`dust` / `particles` / `light particles` 这族合计约 **3%** 概率出现，同时最多 1 个（单独进门控，不从主题默认里强塞）；`sparkles` / `embers` / `fireflies` 不算在这一族里。
- **修复**：生成时会处理明显的冲突（例如特写里塞进下体词、背面视角配回眸词、正面站姿配自慰动作等）；结果底部摘要的 `repaired` 就是修复次数。

> **双人只适合横屏**：双人的槽位和构图按横图 **1216 × 832** 设计。强行用竖屏（832 × 1216）跑双人，裁切、挤位、人物重叠、物种错配都会明显增多。

---

## 6. 齿轮菜单：主题、颜色、背景

左上角齿轮菜单里依次是：**样式管理器…**、**↺ 安全默认**、**夜间主题**、**日间主题**、**界面颜色（RGB）…**、**背景与虚化…**、**说明**。

- **日间 / 夜间主题**：点一下立即切换整套配色，当前使用的主题项带标记；两套主题分别保存自己的自定义颜色。
- **界面颜色（RGB）**：共 15 项颜色——标题文字、正文文字、次要文字、强调色、主按钮/选中、绿、金、红、背景、面板、面板（次级）、结果卡片、边框、分隔线、选中底色。可以在 HSV 色环 + 明度/饱和度方块上取色，也可以直接在 RGB 数值框输入 0–255；点「保存并应用」立即生效；「恢复默认」只恢复当前主题。每个主题单独保存。
- **背景与虚化**：可以「背景图… / 清除背景」；对齐方式有 **填充 / 适应 / 居中 / 拉伸 / 自由**（自由模式在窗口空隙处按住拖动）；「虚化可见度（0–100）」有滑块和数值输入，**0 = 面板不透明，100 = 面板最透（背景最明显）**。背景铺满整个窗口，从三栏的半透明面板后透出；支持 PNG / GIF / PPM，选中的图会复制一份到 `%APPDATA%\DHZ\backgrounds\`。

---

## 7. 画幅建议

- 单人竖图：**832 × 1216**
- 双人横图：**1216 × 832**（双人的槽位与构图按横图设计）

具体出图还受模型、VAE、CLIP、放大算法和平台影响；这个工具只负责拼提示词。

---

## 8. 数据、设置与文件

```text
DHZ-ata-v0.61.exe              启动器
_internal\                     运行时（不要删、不要单独搬走）
data\
  150_rules.json               概率、槽位与主题规则
  131_species_pool_v2.csv      物种池
  139_base_tags.csv            基础标签
  168_scene_dlc.json           场景扩展（DLC）
  169_background_classes.json  背景分类
  184_species_taxonomy.csv     物种分类
  185_species_blank_branches.json  空分支占位
  186_hot_20261211.json        HOT 热度表（e621 post 数，2026-12-11）
  61_artist_index.csv          发布档只保留表头
  171_artist_gender_pool_20261212.csv  发布档只保留表头
  gui_params.json              默认参数面板
corpus\lexicon\lexicon_states.txt
USAGE.md  NOTICE.md  LICENSE  CHANGELOG_ver0.61.md  PACKAGE_INFO.txt
```

`data\` 可以直接改，改完重启程序即可生效，不需要重新打包。联动词库的规则请参考 `NOTICE.md`。

界面设置、字号、开关、栏位收起状态、背景图路径等：

```text
%APPDATA%\DHZ\settings.json
%APPDATA%\DHZ\presets\*.json   样式库
%APPDATA%\DHZ\gui_params.json  参数面板快照
%APPDATA%\DHZ\tag_tree.json    自定义词树叠加层
%APPDATA%\DHZ\backgrounds\     中栏背景图副本
%LOCALAPPDATA%\DHZ\            启动 / 崩溃日志
```

---

## 9. 常见问题

- **画师门是空的？** 发布档就是这样设计的：不带画师标签。右键「添加标签」加自己的即可；没有 `by` 是正常的。
- **画师词不出现 / 没有内置样式？** 发布包没有内置样式文件，只有虚拟的 `safe_default`；画师也要自己加。
- **为什么某个词设了必须还是没出？** 先看它是不是被主题/主题门禁止了、是不是在已删除的分类里，再看结构检查里对应的槽位是否被其它约束挤掉。
- **HOT 开了之后很多词不见了？** 低热度和查不到热度的词在 HOT 模式下不进入随机池；关掉 HOT 就回到原来的完整词池。
- **为什么生成的粒子特效很少？** 粒子族（dust / particles / light particles）合计约 3%，避免白色噪点；想要就手动设必须。
- **生成很慢 / 卡？** 先减少条数；不要同时开多个实例；参数页只影响下一次生成。
- **界面是英文 / 想换语言？** 点右下角的 `中` / `EN` 按钮；生成的 prompt 永远是英文。
- **想回到原始词表？** 退出程序，删掉 `%APPDATA%\DHZ\tag_tree.json`，再启动。
- **想清掉自己的样式？** 退出程序，删掉 `%APPDATA%\DHZ\presets\` 下的对应 json；`safe_default` 是虚拟的，删不掉也无需删。
- **换电脑 / 搬家？** 整个程序文件夹搬走即可；`%APPDATA%\DHZ\` 里的设置、样式、自定义词树不会跟着走，需要自行备份。

---

发布包不附带画师标签、图片或模型。你自行添加的词、生成的提示词和图片，以及所用模型 / 平台的许可与合规，由你自己负责。

---
---

# DHZ Assembler v0.61 — User Guide

DHZ Assembler is a **local, offline prompt builder** for e621-style tags. It reads the rules and tag pools in `data\`, draws tags according to the gates you set on the left, and assembles an English prompt.

- No network, no model calls, no image generation, no data upload.
- Output prompts are always English tags; the UI language (中文 / English) only changes the interface.
- Paste the result into A1111, Forge, ComfyUI, or any other front end.

---

## Contents

1. [Launch and CLI](#1-launch-and-cli)
2. [Interface](#2-interface)
3. [Gates and states](#3-gates-and-states)
4. [Editing the tree and styles](#4-editing-the-tree-and-styles)
5. [Switches and prompts](#5-switches-and-prompts)
6. [Gear menu: themes, colors, background](#6-gear-menu-themes-colors-background)
7. [Resolution advice](#7-resolution-advice)
8. [Data, settings and files](#8-data-settings-and-files)
9. [FAQ](#9-faq)

---

## 1. Launch and CLI

Double-click `DHZ-ata-v0.61.exe` in the same folder. On first launch it reads `data\` next to the exe; it never opens a network connection on its own.

Move the whole folder together: `_internal\`, `data\`, and `corpus\` must stay next to the exe. Do not copy the exe alone. Spaces and non-ASCII characters in the path are fine.

Command line (no window):

```text
DHZ-ata-v0.61.exe --count 20 --seed 1
DHZ-ata-v0.61.exe --count 50 --seed 1000 --nsfw --out prompts.jsonl
DHZ-ata-v0.61.exe --count 10 --mode duo --nsfw
DHZ-ata-v0.61.exe --count 2 --seed 1 --out prompts.jsonl
DHZ-ata-v0.61.exe --selftest
```

| Flag | Meaning |
|---|---|
| `--seed N` | Start at N; `--seed -1` starts randomly |
| `--count N` | Number of prompts; default 10 |
| `--mode solo\|duo` | Solo / Duo |
| `--nsfw` | Enable the NSFW branch |
| `--out FILE` | Write JSONL; writes dhz_prompts.jsonl in the current directory when omitted |
| `--selftest` | Run the built-in self-test and exit |

---

## 2. Interface

```text
[gear] Title · ●Solo ○Duo · Seed [   ] □Random · Count [ 10 ]     [Clear results] [Generate]
☑NSFW  ☐BREAK segments  ☑One-click furry  ☐One-click human  ☐Caption  ☑Weights  ☑Prepend
┌─ Left: Gates ─────────┐ ┌─ Center: Results ────────┐ ┌─ Right: Structure ────┐
│ Search tags…           │ │ Results N    [Copy all][Save] │ │ Check selected         │
│ ▸ Theme   ▸ Species …  │ │ Item 1 seed … [Check][Copy]   │ │ Structure | Parameters │
│                        │ │ …                           │ │                        │
└────────────────────────┘ └─────────────────────────────┘ └────────────────────────┘
[Select all][Default][Must][Forbid] [Safe default] [HOT: off] [Load][Save]   [Left][Center][Right] [中] [A-][A+]
```

(Schematic only; not to scale.)

- **Top bar**: gear menu at far left (Style manager / Safe default / themes / UI colors / Background & transparency / Guide); Solo / Duo; Seed; Random; Count; on the right, `Clear results` and `Generate`.
- **Second row**: NSFW branch, BREAK segments, One-click furry, One-click human, Caption, Weights, Prepend — see section 5.
- **Left pane**: “Gates” header with a Collapse all button; search field (Enter to filter); the gate → branch → leaf tree; at the bottom: selection and state buttons, Safe default, HOT, Load, Save.
- **Center pane**: result cards. Each card shows “Item N · seed”, Check, and Copy; body text can be dragged to select part of it (Ctrl+C copies the selection). At the top right are `Copy all` and `Save`.
  `Clear results` clears only the current results and inspector; the gate tree, switches, and Parameters are left untouched.
- **Right pane**: Structure check (pick an item from the dropdown → `Check selected`, showing count, species, gender, and each slot) and the Parameters tab (probability values).
- **Bottom right**: Left / Center / Right pane toggles (collapse or restore any pane); UI language toggle (`EN` / `中`); font size `A-` / `A+`.
- The left status line shows the current selection / all tags; the result footer shows `Generated … · must … / forbid … / natural … / repaired …`.

---

## 3. Gates and states

22 gates in total:

```text
Theme · Species · Human · Gender · Body · Organs · Clothing · Action
Camera · Shot · Gaze · Eyes · Mouth · Expression
Gas · Fluids · Scene · Light position · Light · Media · Quality · Artist
```

The tree is **gate → branch → leaf**. Click the arrow to expand or collapse; leaves support single select and Ctrl/Shift multi-select. Type in the search box and press Enter to filter to matching tags.

**Three states:**

- **Auto / Default (○)**: no intervention. Tags are drawn using the probabilities and slots in the rules; most tags sit here.
- **Must (●)**: the tag is first drawn normally. If the whole run misses it, up to 40 more seeds are tried; only then is it injected into its slot. **It is a safety net, not a 100% guarantee**, and not a force-inject every time.
- **Forbid (✕)**: removed from the candidate pool. A forbid on the Theme gate / a theme tag also suppresses its branch.

The `Select all / Default / Must / Forbid` buttons at the bottom of the left pane apply to the current selection (gate, branch, or tags); multi-select applies a change to the whole group at once.

**Safe default:**

- Default safety boundary at launch: all Quality tags, all Theme leaves except None (including POV sub-branches), and all Artist leaves are forbidden; NSFW off; One-click furry on; One-click human off. The left status line shows the summary, counted live against the current tree (numbers change with data versions).
- You can still change them by hand; to return to the baseline, click `Safe default` at the bottom left or `↺ Safe default` in the gear menu.
- **safe_default** is the protected virtual style in the style library: always listed at the top; cannot be edited, renamed, or deleted; can be read and exported; its states are generated live from the current gate tree, everything else default. Reading it resets first, then applies. To keep your own copy, read it and use `Save style as…`.

---

## 4. Editing the tree and styles

### 4.1 Editing the tag tree

- **Double-click a leaf** (e.g. `bedroom`) to rename it in place; generation uses the new name immediately.
- **Right-click a leaf**: Rename / Delete this tag.
- **Right-click a branch** (e.g. “living · bedroom”): Add tag / Add branch / Rename branch / Delete branch.
- **Right-click a gate** (e.g. Scene): Add tag / Add branch / Restore hidden items in this gate.
- Deletion asks for confirmation. Deletions only go to a local overlay; bundled CSV / rule files are not changed. Deleted tags can be brought back with “Restore hidden in this gate”.
- **Add tag**: default chance weight 25 (0–100; 100 = always a candidate); an optional note / metadata can be added.
- **Species gate**: right-click “Add species (minimal form)” and fill in group, surface, default color, and the species tag.
- **Artist gate**: empty in the release package. Right-click to add your own; the release does not bundle or recommend any artist tags.

Custom edits are stored in:

```text
%APPDATA%\DHZ\tag_tree.json
```

Close the program, delete this file, and the bundled tree is back (for testing, point `DHZ_TAGS` elsewhere).

### 4.2 Styles (save / load)

A **style** bundles: **enabled states** (which tags are Must / Forbid / Default), **custom tags**, **generation switches** (including HOT), **app preferences** (theme / language / font size / window geometry / pane widths), and a **Parameters snapshot**.

There are three entry points:

- `Load` at the bottom left: opens the load-style dialog.
- `Save` at the bottom left: opens the save-style dialog.
- `Style manager…` in the gear menu: the full list with Load style / Save style / Save style as… / Rename / Delete / Import… / Export… / Refresh / Undo load / Close; right-click the blank area to “New style (save current)…”.

Clicking **Load** at the bottom left opens a list of styles: pick a style, then choose **Replace (default)** or **Merge (keep current)**; the sections stored in that style are applied as a whole.

Clicking **Load style** in the Style manager opens a confirmation that lists the sections the style contains, lets you tick which sections to apply (enabled states are required; custom tags / generation switches / app preferences / Parameters are optional), and asks for Replace or Merge. Entries not present in the current tree are reported as skipped. Unknown legacy fields in style files are preserved.

When saving: Name is required and Note is optional; choose a target (New style… or an existing user style to overwrite) and tick the sections to include (enabled states are required; custom tags, generation switches and app preferences are on by default; Parameters is off by default).

```text
%APPDATA%\DHZ\presets\*.json     style library (user styles; virtual safe_default is read-only)
%APPDATA%\DHZ\gui_params.json    Parameters snapshot
```

- The release package ships **no bundled style files**; the library starts with the virtual `safe_default` only. Every other style is one you saved.
- A legacy `%APPDATA%\DHZ\state_last.json` is migrated into a style entry on first launch; the original file is kept.
- Protected styles cannot be overwritten, renamed, or deleted; use `Save style as…` to keep your own copy.

---

## 5. Switches and prompts

### 5.1 The second-row switches

- **NSFW branch**: off by default. When on, the NSFW branches of Action / Clothing / Expression (etc.) join the random pools; when off, only SFW branches are drawn. **This switch is always yours to click — HOT never changes it.**
- **BREAK segments**: on by default. A1111 / Forge understand `BREAK` and split the prompt at those points; turn it off for front ends that do not (ComfyUI etc.) and you get a single text block.
- **One-click furry**: on by default. When off, the random pools exclude taur, prehistoric species, and species with fur surface, and taur's furry / category bridge is disabled; furry tags you manually set to Must are kept.
- **One-click human**: off by default. Turning it on forces `human` (no need to click Must on the left); the Human gate appears (ethnicity / skin / hair / count), with counts as `1boy` / `1girl` / `2boys` / `2girls`. Human mode disables anthro and ordinary real-animal species, but keeps demon / angel and other mythic creatures, mimics, humanoids, ghosts, robots, and IP characters — pick them yourself when needed. When off, human tags, ethnicity / skin / hair, and human count words are stripped from the result.
  Correct layout: `solo,human,1boy,...` / `solo,human,1girl,...` (no `anthro`, no `furry`); with human off, the normal result is `anthro,furry,dog,...` (no `human`, no `1boy/1girl`).
- **Caption** (衔接器): when on, each card shows an English caption-renderer paragraph (the current structure rendered as fluent handwritten-style sentences); `Copy`, `Copy all`, and `Save` use it too, and saved JSONL rows gain a `caption` field. When off, the tag prompt is shown. The renderer omits quality tokens, weights, and BREAK, and its output is deterministic per structure.
- **Weights**: on (default) keeps A1111-style bracket weight syntax on light-position / timed / media blocks; off removes brackets and weights, leaving plain tags.
- **Prepend**: on moves the quality / artist / style blocks, in their original order, before the subject; off leaves them at the end of the prompt.

### 5.2 HOT (heat weighting)

**HOT** at the bottom left is a separate heat switch, off by default. It affects only five gates: **Species, Gender, Clothing, Action, Expression**.

- Heat comes from the local e621 tag snapshot (post counts as of 2026-12-11, shipped as `data\186_hot_20261211.json`).
- Each gate uses the 25th percentile of its own heat distribution as a cutoff: **tags below the cutoff, or with no heat entry, never enter the HOT random pool**. The survivors are weighted by the square root of post count relative to the gate (compressed so the top tags cannot swallow all the probability).
- Only random draws in those five gates are affected; Theme, Scene, Camera, Shot, Light position, Media, Quality, Artist, and the rest are untouched. Your Must / Forbid settings still apply as usual.
- Example: in the 4-tag Gender gate, `gynomorph` falls below the cutoff, so with HOT on the random pool is only `female` / `male` / `futa`.
- High heat is not the same as a good picture: HOT visibly skews toward common tags (e.g. `smile`). Turn it off when you want more obscure combinations.
- **The NSFW branch switch is never changed by HOT**; it stays in your hands.

### 5.3 Hard rules baked into the prompt

- **One camera + one shot at most**: Camera (the former View/Auxiliary gate is merged in) has 10 tags — `front_view`, `from_side`, `rear_view`, `low-angle_view`, `high-angle_view`, `worm's-eye_view`, `bird's-eye_view`, `dutch_angle`, `foreshortening`, `dynamic_angle` — and each image gets at most one. Shot has 5 tags (`close up`, `full body`, `wide shot`, `upper body`, `cowboy shot`) in a single slot; `full body` and `close up` never appear together.
- **Particle FX**: `dust` / `particles` / `light particles` form one group with about a **3%** total chance, at most one per prompt (gated separately, never forced from theme defaults); `sparkles` / `embers` / `fireflies` are outside this group.
- **Repair**: obvious conflicts are cleaned up at generation time (e.g. lower-body tags inside a close-up, a back view with a backward glance, a front-facing self-action). The `repaired` count in the result footer shows how many fixes ran.

> **Duo is landscape-only**: Duo slots and composition are designed for **1216 × 832**. Running duo in portrait (832 × 1216) noticeably increases cropping, collisions, character overlap, and species mismatches.

---

## 6. Gear menu: themes, colors, background

The gear menu at the top left lists: **Style manager…**, **↺ Safe default**, **Dark theme**, **Light theme**, **UI colors (RGB)…**, **Background & transparency…**, **Guide**.

- **Dark / Light theme**: switches the entire palette immediately; the active theme is marked, and each theme keeps its own custom colors.
- **UI colors (RGB)**: 15 color roles — title text, body text, dim text, accent, primary button/selection, green, gold, red, background, panel, panel (secondary), result card, border, separator, selection fill. Pick a color on the HSV ring + SV square, or type 0–255 RGB values; `Save & apply` takes effect immediately; `Reset defaults` resets only the current theme. Colors are stored per theme.
- **Background & transparency**: `Background…` / `Clear background`; alignment **Fill / Fit / Center / Stretch / Free** (Free drags the backdrop in the gaps between panes); **Pane transparency (0–100)** has a slider and a number box: **0 = panes opaque, 100 = panes clearest (backdrop most visible)**. The image covers the whole window and shows through the three translucent panes; PNG / GIF / PPM are supported, and a copy is kept in `%APPDATA%\DHZ\backgrounds\`.

---

## 7. Resolution advice

- Solo portrait: **832 × 1216**
- Duo landscape: **1216 × 832** (duo slots and composition are designed for landscape)

Results also depend on the model, VAE, CLIP, upscaler, and platform. This tool only assembles the prompt.

---

## 8. Data, settings and files

```text
DHZ-ata-v0.61.exe              launcher
_internal\                     runtime (do not delete or move separately)
data\
  150_rules.json               probabilities, slots and themes
  131_species_pool_v2.csv      species pool
  139_base_tags.csv            base tags
  168_scene_dlc.json           extra scenes (DLC)
  169_background_classes.json  background classes
  184_species_taxonomy.csv     species taxonomy
  185_species_blank_branches.json  blank-branch placeholders
  186_hot_20261211.json        HOT heat table (e621 post counts, 2026-12-11)
  61_artist_index.csv          header row only in the release
  171_artist_gender_pool_20261212.csv  header row only in the release
  gui_params.json              default Parameters panel
corpus\lexicon\lexicon_states.txt
USAGE.md  NOTICE.md  LICENSE  CHANGELOG_ver0.61.md  PACKAGE_INFO.txt
```

`data\` is editable: change a file and restart the program; no rebuild is needed. See `NOTICE.md` for corpus licensing.

UI settings, font size, switches, pane states, background path, etc.:

```text
%APPDATA%\DHZ\settings.json
%APPDATA%\DHZ\presets\*.json   style library
%APPDATA%\DHZ\gui_params.json  Parameters snapshot
%APPDATA%\DHZ\tag_tree.json    custom tag tree overlay
%APPDATA%\DHZ\backgrounds\     copies of chosen backgrounds
%LOCALAPPDATA%\DHZ\            startup / crash logs
```

---

## 9. FAQ

- **Artist gate is empty?** By design: the release ships no artist tags. Right-click “Add tag” to add your own; having no `by` is normal.
- **No artist tags / no bundled styles?** The release bundles no style files, only the virtual `safe_default`; add artists yourself.
- **I set a tag to Must and it still did not appear.** Check whether the Theme gate / a theme tag forbids it, whether it is in a deleted branch, and whether its slot was crowded out by other constraints in the Structure inspector.
- **HOT hides some tags?** In HOT mode, low-heat and no-heat tags do not enter the random pool; turn HOT off to get the full pool back.
- **Why so few particle effects?** The particle group (dust / particles / light particles) is about 3% total to avoid white noise; set tags to Must if you want them.
- **Generation is slow / stalls?** Lower the count first; do not run several instances at once; the Parameters tab only affects the next generation.
- **UI is in Chinese (or English) — how to change it?** Click the `中` / `EN` button at the bottom right; prompts are always English.
- **Return to the original tag tree?** Quit, delete `%APPDATA%\DHZ\tag_tree.json`, relaunch.
- **Delete my styles?** Quit, delete the corresponding JSON under `%APPDATA%\DHZ\presets\`; `safe_default` is virtual and does not need deleting.
- **Moving to another PC?** Move the whole program folder; `%APPDATA%\DHZ\` (settings, styles, custom tree) does not follow it — back that up separately.

---

The release package bundles no artist tags, images, or models. Tags you add, prompts and images you generate, and the licenses / compliance of the models and platforms you use are your own responsibility.
