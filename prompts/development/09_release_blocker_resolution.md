# CareDocs — Final Release Blocker Resolution

Stored on 6 December 2026. The request was to close the gaps from the evaluation at `1c36daf` without redesigning the system or overwriting the original scores.

Constraints that were followed:

- Keep migration `0005_deferral`, the existing database, ports, credentials, and Git history.
- Do not install PyTorch or enable paid Groq fallback.
- Do not print the API key.
- Live Groq calls for this round stay within 20. One synthetic completion was sent.
- The original held-out scores in `evaluation/heldout/v1/` stay as the baseline.
- A new unfamiliar set is in `evaluation/heldout/v2/`.
- Do not push.

The measurements are in `evaluation/regression/REPORT.md`.
