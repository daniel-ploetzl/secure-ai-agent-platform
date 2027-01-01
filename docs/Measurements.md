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

## 🛑 Stopping a session, before and after

| Case | Before | After | Cause and fix |
|---|---|---|---|
| Restart of a pre-started session | 90 s, container left running | 2 s, container exits | The interpreter is PID 1 inside the container, and the kernel discards a SIGTERM that PID 1 has no handler for. The container is not in the service's control group under a rootless runtime, so the service manager cannot reach it. A SIGTERM handler in the client fixes both |
| A session under an unusable profile | about 170 s of retries, then a manual interrupt | one line, at once | The client checks its session with one cheap call before the agent starts |
| The model calling a tool outside its profile | up to 322 s of retries | one finished turn in under a second | The broker screens the model's answer and ends the turn itself |

## 🚫 Refused requests, before and after

| Case | Before | After | Cause and fix |
|---|---|---|---|
| The provider's usage limit is reached | At least 10 refused requests in under three minutes for one question, no usable answer | One request, one line naming the limit | Every failure reached the agent as a server error and was retried as an outage. Refusals now pass through with their own status, which the agent framework does not retry |
| The broker's own daily cap is reached | Retried as an outage for minutes against a limit that lifts at midnight | One request refused in 3 ms with no provider connection, not counted, one line naming the cap | The cap was raised as a fault. It is now returned as a limit and passed on as final |

## 🔔 Waiting for a job, before and after

| Case | Before | After | Cause and fix |
|---|---|---|---|
| A session asked to run two jobs and report | 7 model requests in 19 s, then out of tool rounds with no answer; jobs done 1 to 3 minutes later | 3 model requests, answer 5 s after submission | The worker ran once a minute, one job per run, on a timer that coalesces by up to a minute. A path unit now starts it when a job is queued |
| Ten submissions in 3 s | 6 done, the path unit failed on the start limit and stayed failed | all 10 done in 3 s, 7 worker starts | Each submission arrived after the previous run had exited. A failing run now cannot loop, so the start limit was raised |

## 🧪 Test base

Controls are listed in [Security.md](Security.md) with the kind of evidence behind each.
