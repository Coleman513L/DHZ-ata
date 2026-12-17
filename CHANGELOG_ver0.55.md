# v0.55

2026-12-18（自 v0.54 起的累计更新）

## 更新（中文）

**界面与交互**
- 新增 `辅助视角` 门（共 22 门）：`机位` 门只保留 3 个主朝向（`front_view` / `from_side` / `rear_view`）；9 个角度词（`low-angle_view` / `high-angle_view` / `worm's-eye_view` / `bird's-eye_view` / `dutch_angle` / `foreshortening` / `dynamic_angle` / `from_above` / `high_angle`）移入独立的辅助视角槽位；`cowboy_shot`、`wide_shot` 从机位移除，`wide_shot` 改名 `wide shot` 并归入景别（景别词：`cowboy shot` / `close up` / `full body` / `upper body` / `wide shot`）。
- 中文界面覆盖 GUI 标题、22 门、全部分支与门级选项、1195 个深层叶子 tag、参数分组和状态提示；只改显示，生成的 prompt 仍为英文原 tag。树行高按字体行高自适应，修复个别叶子文字被裁切；树列宽自适应。
- 界面与文档中，原「性格」/「行为·状态词」的称呼统一改为「动作词」；7 个词（`seductive` / `playful` 等）归入动作槽的规则不变（详见「POV 与槽位排序」）。
- 主题门里的 `serpentine` 显示名改为 `Draconcopode`（中文 `Draconcopode（蛇形无腿）`）；内部 key、生成 tag、约束键与预置档格式不变。
- 新增 `lgbt` 主题（默认开启：单人 16%、双人 22%）与双人 pride 标签；单人以 `gay` / `lesbian` / `bara` / `yaoi` / `yuri` / `sapphic` 等入池；双人只有非 male/female 配对才可抽到，直配不出 pride。
- 预置档载入改为叠加：不再把人类门状态与安全默认禁项清回默认；一键 furry 可与作者预置档同时生效。
- 默认英文界面、默认字号 10。

**POV 与槽位排序**
- POV 并入主题门：`POV 总开关` + 6 组细支——角色（`receiving_pov` / `penetrating_pov`）、观者性别（`male_pov` / `female_pov`）、年龄（`young_pov` / `older_pov`）、主从（`dominant_pov` / `submissive_pov`）、配对（`human_on_anthro` / `anthro_penetrating_human` / `human_on_feral` / `feral_penetrating_human`）、细节（`first_person_view` / `pov_hands`）。全部输出为规范下划线 tag；总开关必须/禁止即强制是否出 POV，细支约束对应标签（角色或观者性别不兼容时自动不出 POV）；不选时沿用原概率 0.15（仅 NSFW）；futa 仍走 `herm_camera`，不叠加 POV。
- 全局槽序最终为：数量 → 物种 → 特征 → 发/眼 → 性别 → 年龄 → 体型 → 服装 → 器官 → POV → 动作 → 表情 → 视线 → 机位 → 景别 → 辅助视角 → 状态 → 气液。`性别` 词排在 `mature_*` / `older_*` / `younger_*` 等年龄词之前。
- 动作词（原性格词）全部归入动作槽：`personality_tags` / `personality_prob` 已删除（原「性格」槽整体取消）；`action_trait_tags` 含 7 词——`submissive` / `dominant` / `seductive` / `shy` / `playful` / `serious` / `confident`（总触发概率 0.35，权重 0.28 / 0.18 / 0.14 / 0.08 / 0.08 / 0.06 / 0.06），只随动作槽输出，不再排在 `muscular` 等体型词前。
- POV 段顺序：物种配对词 → 性别×性别词（如 `male_penetrating_female`）→ 体型大小词（`young_pov` 前放 `larger_<主角色性别>`，`older_pov` 前放 `smaller_<主角色性别>`）→ `young_pov` / `older_pov` → `first_person_view` → 观者性别 / 角色 / `pov_hands` / 主从 → kink。部位与深度词移到动作槽末尾（其余动作词之后，部位在前、深度在后）；`first_person_view` 不再出现在机位槽。
- 视线：POV 只保留 `looking at viewer` / `looking_aside` / `eye_contact`（同属看向观者），其余视线（`looking_at_another`、回望族、`looking_up` / `looking_down` 等）剔除，无合法项时回落 `looking at viewer`；solo（含非 POV）不再抽 `looking_at_another`。主题动作带入的视线词直接剔除，只由视线槽输出。`looking_up` / `looking_down` 仍属于视线（眼球方向），不参与视角重排。
- `seductive` / `shy` / `playful` / `serious` / `confident` 与 `submissive` / `dominant` 一起归入动作槽（`action_trait_tags`，总概率 0.35；见上条）；`smug` 只从表情槽出（权重 0.095），不再出现在性格槽；`daddy_kink` / `mommy_kink` 不再进入体型槽，只在 POV 中输出并置于 POV 段尾（非 POV solo 仅 incest 主题保留原 kink 逻辑）。
- `slithering` 从无腿备用动作移到气液槽（`wet` 附近），通名液体替换时保留；POV 下禁用 `coiling` / `tail_wrap` 等 coiling 类动作。
- legless 角色（serpentine / naga / lamia 等）的 POV 不再输出物种配对词（含约束带入）；POV 下禁用的规则同样适用。

