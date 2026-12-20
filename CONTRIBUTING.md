# Contributing to Gatorrent

Thanks for your interest in Gatorrent. Bug reports, feature ideas, and fixes
are welcome.

## Reporting bugs

Please check [existing issues](https://github.com/GareBear99/gatorrent/issues)
first to avoid duplicates. A useful bug report includes:

- Gatorrent version (see `version.py` / the app title)
- Operating system and version (macOS and Linux are the tested platforms;
  Windows is untested)
- What you were downloading (torrent / YouTube / SoundCloud — a link helps,
  if you're comfortable sharing it)
- Steps to reproduce
- Expected vs. actual behaviour
- Screenshots or log output, if applicable

## Suggesting features

Open an issue describing the feature, the use case, and why it belongs in
Gatorrent. Check first whether it has already been suggested.

## Pull requests

1. Fork the repository and create a branch for your change.
2. Keep changes focused — one fix or feature per pull request.
3. Run the checks before submitting:

   ```bash
   python3 -m py_compile Main.py
   python3 test_speed_ring_fix.py
   python3 test_loader_lockup_fix.py
   python3 smoke_test.py
   ```

4. Describe what changed and how you verified it.

## Ground rules

- Be respectful and constructive.
- Never commit keys, wallets, balances, or other local runtime data — the
  `.gitignore` already excludes these; keep it that way.
- The DINO/CROC/GAT economy is in progress and not live on-chain yet. Please
  don't describe it as live in docs or UI text.
