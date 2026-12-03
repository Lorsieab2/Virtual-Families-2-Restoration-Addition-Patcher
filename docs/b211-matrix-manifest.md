# B211 (PREVIEW) matrix manifest

Built on 3 December 2026 from main `eed4df4` (the merge of PR #576; recorded in `data/vf2/build-matrix-release-b211.json`) with `work/build_matrix_parallel.ps1`: four parts of `work/build_matrix.ps1` in four worktrees of one commit, then collected. 32 variants, seeded from the B210 matrix, 32 distinct executables. Every executable gains the Difficulty Sliders' `.vf2sldr` words, the Pick an Event, Custom Events and Story / Cheat Upgrades rows of the Special Upgrades store, the More Events reroutes, and the Last Names and Game Log sections.

Release DLLs (as shipped in the zip), built fresh from main `313f9e1` (the merge of #577, which changes only the Skin Tones masks and their rules; the bundle is exported from it):

- `vf2clip_b200.dll`: SHA-256 `856e4168758fd1e099cc38ac17a3d4e65fe3a8edaf569a1bbbfae586a470c7f4`.
- `vf2customevents_b200.dll`: SHA-256 `911a91008a38bd53dcac05ddc308c98627896a829855839102870feccaffa30e`.
- `vf2fsmouse_b200.dll`: SHA-256 `36c5095760bfd4b0354372e57c3f1a2628219386f4e057767a6a6808dea266e8`.
- `vf2gamelog_b200.dll`: SHA-256 `705856a1130706e6d9acd4235836a48d0bcae417153884738dc17abca6aca4d7`.
- `vf2history_b200.dll`: SHA-256 `a130306e13e4706a2ac112c6751b542c0566ad41f279ab31012d8f41f83a2d35`.
- `vf2kids_b200.dll`: SHA-256 `182cf955ebb4dd54a44ce3493b63093cacca1b3410c0502e9337b87e153235f3`.
- `vf2lastnames_b200.dll`: SHA-256 `de90ddbdc6993edd4d0006d261d9dd42b45850bf711841c74feeb4d73ae3feac`.
- `vf2outfits_b200.dll`: SHA-256 `cd2ad0f3fec6f8693f9b53695d4e444438f3980ed257e7b399be0d8bd1530322`.
- `vf2refresh_b200.dll`: SHA-256 `7f9eea47f73dd015323daec788214310226909f7abbc31c75c5c3c7aca630764`.
- `vf2revive_b200.dll`: SHA-256 `af092500e8e9bfa9c807b1cf5d3b39ea2179bddf5de25cc0dbf912ce99303e8d`.
- `vf2sharp_b200.dll`: SHA-256 `bc4b3006708007e1359afae3997b8b4a270a959abc7ff52be80f51f526e045ba`.
- `vf2skin_b200.dll`: SHA-256 `375b1f1bc5fef5f54bcea6484fa2d92da15f6af34931848b607eca6146610a08`.
- `vf2stats_b200.dll`: SHA-256 `94498bea689646fb710024e1b125a5f9ca746fb3936b1ee3044be6d2e5c221f0`.
- `vf2story_b200.dll`: SHA-256 `8c0d6b942db492cbe69591b714fd175b321ac2dda7ac71543bc0afbf1a385ca5`.
- `vf2time_b200.dll`: SHA-256 `faf4e3b38f2ed0490094f60a3ff75d0fe8c0039b145a3dbead1567912a5c0c4b`.
- `vf2titlebox_b200.dll`: SHA-256 `2d6845f676dcc37c66b838bd34b769f85a381fdb534e29cd762e680bacf0d15c`.
- `vf2tr_b200.dll`: SHA-256 `457a804ae921a0d35fe603b31fa82350b079540fdc754b9ee038b122e60fe41d`.
- `vf2unicodefont_b200.dll`: SHA-256 `a0c738bdef09affd8ba1a2c6e3b62d0a52339c1d0d2a41c3ab5564b8e984755b`.
- `vf2winrestore_b200.dll`: SHA-256 `a69e20119aed093556a63f4a9212863318e95994634994bfef109a53d9c96eb1`.

| Variant | Size (bytes) | SHA-256 |
|---|---|---|
| behavior_patches | 1841152 | `eacbf49670599a2dcfd299fc6468800637806c2e79b109128c55c9e29de96244` |
| behavior_patches_mobile_renovations | 1854976 | `f3f0edc55f9b9146bfbd2e393e021d1bd4835a8aa342dcc96234b3777774be7f` |
| cheat_upgrades | 1797632 | `2fb0624bf8d5a6d040ebe761871daef27880e478b64dc71c627e7826d47d502a` |
| cheat_upgrades_behavior_patches | 1843712 | `51513900f8480298c17416334af88bce14bf2e42b973de7377689d847f4f08d1` |
| cheat_upgrades_behavior_patches_mobile_renovations | 1857536 | `114288b0486aef78156698b6f702d954436df40b290157004f9fd767c6327288` |
| cheat_upgrades_holiday_ornaments | 1800192 | `cfa7f1de30fcdeb870783a896cf431f7b22342feb89db7715baaa2974ff9e5a6` |
| cheat_upgrades_holiday_ornaments_behavior_patches | 1845760 | `cc142be1e3f202119c8e34455bb66a2d224c2a728010beda293abbf9ad6e900e` |
| cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations | 1860096 | `537d39f89196c69e505c5fc82fcafa13661c32988ff01d7a6c8d74542f2cf903` |
| cheat_upgrades_holiday_ornaments_mobile_renovations | 1814016 | `b2cc32e5f397ee9128d89ec7734b0fc72eb7965e4ad52409d5a5de06c5350b5d` |
| cheat_upgrades_mobile_renovations | 1811456 | `e3ba9485873ccf81c1d1405a25d058d64d19109b2c0b48fd4fc1ba79c35cf5c0` |
| core | 1795584 | `1c99fb5f98b3f1441ac998ace31f5ce61583e8d112879404efaa4ab33599102c` |
| final_all_enabled | 1890304 | `c8091a7b0b4aca8e72f082895b4321b92150cba3b3d7f893788076af57e75e1f` |
| holiday_ornaments | 1798144 | `eb6558d0457e49bd5700dd5aef0d565ed934c3ec3738d280e49f889e1349e039` |
| holiday_ornaments_behavior_patches | 1843712 | `30bb13b3e4ad6e8c1814ae591e9be24d8e484ee557a28dc676c8fd6dccf030b4` |
| holiday_ornaments_behavior_patches_mobile_renovations | 1857536 | `c70413027e82c37165d1b886cad9edfc2aec3a71e0776a33eff5ab21033e7753` |
| holiday_ornaments_mobile_renovations | 1811968 | `c8cf23c52b2c834a5a986534e0cea6c9f28b946c5f09e3eeaa1bc3e42c0fdfef` |
| island_events | 1825280 | `9ad02a8c0445e2e4a88fd5d254e276ad662c04d7906bc2d3c771454dd7d8588a` |
| island_events_behavior_patches | 1870848 | `78f364f6c6bf7be21d0e5f3891af20630b1e0bb4b34f38e114631a59cb901e9b` |
| island_events_behavior_patches_mobile_renovations | 1885696 | `a6a95919e70af45987f859aafdee3726b36820d74c858786c55dba1ed634b9ee` |
| island_events_cheat_upgrades | 1827328 | `5de738c45c7173585be5146f8174065e600eb6dfa1c78e41457060fa93fd0fcf` |
| island_events_cheat_upgrades_behavior_patches | 1873408 | `05587e4bd7b87ca51dfd305718b4750170ff12d02775148a5f1307c223c28799` |
| island_events_cheat_upgrades_behavior_patches_mobile_renovations | 1887232 | `28f69fc56a17e0fdf2d1c30981c19a5a1fc33e88dc5081ecb7c510b5adeb4a1a` |
| island_events_cheat_upgrades_holiday_ornaments | 1830400 | `217f6df4d418b3c6c282295e55fc858826671c8294456d251dde30733597cae2` |
| island_events_cheat_upgrades_holiday_ornaments_behavior_patches | 1876480 | `a1cce112ba864516050ad495d5c29f9773dc0fcd6d0a06cb08df735913b88a12` |
| island_events_cheat_upgrades_holiday_ornaments_mobile_renovations | 1844736 | `77b839593b11659065bbc35b9eb29d5c01c603c9b061c2a78722e6a8390dc89b` |
| island_events_cheat_upgrades_mobile_renovations | 1842176 | `2c19d6894dcae89d78414525ac9a17857e5aa293570e9f8c2ffb684c0f8129b0` |
| island_events_holiday_ornaments | 1828352 | `b34df137eaa9d07e3fa5d791a142d98508348cfdf04a0b403e00ad29408159b7` |
| island_events_holiday_ornaments_behavior_patches | 1873920 | `2cc8da247941a7f8fcb1eb64f84ebd7b52bf73c0bf25a2e31df8a85b98685ac1` |
| island_events_holiday_ornaments_behavior_patches_mobile_renovations | 1887744 | `1dabb138eab410c534823131fa116dd473a3ca527aca7f2493d23af74cb80afb` |
| island_events_holiday_ornaments_mobile_renovations | 1842176 | `feb4cddc14b7e0d1a49a54349d112389cdd522321b3ac42660b794318f42b928` |
| island_events_mobile_renovations | 1839616 | `53dc110b3ac79535b454af44699648c63f9af894563833d938d377ab052fb26a` |
| mobile_renovations | 1809408 | `27012a9830a485e1dbfcf34dde5e9738db06b443f648bc716cae7e52aced1823` |
