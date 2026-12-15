# v0.54

2026-12-14（2026-12-15 画风门修复更新）

## 修复（中文）

- **性别门**：禁 `female`/`gynomorph`/`futa` 后仍可能出 female——现在性别在抽签前就按禁项过滤（单人性别权重、物种性别提示、双人关系池三处）。`forbid futa` 连带 `herm`/`futanari`/`dickgirl`，`forbid gynomorph` 连带 `gynomorph`；remaining 性别全是 female 系时，breast 族与 pussy/vulva/vagina 族一并进禁区。
- **男男场景泄漏**：male receiving POV 固定 `anal_penetration`，观者固定 `male pov`，新增配对矩阵同时写 `male_penetrating_male` 等配对标签；POV 配对方向改为按角色取（receiving = `anthro_penetrating_human`）。
- 动作词（touching/holding/grabbing）、触手缠绕、液体词都按「场上有没有胸/外阴」过滤；cloaca 物种的男性改 `humanoid_penis`。
- 新增规则键 `pov_pair_by_role`。
- **画师门**：tree 里禁止的画师在 2D/厚涂下不再漏出（画师锚 `by <name>` 不再绕过 forbid；画师门列出全部画师）。
- **画风门（2026-12-15）**：tree 里画风（2D 动画 / 厚涂 / 3D / 写实）的「必须 / 禁止」现在生效——选档只在允许池里抽，必须画风优先；四档全禁时省略画风段。
- **文档（2026-12-15）**：`NOTICE.md` 内容边界表述修正——含 `blood_from_mouth`、`bleeding` 等血液词（来自液体槽；`vore` 阶段词本身不带血液），不含明确的 `gore`、`cooking with furs`、`cooking with humanoids` 等。
- 公开版默认值：界面默认英文、默认字号 10。

## 验证（中文）

- 门禁 300 seed 双人：male/male 300/300，违禁词 0。
- 强制 POV 200 seed 男主体：200/200 `anthro_penetrating_human + male pov + receiving pov`，违禁词 0。
- ver0.51 回归 PASS（SFW 1200 / NSFW 1200 / 双人各 400）。

## 哈希

- `DHZ-ata-v0.54.exe` sha256：`A4E25150216EC5AB3AF54B87A944C6EF4D6A204EB304FCB765C3E3CA8E85BBF7`
- `data/150_rules.json` sha256：`7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
- `DHZ-ata-v0.54-win64.zip` sha256：`1D54EEFF5AF9AE61A64F315D9A5B017F686E8107FE7D35A8B50DBEA3BDA50793`

## Fixes (English)

- **Gender gate**: forbidding `female`/`gynomorph`/`futa` could still produce female; genders are now filtered before sampling (solo gender weights, species gender hints, duo relation pool). `forbid futa` also bans `herm`/`futanari`/`dickgirl`, `forbid gynomorph` also bans `gynomorph`; when only female-class genders remain, breast-family and pussy/vulva/vagina-family tags are banned too.
- **Male/male leak**: male receiving POV always writes `anal_penetration` and `male pov`; a new pair matrix adds `male_penetrating_male` etc.; POV pair direction now follows the role (receiving = `anthro_penetrating_human`).
- Action words (touching/holding/grabbing), tentacle wrap and fluid pools are filtered by whether breasts/vulva are present; male cloaca species use `humanoid_penis`.
- New rule key `pov_pair_by_role`.
- **Artist gate**: artists forbidden in the tree no longer leak in 2D/厚涂 output (the `by <name>` anchor no longer bypasses forbid; the artist gate lists all artists).
- **Style gate (2026-12-15)**: must / forbid on styles (2D 动画 / 厚涂 / 3D / 写实) in the tree now work — style is drawn from the allowed pool, must styles take priority, and with all four forbidden the style section is omitted.
- **Docs (2026-12-15)**: corrected the content-boundary wording in `NOTICE.md` — blood tags (`blood_from_mouth`, `bleeding`, etc.) are included via the liquid slot (vore stage tags themselves add no blood), while explicit `gore`, `cooking with furs`, `cooking with humanoids`, etc. are not.
- Public build defaults: English UI by default, default font size 10.

## Verification (English)

- Gate, 300 seeds, duo: male/male 300/300, forbidden words 0.
- Forced POV, 200 seeds, male subject: 200/200 `anthro_penetrating_human + male pov + receiving pov`, forbidden words 0.
- ver0.51 regression PASS (SFW 1200 / NSFW 1200 / duo 400 each).

## Hashes

- `DHZ-ata-v0.54.exe` sha256: `A4E25150216EC5AB3AF54B87A944C6EF4D6A204EB304FCB765C3E3CA8E85BBF7`
- `data/150_rules.json` sha256: `7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
- `DHZ-ata-v0.54-win64.zip` sha256: `1D54EEFF5AF9AE61A64F315D9A5B017F686E8107FE7D35A8B50DBEA3BDA50793`