**主题与内容规则**
- 新增 `Draconcopode` 主题（内部 `serpentine`）：蛇形无腿形态，可选物种只限 `snake` / `cobra` / `naga`，输出自动带 `draconcopode` 锚点与 `legless` / `naga`；naga 额外补基础物种 `snake`。与 taur / feral 互斥；写实（`realistic` / `photorealism`）与 legless 门及细支互斥。
- 触手：`goo_tentacles` / `penis_tentacles` / `tentacle_ovipositor` 三分与具体部位词、`oviposition`（单人+双人）；legless 角色禁用触手缠绕类（`tentacle_around_*`、`restrained_by_tentacles`，含 legless + POV 与双人），保留触手类型、穿刺动作与 `tentacle_in_*`。
- 双人特殊形态体位：legless 用 `coiling`；taur / feral 用 `mounting` / `belly_riding` / `doggystyle`；legless 过滤无腿禁用动作。female/female 双人无阴茎方不写阴茎效果词，插入使用 strapon 相关标签与部位词。
- feral 极限形态修正：不再输出手部动作（`holding_*` / `grabbing_*` / `touching_*` / `hand_on_*` 等 73 项）；过滤 anthropomorphic 专属体型与人类胸部特征（`busty_feral` 例外）；补 feral 体型映射；新增 feral POV 配对；无阴茎不出 `tentacle_around_penis`；`gynomorph` 不出 `vaginal_penetration`；海洋/鸟类/昆虫等不再加 `quadruped`（鸟类改用 `bipedal_feral`）。
- 手部/尾巴效果词：移除 `holding_object` / `grabbing_object`；尾巴相关效果只在有尾物种且机位不是 `front_view` / `first_person_view` 时输出（双人要求至少一方有尾）；尾巴动作在机位确定后过滤。
- cloaca 角色（鳞类 / 爬行两栖 / 龙鳞龙 / 鸟类，以及 naga / lamia 与鳞片体表的史前具体种）全程禁用 anus / anal 相关标签，改写为合法 cloaca 标签（`cloacal_penetration` / `cloacalingus` / `cloacal_masturbation` / `sex_toy_in_cloaca` / `spread_cloaca` / `presenting_cloaca` / `tentacle_in_cloaca` / `penis_in_cloaca` / `strapon_in_cloaca` / `cloaca_juice` / `cloacal_fluids` 等），无对应词则剔除；`build_organs` 不再给 cloaca 角色生成 anus 槽。
- legless 角色禁用 butt 相关（器官 / 动作 / 道具 / `rear_view` 强制补 butt）；hips 类正常启用（`wide_hips` / `huge_hips` / `hyper_hips` / `love_handles` / `hip_dips` 等），不被 butt 过滤误伤。
- 非人形态（anthro / taur / feral / serpentine 等）体型词去掉性别后缀：`muscular_male` / `muscular_female` / `muscular_gynomorph` / `muscular_herm` → `muscular`，`slim_*` → `slim`，`slightly_chubby_*` → `slightly_chubby`，`overweight_*` → `overweight`，`obese_*` → `obese`，`morbidly_obese_*` → `morbidly_obese`；双人附加体型词同规则中性化。年龄词、穿透/动作词、`_feral` / `_taur` 形态后缀保留；人类角色保持带性别的体型词。
- `daddy_kink` / `mommy_kink`：单人与 POV 不再只出 `daddy` / `mommy`；`smaller_penetrated` / `larger_penetrated` 前补 `<gender>_penetrated`。
- solo 机位/背面器官：非 `rear_view` 不再生成 `anus` / `puffy_anus` 等背面器官，气雾/气味词也从非背面来源抽取；光位统一归一化去重（`rim light` / `rim_light` 不再重复）；`rear_view` 下 `upper body` 自动改 `cowboy shot` / `full body`。
- 背景物件按室内/室外重新分类：`169_background_classes.json` 313 项（indoor 144 / outdoor 89 / both 80 / review 0），场景库、灯光来源、光位池和场景前景锚点同步按室内外过滤；`light_sources.lantern` 权重 3→1。
- 6 个环境物种 tag 改名：`ambient_arthropod` / `ambient_flier` / `ambient_bat` / `ambient_insect` / `ambient_butterfly` / `ambient_firefly` → `arthropod_(species)` / `flier_(species)` / `bat_(species)` / `insect_(species)` / `butterfly_(species)` / `firefly_(species)`；物种数据与预置档同步改名，词库检查允许 `_(species)` 后缀。
- 自测告警清理：主题门空名默认叶子（「（无主题）」）不再报 WARN。

