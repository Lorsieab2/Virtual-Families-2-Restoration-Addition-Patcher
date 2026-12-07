# B212 (PREVIEW) matrix manifest

## Final build (2026-12-07)

The B212 (PREVIEW) release is this build. It replaces the 4 and 5 December candidate described below.

- **Executables:** all 32 variants built on 7 December 2026 from main `129dda2` (the merge of #627; recorded in `data/vf2/build-matrix-release-b212.json`), seeded from the B211 matrix, in 8 parallel parts. Their identities are in `data/vf2/release-identities-B212.json`.
- **Release DLLs** (as shipped in the zip), built fresh from `129dda2` with the translation limits regenerated from these executables:
  - `vf2ball_b200.dll`: SHA-256 `458ad7a1702581f025c10c260a341fd76f94d1734b555aa5c85d6968910764c3`.
  - `vf2clip_b200.dll`: SHA-256 `0b41ae47e128a9229507a6af37e449e0e6966ee729f73a9b2c6e4c3fb1adc905`.
  - `vf2customevents_b200.dll`: SHA-256 `d361ee36db80a24cb17fa8c19969787c09121c32ff443e59ae2cc5be4438b803`.
  - `vf2details_b200.dll`: SHA-256 `bfef5e98165cc9fc508e8ce3fb7c4ee8ba197b02cddd5e8c770dd464a41b620a`.
  - `vf2fsmouse_b200.dll`: SHA-256 `e15f1de053a1fb0c0883bcfaad0d810ab062094a7cd65c9834f54099df1c0714`.
  - `vf2gamelog_b200.dll`: SHA-256 `8403a19b2d730a6ba8fdc967f6275dba7223e917947d9c3bd22462998ff51e0f`.
  - `vf2gender_b200.dll`: SHA-256 `14f1b2b52f67bacf8270e3ebeea46860f6c2a0a702fb574fe4b0adb6e6685a61`.
  - `vf2history_b200.dll`: SHA-256 `deb701ca4acf7181fa2a202b25db16e4828681bb8577d005ab16b846e2a90378`.
  - `vf2kids_b200.dll`: SHA-256 `56bf90675372e976c35abe065cefc8c77247f319722b1010714eab5f2b44f7b6`.
  - `vf2lastnames_b200.dll`: SHA-256 `82bddbaac24ef4c3b80238afd8437ee90198ac1ac1b17a620d643b83f9e4cc20`.
  - `vf2mailhint_b200.dll`: SHA-256 `5a0428cf14f5e0c4dbb396acb4aba105bc5d216befc32170c87ea22eb4a86ba0`.
  - `vf2origlook_b200.dll`: SHA-256 `b752f28987b9f9f8cfd2db64c0b191c1e675693e688643ee3aa9197cba3d4df5`.
  - `vf2outfits_b200.dll`: SHA-256 `dcb667947d04c582bd42d8c4b53e0dddee6e8d853c419b7abbf37aebf200c14e`.
  - `vf2refresh_b200.dll`: SHA-256 `bda23cfc76e62f70390b1d412814f83801940cca8b4c9caa4b63470be6af9f10`.
  - `vf2revive_b200.dll`: SHA-256 `8f7dbc9f737e84b44f5614716f78df4749efb6dcca89a0e09372640456dab8e6`.
  - `vf2sharp_b200.dll`: SHA-256 `9485425449b7726e78a133a6a09515ccc87305ea16459dd085b076355308f29a`.
  - `vf2skin_b200.dll`: SHA-256 `5898aa6f37d96384ab51252fff0d3b319e9c644da7672d74387944ef40840ca7`.
  - `vf2slots_b200.dll`: SHA-256 `a744882255510f717da4a5f6c49b245f26d5f2c5bd700071c2bb18505444ce70`.
  - `vf2stats_b200.dll`: SHA-256 `9d3a7fd027b7ee52e8f5029e54860bc70d4cca2ef9d82c6adfdfba6ff8aaf330`.
  - `vf2story_b200.dll`: SHA-256 `ed69485037f1da08296b798658451d1f6d957c9fa8592cc43752df0b5d10a596`.
  - `vf2time_b200.dll`: SHA-256 `1b628d45aa628c804c3d0472f5a396733b0e006c7c06c27fcccd2274688f6b86`.
  - `vf2titlebox_b200.dll`: SHA-256 `05f583989b9d17a90a1480a3998e9ecea730fe3ce8c60a5ac45531db731f5e8d`.
  - `vf2tr_b200.dll`: SHA-256 `c64ab1499b58f66ffad87278b6c0395825b381569b4ea920db093b01910262c0`.
  - `vf2unicode_b200.dll`: SHA-256 `37b03c8f1aac16f345a83795e6c4ec455a6e7d637414b216f04d42738955ae46`.
  - `vf2winrestore_b200.dll`: SHA-256 `bface665005b73924073e05c3e5a2a2fc1137f64317335b94fb9c453ef04fcff`.
- **Bundle:** `VF2-B212-Release.zip`, 174,912,653 bytes, SHA-256 `ac0206a04b253104894f22cc91dc2ffa451de5d42bbcff62963f67c71b861582`. The release gate passed on it.

## Earlier candidate (4 and 5 December 2026)

Built on 4 December 2026 from main `daeb59a` (the merge of PR #609; recorded in `data/vf2/build-matrix-release-b212.json`) with `work/build_matrix_parallel.ps1`: eight parts of `work/build_matrix.ps1` in eight worktrees of one commit, then collected. 32 variants, seeded from the B211 matrix, 32 distinct executables. Every executable gains the Difficulty Sliders' eleventh `.vf2sldr` word (Collectible Frequency, #583), health 0 in Story / Cheat Upgrades (#584), Pick an Event and Content Filters building the game's event list first and the Set Age to 18 question with its three string records 0x1011 to 0x1013 (#585), the Owned Upgrades host (#586) and the More Events 2 money query (#582).

Release DLLs (as shipped in the zip), built fresh on 5 December 2026 from the `release/b212-prep` branch: `daeb59a` plus the translation limits regenerated from these executables (only `vf2tr_b200.dll` reads them; the bundle is exported from the same tree). `vf2unicodefont_b200.dll` is `build_b200unicode.bat`'s `vf2unicode_b200.dll`, byte for byte.

- `vf2ball_b200.dll`: SHA-256 `730ba768652bd34cc5ee9938a2a722c6c70de6773148b95faa88a7a042f42b12`.
- `vf2clip_b200.dll`: SHA-256 `075731356ce895d072ab3558d7cdc81f8634f4a11638c5acf5b5e05400841829`.
- `vf2customevents_b200.dll`: SHA-256 `63af04f42ef67ded624892d0eb0fd9754c3c1b9539577fac8809f346037d217b`.
- `vf2details_b200.dll`: SHA-256 `107cc05f3ded397a1e19b628ab0f495884a89e39f52d6d8c41fe2dd392836095`.
- `vf2fsmouse_b200.dll`: SHA-256 `c7f2e1914232df132dd64fd4879cdedaf9be5f65198f26c67b127134a38aaa9f`.
- `vf2gamelog_b200.dll`: SHA-256 `e20f8b01bbd73c34be34af57cdd19c57af7551edc143219ef6542b676116b7f9`.
- `vf2gender_b200.dll`: SHA-256 `8b26d2b32dc82d609c07aaf34acde9f76e3c95c4ee783ebab7e5efa881436e1b`.
- `vf2history_b200.dll`: SHA-256 `dc4be2b4c59424e4676d8d5d29596be635889510cf1ddae094fddeaace645dda`.
- `vf2kids_b200.dll`: SHA-256 `566f4699e5efde6a6d9eefef30b39e9e16da0dcffbb6f70bd790443a9d9ca2d2`.
- `vf2lastnames_b200.dll`: SHA-256 `317cedc370ce6d0abb287f89890fdf1f3ca04eccc021425494a11824863ff3db`.
- `vf2origlook_b200.dll`: SHA-256 `f12a4b0e607535026fd1a8b31f969e57de96dfa668565776dfa85544dfe67e95`.
- `vf2outfits_b200.dll`: SHA-256 `99e9b770117aa92fc59b88bb8e163b6b6722c3b9da58f0bcf89701fa9eeb6886`.
- `vf2refresh_b200.dll`: SHA-256 `5f4c28a780adc0f70e5f4dbc2cd843387ee88eb67baba2991b4aaab572dbe119`.
- `vf2revive_b200.dll`: SHA-256 `1394e36f5882bfa8b4f3c4ad26fba3fbba8ba3be54186c8b805d058e668bbdfb`.
- `vf2sharp_b200.dll`: SHA-256 `6f076da15d04e7772555611f8a1faa615affbdfffb1d1d44fabb79ccb8909f68`.
- `vf2skin_b200.dll`: SHA-256 `0dcb740f0a0e39a386551c20f689ed6aaa8eb89f73f7be32a59ecd1769ec6201`.
- `vf2slots_b200.dll`: SHA-256 `34fe2e7e5483e07b2c499277aa3634bb8ae4b1ca7b799029b48f3d8f56419e48`.
- `vf2stats_b200.dll`: SHA-256 `8175be2225e13c9a8f8a4e9ee39f4c6c24aebad90247133218063aee6a6722f2`.
- `vf2story_b200.dll`: SHA-256 `bbc835aceb498d7cd6cc7be610acc634fcd30e31353ce0ecc570039f6bdadfe0`.
- `vf2time_b200.dll`: SHA-256 `2d6d5d3f2c5146d50094c6eb2a21d070108ec20ef1311f7e419962d60ca03fd9`.
- `vf2titlebox_b200.dll`: SHA-256 `041c3c6291d295912199f95b8ebdd26d6b696272e76593f4ca0d6321263cbc58`.
- `vf2tr_b200.dll`: SHA-256 `01d4a6a1173d475d2e09f91db21acd00aeb996ee53979e42766c373731f2a5a2`.
- `vf2unicodefont_b200.dll`: SHA-256 `9e5100a3d903e1a03b7f7cc0f549bd4a35dbcb3fb34e3c2d243d9cecdd1ec74e`.
- `vf2winrestore_b200.dll`: SHA-256 `d07be39eedfa3440eaeca2ae79e257a337f57d51849592e836b29a317d3565f9`.

| Variant | Size (bytes) | SHA-256 |
|---|---|---|
| behavior_patches | 1842688 | `bcfa8e3c18f6bf5ca9afbdfa71d9c33f03da43af8304753684e4f34408033a9b` |
| behavior_patches_mobile_renovations | 1856512 | `ea621084325e036e7c0844aea1a00905901a5487d4fb88eacef75daa39edc4f3` |
| cheat_upgrades | 1799680 | `4096814b38d01992dd2f652b801ac7760450cdb098f07ad29dda648550d4144a` |
| cheat_upgrades_behavior_patches | 1845760 | `e0a95a1bf2a7e646851e53349e39139edf24e549ad4e8947582134f178bf6ac5` |
| cheat_upgrades_behavior_patches_mobile_renovations | 1859072 | `46fc28cb2ec8e137b3e56784965f2b4689fe79741ae589f766579ae581c3a286` |
| cheat_upgrades_holiday_ornaments | 1802752 | `bd403a51069c4d05985791d36a89520c56b9d27729eeb55200b1d78f1bdd20c7` |
| cheat_upgrades_holiday_ornaments_behavior_patches | 1848320 | `41ed8d1f95cf5b2c53ab3d1f7dd744efae48bcfc6ef74c60e60606a6a3eed2d1` |
| cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations | 1861632 | `8440760420c060ee6c5c34babb2d0f9f26d58b218e5ffc18640adcc89d7e23c8` |
| cheat_upgrades_holiday_ornaments_mobile_renovations | 1815552 | `48a753494910555a120a5e620657894da110927eaea0bcc2a9aae1378c25919b` |
| cheat_upgrades_mobile_renovations | 1812992 | `3a66a23b0764f7428c045b6f8a9d9666b32d14f497e27bb465806e9c33f09cb0` |
| core | 1797632 | `93ce8ab7267b0c812a46d42bc5915db80bf1019f2e1f58beb516b1d5e02b10cd` |
| final_all_enabled | 1891840 | `1d2ff7abb16ba0ade9cf3c4f97bb14982dcf004968d54fe188c2c648bd4f367c` |
| holiday_ornaments | 1800192 | `9ba85fa00b0f733b358b933543ff619b0a558f3ec4ad8a71ec8f0ff8767ed3d8` |
| holiday_ornaments_behavior_patches | 1845248 | `0ea98ba266671df4d0baa756cb0965b4e9f371d15c4a52d1b45968e874801f67` |
| holiday_ornaments_behavior_patches_mobile_renovations | 1859072 | `16d6105b6d5155c9246e5457994052ebf19b202e05b3cc103cb23dedcf5137d8` |
| holiday_ornaments_mobile_renovations | 1814016 | `898cd2e157e1aa6c88357def69d337707ed0d2bbcf35b4cad86bfd4fc7d8c404` |
| island_events | 1827840 | `202410529da1481734009fb68126ff29d50fb826031628a0465a8f9bef65eb8a` |
| island_events_behavior_patches | 1873408 | `501a0c4650b1c6e55eb75edecc36fb7ced439b4df744b10b7879ece29944fadf` |
| island_events_behavior_patches_mobile_renovations | 1887232 | `634a98a8a4b1eddbbe412d791eb9c8216a8235657410415675f3209afbfd7485` |
| island_events_cheat_upgrades | 1830400 | `c9f5538b1dffcdf4889c2af428c069067a738cc98ab630b56fea9c78d3344540` |
| island_events_cheat_upgrades_behavior_patches | 1875456 | `16a2311dd3a091a3d4887a6b0cfe385999c9ff3bf12b0d305e93ccc8aa5765c0` |
| island_events_cheat_upgrades_behavior_patches_mobile_renovations | 1889280 | `f443a717a78e896db1516385b7f8146c922739a6a4b5d18c23a63d19dd02d50c` |
| island_events_cheat_upgrades_holiday_ornaments | 1832448 | `7f5da02f740670b0edb290cb1d1c32175368c4a5a1a326f3c23bcc50d5386f63` |
| island_events_cheat_upgrades_holiday_ornaments_behavior_patches | 1878528 | `fe67e28f9624c017f7915ee0121537bbf44b3edacc8a232c2b8b529f04e96c2c` |
| island_events_cheat_upgrades_holiday_ornaments_mobile_renovations | 1846272 | `d75837f7ba9af476e6eda21cd5c7dd010b9b2a37671bb24f276b34843190d098` |
| island_events_cheat_upgrades_mobile_renovations | 1843712 | `f1f11df5da2d6b71614eeb834df88fb96bd640da034cac577c297fd12f0cbfba` |
| island_events_holiday_ornaments | 1830912 | `a9a2be9581475450c77aa58cf346268431bbe8d800c02704b979f984a90b3a7f` |
| island_events_holiday_ornaments_behavior_patches | 1875456 | `677b69e1ec3d6b401f11db98acacb6ad896d766181ca796ec72205ea08b4d2be` |
| island_events_holiday_ornaments_behavior_patches_mobile_renovations | 1889280 | `ef4a89558816440ccc9f08ee2caa77cc26fe194fa324c0401c753029ae396cc5` |
| island_events_holiday_ornaments_mobile_renovations | 1844736 | `167f0b420ff45db84de16a42b23e380927536a2e992d12b156b0e8c94073fed2` |
| island_events_mobile_renovations | 1841664 | `786c8873a2d6f9186e5eef18c32a80454ae47265b2a00d1e7b51b4bcaa8bbe58` |
| mobile_renovations | 1811456 | `deca9a15687e5987148394858ef4c79be8c10529ad36ea16c72da955567f659b` |
