# Gatorrent tokens — DINO / CROC / GAT

Written and tested locally 2026-12-09. **Nothing is deployed to any
network.** Mainnet deployment needs Gary's explicit funding approval and
treasury/owner addresses first (see "Before any real deploy" below). Supplies are set (below).

## The model (Gary, 2026-12-03)

- **DINO is the coin** — the main token, treated as the coin. Token-first on
  a cheap EVM chain (Base by default; Polygon/Arbitrum also wired in the
  deploy script). If it takes off, DINO gets its own chain later and this
  contract's holder snapshot is the migration source.
- **CROC is the token** — the utility token.
- **GAT is the governance token** — with vote delegation and checkpoints.
- All three are fungible ERC-20s, not NFTs (no art, just emojis).

## Contracts

| File | Token | Notes |
|---|---|---|
| `contracts/GatorrentERC20.sol` | shared base | Fixed supply, EIP-2612 permit, pause, two-step ownership, burn. Self-contained, no imports. |
| `contracts/Dino.sol` | DINO "Gatorrent Dino" | Plain fixed-supply ERC-20. |
| `contracts/Croc.sol` | CROC "Gatorrent Croc" | Plain fixed-supply ERC-20. |
| `contracts/Gat.sol` | GAT "Gatorrent Governance" | Adds delegation, vote checkpoints, `getPastVotes`/`getPastTotalSupply`, `delegateBySig`, ERC-6372 clock. |

Guarantees by construction (all covered by tests):

- The whole supply is minted once, in the constructor, to one treasury
  address. **There is no mint function**, so supply can never grow; burning
  only shrinks it.
- No transfer tax, no blacklist, no external transfer hooks, no proxy or
  upgrade path, no owner withdrawal.
- The owner's only powers are pause/unpause and two-step ownership
  transfer. Pausing blocks transfers/burns; it cannot move or seize a
  balance. Renouncing ownership permanently removes the pause power.
- 18 decimals, standard `transfer/transferFrom/approve` plus
  `increaseAllowance/decreaseAllowance` and gasless EIP-2612 `permit`.
- GAT balances carry no votes until delegated (delegate to yourself to
  activate), the standard ERC20Votes behaviour.

## Supplies — set 2026-12-09 (Gary: "ok whatever do whats best")

Canonical figures live in `supplies.json` and are the deploy defaults.
Env overrides that differ are refused unless
`ALLOW_SUPPLY_OVERRIDE=YES_GARY_APPROVED` is set, so a wrong supply
cannot be deployed by accident.

| Token | Supply (whole) | Role in the ratio |
|---|---|---|
| DINO | **2,100,000** | The coin. Scarcest, 10x scarcer than a 21M cap, so unit price rises fastest per dollar of demand (price = market value / circulating supply; $1M of demand over 2.1M = ~$0.48, vs ~$0.05 at 21M). |
| CROC | **21,000,000** | The token. 10x DINO, so everyday download earning stays readable in whole/fractional units. |
| GAT | **10,500,000** | Governance. 5x DINO, half of CROC: scarce, but spendable in whole units for speed boosts and staking locks. |

Clean 1:10:5 ratio (DINO:CROC:GAT). Supply alone creates no value —
demand from verified bandwidth, staking locks, and governance spending
does. Suggested treasury policy (not enforced on-chain; contracts mint
100% to the one treasury address): 50% earning reserve, 20% liquidity,
15% community/governance, 15% team/owner.

## Test locally (no network, no wallet, no money)

```sh
npm install
npm run compile   # solc 0.8.28, optimizer 200, Shanghai EVM
npm test          # 53 checks on an in-process @ethereumjs/vm EVM
```

Compiled sizes: Dino/Croc 4,536 bytes, Gat 7,193 bytes (EIP-170 limit
24,576). Tests cover deployment and constructor guards, transfers,
allowances (including infinite), burn/burnFrom, pause, two-step ownership
and renounce, permit (valid, replay, expired, wrong signer), and GAT votes
(delegate, undelegate, transfer/burn vote movement, historical lookups,
`delegateBySig` and its replay).

## Deploy (only when Gary says so)

```sh
# Plan only — no key needed, sends nothing:
node scripts/deploy.js --network base-sepolia --dry-run

# Testnet, then mainnet, with env set by Gary (never committed):
#   DEPLOYER_PRIVATE_KEY  funded deployer wallet
#   TREASURY_ADDRESS      receives the entire fixed supply of each token
#   OWNER_ADDRESS         pause-power holder (multisig recommended)
#   (supplies default to supplies.json; overrides need ALLOW_SUPPLY_OVERRIDE)
node scripts/deploy.js --network base-sepolia
CONFIRM_MAINNET_DEPLOY=YES_GARY_APPROVED node scripts/deploy.js --network base
```

The script verifies the RPC chain id, checks the deployer balance, deploys
all three, re-reads each `totalSupply` on-chain, and writes
`deployments/<network>.json` (addresses only, never keys). Mainnet is
refused without the explicit confirmation variable. Expected cost on Base
is well under a dollar for all three at typical gas prices, but that is an
estimate, not a quote — check gas at deploy time.

## Before any real deploy

1. Gary supplies the treasury/owner addresses. (Supplies set 2026-12-09, above.)
2. Gary funds the deployer wallet (a few dollars of ETH on Base is plenty).
3. Deploy to Base Sepolia first, verify source on the explorer, and click
   through transfers/permit/delegation with a real wallet.
4. Decide the owner end-state: multisig, or renounce after launch (renounce
   kills the pause safety valve forever — that is the point, and the risk).
5. Independent review/audit before meaningful value sits on these
   contracts. Local tests passing is not an audit.

## Honest bounds

- Tested on a local EVM only; not yet on Base Sepolia or any live network.
- No liquidity, listing, or market exists; deploying a token does not make
  it tradeable or valuable.
- The pause power is a centralisation lever until renounced or multisigged.
- GAT governance is the voting-power layer only; there is no governor/
  timelock contract yet, and no on-chain treasury for proposals to spend.
