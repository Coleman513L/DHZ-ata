# DHZ 组装器 ver0.54 修复日志

2026-12-14 · 基于 ver0.53

本次只动两个 P0（男男场景的性别泄漏），不改词库结构。

## P0-A 性别门：禁了 female/gynomorph/futa 仍出 female

- 根因：`_design_once` 抽性别时不看 forbid，靠 `_constrain` 40 个种子凑；`species_gender_hint` 能把抽中的性别直接改掉；`_constrain` 只做整词 token 匹配，没有性别别名族——`forbid futa` 拦不住 `herm`/`futanari`/`dickgirl`。
- 修法：
  - 新增性别别名族表与 `_gender_class_hit`；`_forbid_hit` 变成「整词 → token → 性别族」三级。`forbid futa` 连带 herm/futanari/dickgirl，`forbid gynomorph` 连带 gynomorph，两者都在 forbid 才连带 intersex。
  - `_constrain` 先算出「还剩哪些性别」`_allow`，下发 `gender_allow`：单人侧过滤 `solo_gender_weights` 与 `species_gender_hint`，双人侧过滤 `duo_rel_weights` 关系池。全部性别被禁时 `_allow=None`（不拦，避免 0 候选）。
  - 剩下的性别全属 female 系时，解剖词（breast 族 / pussy、vulva、vagina 族）进入禁区，命中不算过关，交 `_repair_prompt` 修。

## P0-B male/male 里的 vaginal_penetration / female / herm 泄漏

- POV 部位词：`_pov_penetration_site` 在 receiving pov 下按观者性别定受体，与主体性别脱钩。现在 receiving 且主体 male → 固定 `anal_penetration`。
- POV 配对标签：原来固定写 `human on anthro`（把方向写反了）。改读 `pov_pair_by_role`：receiving → `anthro_penetrating_human`，penetrating → `human on anthro`。
- 男主体 receiving 的观者性别固定 `male pov`（原来按 75/25 抽 `female pov`——女观者 × 男主体 × vaginal 正是 herm 化的配方）。
- 新增配对矩阵 `_pov_pair_tag`（方向 × 主体性别 × 观者性别），与部位词一起写入：`male_penetrating_male` / `male_penetrating_female` / `herm_penetrating_male` 等。
- 动作词：`_effect_word` 增加 `_effect_ok`（breast 族需胸在场；pussy/vulva/vagina 需外阴）；双人按 `_any_breast`/`_any_vulva`、单人按 `fem_present` 传。
- 触手缠绕：新增 `_wrap_pool(has_breast)`，无胸剔掉 breast/nipple 词。
- 液体池：`_cap` 补「vagina」词要外阴、「breast」族要胸；双人传 `has_breast=_any_breast`。
- cloaca 物种的男性：原先会写 `cloaca`（该物种的「阴茎」词条），在男男场景里被模型读成泄殖腔→herm；男性格一律改 `humanoid_penis`。

## 验证

- `_probe_v054_gate.py` 300 seed：双人 must male + forbid female/gynomorph/futa → male/male=300/300，违禁词 0，repaired 0；单人同门禁 → 违禁词 0。
- `_probe_v054_pov.py` 200 seed 强制 POV：200/200 为 `anthro_penetrating_human + male pov + receiving pov`；BAD 词 0（含 cloaca）；`anal_penetration` 126 / `male_penetrating_male` 126。
- `_probe_v054_site.py`：女主体 nude → vaginal 149 / anal 51；clothed → anal 200；男主体 receiving → anal 200（女/半兽人通道没有被误杀）。
- `_probe_ver051_regress.py`：SFW 1200 / NSFW 1200 / 双人各 400 → PASS，问题 0。
- GUI 结构冒烟 OK；打包 exe `--selftest` exit 0。

## 补充修复（2026-12-14 晚）