**物种与数据**
- 物种门「必须 / 禁止」接入物种抽取：标必须的物种直接强制物种槽（solo 与 duo 都生效；低于自动池 posts 门槛的物种也可强制，多个必须物种取其一，双人单物种强制时两侧同种）；标禁止的物种直接从物种池剔除。自动随机池补齐物种分类清理后新增的 7 个类群（宝可梦 / 数码宝贝 / 神话/虚构 / 非兽类 / 其它 / 蝙蝠 / 灵长），并按物种名去重（`pikachu` / `charizard` 等不再重复计权），自动池由 239 条增至 404 条；`wargreymon` 回到默认池（默认权重约 0.07%，要稳定出请标「必须」）。写实 × legless 排除表补 `draconcopode`。
- 自动随机物种池加入 posts 门槛：`auto_species_min_posts: 500`，只纳入 `131_species_pool_v2.csv` 中 posts ≥ 500、类群可随机且不在排除表的可用物种；`extra_species`（naga 等）豁免；阈值 ≤0 可关闭。自动池由 271 条收窄为 239 条（剔除 32 个低 posts 物种）；手动门与强制选择不受影响。
- 物种库清理：移除 13 个 IP 种族（`argonian` / `gungan` / `charr` / `na'vi` / `yordle` / `worgen` / `xenomorph` / `yautja` / `chocobo` / `elf` / `experiment_(lilo_and_stitch)` / `earth_pony` / `ender_dragon`）；`deathclaw` 保留并归类为鳞类。
- 猪 / 昆虫 / 节肢 / 软体四类只保留门→科→属的分支与细支槽位，不再预置具体物种 tag（空节点可右键「添加标签」自定义）；新增 `185_species_blank_branches.json` 保存 17 个空分支骨架，移除 35 个具体物种，同时修正 8 个类群错分（`worm` / `earthworm` / `elephant` / `hedgehog` → 其它，`insect` / `ruminant` → 上位词，`nergigante` → 虚构物种，`hippogriff` → 神话/虚构）。
- 河马 / 犀牛 / 大象：新增 `common_hippopotamus`（e621 posts 3,368；类群 其它；184 门 真实动物 / 科 `hippopotamid` / 属 未细分）；`rhinoceros`、`elephant` 原已在池中；野猪类与 `porcupine` 未加入。数据现为 131 = 653 行、184 = 654 行。

