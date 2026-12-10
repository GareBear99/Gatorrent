// Compile DINO / CROC / GAT with the pinned solc-js. No network needed
// after `npm install`. Writes artifacts/<Name>.json (abi + bytecode).
const fs = require("fs");
const path = require("path");
const solc = require("solc");

const ROOT = path.join(__dirname, "..");
const FILES = ["GatorrentERC20.sol", "Dino.sol", "Croc.sol", "Gat.sol"];
const CONTRACTS = { "Dino.sol": "Dino", "Croc.sol": "Croc", "Gat.sol": "Gat" };

function compileAll() {
  const sources = {};
  for (const f of FILES) {
    sources[f] = { content: fs.readFileSync(path.join(ROOT, "contracts", f), "utf8") };
  }
  const input = {
    language: "Solidity",
    sources,
    settings: {
      optimizer: { enabled: true, runs: 200 },
      // Shanghai (not Cancun) for portability across Base/Polygon/Arbitrum.
      evmVersion: "shanghai",
      outputSelection: { "*": { "*": ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"] } },
    },
  };
  const output = JSON.parse(solc.compile(JSON.stringify(input)));
  const errors = (output.errors || []).filter((e) => e.severity === "error");
  const warnings = (output.errors || []).filter((e) => e.severity !== "error");
  for (const w of warnings) console.error("solc warning:", w.formattedMessage || w.message);
  if (errors.length) {
    for (const e of errors) console.error(e.formattedMessage || e.message);
    throw new Error(`solc failed with ${errors.length} error(s)`);
  }
  const artifacts = {};
  for (const [file, name] of Object.entries(CONTRACTS)) {
    const c = output.contracts[file][name];
    artifacts[name] = {
      contractName: name,
      sourceFile: `contracts/${file}`,
      compiler: solc.version(),
      abi: c.abi,
      bytecode: "0x" + c.evm.bytecode.object,
      deployedBytecode: "0x" + c.evm.deployedBytecode.object,
    };
  }
  return artifacts;
}

if (require.main === module) {
  const artifacts = compileAll();
  const dir = path.join(ROOT, "artifacts");
  fs.mkdirSync(dir, { recursive: true });
  for (const [name, a] of Object.entries(artifacts)) {
    fs.writeFileSync(path.join(dir, `${name}.json`), JSON.stringify(a, null, 2) + "\n");
    const size = (a.deployedBytecode.length - 2) / 2;
    console.log(`${name}: deployed bytecode ${size} bytes (EIP-170 limit 24576) -> artifacts/${name}.json`);
    if (size > 24576) throw new Error(`${name} exceeds EIP-170 contract size limit`);
  }
  console.log(`Compiled OK with solc ${solc.version()}`);
}

module.exports = { compileAll };
