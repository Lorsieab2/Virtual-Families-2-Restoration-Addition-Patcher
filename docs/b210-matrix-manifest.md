# B210 matrix manifest

Built on 28 November 2026 from main `669aa6b` (the merge of PR #546; recorded in `data/vf2/build-matrix-release-b210.json`, merged as #547) with `work/build_matrix_parallel.ps1`: four parts of `work/build_matrix.ps1` in four worktrees of one commit, then collected. 32 variants, seeded from the B209 matrix, 32 distinct executables. Every executable gains the Revive and Skin Tones setting bytes and the Revive row of the Special Upgrades store (Skin Tones stays off: it is held for the next release).

Release DLLs (as shipped in the zip), built fresh from main `5a762c5` (the bundle is exported from it; #547 changed only the release config):

- `vf2time_b200.dll`: SHA-256 `8d29e72284dbc15007f833f003d2d85e2d397e8bcba19f84bf23e2b145c2fa6a`.
- `vf2kids_b200.dll`: SHA-256 `3498243a2b1e9483166dc6fa4e6b35891dbf04740218d8973a4f2c5c6f514b01`.
- `vf2history_b200.dll`: SHA-256 `56a49b23e2c5825c99092435aaaae17d66367e92aa047f0fdbcda31729e3ab57`.
- `vf2outfits_b200.dll`: SHA-256 `24c73ff9e2350f13451531d33eb872b1d6f14eb18b1880fcef07e76d317b5ed8`.
- `vf2refresh_b200.dll`: SHA-256 `4b7a8710dd93202a7aab5b4e0fa6d62b4597348caa6630ebc06039af6a9bff9c`.
- `vf2unicodefont_b200.dll`: SHA-256 `48f2bee0fd70d03257717c55962dfaacbc46b9bc44060405ff121ce8906413c8`.
- `vf2clip_b200.dll`: SHA-256 `ac62e7d8158fdfa307be4e4c2180364bef8c8f1c66d20256abef1555817ab99c`.
- `vf2titlebox_b200.dll`: SHA-256 `66bb6e794d1ccc30b1ea4e1df6ed0e061498c0f6fb64dd22a46cd585432f4578`.
- `vf2tr_b200.dll`: SHA-256 `c56796d02ab3a7e31f53c579bb7f3d0a88f69ac21d3a7c84630a18d083e2793a`.
- `vf2revive_b200.dll`: SHA-256 `82215df0e61c35caab62303f10efef53feec1042973ad996b6cbe5738b6256d3`.

| Variant | Size (bytes) | SHA-256 |
|---|---|---|
| behavior_patches | 1826816 | `607de021310478a407f29131bdec6c6172c7135ada9057bdaa5a7b7aabe8bd03` |
| behavior_patches_mobile_renovations | 1840128 | `eb90d6bbc06403ccbe119d85524ac0f25e611635400be61e7f5db2da9c93a02f` |
| cheat_upgrades | 1783296 | `73bc103a01f574193bde1c1caf652b6454ae1724ff7726fecd07ada5584200cb` |
| cheat_upgrades_behavior_patches | 1828864 | `d35e202c26b7e1328c0064e7a26667777ed3a6cb66d9459548bbea66dc01c527` |
| cheat_upgrades_behavior_patches_mobile_renovations | 1842688 | `1e73f7851a3a33bb8ae7e01373e3ff761326d77642de54fa267ecaafa22f0526` |
| cheat_upgrades_holiday_ornaments | 1785856 | `cff9331f7ec23deb04d4c301834872b2cee020f950293fa8df01dcb1b643bad1` |
| cheat_upgrades_holiday_ornaments_behavior_patches | 1831424 | `b3cbaf8b2849eec7a066bbf01decb0dce3fb303dce6f56648f49af93b968be03` |
| cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations | 1845248 | `bf5ca25a4fc8ff8f50fbc284aea4a6f91623c2010119df58d3e19eb9c3b4e70b` |
| cheat_upgrades_holiday_ornaments_mobile_renovations | 1799680 | `e5d83118e0e72b3878f7c13b5b59e1059fe43078644af8aa0aef1e1adc3dff18` |
| cheat_upgrades_mobile_renovations | 1797120 | `3ce8e846ecfab8387d169b03ecb59106f6d1f3503d8412892789bc73b57e736a` |
| core | 1781248 | `e93ddc949767f502193399b5f77c1f054ed72a1e0550a5c88d13ffb9bdcf05cd` |
| final_all_enabled | 1875456 | `10f0671750d999cccd558858ca75c3f2369e494c5411d7db25ffdadb597c0c79` |
| holiday_ornaments | 1783808 | `edac13e370c43fa27061df6b9cf8d5d4609741b6065c651c14d2d955bd4e7b2a` |
| holiday_ornaments_behavior_patches | 1828864 | `363fdc531554500d5c62bcc5d1e38b2a798072af027244f6a7674b9d00928f5a` |
| holiday_ornaments_behavior_patches_mobile_renovations | 1843200 | `dabe05c68aadc4de547810676bdc800ca401712bbe79712be7aedb70c669a57f` |
| holiday_ornaments_mobile_renovations | 1798144 | `f83771296c65977b954b51d683df1cf09f6464fe4265cdc2c9eead6fd20cd47e` |
| island_events | 1811456 | `cb47ee4093eb80c689cb24d2cbb0808e0bdd3564b3316744edd646e6aae340d0` |
| island_events_behavior_patches | 1857024 | `6a46c15ad3774e61d01b3c75f530f98e4cdac1db14b50dae5f058af71ef7b83b` |
| island_events_behavior_patches_mobile_renovations | 1871360 | `d3d9c812bf194ae995c7e0c3629b93676fff69674d3dd1ab6aab6efac53461a0` |
| island_events_cheat_upgrades | 1812992 | `6e74c124f0fb2c566e77734f747ef87d432be01c71ee8d3461b12f4ddfaf313a` |
| island_events_cheat_upgrades_behavior_patches | 1858560 | `bfd60b39220ad84d3965853c1dd0cd015d9cadb9f0c9376545c915ec890a7449` |
| island_events_cheat_upgrades_behavior_patches_mobile_renovations | 1872896 | `8ed4ee79f8c3f86d607d28368dfd044f417e19ab4404658e72f14a7a6a1c893a` |
| island_events_cheat_upgrades_holiday_ornaments | 1816576 | `49bd55c6980c67e93a1028fabaa85822f51af63893a0da9dcf98af207542735c` |
| island_events_cheat_upgrades_holiday_ornaments_behavior_patches | 1861632 | `fea1edcaf69732abe06304dd9ae1446e3d64526e74792b4c146f44fef26aadf2` |
| island_events_cheat_upgrades_holiday_ornaments_mobile_renovations | 1829888 | `e693bc813417f22bc54b4718ce89cc077db0ea677344a266f523c8fd342dd40c` |
| island_events_cheat_upgrades_mobile_renovations | 1826816 | `682ae2b54ad581ed5f1571213b0425a4c656eec36a48384c5e19428e9dc63a65` |
| island_events_holiday_ornaments | 1814016 | `bb80935d2ff57e36e9edbf51d9b24dc28630200a2f21a3f54ac77bb369666ed0` |
| island_events_holiday_ornaments_behavior_patches | 1860096 | `a5623633199be3ef1b19ebe19eb503c69c772dcecdb3b73dff35bc6dfb1eb742` |
| island_events_holiday_ornaments_behavior_patches_mobile_renovations | 1873920 | `fdaaee623ee3f736a498d3ac811abefffd2565d24119c9a107cc90be452a0bf8` |
| island_events_holiday_ornaments_mobile_renovations | 1827840 | `722b16c2e7955b63207becbb21efb4bd8e8618f409aee98dd3a51cef73ae8441` |
| island_events_mobile_renovations | 1825792 | `508a1232ccc1e0b7e7a6459aab3539ccf8202c5d8eb5a68ceb392e576878e9e9` |
| mobile_renovations | 1795584 | `ebc7c64bbf8698e89347ea5107d26b6caacfb3208f09bca845e574f7726e4264` |
