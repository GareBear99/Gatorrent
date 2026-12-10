// Deploy DINO / CROC / GAT. Deployment-READY, not deployment-eager:
//
//   node scripts/deploy.js --network base-sepolia --dry-run   # plan only, no key, no tx
//   node scripts/deploy.js --network base-sepolia             # testnet (needs env below)
//   node scripts/deploy.js --network base                     # MAINNET: extra hard gate
//
// Required env for a real deploy (never commit these; the key is read from
// the environment only and is never written to disk or printed):
//   DEPLOYER_PRIVATE_KEY   funded deployer wallet (Gary's, supplied by Gary)
//   TREASURY_ADDRESS       receives the entire fixed supply of each token
//   OWNER_ADDRESS          pause/ownership holder (can be the treasury)
//   Supplies default to the canonical supplies.json (Gary, 2026-12-09:
//   DINO 2,100,000 / CROC 21,000,000 / GAT 10,500,000). Env overrides
//   DINO_SUPPLY/CROC_SUPPLY/GAT_SUPPLY are refused unless they match the
//   canonical figures or ALLOW_SUPPLY_OVERRIDE=YES_GARY_APPROVED is set.
// Mainnet additionally requires CONFIRM_MAINNET_DEPLOY=YES_GARY_APPROVED
// and is refused without it. Nothing here spends money on its own.
const fs = require("fs");
const path = require("path");
const { ethers } = require("ethers");
const { compileAll } = require("./compile");

const NETWORKS = {
  "base-sepolia": { chainId: 84532, rpc: "https://sepolia.base.org", mainnet: false },
  base: { chainId: 8453, rpc: "https://mainnet.base.org", mainnet: true },
  polygon: { chainId: 137, rpc: "https://polygon-rpc.com", mainnet: true },
  arbitrum: { chainId: 42161, rpc: "https://arb1.arbitrum.io/rpc", mainnet: true },
};
const TOKENS = [
  { name: "Dino", symbol: "DINO", env: "DINO_SUPPLY" },
  { name: "Croc", symbol: "CROC", env: "CROC_SUPPLY" },
  { name: "Gat", symbol: "GAT", env: "GAT_SUPPLY" },
];

function parseArgs(argv) {
  const args = { network: null, dryRun: false };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--network") args.network = argv[++i];
    else if (argv[i] === "--dry-run") args.dryRun = true;
    else throw new Error(`unknown argument: ${argv[i]}`);
  }
  if (!args.network || !NETWORKS[args.network]) {
    throw new Error(`--network must be one of: ${Object.keys(NETWORKS).join(", ")}`);
  }
  return args;
}

const CANONICAL = require("../supplies.json").suppliesWholeTokens;

function readPlan() {
  const missing = [];
  const plan = { treasury: process.env.TREASURY_ADDRESS, owner: process.env.OWNER_ADDRESS, supplies: {} };
  if (!plan.treasury || !ethers.isAddress(plan.treasury)) missing.push("TREASURY_ADDRESS (valid address)");
  if (!plan.owner || !ethers.isAddress(plan.owner)) missing.push("OWNER_ADDRESS (valid address)");
  for (const t of TOKENS) {
    const canonical = BigInt(CANONICAL[t.symbol]);
    const raw = process.env[t.env];
    if (!raw) {
      plan.supplies[t.symbol] = canonical;
    } else if (!/^[0-9]+$/.test(raw) || BigInt(raw) === 0n) {
      missing.push(`${t.env} (whole tokens, > 0)`);
    } else if (BigInt(raw) !== canonical && process.env.ALLOW_SUPPLY_OVERRIDE !== "YES_GARY_APPROVED") {
      missing.push(`${t.env}=${raw} differs from canonical ${canonical} (set ALLOW_SUPPLY_OVERRIDE=YES_GARY_APPROVED to override)`);
    } else {
      plan.supplies[t.symbol] = BigInt(raw);
    }
  }
  return { plan, missing };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const net = NETWORKS[args.network];
  const artifacts = compileAll();
  const { plan, missing } = readPlan();

  console.log(`Network: ${args.network} (chainId ${net.chainId}${net.mainnet ? ", MAINNET" : ", testnet"})`);
  for (const t of TOKENS) {
    const size = (artifacts[t.name].deployedBytecode.length - 2) / 2;
    console.log(
      `  ${t.symbol} (${t.name}): supply ${plan.supplies[t.symbol] ?? "<unset>"} whole tokens, ` +
        `bytecode ${size} bytes, fixed supply, no mint function`
    );
  }
  console.log(`  Treasury (receives all supply): ${plan.treasury ?? "<unset>"}`);
  console.log(`  Owner (pause power only):       ${plan.owner ?? "<unset>"}`);

  if (args.dryRun) {
    console.log(missing.length ? `Dry run only. Still needed before a real deploy: ${missing.join("; ")}` : "Dry run only. Plan is complete; no transaction sent.");
    return;
  }
  if (missing.length) throw new Error(`refusing to deploy, missing/invalid: ${missing.join("; ")}`);
  if (!process.env.DEPLOYER_PRIVATE_KEY) throw new Error("refusing to deploy: DEPLOYER_PRIVATE_KEY is not set");
  if (net.mainnet && process.env.CONFIRM_MAINNET_DEPLOY !== "YES_GARY_APPROVED") {
    throw new Error(
      "refusing MAINNET deploy: set CONFIRM_MAINNET_DEPLOY=YES_GARY_APPROVED only after Gary explicitly approves funding and supplies"
    );
  }

  const provider = new ethers.JsonRpcProvider(process.env.RPC_URL || net.rpc, net.chainId);
  const wallet = new ethers.Wallet(process.env.DEPLOYER_PRIVATE_KEY, provider);
  const network = await provider.getNetwork();
  if (Number(network.chainId) !== net.chainId) {
    throw new Error(`RPC chainId ${network.chainId} does not match ${args.network} (${net.chainId}); refusing`);
  }
  const balance = await provider.getBalance(wallet.address);
  console.log(`Deployer ${wallet.address} balance ${ethers.formatEther(balance)} ETH`);
  if (balance === 0n) throw new Error("deployer has zero balance; refusing");

  const deployed = {};
  for (const t of TOKENS) {
    const a = artifacts[t.name];
    const factory = new ethers.ContractFactory(a.abi, a.bytecode, wallet);
    const supplyBase = plan.supplies[t.symbol] * 10n ** 18n;
    const contract = await factory.deploy(supplyBase, plan.treasury, plan.owner);
    await contract.waitForDeployment();
    const address = await contract.getAddress();
    const onChainSupply = await contract.totalSupply();
    if (onChainSupply !== supplyBase) throw new Error(`${t.symbol} on-chain supply mismatch after deploy`);
    deployed[t.symbol] = { address, supplyWholeTokens: plan.supplies[t.symbol].toString(), tx: contract.deploymentTransaction()?.hash };
    console.log(`${t.symbol} deployed at ${address} (supply verified on-chain)`);
  }

  const dir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${args.network}.json`);
  fs.writeFileSync(
    file,
    JSON.stringify({ network: args.network, chainId: net.chainId, treasury: plan.treasury, owner: plan.owner, tokens: deployed }, null, 2) + "\n"
  );
  console.log(`Wrote ${file}. Next: verify source on the chain explorer, then renounce or multisig the owner.`);
}

if (require.main === module) {
  main().catch((err) => {
    console.error("deploy failed:", err.message);
    process.exit(1);
  });
}
