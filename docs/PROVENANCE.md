# Provenance — 0.2.0

| | |
|---|---|
| Built from | the `rc4-work` working copy, which started as a byte-identical copy of frozen 0.2.0-rc.3 (app fingerprint `3852c250621c0a7a`; archive SHA-256 `0f49f7ce2e447c80809dcd1805ded57448fa5b58a061e569115e65387cffc708`) |
| Earlier starting release | 0.1.1-rc.2: app fingerprint `de8c07ae60966fdc`; archive SHA-256 `c01d1e9b0d3707a38d22250081a9925e15d8f75ad0ac42b415ca1a59bc1fae95`; evidence `001f584e506f68f66916cbed883a48811af6cd0b199ab86207ef0c711d9bdbf1` |
| Intermediate snapshot | Phase 2.0 final state, app fingerprint `5cdb258c97e55e89` (read-only) |
| Method | 0.2.0-rc.4 is a byte-identical copy of the `rc4-work` working copy at freeze time; the fingerprints are recorded in the evidence archive (`FINGERPRINT.txt`) |
| Change record | the evidence archive contains the exact patch 0.2.0-rc.3 → 0.2.0-rc.4 for every file |

## Lineage

| Release | App fingerprint | Archive SHA-256 | From |
|---|---|---|---|
| 0.1.0 | `23f0a52801917258` | `042c12d7af77595fe6a9d22a334a5c251cb30109288b0167368df4a6ae7402a5` | Phase 1.6 extraction from the Phase 1 – 1.4.2 reference (`e144278c716db7ae`) |
| 0.1.1-rc.1 | `e745ee5c73f85990` | `e7b0be8132badd896d95fa519eb7ec7cd8673122c56e548b405ac5933c6171be` | 0.1.0 (proprietary metadata, archive distribution) |
| 0.1.1-rc.2 | `de8c07ae60966fdc` | `c01d1e9b0d3707a38d22250081a9925e15d8f75ad0ac42b415ca1a59bc1fae95` | rc.1 (publisher SaarthiERP by Xoloteq Labs) |
| 0.1.1-rc.3 | `2135671e6c4fcc5b` | `b8616f9441e9bd1709906a72178b81234e86b5d2ebf8cee6633f92ea49691612` | rc.2 + Phase 2.0 hardening + Phase 2.2 business rules |
| 0.1.1-rc.4 | `d161937d0ed3ed1a` | `bece420dd069ef9634888f5c10c45abce2a1a692be7abe83c14649086f1145ac` | rc.3 + final review (F-01 portal keys, F-02 in-app notifications, F-03 audit timeline) |
| 0.1.1-rc.5 | `4632b9c7cca1995d` | `bcf109bc43b98b138a835d3d107f12162ed21caa31b63da5991cf5c32c67a5ba` | rc.4 + final closure (F-04 notification reliability, F-05 unknown-outcome wording) |
| 0.2.0-rc.1 | `42c4f894b79302eb` | `0678c1ec82c3198820a3409577e4f54ec9393c10fe9dbb4aadb319200eac118b` | rc.5 + independent SaarthiERP application (`/saarthierp`) |
| 0.2.0-rc.2 | `efe20650a8fd6612` | `6ed39fa7d34e62e4f450ebd8a7386ca44b921525f19e2a355834c63bd2f64fe6` | 0.2.0-rc.1 + real-browser, signed-in, security and load validation fixes |
| 0.2.0-rc.3 | `3852c250621c0a7a` | `0f49f7ce2e447c80809dcd1805ded57448fa5b58a061e569115e65387cffc708` | rc.2 + complete server-side paging, strict page CSP |
| 0.2.0-rc.4 | in the evidence archive | in the evidence archive and `SHA256SUMS-0.2.0-rc.4` | rc.3 + D-1 submission guard, D-2 reference rules |

0.1.0, 0.1.1-rc.1, 0.1.1-rc.2, 0.1.1-rc.3 and 0.1.1-rc.4 (sources, archives and evidence) and the Phase 2.0 snapshot were verified unchanged when rc.5 was built.
