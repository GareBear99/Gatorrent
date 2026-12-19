// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import "./GatorrentERC20.sol";

/// @title Croc (CROC)
/// @notice The Gatorrent utility token (Gary, 2026-12-03: "DINO is the coin,
///         CROC is the token, GAT is the governance"). Fungible ERC-20,
///         not an NFT.
/// @dev Fixed supply minted once to `recipient` in the constructor; there is
///      no mint function. See GatorrentERC20 for the full guarantee list.
contract Croc is GatorrentERC20 {
    constructor(uint256 supply_, address recipient_, address owner_)
        GatorrentERC20("Gatorrent Croc", "CROC", supply_, recipient_, owner_)
    {}
}
