# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| Latest (`main`) | ✅ |

Gatorrent is in active development (1.0.0 Alpha). Security fixes land on
`main`; there are no maintained release branches yet.

## Reporting a vulnerability

Please do **not** open a public issue for security vulnerabilities.

Instead, report privately via
[GitHub Security Advisories](https://github.com/GareBear99/gatorrent/security/advisories/new),
or contact the maintainer through [GitHub](https://github.com/GareBear99).

Please include:

- A description of the vulnerability
- Steps to reproduce
- Potential impact
- A suggested fix, if you have one

## What to expect

- **Acknowledgment:** as soon as the report is seen
- **Assessment:** after reproduction
- **Fix:** as soon as practical, depending on severity

## Scope notes

- The DINO/CROC/GAT economy currently runs locally in the app; it is not live
  on-chain yet. Reports about the local economy logic are still welcome.
- Local runtime data (keys, wallets, balances) is excluded from this
  repository by `.gitignore`. If you ever find such data committed here,
  please report it privately right away.