- 规则数据 `body_silhouette_female_only` 补 `top_heavy`（女体型门漏词，G06 female body gate）。
- GUI 媒介门去掉重复叶子 rain/snow/fog（原本重复出现）。
- GUI 英文界面：场景树 6 个中文分支名补英文（旅馆客房 / 餐厅酒馆 / 商店商场 / 健身泳池 / 桑拿浴室 / 走廊楼梯），画质 3 个叶子补英文（2D 动画 / 厚涂 / 写实）；搜索框同时匹配中文原名与英文显示名。
- 作者配置 `data/presets/preset_author.json` 改为仅含 97 个物种禁用（易出错 / 不适合多数模型生成的科目）；名称「作者配置（97 物种禁）」，不并入人类 / 主题 / 服装条目，不改程序默认与主题开关。

## 画师门修复（2026-12-15 凌晨）

- 根因：画师锚以 `by <画师名>` 写进 prompt，`_forbid_hit` 的整词匹配拿 `by X` 去比 forbid 里的裸名 `X`，命中不了；`_artist_anchor` 抽样时也不看 forbid，所以树里禁了画师，2D / 厚涂（artist_prob 0.6）照样出。另外 GUI 画师门只列 CSV 前 30 个，后面的画师在树里根本禁不掉。
- 修法：`_forbid_hit` 对 `by ` 前缀剥离后再比 forbid；`_artist_anchor` 增加 `art_forbid` 参数（`_design_once` / `_design_duo_once` 透传 `_constrain` 的 forbid），抽样前先过滤被禁画师；GUI 画师门列出全部画师（去掉 `[:30]`）。
- 验证：`_probe_artist_forbid2.py` 300 seed × 2D/厚涂：禁前 30 个 → 禁项泄漏 0（未禁的画师仍可用）；禁全部画师 → 画师标签 0；不禁 → 2D / 厚涂照常带画师标签。exe `--selftest` exit 0。

## 公开版默认值（2026-12-15）

- 默认界面语言改为英文（`LANG_DEFAULT = "en"`）；默认字号 10（未保存过字号时）。自用档 0.54a 保持原样。

## 画风门修复（2026-12-15）

- 根因：画风在 `_design_once` / `_design_duo_once` 里直接按 `style_weights` 抽，不看 constraints；树里的画风叶是中文标签（2D 动画 / 厚涂 / 3D / 写实），prompt 里写的是成对英文 token（`flat colors` / `anime coloring`、`impasto` / `painterly`、`3d (artwork)` / `3d animation`、`realistic` / `photorealism`），`_constrain` 的整词匹配对不上，树里标「必须 / 禁止」画风不生效。
- 修法：新增 `_style_alias_map` / `_style_plan` / `_pick_style`；`_constrain` 先把画风别名从 must 里剥离、把被禁画风的成对 token 并进 forbid，再下发 `style_allow` / `style_must`；选档只在允许池里按 `style_weights` 抽，必须画风优先，四档全禁时省略画风段（不写画风 token）。键名（`2D`）、树标签（`2D 动画`）与英文 token 都认；`_forbid_hit` 仍作兜底。
- 验证：单人 / 双人各 30 seed——must 2D 动画 → 30/30 2D；must 厚涂 → 30/30 厚涂；禁厚涂 / 3D / 写实 → 30/30 2D；禁 2D 动画 → 0 条含 2D；四档全禁 → 30/30 无画风段；被禁画风命中 0。自用档画师门行为不变（全禁画师 → 0 条带画师）。`dhz_selftest.py --suite all`：PASS 60 / FAIL 0 / WARN 1（既有 theme 空叶名）；重建 exe `--selftest` exit 0。

## 内容边界文档修正（2026-12-15）

- `NOTICE.md` 第 3 节修正：工具含 `blood_from_mouth`、`bleeding` 等血液词（来自液体槽；`vore` 阶段词本身不带血液），不含明确的 `gore`、`cooking with furs`、`cooking with humanoids` 等。原表述误写成「vore 不含血液词」。

## 版本

