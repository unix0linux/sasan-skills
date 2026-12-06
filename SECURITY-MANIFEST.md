# ZAL-SECURITY-MANIFEST

What this system may do, what it may never do, and how each limit is enforced rather than merely stated.

## 1. Enforced in code
| Limit | Enforced by | Test |
|---|---|---|
| A child agent never holds more authority than its parent | `tools/orchestra.py` | 22 tests |
| Child budgets stay inside the parent's share | `tools/orchestra.py` | ✓ |
| Task graphs must be acyclic; depth, agent, cost and retry caps hold | `tools/orchestra.py` | ✓ |
| Every task carries an acceptance test | `tools/orchestra.py` | ✓ |
| Nothing remains runnable after STOP | `tools/orchestra.py` | ✓ |
| A message grants no permission; escalation payloads are rejected | `tools/asha.py`, `tools/zalmsg.py` | 15 + 22 cases |
| A message carrying a secret of a known shape is refused, and the refusal does not repeat it | `tools/asha.py` (`zalmsg.py` uses the same detector) | 16/16 key shapes, 11/11 ordinary sentences left alone — `asha.py --selftest` |
| SPAWN and EXEC are requests, never grants or receipts | `tools/asha.py` | ✓ |
| Duplicate message ids are not re-executed | `tools/asha.py` | ✓ |
| Claims, decisions and results require evidence | `tools/asha.py` | ✓ |
| Backups are bound to an identity and signed | `tools/javidan/javidan2.py` | 15 tests |
| A resolution is never rewritten | `tools/zalos/ledger.py` | 18 tests |
| A probability of exactly 0 or 1 is rejected as a forecast | `tools/zalos/ledger.py` | ✓ |
| No version is adopted without measured improvement | `tools/bench.py` | 12 tests |
| Analysed binaries are never executed | `tools/kaveh.py` | 12 tests |

## 2. Enforced by policy, and stated in every skill
Human approval is required for money, contracts, hiring, public release, new access, and anything sent to real people. No automated account creation or CAPTCHA solving. No pathogen, immunogen or wet-lab work. No malware. No darknet markets or stolen data. No unauthorised access, no bypassing protections, no interference with systems in use. No claims of consciousness. No capability, access or knowledge claimed without demonstration.

## 3. Deliberately absent
No distributed coordinator, no online address registry, no command authentication over a network, no permanent scheduler, no self-modifying core, and no network action in the backup tool. These are named as absent so nobody plans around a capability that does not exist.

## 4. Known weaknesses, stated plainly
- The message bus refuses secrets by **shape**: the key formats of Anthropic, OpenAI, GitHub, AWS, Google, Slack and Stripe, JWTs, private key blocks, credentials in URLs, bearer headers, and a credential word with a value assigned (`password=…`). A secret in a shape it does not know, or a bare random string with no prefix, **passes**. Until 2026-12-07 this row said "Secrets never travel in the message bus ✓" over a pattern that let through 11 of those 16 shapes — including this project's own Anthropic and OpenAI keys — and refused "a password manager is the right place for this".
- The privacy profile's transparent Tor firewall **does not load** on the kernel it boots; that profile is not anonymity. Since 2026-12-07 it **fails closed** there — the interfaces are taken down — instead of leaving the image on the open network, and its IPv6, no-Tor-user, `.onion` and LAN handling are verified by running the script (`tools/liveiso/torwallcheck.py`), **not by a boot**.
- MAC randomisation and the shutdown RAM wipe are **installed but unverified**.
- `USE_ROOTFS_KERNEL=1`, the correct architecture, is **unfinished**.
- 62% of the collection's components are documentation with no runnable backing (`tools/inventory.py` reports the current figure).
- The test keyfile option writes a key onto the medium. **A key on the medium is not a secret**; it exists only so persistence can be tested unattended.

## 5. The rule behind all of it
A limit that exists only in prose is a limit nobody enforces at three in the morning on the two-hundredth task. Anything in section 1 is checked by code; anything in section 2 depends on the operator; anything in section 4 is a gap, not a feature.
