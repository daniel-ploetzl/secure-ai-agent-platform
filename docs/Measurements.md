# Measurements

All figures from the production deployment, December 2026. Each was taken with timing marks in the code or with logs, not by stopwatch. Evidence directories with checksums are kept in the private repository.

## ⏱️ Chat latency, before and after

| Stage | Time per question | Cause and fix |
|---|---|---|
| Initial | 89 to 141 s | Tool search enabled the model to make 10 calls. Fixed by disabling it and limiting iterations |
| After first fix | 26 to 51 s | Broker limited to a tenth of a core. Fixed by a CPU slice of one core |
| With pre started session | 17 s in the CPU test | Container start, code import and agent setup moved out of the question path |

## 💻 Terminal session

| Measure | Result |
|---|---|
| Session start | 9.4 to 15.3 s, dominated by Python imports (about 5 s) and agent construction |
| Per question | 1.9 to 5.6 s |
| Network share | 0.1 to 0.2 s |
| Model share | 1.7 to 6.1 s for the same short question |

The client prints a dim timing line under every answer: before model, model, after model and network. This made the model the visible variable instead of a guess.

## 📡 A slow machine, explained

Two laptops on the same network had very different latency to the server (average 162 ms against 67 ms, equal minimum 38 ms). The minimum being equal pointed at a delay that was added, not at distance. WiFi power save on the slower machine batched packets to the access point beacon interval. An A, B, A, B test on one network confirmed it: about 195 ms with power save on and 67 to 100 ms with it off. The fix is a configuration drop in that survives reconnects, with a verification test.

## 🧪 Test base

22 test files run in CI. Controls are listed in [Security.md](Security.md) with the kind of evidence behind each.