- 手部动作词：`effect_verb_prob` 0.32 → 0.05（覆盖 `holding_*` / `grabbing_*` / `touching_*` 等全部效果动词族；旧的死键 `holding_prob` 同步为 0.05），手中物品动作总率约 5%。
- BDSM 禁止：主题门 `bdsm` 被标「禁止」（`theme_ban` 含 `bdsm`）时，服装配饰池排除 `harness` / `chest_harness` / `body_harness` 子类。

## 验证（中文）

- 源码默认自测：PASS 86 / FAIL 0 / WARN 0 / SKIP 0；扩展 `--full`（隔离本机画师 overlay）PASS 87 / FAIL 0 / WARN 0 / SKIP 0。
- 可执行文件 `--selftest` 退出码 0；GUI 冒烟启动正常。
- 关键校验：22 门与 1195 个叶子中文显示、辅助视角槽位与视角词分离、性别在年龄前、7 个动作词只从动作槽输出且无「性格」槽、物种门必须/禁止生效（必须 wargreymon solo 40/40、duo 30/30，禁止 200 次无出现，低 posts 物种 greymon 必须 20/20，多必须只出一条）、自动池 239→404 且 posts ≥ 500、legless 无 butt 且保留 hips、cloaca 无 anus/anal 词、POV 顺序与视线限制、写实与 legless 互斥、触手缠绕限制、非人体型词中性化、空分支骨架、手部动作总率约 5% 且 BDSM 禁止时无 harness 配饰。

## 哈希

- `DHZ-ata-v0.55.exe` sha256：`5108B90965D968BB280FDD1923D00211014EBF1A1CBF6682880646C65872AD70`（1,466,789 B）
- `data\150_rules.json` sha256：`B645402672A6E129FAE7F0F931291CFEC8A600719359049510FFE199FDDFFC45`（93,309 B）
- 发布 zip 的 sha256 见 `README.md` 下载区。

## Changes (English)

**UI and gates**
- New **View angle** gate (22 gates total): `Camera` now holds only the 3 primary orientations (`front_view` / `from_side` / `rear_view`); the 9 auxiliary angles (`low-angle_view` / `high-angle_view` / `worm's-eye_view` / `bird's-eye_view` / `dutch_angle` / `foreshortening` / `dynamic_angle` / `from_above` / `high_angle`) move to a separate auxiliary-view slot. `cowboy_shot` and `wide_shot` leave the camera pool; `wide_shot` is renamed `wide shot` and joins the Shot pool (`cowboy shot` / `close up` / `full body` / `upper body` / `wide shot`).
- Chinese UI now covers the window title, all 22 gates, every branch and gate option, all 1,195 deep leaf tags, parameter groups and status messages. Display only — generated prompts remain the original English tags. Tree row height follows the font's line height (clipping fixed); the tree column auto-sizes.
- UI and documentation now consistently call the former personality / behaviour-state words "action words"; the seven-word action-slot rule is unchanged (see "POV and slot order").
- The `serpentine` theme label is now `Draconcopode` (Chinese: `Draconcopode（蛇形无腿）`); internal key, generated tags, constraint keys and preset format are unchanged.
- New `lgbt` theme (enabled by default: solo 16%, duo 22%) and duo pride tags: solo adds `gay` / `lesbian` / `bara` / `yaoi` / `yuri` / `sapphic` etc.; duo only rolls it for non-male/female pairs (straight pairs never get pride).
- Loading a preset now merges instead of resetting: human gate state and the safe-default forbids are no longer wiped; one-click furry works together with an author preset.
- English UI and font size 10 remain the defaults.

