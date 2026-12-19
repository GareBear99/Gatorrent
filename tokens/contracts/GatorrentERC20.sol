// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title GatorrentERC20
/// @notice Fixed-supply ERC-20 base for the Gatorrent tokens (DINO, CROC, GAT).
/// @dev Deliberately small and self-contained (no external imports) so the
///      exact deployed source is auditable in one file.
///
///      Guarantees by construction:
///      - The entire supply is minted once, in the constructor, to one
///        recipient. There is NO mint function, so supply can never grow.
///      - No transfer tax/fee, no blacklist, no transfer hooks to external
///        contracts, no proxy/upgrade path, no owner withdrawal function.
///      - The only owner powers are pause/unpause and two-step ownership
///        transfer. Pausing blocks transfers and burns; it cannot move or
///        seize anyone's balance. Renouncing ownership permanently removes
///        the pause power.
///      - Holders can burn their own tokens (supply only ever shrinks).
///      - EIP-2612 permit (gasless approvals) with EIP-712 domain separation
///        that is recomputed with the live chain id (fork-safe).
abstract contract GatorrentERC20 {
    string public name;
    string public symbol;
    uint8 public constant decimals = 18;
    uint256 public totalSupply;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => uint256) public nonces;

    address public owner;
    address public pendingOwner;
    bool public paused;

    bytes32 private constant _PERMIT_TYPEHASH =
        keccak256("Permit(address owner,address spender,uint256 value,uint256 nonce,uint256 deadline)");
    bytes32 private constant _DOMAIN_TYPEHASH =
        keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)");
    // secp256k1n / 2, for signature-malleability rejection.
    uint256 private constant _SECP256K1N_HALF =
        0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event OwnershipTransferStarted(address indexed previousOwner, address indexed newOwner);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);
    event Paused(address indexed account);
    event Unpaused(address indexed account);

    error ZeroAddress();
    error ZeroSupply();
    error InsufficientBalance(address account, uint256 balance, uint256 needed);
    error InsufficientAllowance(address spender, uint256 allowance, uint256 needed);
    error ContractPaused();
    error NotOwner();
    error NotPendingOwner();
    error PermitExpired(uint256 deadline);
    error InvalidSignature();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    modifier whenNotPaused() {
        if (paused) revert ContractPaused();
        _;
    }

    /// @param supply_ Total fixed supply in base units (18 decimals).
    /// @param recipient_ Receives the entire supply at deployment.
    /// @param owner_ Holds only the pause / ownership-transfer powers.
    constructor(
        string memory name_,
        string memory symbol_,
        uint256 supply_,
        address recipient_,
        address owner_
    ) {
        if (supply_ == 0) revert ZeroSupply();
        if (recipient_ == address(0) || owner_ == address(0)) revert ZeroAddress();
        name = name_;
        symbol = symbol_;
        owner = owner_;
        totalSupply = supply_;
        balanceOf[recipient_] = supply_;
        emit Transfer(address(0), recipient_, supply_);
        emit OwnershipTransferred(address(0), owner_);
        _afterTokenTransfer(address(0), recipient_, supply_);
    }

    // ---------------------------------------------------------------- ERC-20

    function transfer(address to, uint256 value) external whenNotPaused returns (bool) {
        _transfer(msg.sender, to, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) external whenNotPaused returns (bool) {
        _spendAllowance(from, msg.sender, value);
        _transfer(from, to, value);
        return true;
    }

    function approve(address spender, uint256 value) external returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function increaseAllowance(address spender, uint256 addedValue) external returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        uint256 newAllowance = allowance[msg.sender][spender] + addedValue;
        allowance[msg.sender][spender] = newAllowance;
        emit Approval(msg.sender, spender, newAllowance);
        return true;
    }

    function decreaseAllowance(address spender, uint256 subtractedValue) external returns (bool) {
        uint256 current = allowance[msg.sender][spender];
        if (current < subtractedValue) revert InsufficientAllowance(spender, current, subtractedValue);
        uint256 newAllowance = current - subtractedValue;
        allowance[msg.sender][spender] = newAllowance;
        emit Approval(msg.sender, spender, newAllowance);
        return true;
    }

    /// @notice Burn your own tokens. Supply only ever shrinks.
    function burn(uint256 value) external whenNotPaused {
        _burn(msg.sender, value);
    }

    function burnFrom(address account, uint256 value) external whenNotPaused {
        _spendAllowance(account, msg.sender, value);
        _burn(account, value);
    }

    // ---------------------------------------------------------------- permit

    function DOMAIN_SEPARATOR() public view returns (bytes32) {
        return keccak256(
            abi.encode(_DOMAIN_TYPEHASH, keccak256(bytes(name)), keccak256(bytes("1")), block.chainid, address(this))
        );
    }

    function permit(
        address owner_,
        address spender,
        uint256 value,
        uint256 deadline,
        uint8 v,
        bytes32 r,
        bytes32 s
    ) external {
        if (block.timestamp > deadline) revert PermitExpired(deadline);
        if (spender == address(0)) revert ZeroAddress();
        bytes32 structHash = keccak256(abi.encode(_PERMIT_TYPEHASH, owner_, spender, value, nonces[owner_], deadline));
        address signer = _recover(keccak256(abi.encodePacked("\x19\x01", DOMAIN_SEPARATOR(), structHash)), v, r, s);
        if (signer != owner_) revert InvalidSignature();
        nonces[owner_] += 1;
        allowance[owner_][spender] = value;
        emit Approval(owner_, spender, value);
    }

    // ----------------------------------------------------------------- owner

    function pause() external onlyOwner {
        paused = true;
        emit Paused(msg.sender);
    }

    function unpause() external onlyOwner {
        paused = false;
        emit Unpaused(msg.sender);
    }

    /// @notice Step 1 of ownership transfer; the new owner must accept.
    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress();
        pendingOwner = newOwner;
        emit OwnershipTransferStarted(owner, newOwner);
    }

    /// @notice Step 2: the pending owner accepts. Prevents bricking the
    ///         contract by transferring to a wrong/uncontrolled address.
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotPendingOwner();
        address previousOwner = owner;
        owner = msg.sender;
        pendingOwner = address(0);
        emit OwnershipTransferred(previousOwner, msg.sender);
    }

    /// @notice Permanently give up the pause power. Irreversible.
    function renounceOwnership() external onlyOwner {
        address previousOwner = owner;
        owner = address(0);
        pendingOwner = address(0);
        emit OwnershipTransferred(previousOwner, address(0));
    }

    // -------------------------------------------------------------- internal

    function _transfer(address from, address to, uint256 value) internal {
        if (to == address(0)) revert ZeroAddress();
        uint256 fromBalance = balanceOf[from];
        if (fromBalance < value) revert InsufficientBalance(from, fromBalance, value);
        unchecked {
            balanceOf[from] = fromBalance - value;
            balanceOf[to] += value;
        }
        emit Transfer(from, to, value);
        _afterTokenTransfer(from, to, value);
    }

    function _burn(address account, uint256 value) internal {
        uint256 accountBalance = balanceOf[account];
        if (accountBalance < value) revert InsufficientBalance(account, accountBalance, value);
        unchecked {
            balanceOf[account] = accountBalance - value;
            totalSupply -= value;
        }
        emit Transfer(account, address(0), value);
        _afterTokenTransfer(account, address(0), value);
    }

    function _spendAllowance(address owner_, address spender, uint256 value) internal {
        uint256 current = allowance[owner_][spender];
        if (current != type(uint256).max) {
            if (current < value) revert InsufficientAllowance(spender, current, value);
            unchecked {
                allowance[owner_][spender] = current - value;
            }
        }
    }

    function _useNonce(address account) internal returns (uint256 nonce) {
        nonce = nonces[account];
        nonces[account] = nonce + 1;
    }

    function _recover(bytes32 digest, uint8 v, bytes32 r, bytes32 s) internal pure returns (address) {
        if (uint256(s) > _SECP256K1N_HALF || (v != 27 && v != 28)) revert InvalidSignature();
        address signer = ecrecover(digest, v, r, s);
        if (signer == address(0)) revert InvalidSignature();
        return signer;
    }

    /// @dev Hook for GAT vote checkpoints. No-op for DINO/CROC.
    function _afterTokenTransfer(address from, address to, uint256 value) internal virtual {}
}
