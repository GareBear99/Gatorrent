// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import "./GatorrentERC20.sol";

/// @title Dino (DINO)
/// @notice The main Gatorrent token, treated as the coin (Gary, 2026-12-03:
///         "DINO is the coin, CROC is the token, GAT is the governance").
///         Token-first on a cheap EVM chain (Base); if it takes off, DINO
///         gets its own chain later and this contract is the migration
///         snapshot source. Fungible ERC-20, not an NFT.
/// @dev Fixed supply minted once to `recipient` in the constructor; there is
///      no mint function. See GatorrentERC20 for the full guarantee list.
contract Dino is GatorrentERC20 {
    constructor(uint256 supply_, address recipient_, address owner_)
        GatorrentERC20("Gatorrent Dino", "DINO", supply_, recipient_, owner_)
    {}
}
