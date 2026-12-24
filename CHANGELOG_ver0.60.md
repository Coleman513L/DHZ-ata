# DHZ Assembler ver0.60 更新日志 / Changelog

2026-12-25（自 ver0.58 起的累计更新 / cumulative since ver0.58）

## 中文

在 ver0.58 基础上：

- 新增「caption 衔接器」：把装配结果按槽位改写为一段英文自然语言描述（约 60–280 词；不输出质量串、权重与 BREAK 段；同一 seed 结果确定）。GUI 新增「caption 模式」开关，CLI 新增 `--caption`。
- 新增两项输出开关：可关闭光位与限时的括号权重语法；可将 [质量][画师][画风] 三块按原顺序前置到主体行之前。GUI 与 CLI（`--no-weights` / `--prepend`）均可设置，默认保持原有行为。
- 「光」门与「光位」门拆分：光门列实际光源与环境光词，光位门列光照位置词。
- NSFW 逻辑修补。
- 现在可以对具体颜色进行选择和禁止。
- 修复了一些异常高出现率的动作。
- 版本号跳过 ver0.59：本次新增的 caption 开关用于 Anima、MOSS 等使用大语言文本编码器的模型；该转换目前尚未完善，效果可能不尽人意。
- 备注：本组装器目前仅供文生图使用，尚未支持文生视频等导演句式的 prompt 组装。

## English

Building on ver0.58:

- New "caption" mode: renders the assembled spec as an English natural-language paragraph (about 60–280 words; no quality tags, weights or BREAK block; deterministic per seed). The GUI adds a "caption mode" toggle and the CLI adds `--caption`.
- Two new output switches: disable bracket weight syntax for light position and timed effects, and move the [quality][artist][style] blocks (original order) before the subject line. Available in the GUI and CLI (`--no-weights` / `--prepend`); existing behavior is unchanged by default.
- The light gate is split from the light-position gate: the light gate lists actual light sources and ambient light tags; the light-position gate lists light-position tags.
- NSFW logic fixes.
- Specific colors can now be selected and forbidden.
- Fixed some actions that appeared far too often.
- Version numbering skips ver0.59: the new caption toggle targets models that use large-language text encoders such as Anima and MOSS; the conversion is still early and results may be less than ideal.
- Note: DHZ Assembler is currently for text-to-image only; director-style prompt assembly such as text-to-video is not supported yet.

数据文件与可执行文件哈希见 README.md；使用说明见 USAGE.md。
Data file and executable hashes are listed in README.md; usage is in USAGE.md.