**POV and slot order**
- POV is now part of the Theme gate: a master `POV` switch plus six sub-groups — role (`receiving_pov` / `penetrating_pov`), viewer gender (`male_pov` / `female_pov`), age (`young_pov` / `older_pov`), dom/sub (`dominant_pov` / `submissive_pov`), pairing (`human_on_anthro` / `anthro_penetrating_human` / `human_on_feral` / `feral_penetrating_human`), details (`first_person_view` / `pov_hands`). All outputs are canonical underscore tags. Must/Forbid on the master forces POV on or off; sub-branch constraints apply to their tags (an incompatible role/viewer yields no POV). When unset, the old 0.15 probability remains (NSFW only); futa still uses `herm_camera` without POV.
- Final global slot order: count → species → features → hair/eyes → gender → age → build → clothing → organs → POV → actions → expression → gaze → camera → shot → view angle → state → gas/fluids. Bare gender tags now come before `mature_*` / `older_*` / `younger_*`.
- All action words (formerly personality words) moved to the action slot: `personality_tags` / `personality_prob` are removed (the personality slot is gone); `action_trait_tags` holds seven words — `submissive` / `dominant` / `seductive` / `shy` / `playful` / `serious` / `confident` (overall chance 0.35; weights 0.28 / 0.18 / 0.14 / 0.08 / 0.08 / 0.06 / 0.06), emitted only in the action slot and never before body words such as `muscular`.
- POV order: species pairing → gender×gender tag (e.g. `male_penetrating_female`) → size tag (`larger_<main-role gender>` before `young_pov`, `smaller_<main-role gender>` before `older_pov`) → `young_pov` / `older_pov` → `first_person_view` → viewer gender / role / `pov_hands` / dom-sub → kink. Site and depth tags moved out of POV to the end of the action segment (site before depth; after all other actions); `first_person_view` no longer appears in the camera slot.
- Gaze: under POV only `looking at viewer` / `looking_aside` / `eye_contact` are kept; `looking_at_another`, the look-back family, `looking_up` / `looking_down` etc. are removed, falling back to `looking at viewer` when nothing valid remains. Solo (including non-POV) no longer draws `looking_at_another`. Gaze words coming from theme actions are stripped; only the gaze slot emits gaze. `looking_up` / `looking_down` remain gaze (eye direction) and are not part of the camera-slot reorder.
- `seductive` / `shy` / `playful` / `serious` / `confident` join `submissive` / `dominant` in the action slot (`action_trait_tags`, overall 0.35 — see the bullet above); `smug` comes only from the expression slot (weight 0.095), never personality; `daddy_kink` / `mommy_kink` no longer appear in the build slot and are emitted only for POV at the end of the POV segment (non-POV solo keeps the old kink logic only for the incest theme).
- `slithering` moves from the legless fallback action pool to the fluids slot (near `wet`) and survives the generic fluid replacement; `coiling` / `tail_wrap` etc. are banned under POV.
- Legless roles (serpentine / naga / lamia etc.) under POV no longer output species pairing tags (including ones brought in by constraints); other POV bans apply equally.

