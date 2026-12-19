# DHZ Assembler ver0.56 — 更新日志 / Changelog

2026-12-19（自 ver0.55 起的累计更新 / cumulative since ver0.55）

## 中文

- **视角与机位**：辅助视角池精简为 7 词（合并同义别名），机位权重归一；视角词按族互斥、别名归一、禁项连带同族，缺失视角词补回到对应槽位。
- **界面槽位**：新增独立「眼向」槽；双人关系块移入互动段。
- **主题与规则**：必须组语义改为组内至少一个；全局超级词最多 1 个；`nude` 槽统一规则；静态姿态优先于位移动作；`serpentine` 与 `lgbt` 主题收窄。
- **安全默认与预置档**：启动即套用安全默认（画质、画师、主题禁用）；内置「安全预置档（ver0.56）」（性别仅 male）；载入预置档先重置再套用。
- **画师与服装**：公开版不内置画师标签；画师全池等概率、保持 2–3 个；删除 `keyhole_turtleneck`，新增 `cutout`、`furgonomics` 入服装效果池。
- **物种与数据**：物种表整理（宝可梦、洗翠、神话与虚构物种等）；新增 SCP / 地狱客栈 / 星际火狐 条目；IP 角色跳过部分外观槽位；新增 4 个室内背景；数据集为 `131 = 593` 行、`184 = 594` 行。

## English

- **Views & camera**: auxiliary-view pool reduced to 7 words (aliases merged), camera weights normalised; view families are exclusive, aliases normalised, forbids closed over families, and missing view words are inserted into their proper slot.
- **UI slots**: new standalone eye-direction slot; duo relationship block moved into the interaction area.
- **Themes & rules**: must groups mean at least one; at most one huge/hyper word per prompt; unified nude-slot rule; static pose wins over movement; `serpentine` and `lgbt` themes narrowed.
- **Safe defaults & preset**: safe defaults applied on startup (quality, artists, themes forbidden); bundled "Safe preset (ver0.56)" (male only); loading a preset resets selections first.
- **Artists & clothing**: no artist tags bundled in the public build; uniform full-pool sampling, 2–3 artists; `keyhole_turtleneck` removed, `cutout` and `furgonomics` added to the clothing effect pool.
- **Species & data**: species tables cleaned (Pokémon, Hisuian, myth and fiction entries); SCP / Hazbin Hotel / Star Fox entries added; IP characters skip some appearance slots; 4 indoor backgrounds added; datasets are `131 = 593` rows and `184 = 594` rows.

数据文件与可执行文件哈希见 README.md；使用说明见 USAGE.md。
Data file and executable hashes are listed in README.md; usage is in USAGE.md.