- `VER = ver0.54`（`dhz_gui2.py` / `dhz_i18n.py`）；新增 `DHZ-v054.spec`。
- exe sha256：`A4E25150216EC5AB3AF54B87A944C6EF4D6A204EB304FCB765C3E3CA8E85BBF7`
- `data/150_rules.json` sha256：`7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`

---

# DHZ Assembler ver0.54 Changelog (English)

2026-12-14 · based on ver0.53

Only two P0 fixes (gender leak in male/male scenes); vocabulary structure unchanged.

## P0-A Gender gate: forbidding female/gynomorph/futa still produced female

- Root cause: `_design_once` drew gender without checking forbid and relied on `_constrain`'s 40 retries; `species_gender_hint` could overwrite the drawn gender; `_constrain` only matched whole tokens and had no gender alias family — `forbid futa` could not block `herm`/`futanari`/`dickgirl`.
- Fix:
  - Added a gender alias-family table and `_gender_class_hit`; `_forbid_hit` is now three-level: exact word → token → gender family. `forbid futa` also bans herm/futanari/dickgirl; `forbid gynomorph` also bans gynomorph; `intersex` is banned only when both are forbidden.
  - `_constrain` computes the remaining genders `_allow` and passes `gender_allow`: solo filters `solo_gender_weights` and `species_gender_hint`; duo filters the `duo_rel_weights` relation pool. If all genders are forbidden, `_allow=None` (no filter, to avoid 0 candidates).
  - When all remaining genders are female-type, anatomy words (breast family / pussy, vulva, vagina family) enter the forbidden zone; hits fail and are repaired by `_repair_prompt`.

## P0-B vaginal_penetration / female / herm leak in male/male

- POV penetration site: `_pov_penetration_site` picked the receptor by viewer gender regardless of subject gender. Now receiving + male subject → always `anal_penetration`.
- POV pair tag: used to write `human on anthro` (reversed direction). Now it reads `pov_pair_by_role`: receiving → `anthro_penetrating_human`, penetrating → `human on anthro`.
- For a male subject in receiving POV the viewer gender is fixed to `male pov` (was a 75/25 draw of `female pov` — female viewer × male subject × vaginal is exactly the herm-making recipe).
- New pair matrix `_pov_pair_tag` (direction × subject gender × viewer gender), written together with the site tag: `male_penetrating_male` / `male_penetrating_female` / `herm_penetrating_male`, etc.
- Action words: `_effect_word` gained `_effect_ok` (breast family needs breasts; pussy/vulva/vagina need vulva); duo passes `_any_breast`/`_any_vulva`, solo passes `fem_present`.
- Tentacle wrap: new `_wrap_pool(has_breast)` drops breast/nipple words when there are no breasts.
- Fluid pool: `_cap` now requires vulva for "vagina" words and breasts for the "breast" family; duo passes `has_breast=_any_breast`.
- Male subjects of cloaca species: previously wrote `cloaca` (their "penis" entry), which the model reads as a cloaca → herm in male/male. Males now always use `humanoid_penis`.

## Verification

- `_probe_v054_gate.py` 300 seeds: duo must male + forbid female/gynomorph/futa → male/male = 300/300, forbidden words 0, repaired 0; solo with the same gate → forbidden words 0.
- `_probe_v054_pov.py` 200 seeds forcing POV: 200/200 `anthro_penetrating_human + male pov + receiving pov`; BAD words 0 (incl. cloaca); `anal_penetration` 126 / `male_penetrating_male` 126.
- `_probe_v054_site.py`: female subject nude → vaginal 149 / anal 51; clothed → anal 200; male receiving → anal 200 (female/anthro paths not over-blocked).
- `_probe_ver051_regress.py`: SFW 1200 / NSFW 1200 / duo 400 each → PASS, issues 0.
- GUI structure smoke OK; packaged exe `--selftest` exit 0.

## Supplemental fixes (2026-12-14 evening)