**Themes and content rules**
- New `Draconcopode` theme (internally `serpentine`): legless serpentine form limited to `snake` / `cobra` / `naga`; output carries the `draconcopode` anchor plus `legless` / `naga`; naga also adds the base species `snake`. Mutually exclusive with taur / feral; realistic (`realistic` / `photorealism`) is mutually exclusive with the legless gate and its sub-branches.
- Tentacles: `goo_tentacles` / `penis_tentacles` / `tentacle_ovipositor` types plus specific part tags and `oviposition` (solo + duo). Legless roles never receive tentacle wrap tags (`tentacle_around_*`, `restrained_by_tentacles`, including legless + POV and duo); tentacle types, penetration actions and `tentacle_in_*` remain.
- Duo special-form positions: legless uses `coiling`; taur / feral uses `mounting` / `belly_riding` / `doggystyle`; legless filters legless-forbidden acts. For female/female duo the partner without a penis gets no penis effect words; penetration uses strapon tags and sites.
- Feral extreme-form fixes: no hand actions (`holding_*` / `grabbing_*` / `touching_*` / `hand_on_*`, 73 items); anthropomorphic-only builds and human breast details are filtered (`busty_feral` excepted); feral build mappings completed; feral POV pairings added; no `tentacle_around_penis` without a penis; `gynomorph` no longer gets `vaginal_penetration`; marine/avian/insect species no longer get `quadruped` (birds use `bipedal_feral`).
- Hand/tail effect words: `holding_object` and `grabbing_object` removed; tail effects appear only for tailed species and when the camera is not `front_view` / `first_person_view` (duo requires at least one tailed side); tail actions are filtered after the camera is chosen.
- Cloaca species (scalie / reptile-amphibian / dragon / avian, plus naga / lamia and scaly prehistoric species) never output anus/anal tags anywhere; they are rewritten to valid cloaca tags (`cloacal_penetration` / `cloacalingus` / `cloacal_masturbation` / `sex_toy_in_cloaca` / `spread_cloaca` / `presenting_cloaca` / `tentacle_in_cloaca` / `penis_in_cloaca` / `strapon_in_cloaca` / `cloaca_juice` / `cloacal_fluids` etc.) or removed when no equivalent exists; `build_organs` no longer emits an anus for cloaca roles.
- Legless roles never get butt-related organs/actions/toys (including the `rear_view` forced butt); hips remain enabled (`wide_hips` / `huge_hips` / `hyper_hips` / `love_handles` / `hip_dips` etc.) and are not caught by the butt filter.
- Non-human forms (anthro / taur / feral / serpentine etc.) drop gender suffixes from build words: `muscular_male` / `muscular_female` / `muscular_gynomorph` / `muscular_herm` → `muscular`; `slim_*` → `slim`; `slightly_chubby_*` → `slightly_chubby`; `overweight_*` → `overweight`; `obese_*` → `obese`; `morbidly_obese_*` → `morbidly_obese`; duo extra build words use the same neutral forms. Age words, penetration/action words and `_feral` / `_taur` form suffixes are kept; human characters keep gendered build words.
- `daddy_kink` / `mommy_kink`: solo and POV no longer output bare `daddy` / `mommy`; `smaller_penetrated` / `larger_penetrated` get a `<gender>_penetrated` prefix.
- Solo camera/back organs: non-`rear_view` no longer generates `anus` / `puffy_anus` etc.; gas/smell words use non-back sources too. Light-position tags are normalized and deduplicated (`rim light` / `rim_light` no longer repeat); under `rear_view`, `upper body` becomes `cowboy shot` / `full body`.
- Background props are reclassified indoor/outdoor: `169_background_classes.json` has 313 entries (indoor 144 / outdoor 89 / both 80 / review 0); scene library, light sources, light-position pools and scene foreground anchors follow the indoor/outdoor split; `light_sources.lantern` weight 3 → 1.
- Six ambient species tags renamed: `ambient_arthropod` / `ambient_flier` / `ambient_bat` / `ambient_insect` / `ambient_butterfly` / `ambient_firefly` → `arthropod_(species)` / `flier_(species)` / `bat_(species)` / `insect_(species)` / `butterfly_(species)` / `firefly_(species)`. Species data and presets renamed accordingly; the lexicon check accepts the `_(species)` suffix on known base words.
- Self-test warning cleanup: the theme gate's empty default leaf（「（无主题）」 / "(no theme)"）no longer reports a WARN.

