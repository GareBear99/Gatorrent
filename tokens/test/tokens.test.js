// Local EVM tests for DINO / CROC / GAT. Runs entirely in-process on
// @ethereumjs/vm: no network, no wallet, no money. `npm test`.
const assert = require("assert");
const { ethers } = require("ethers");
const { compileAll } = require("../scripts/compile");

let passed = 0;
function check(label, cond) {
  assert(cond, label);
  passed++;
  console.log(`  ok ${passed} - ${label}`);
}
const E18 = 10n ** 18n;

async function main() {
  const { VM } = await import("@ethereumjs/vm");
  const { Block } = await import("@ethereumjs/block");
  const { Address, hexToBytes, bytesToHex, Account } = await import("@ethereumjs/util");

  const artifacts = compileAll();
  for (const name of ["Dino", "Croc", "Gat"]) {
    const size = (artifacts[name].deployedBytecode.length - 2) / 2;
    check(`${name} compiles, deployed bytecode ${size} bytes < EIP-170 limit`, size > 0 && size <= 24576);
    const fns = artifacts[name].abi.filter((x) => x.type === "function").map((x) => x.name);
    check(`${name} ABI has no mint/blacklist/tax/upgrade function`,
      !fns.some((f) => /mint|blacklist|setFee|setTax|upgrade|withdraw/i.test(f)));
  }

  // Deterministic local test keys (public, worthless, never use elsewhere).
  const key = (n) => "0x" + n.toString(16).padStart(64, "0");
  const treasury = new ethers.Wallet(key(1));
  const owner = new ethers.Wallet(key(2));
  const alice = new ethers.Wallet(key(3));
  const bob = new ethers.Wallet(key(4));
  const carol = new ethers.Wallet(key(5));
  const deployer = new ethers.Wallet(key(6));

  const vm = await VM.create();
  for (const w of [treasury, owner, alice, bob, carol, deployer]) {
    await vm.stateManager.putAccount(Address.fromString(w.address), Account.fromPartialAccountData({ balance: 10n ** 20n }));
  }

  let blockNumber = 100n;
  let timestamp = 1_800_000_000n;
  const nextBlock = () => {
    blockNumber += 1n;
    timestamp += 12n;
    return Block.fromBlockData({ header: { number: blockNumber, timestamp, gasLimit: 30_000_000n } });
  };

  async function run(caller, to, dataHex) {
    const result = await vm.evm.runCall({
      caller: Address.fromString(caller),
      origin: Address.fromString(caller),
      to: to ? Address.fromString(to) : undefined,
      data: hexToBytes(dataHex),
      gasLimit: 10_000_000n,
      block: nextBlock(),
      skipBalance: true,
    });
    return result;
  }

  async function deploy(name, supplyWhole, recipient, ownerAddr) {
    const a = artifacts[name];
    const iface = new ethers.Interface(a.abi);
    const data = a.bytecode + iface.encodeDeploy([supplyWhole * E18, recipient, ownerAddr]).slice(2);
    const result = await run(deployer.address, null, data);
    if (result.execResult.exceptionError) {
      throw new Error(`${name} deploy reverted: ${result.execResult.exceptionError.error}`);
    }
    return { address: result.createdAddress.toString(), iface, name };
  }

  async function call(contract, caller, fn, args = []) {
    const data = contract.iface.encodeFunctionData(fn, args);
    const result = await run(caller, contract.address, data);
    if (result.execResult.exceptionError) {
      const raw = bytesToHex(result.execResult.returnValue);
      let reason = result.execResult.exceptionError.error;
      try { reason = contract.iface.parseError(raw)?.name || reason; } catch {}
      const err = new Error(`${contract.name}.${fn} reverted: ${reason}`);
      err.revertName = reason;
      throw err;
    }
    const decoded = contract.iface.decodeFunctionResult(fn, bytesToHex(result.execResult.returnValue));
    return { value: decoded.length === 1 ? decoded[0] : decoded, logs: result.execResult.logs || [], block: blockNumber };
  }
  const view = (c, fn, args) => call(c, alice.address, fn, args).then((r) => r.value);
  async function expectRevert(label, promise, revertName) {
    try {
      await promise;
    } catch (err) {
      check(`${label} reverts${revertName ? ` (${revertName})` : ""}`, !revertName || err.revertName === revertName);
      return;
    }
    assert.fail(`${label} should have reverted`);
  }

  console.log("Deploy (local EVM only):");
  const dino = await deploy("Dino", 1_000_000n, treasury.address, owner.address);
  const croc = await deploy("Croc", 2_000_000n, treasury.address, owner.address);
  const gat = await deploy("Gat", 100_000n, treasury.address, owner.address);

  for (const [c, symbol, supply] of [[dino, "DINO", 1_000_000n], [croc, "CROC", 2_000_000n], [gat, "GAT", 100_000n]]) {
    check(`${symbol} symbol/name/decimals`, (await view(c, "symbol")) === symbol && (await view(c, "decimals")) === 18n);
    check(`${symbol} totalSupply = ${supply} whole, all held by treasury`,
      (await view(c, "totalSupply")) === supply * E18 && (await view(c, "balanceOf", [treasury.address])) === supply * E18);
    check(`${symbol} owner is the owner wallet, not paused`,
      (await view(c, "owner")).toLowerCase() === owner.address.toLowerCase() && (await view(c, "paused")) === false);
  }
  await expectRevert("Dino zero-supply deploy", deploy("Dino", 0n, treasury.address, owner.address));
  await expectRevert("Dino zero-recipient deploy", deploy("Dino", 1n, ethers.ZeroAddress, owner.address));

  console.log("ERC-20 behaviour (DINO, spot-checked on CROC):");
  const t = await call(dino, treasury.address, "transfer", [alice.address, 1000n * E18]);
  check("transfer moves balance and emits Transfer",
    (await view(dino, "balanceOf", [alice.address])) === 1000n * E18 && t.logs.length === 1);
  await call(croc, treasury.address, "transfer", [alice.address, 7n * E18]);
  check("CROC transfer works independently", (await view(croc, "balanceOf", [alice.address])) === 7n * E18);
  await expectRevert("transfer more than balance", call(dino, alice.address, "transfer", [bob.address, 1001n * E18]), "InsufficientBalance");
  await expectRevert("transfer to zero address", call(dino, alice.address, "transfer", [ethers.ZeroAddress, 1n]), "ZeroAddress");

  await call(dino, alice.address, "approve", [bob.address, 300n * E18]);
  await call(dino, bob.address, "transferFrom", [alice.address, carol.address, 120n * E18]);
  check("approve + transferFrom spends allowance exactly",
    (await view(dino, "allowance", [alice.address, bob.address])) === 180n * E18 &&
    (await view(dino, "balanceOf", [carol.address])) === 120n * E18);
  await expectRevert("transferFrom beyond allowance", call(dino, bob.address, "transferFrom", [alice.address, carol.address, 181n * E18]), "InsufficientAllowance");
  await call(dino, alice.address, "approve", [bob.address, ethers.MaxUint256]);
  await call(dino, bob.address, "transferFrom", [alice.address, carol.address, 10n * E18]);
  check("infinite allowance is not decremented", (await view(dino, "allowance", [alice.address, bob.address])) === ethers.MaxUint256);
  await call(dino, alice.address, "approve", [bob.address, 50n * E18]);
  await call(dino, alice.address, "increaseAllowance", [bob.address, 5n * E18]);
  await call(dino, alice.address, "decreaseAllowance", [bob.address, 15n * E18]);
  check("increase/decreaseAllowance", (await view(dino, "allowance", [alice.address, bob.address])) === 40n * E18);

  console.log("Burn (supply only shrinks):");
  const supplyBefore = await view(dino, "totalSupply");
  await call(dino, alice.address, "burn", [100n * E18]);
  check("burn reduces balance and totalSupply",
    (await view(dino, "totalSupply")) === supplyBefore - 100n * E18);
  await call(dino, bob.address, "burnFrom", [alice.address, 40n * E18]);
  check("burnFrom spends allowance and shrinks supply",
    (await view(dino, "totalSupply")) === supplyBefore - 140n * E18 &&
    (await view(dino, "allowance", [alice.address, bob.address])) === 0n);

  console.log("Pause + ownership:");
  await expectRevert("non-owner cannot pause", call(dino, alice.address, "pause"), "NotOwner");
  await call(dino, owner.address, "pause");
  await expectRevert("paused transfer", call(dino, alice.address, "transfer", [bob.address, 1n]), "ContractPaused");
  await expectRevert("paused burn", call(dino, alice.address, "burn", [1n]), "ContractPaused");
  await call(dino, owner.address, "unpause");
  await call(dino, alice.address, "transfer", [bob.address, 1n * E18]);
  check("unpause restores transfers", (await view(dino, "balanceOf", [bob.address])) === 1n * E18);

  await call(dino, owner.address, "transferOwnership", [carol.address]);
  await expectRevert("wrong account cannot accept ownership", call(dino, alice.address, "acceptOwnership"), "NotPendingOwner");
  check("owner unchanged until acceptance", (await view(dino, "owner")).toLowerCase() === owner.address.toLowerCase());
  await call(dino, carol.address, "acceptOwnership");
  await expectRevert("old owner loses pause power", call(dino, owner.address, "pause"), "NotOwner");
  await call(dino, carol.address, "renounceOwnership");
  check("renounce sets owner to zero address", (await view(dino, "owner")) === ethers.ZeroAddress);
  await expectRevert("nobody can pause after renounce", call(dino, carol.address, "pause"), "NotOwner");

  console.log("EIP-2612 permit:");
  const chainId = 1; // @ethereumjs/vm default common
  const domain = { name: await view(croc, "name"), version: "1", chainId, verifyingContract: croc.address };
  const permitTypes = { Permit: [
    { name: "owner", type: "address" }, { name: "spender", type: "address" },
    { name: "value", type: "uint256" }, { name: "nonce", type: "uint256" },
    { name: "deadline", type: "uint256" } ] };
  const deadline = timestamp + 3600n;
  const permitValue = { owner: alice.address, spender: bob.address, value: 3n * E18, nonce: 0n, deadline };
  const sig = ethers.Signature.from(await alice.signTypedData(domain, permitTypes, permitValue));
  await call(croc, carol.address, "permit", [alice.address, bob.address, 3n * E18, deadline, sig.v, sig.r, sig.s]);
  check("permit sets allowance from signature (submitted by a third party)",
    (await view(croc, "allowance", [alice.address, bob.address])) === 3n * E18 &&
    (await view(croc, "nonces", [alice.address])) === 1n);
  await expectRevert("permit replay", call(croc, carol.address, "permit", [alice.address, bob.address, 3n * E18, deadline, sig.v, sig.r, sig.s]), "InvalidSignature");
  const expired = { ...permitValue, nonce: 1n, deadline: timestamp - 1n };
  const expiredSig = ethers.Signature.from(await alice.signTypedData(domain, permitTypes, expired));
  await expectRevert("expired permit", call(croc, carol.address, "permit", [alice.address, bob.address, 3n * E18, expired.deadline, expiredSig.v, expiredSig.r, expiredSig.s]), "PermitExpired");
  const wrongSigner = { ...permitValue, nonce: 1n };
  const wrongSig = ethers.Signature.from(await bob.signTypedData(domain, permitTypes, wrongSigner));
  await expectRevert("permit signed by wrong key", call(croc, carol.address, "permit", [alice.address, bob.address, 3n * E18, deadline, wrongSig.v, wrongSig.r, wrongSig.s]), "InvalidSignature");

  console.log("GAT governance votes:");
  await call(gat, treasury.address, "transfer", [alice.address, 500n * E18]);
  await call(gat, treasury.address, "transfer", [bob.address, 200n * E18]);
  check("GAT CLOCK_MODE is blocknumber", (await view(gat, "CLOCK_MODE")) === "mode=blocknumber&from=default");
  check("undelegated balance carries zero votes", (await view(gat, "getVotes", [alice.address])) === 0n);
  const delegateBlock = (await call(gat, alice.address, "delegate", [alice.address])).block;
  check("self-delegation activates votes equal to balance", (await view(gat, "getVotes", [alice.address])) === 500n * E18);
  await call(gat, bob.address, "delegate", [alice.address]);
  check("delegating to another account adds their balance to the delegate",
    (await view(gat, "getVotes", [alice.address])) === 700n * E18 && (await view(gat, "getVotes", [bob.address])) === 0n);
  await call(gat, alice.address, "transfer", [carol.address, 100n * E18]);
  check("transfer to undelegated account removes votes from sender's delegate",
    (await view(gat, "getVotes", [alice.address])) === 600n * E18);
  await call(gat, carol.address, "delegate", [carol.address]);
  await call(gat, alice.address, "transfer", [carol.address, 50n * E18]);
  check("transfer between delegated accounts moves votes",
    (await view(gat, "getVotes", [alice.address])) === 550n * E18 &&
    (await view(gat, "getVotes", [carol.address])) === 150n * E18);
  check("getPastVotes returns historical votes at the delegation block",
    (await view(gat, "getPastVotes", [alice.address, delegateBlock])) === 500n * E18);
  check("getPastVotes before any delegation is zero",
    (await view(gat, "getPastVotes", [alice.address, delegateBlock - 1n])) === 0n);
  await expectRevert("getPastVotes at current/future block", view(gat, "getPastVotes", [alice.address, blockNumber + 10n]), "FutureLookup");
  const supplyBlockBeforeBurn = blockNumber;
  await call(gat, alice.address, "burn", [50n * E18]);
  check("burn removes votes and shrinks past-total-supply correctly",
    (await view(gat, "getVotes", [alice.address])) === 500n * E18 &&
    (await view(gat, "getPastTotalSupply", [supplyBlockBeforeBurn])) === 100_000n * E18 &&
    (await view(gat, "totalSupply")) === 99_950n * E18);
  await call(gat, bob.address, "delegate", [ethers.ZeroAddress]);
  check("undelegating removes voting power", (await view(gat, "getVotes", [alice.address])) === 300n * E18);

  const gatDomain = { name: await view(gat, "name"), version: "1", chainId, verifyingContract: gat.address };
  const delegationTypes = { Delegation: [
    { name: "delegatee", type: "address" }, { name: "nonce", type: "uint256" },
    { name: "expiry", type: "uint256" } ] };
  const expiry = timestamp + 3600n;
  const bobNonce = await view(gat, "nonces", [bob.address]);
  const dSig = ethers.Signature.from(await bob.signTypedData(gatDomain, delegationTypes,
    { delegatee: carol.address, nonce: bobNonce, expiry }));
  await call(gat, alice.address, "delegateBySig", [carol.address, bobNonce, expiry, dSig.v, dSig.r, dSig.s]);
  check("delegateBySig delegates from signature",
    (await view(gat, "delegates", [bob.address])).toLowerCase() === carol.address.toLowerCase() &&
    (await view(gat, "getVotes", [carol.address])) === 350n * E18);
  await expectRevert("delegateBySig replay", call(gat, alice.address, "delegateBySig", [carol.address, bobNonce, expiry, dSig.v, dSig.r, dSig.s]), "InvalidSignature");

  console.log(`\nAll ${passed} checks passed. Local EVM only: nothing was deployed to any network.`);
}

main().catch((err) => {
  console.error("\nTEST FAILURE:", err.message);
  process.exit(1);
});
