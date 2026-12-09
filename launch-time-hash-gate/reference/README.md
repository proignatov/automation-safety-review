# reference/ — launch-time-hash-gate library and demo

`hash_gate_lib/` is an adaptation of this project's own internal
library: the same freeze/gated_launch/drift/journal/review_checks
logic, but with a plain-file signing key (not an OS keychain), so the
demo runs from a clean clone with no OS-specific dependencies.

In the production integration this was developed against, the
approver's signing key lives in the OS keychain of the SAME user
account that also runs the process preparing the draft (self-approval
is still open — see `LIMITS.md`, this is not a closed boundary). A
separate, non-interactive OS account exists, in production, only for
the effect executor (the sender process) — its code is deployed only
through a privileged operation, never by itself. See `SKILL.md`
(b)/(c) and `LIMITS.md`.

`demo/` runs a synthetic campaign (every address is `*@example.com`,
the attachment and code are for demonstration only). To run it
(commands from this `reference/` folder, the same one this README is
in):

```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd demo
python3 run_demo.py
```

Expected result: `PASS: 18, FAIL: 0`, exit code 0. The run exercises
points (a)-(g) of `SKILL.md` in order (the `===` headers in the
output), then ends with three attacks (a tampered approval record, a
tampered attachment, a tampered ledger entry) that the gate must
catch, plus one clean run that must pass.

Dependencies: `requirements.txt` in the parent folder (`cryptography`,
`jcs`) — only those, no `keyring`.