**Species and data**
- The species gate's must / forbid now drives species selection: a must species forces the species slot (solo and duo; works even below the automatic posts floor; multiple must species choose one; a single forced species in duo is used on both sides), and a forbid species is removed from the pool. The automatic pool now includes the seven new groups created by the species cleanup (宝可梦 / 数码宝贝 / 神话/虚构 / 非兽类 / 其它 / 蝙蝠 / 灵长) and deduplicates by species name (`pikachu` / `charizard` etc. no longer get double weight), growing from 239 to 404 entries; `wargreymon` is back in the default pool (about 0.07% default weight — mark it must for reliable output). The realistic × legless exclusion list adds `draconcopode`.
- Automatic random species pool gains a post-count floor: `auto_species_min_posts: 500`. Only usable species in `131_species_pool_v2.csv` with posts ≥ 500, a randomizable group and not on the exclusion list enter the pool; `extra_species` (naga etc.) are exempt; a threshold ≤ 0 disables the filter. The automatic pool shrinks from 271 to 239 entries (32 low-post species dropped); manual gates and forced picks are unaffected.
- Species cleanup: 13 IP species removed (`argonian` / `gungan` / `charr` / `na'vi` / `yordle` / `worgen` / `xenomorph` / `yautja` / `chocobo` / `elf` / `experiment_(lilo_and_stitch)` / `earth_pony` / `ender_dragon`); `deathclaw` is kept and moved to scalie.
- Pig, insect, arthropod and mollusc groups keep only the phylum → family → genus branch/leaf-slot skeleton, with no concrete species tags preloaded (empty nodes can be customized via right-click "Add tag"). `185_species_blank_branches.json` stores 17 blank branch skeletons; 35 concrete species were removed and 8 group misclassifications fixed (`worm` / `earthworm` / `elephant` / `hedgehog` → 其它, `insect` / `ruminant` → umbrella, `nergigante` → fictional species, `hippogriff` → myth/fiction).
- Hippo / rhino / elephant: added `common_hippopotamus` (e621 posts 3,368; group 其它; 184 phylum 真实动物 / family `hippopotamid` / genus 未细分); `rhinoceros` and `elephant` were already present; wild boars and `porcupine` were not added. Data is now 131 = 653 rows, 184 = 654 rows.

- Hand-action verbs: `effect_verb_prob` 0.32 → 0.05 (covers every `effect_verbs` family — `holding_*`, `grabbing_*`, `touching_*` etc.; the dead `holding_prob` key is synced to 0.05), keeping hand-held item actions at about 5% overall.
- BDSM forbidden: when the BDSM theme is marked forbidden (`theme_ban` contains `bdsm`), the clothing accessory pool excludes the `harness` subcategory (`harness` / `chest_harness` / `body_harness`).

## Verification (English)

- Default source self-test: PASS 86 / FAIL 0 / WARN 0 / SKIP 0; extended `--full` (isolated local artist overlay) PASS 87 / FAIL 0 / WARN 0 / SKIP 0.
- The executable's `--selftest` exits 0; GUI smoke launch is clean.
- Key checks: Chinese labels for 22 gates and 1,195 leaves, auxiliary-view slot separated from primary cameras, gender before age, all seven action words emitted only in the action slot with no personality slot, species must/forbid effective (must wargreymon solo 40/40, duo 30/30; forbid absent in 200; low-post greymon must 20/20; multiple must yields one), automatic pool 239→404 with posts ≥ 500, legless without butt but with hips, cloaca without anus/anal words, POV order and gaze rules, realistic vs legless exclusion, tentacle-wrap restriction, non-human build neutralization, blank-branch skeletons, hand-action rate about 5% and no harness accessories when BDSM is forbidden.

## Hashes

- `DHZ-ata-v0.55.exe` sha256: `5108B90965D968BB280FDD1923D00211014EBF1A1CBF6682880646C65872AD70` (1,466,789 B)
- `data\150_rules.json` sha256: `B645402672A6E129FAE7F0F931291CFEC8A600719359049510FFE199FDDFFC45` (93,309 B)
- Release zip hashes are listed in `README.md` (Downloads).
