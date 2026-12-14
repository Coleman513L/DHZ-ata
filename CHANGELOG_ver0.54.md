# v0.54

2026-12-14

## 修复（中文）

- **性别门**：禁 `female`/`gynomorph`/`futa` 后仍可能出 female——现在性别在抽签前就按禁项过滤（单人性别权重、物种性别提示、双人关系池三处）。`forbid futa` 连带 `herm`/`futanari`/`dickgirl`，`forbid gynomorph` 连带 `gynomorph`；remaining 性别全是 female 系时，breast 族与 pussy/vulva/vagina 族一并进禁区。
- **男男场景泄漏**：male receiving POV 固定 `anal_penetration`，观者固定 `male pov`，新增配对矩阵同时写 `male_penetrating_male` 等配对标签；POV 配对方向改为按角色取（receiving = `anthro_penetrating_human`）。
- 动作词（touching/holding/grabbing）、触手缠绕、液体词都按「场上有没有胸/外阴」过滤；cloaca 物种的男性改 `humanoid_penis`。
- 新增规则键 `pov_pair_by_role`。
- **画师门**：tree 里禁止的画师在 2D/厚涂下不再漏出（画师锚 `by <name>` 不再绕过 forbid；画师门列出全部画师）。
- 公开版默认值：界面默认英文、默认字号 10。

## 验证（中文）

- 门禁 300 seed 双人：male/male 300/300，违禁词 0。
- 强制 POV 200 seed 男主体：200/200 `anthro_penetrating_human + male pov + receiving pov`，违禁词 0。
- ver0.51 回归 PASS（SFW 1200 / NSFW 1200 / 双人各 400）。

## 哈希

- `DHZ-ata-v0.54.exe` sha256：`966FDD8E8A43DFA5036E28968705863F34AF1F4F8787FFE9D6F22EAE403A82A1`
- `data/150_rules.json` sha256：`7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
- `DHZ-ata-v0.54-win64.zip` sha256：`29FC39CC12C37304D5A948E5D5851E3D0179161357E5040E1F7B9BC39E12B299`

## Fixes (English)

- **Gender gate**: forbidding `female`/`gynomorph`/`futa` could still produce female; genders are now filtered before sampling (solo gender weights, species gender hints, duo relation pool). `forbid futa` also bans `herm`/`futanari`/`dickgirl`, `forbid gynomorph` also bans `gynomorph`; when only female-class genders remain, breast-family and pussy/vulva/vagina-family tags are banned too.
- **Male/male leak**: male receiving POV always writes `anal_penetration` and `male pov`; a new pair matrix adds `male_penetrating_male` etc.; POV pair direction now follows the role (receiving = `anthro_penetrating_human`).
- Action words (touching/holding/grabbing), tentacle wrap and fluid pools are filtered by whether breasts/vulva are present; male cloaca species use `humanoid_penis`.
- New rule key `pov_pair_by_role`.
- **Artist gate**: artists forbidden in the tree no longer leak in 2D/厚涂 output (the `by <name>` anchor no longer bypasses forbid; the artist gate lists all artists).
- Public build defaults: English UI by default, default font size 10.

## Verification (English)

- Gate, 300 seeds, duo: male/male 300/300, forbidden words 0.
- Forced POV, 200 seeds, male subject: 200/200 `anthro_penetrating_human + male pov + receiving pov`, forbidden words 0.
- ver0.51 regression PASS (SFW 1200 / NSFW 1200 / duo 400 each).

## Hashes

- `DHZ-ata-v0.54.exe` sha256: `966FDD8E8A43DFA5036E28968705863F34AF1F4F8787FFE9D6F22EAE403A82A1`
- `data/150_rules.json` sha256: `7018248FE74A53D9B99C819014F6095A38AB4441FD7AD8198CE8E32304EE2E48`
- `DHZ-ata-v0.54-win64.zip` sha256: `29FC39CC12C37304D5A948E5D5851E3D0179161357E5040E1F7B9BC39E12B299`