- Rule data `body_silhouette_female_only` now includes `top_heavy` (missed female-body gate word, G06).
- GUI media gate: removed duplicate leaves rain/snow/fog (they appeared twice).
- GUI English UI: added English labels for 6 Chinese scene branches (旅馆客房 / 餐厅酒馆 / 商店商场 / 健身泳池 / 桑拿浴室 / 走廊楼梯) and 3 quality leaves (2D 动画 / 厚涂 / 写实); search box now matches both the Chinese names and the English display names.
- Author preset `data/presets/preset_author.json` now contains only 97 species bans (error-prone / unsuitable for most models); name changed to 「作者配置（97 物种禁）」, no human / theme / clothing entries merged, program defaults and theme switches untouched.

## Artist gate fix (early 2026-12-15)

- Root cause: artist anchors are written as `by <name>`; `_forbid_hit` compared the whole chunk `by X` against bare `X` in forbid and never matched; `_artist_anchor` also sampled without looking at forbid, so forbidding artists in the tree did not stop 2D / 厚涂 output (artist_prob 0.6). The GUI artist gate also listed only the first 30 CSV rows, leaving the rest un-forbiddable.
- Fix: `_forbid_hit` strips the `by ` prefix before comparing with forbid; `_artist_anchor` takes `art_forbid` (passed from `_constrain` through `_design_once` / `_design_duo_once`) and filters banned artists before sampling; the GUI artist gate now lists all artists (removed `[:30]`).
- Verified: `_probe_artist_forbid2.py` 300 seeds × 2D/厚涂: forbid first 30 → 0 forbidden leaks (unbanned artists still usable); forbid all artists → 0 artist tags; no forbid → 2D / 厚涂 still show artist tags. exe `--selftest` exit 0.

## Public build defaults (2026-12-15)

- Default UI language is English (`LANG_DEFAULT = "en"`); default font size is 10 (when no font size has been saved). The 0.54a self-use build is unchanged.

## Style gate fix (2026-12-15)

- Root cause: style was drawn directly from `style_weights` in `_design_once` / `_design_duo_once` without looking at constraints; the tree leaves use Chinese labels (2D 动画 / 厚涂 / 3D / 写实) while prompts carry the paired English tokens (`flat colors` / `anime coloring`, `impasto` / `painterly`, `3d (artwork)` / `3d animation`, `realistic` / `photorealism`). `_constrain`'s whole-token matching never matched, so must/forbid on style in the tree did nothing.
- Fix: added `_style_alias_map` / `_style_plan` / `_pick_style`; `_constrain` first strips style aliases from must and folds forbidden styles' paired tokens into forbid, then passes `style_allow` / `style_must`; style is now picked from the allowed pool using `style_weights`, must styles take priority, and when all four are forbidden the style section is omitted (no style tokens). Key (`2D`), tree label (`2D 动画`) and English tokens are all recognised; `_forbid_hit` remains as a backstop.
- Verified: 30 seeds each for solo / duo — must 2D 动画 → 30/30 2D; must 厚涂 → 30/30; forbid 厚涂/3D/写实 → 30/30 2D; forbid 2D 动画 → 0 with 2D; all four forbidden → 30/30 with no style section; forbidden-style hits 0. Self-use artist gate unchanged (forbid all artists → 0 artist tags). `dhz_selftest.py --suite all`: PASS 60 / FAIL 0 / WARN 1 (pre-existing theme empty-leaf name); rebuilt exe `--selftest` exit 0.

## Content-boundary notice correction (2026-12-15)

- `NOTICE.md` section 3 corrected: the tool includes blood tags such as `blood_from_mouth` and `bleeding` (from the liquid slot; vore stage tags themselves add no blood), but does not include explicit `gore`, `cooking with furs`, `cooking with humanoids`, etc. The previous wording wrongly said vore does not include blood tags.

## Versions

- `VER = ver0.54` (`dhz_gui2.py` / `dhz_i18n.py`); new `DHZ-v054.spec`.
- exe sha256: `A4E25150216EC5AB3AF54B87A944C6EF4D6A204EB304FCB765C3E3CA8E85BBF7`
- `data/150_rules.json` sha256: `7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
