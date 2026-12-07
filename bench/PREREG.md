# Pre-registration (hashes written 2026-12-07T05:47Z, before any run)

Terms: bench/PREREG-terms.md. The answer keys live outside this repository and are hashed in place; their copies sit outside every folder an arm is pointed at. Rewritten on 2026-12-07 for Addendum 1 of the terms, before the first scored run. The first version of this index is in commit f9ffaa6 (terms hash 98be4f42364f76f4cd409a130b7678cf6b69092255d8b070c2f7b189d3d3efa5). Four rows are new (harness/b3.py, harness/score.py, harness/scorer-prompt.md, probe/questions-c2.json), the terms row has its new hash, and every other row is unchanged.

| label | path | sha256 | bytes | questions |
| --- | --- | --- | ---: | ---: |
| file | `bench/PREREG-terms.md` | `d7f9fb090a0d183178d3f04595ec760fb8acc14de835862efb509de9a51b61e4` | 16219 |  |
| file | `bench/questions/c1-core.json` | `fc6b6a1582f6f71b87e4be8045cbaed2ae7d667466f8ff810a9f6f3258c8df72` | 1791 | 10 |
| file | `bench/questions/c1-v2.json` | `682b497923e23553f5f2fc81be7ef1f9b0130d0fae762c7b62d2cdcf8dfd5b0d` | 1428 | 12 |
| file | `bench/questions/c2-v2.json` | `9329f5c3ab8b6e5b14833686fe1ceaee904f597baad6fae6d9e1c083083fcbdd` | 1999 | 16 |
| file | `bench/questions/design-v2.json` | `92b3d27946803c841517a3aa2aa1887985bb52219c4e03ecd67102bdd25db086` | 2612 | 28 |
| file | `bench/harness/run_arm.py` | `b2e714c02420403b053353faf297ec2ec13ff02bd0fcf63fac8fd302fcdc44b3` | 7336 |  |
| file | `bench/harness/recorder.py` | `a4da9314a1e0eeb10f186725d0b1f339bcfb197480a95f92695b61f77b6e164b` | 3255 |  |
| file | `bench/harness/scoresheet.py` | `4efcea4f59db87bbbe9b74fc8af0d9bc98a67cc8ae2bcc3ead224c6d1d3d688b` | 7221 |  |
| file | `bench/harness/aggregate.py` | `d5c7afc7ba574727a9a444f126a8245518f015be74b427a217ccf89ede67c298` | 2326 |  |
| file | `bench/harness/prereg.py` | `4f9eb5823263400a095764906b9d0b595ce9e3b470284f6b60dd7da71143162a` | 4214 |  |
| file | `bench/harness/b3.py` | `2d1104c0734dac2b9d135b3673137d66ee7d51e0d17eab59b536bebf61d44d77` | 18904 |  |
| file | `bench/harness/score.py` | `3edccb2b3254db694cad5df319cb1e6699613cab17f7d6e0814c3c20365b5004` | 9056 |  |
| file | `bench/harness/scorer-prompt.md` | `f5c7eec562edf0f1f30ed1cd34f479a0fc17442ef59f3ceba1c12c32c29fae96` | 1218 |  |
| file | `bench/probe/questions-c2.json` | `d9778e07f82b3ecaddb76be201b783514bd0305f3785c4ea0402417a1d34ac13` | 240 | 2 |
| file | `bench/corpora/c1.sha256` | `43ed9e95329769f414bf2399de7326234d8dc975204743ef1471e3494d749923` | 64823 |  |
| file | `bench/corpora/c2.sha256` | `8ba2239046d8137a9a9fabc990a0691544d09d255750b2ad57b06fafdf02fcb7` | 3514 |  |
| key:c1-core | `/home/user/bench-keys/c1-core-answer-key.md` | `5cc514110945100212f2d2426b266febd38fdab111235c46ae600b5ac724debc` | 3377 |  |
| key:c1-v2 | `/home/user/bench-keys/c1-v2-answer-key.md` | `7bc53d2a86c438faf371caf96a31b91b6b60090388e5a5e2cd68bae0817e01a3` | 4276 |  |
| key:c2-v2 | `/home/user/bench-keys/c2-v2-answer-key.md` | `86e75eb76aac22778e011d9efe61af569b213f03180a059ab0620b88ccf1856f` | 6763 |  |

Verify: `python bench/harness/prereg.py verify bench/PREREG.md`
