// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import "./GatorrentERC20.sol";

/// @title Gat (GAT)
/// @notice The Gatorrent governance token (Gary, 2026-12-03: "DINO is the
///         coin, CROC is the token, GAT is the governance"). Fungible
///         ERC-20, not an NFT, with vote delegation and block-number
///         checkpoints (ERC-5805 / ERC-6372 style) so a governor contract
///         can read historical voting power.
/// @dev Fixed supply minted once to `recipient` in the constructor; there is
///      no mint function. Balances carry NO votes until delegated (delegate
///      to yourself to activate your own voting power) — the standard
///      ERC20Votes behaviour, so vote counting stays O(1) per transfer.
contract Gat is GatorrentERC20 {
    struct Checkpoint {
        uint32 fromBlock;
        uint224 votes;
    }

    mapping(address => address) public delegates;
    mapping(address => Checkpoint[]) private _checkpoints;
    Checkpoint[] private _totalSupplyCheckpoints;

    bytes32 private constant _DELEGATION_TYPEHASH =
        keccak256("Delegation(address delegatee,uint256 nonce,uint256 expiry)");

    event DelegateChanged(address indexed delegator, address indexed fromDelegate, address indexed toDelegate);
    event DelegateVotesChanged(address indexed delegate, uint256 previousBalance, uint256 newBalance);

    error FutureLookup(uint256 blockNumber, uint256 currentBlock);
    error CheckpointOverflow();
    error DelegationExpired(uint256 expiry);

    constructor(uint256 supply_, address recipient_, address owner_)
        GatorrentERC20("Gatorrent Governance", "GAT", supply_, recipient_, owner_)
    {}

    // ------------------------------------------------------------- ERC-6372

    function clock() public view returns (uint48) {
        return uint48(block.number);
    }

    function CLOCK_MODE() public pure returns (string memory) {
        return "mode=blocknumber&from=default";
    }

    // ------------------------------------------------------------- delegation

    function delegate(address delegatee) external {
        _delegate(msg.sender, delegatee);
    }

    /// @notice Gasless delegation by EIP-712 signature (shares the permit
    ///         nonce space, as in ERC20Votes).
    function delegateBySig(address delegatee, uint256 nonce, uint256 expiry, uint8 v, bytes32 r, bytes32 s)
        external
    {
        if (block.timestamp > expiry) revert DelegationExpired(expiry);
        bytes32 structHash = keccak256(abi.encode(_DELEGATION_TYPEHASH, delegatee, nonce, expiry));
        address signer = _recover(keccak256(abi.encodePacked("\x19\x01", DOMAIN_SEPARATOR(), structHash)), v, r, s);
        if (nonce != _useNonce(signer)) revert InvalidSignature();
        _delegate(signer, delegatee);
    }

    function _delegate(address account, address delegatee) internal {
        address oldDelegate = delegates[account];
        delegates[account] = delegatee;
        emit DelegateChanged(account, oldDelegate, delegatee);
        _moveVotingPower(oldDelegate, delegatee, balanceOf[account]);
    }

    // ------------------------------------------------------------------ votes

    function getVotes(address account) public view returns (uint256) {
        Checkpoint[] storage ckpts = _checkpoints[account];
        return ckpts.length == 0 ? 0 : ckpts[ckpts.length - 1].votes;
    }

    function getPastVotes(address account, uint256 blockNumber) public view returns (uint256) {
        if (blockNumber >= block.number) revert FutureLookup(blockNumber, block.number);
        return _upperLookup(_checkpoints[account], blockNumber);
    }

    function getPastTotalSupply(uint256 blockNumber) public view returns (uint256) {
        if (blockNumber >= block.number) revert FutureLookup(blockNumber, block.number);
        return _upperLookup(_totalSupplyCheckpoints, blockNumber);
    }

    function numCheckpoints(address account) public view returns (uint256) {
        return _checkpoints[account].length;
    }

    function checkpoints(address account, uint256 index) public view returns (uint32 fromBlock, uint224 votes) {
        Checkpoint storage ckpt = _checkpoints[account][index];
        return (ckpt.fromBlock, ckpt.votes);
    }

    // -------------------------------------------------------------- internal

    function _afterTokenTransfer(address from, address to, uint256 value) internal override {
        if (from == address(0)) {
            _writeCheckpoint(_totalSupplyCheckpoints, _add, value);
        } else if (to == address(0)) {
            _writeCheckpoint(_totalSupplyCheckpoints, _subtract, value);
        }
        _moveVotingPower(
            from == address(0) ? address(0) : delegates[from],
            to == address(0) ? address(0) : delegates[to],
            value
        );
    }

    function _moveVotingPower(address from, address to, uint256 value) internal {
        if (from != to && value > 0) {
            if (from != address(0)) {
                uint256 oldVotes = getVotes(from);
                uint256 newVotes = oldVotes - value;
                _writeCheckpoint(_checkpoints[from], _subtract, value);
                emit DelegateVotesChanged(from, oldVotes, newVotes);
            }
            if (to != address(0)) {
                uint256 oldVotes = getVotes(to);
                uint256 newVotes = oldVotes + value;
                _writeCheckpoint(_checkpoints[to], _add, value);
                emit DelegateVotesChanged(to, oldVotes, newVotes);
            }
        }
    }

    function _add(uint256 a, uint256 b) private pure returns (uint256) {
        return a + b;
    }

    function _subtract(uint256 a, uint256 b) private pure returns (uint256) {
        return a - b;
    }

    function _writeCheckpoint(
        Checkpoint[] storage ckpts,
        function(uint256, uint256) pure returns (uint256) op,
        uint256 delta
    ) private {
        uint256 length = ckpts.length;
        uint256 oldVotes = length == 0 ? 0 : ckpts[length - 1].votes;
        uint256 newVotes = op(oldVotes, delta);
        if (newVotes > type(uint224).max) revert CheckpointOverflow();
        if (length > 0 && ckpts[length - 1].fromBlock == uint32(block.number)) {
            ckpts[length - 1].votes = uint224(newVotes);
        } else {
            ckpts.push(Checkpoint({fromBlock: uint32(block.number), votes: uint224(newVotes)}));
        }
    }

    /// @dev Binary search: votes in effect at `blockNumber` (last checkpoint
    ///      whose fromBlock <= blockNumber), or 0 if none.
    function _upperLookup(Checkpoint[] storage ckpts, uint256 blockNumber) private view returns (uint256) {
        uint256 length = ckpts.length;
        if (length == 0) return 0;
        if (ckpts[length - 1].fromBlock <= blockNumber) return ckpts[length - 1].votes;
        if (ckpts[0].fromBlock > blockNumber) return 0;
        uint256 low = 0;
        uint256 high = length - 1;
        while (low < high) {
            uint256 mid = (low + high + 1) / 2;
            if (ckpts[mid].fromBlock <= blockNumber) {
                low = mid;
            } else {
                high = mid - 1;
            }
        }
        return ckpts[low].votes;
    }
}
