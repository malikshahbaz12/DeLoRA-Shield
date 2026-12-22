// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable, Ownable2Step} from "@openzeppelin/contracts/access/Ownable2Step.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

/// @notice What the vault asks the coordinator about a round.
interface IRoundStatus {
    function isSettled(uint256 roundId) external view returns (bool);
}

/// @title StakingVault
/// @notice Holds client stake, locks it while a round the client joined is unsettled, and settles
///         slashes: 100% confiscated, half burned, half credited to the honest set (FR-10).
/// @dev Specification: docs/architecture/CONTRACTS.md. Not audited. The staking token must be a
///      plain ERC-20 (no transfer fee, no rebasing).
contract StakingVault is Ownable2Step, ReentrancyGuard {
    using SafeERC20 for IERC20;

    address public constant BURN_ADDRESS = 0x000000000000000000000000000000000000dEaD;
    /// @notice Most unsettled rounds one client may have; bounds the lock loop.
    uint256 public constant MAX_OPEN_ROUNDS = 8;
    /// @notice How long after a round's reveal deadline a missing reveal holds the stake.
    uint256 public constant MISSING_REVEAL_COOLDOWN = 1 days;

    IERC20 public immutable stakingToken;
    uint256 public immutable minimumStake;

    address public roundCoordinator;
    address public slashingEngine;

    /// @notice Sum of all staked balances.
    uint256 public totalActiveStaked;
    mapping(address => uint256) public stakedBalances;
    mapping(address => uint256) public cooldownUntil;
    mapping(address => uint256) public timeoutCount;
    mapping(address => bool) public isSlashedAndBlacklisted;
    mapping(address => uint256[]) private _openRounds;

    event ContractsConfigured(address indexed coordinator, address indexed slashingEngine);
    event StakeDeposited(address indexed node, uint256 amount, uint256 newBalance);
    event StakeWithdrawn(address indexed node, uint256 amount, uint256 remainingBalance);
    event RoundStakeLocked(address indexed node, uint256 indexed roundId);
    event MissingRevealCooldownApplied(address indexed node, uint256 until, uint256 totalTimeouts);
    event StakeSlashed(uint256 indexed roundId, address indexed attacker, uint256 confiscated);
    event RewardCredited(uint256 indexed roundId, address indexed node, uint256 amount);
    event SlashSettled(
        uint256 indexed roundId, uint256 confiscated, uint256 burned, uint256 redistributed
    );

    error UnauthorizedCaller();
    error ZeroAddress();
    error AlreadyConfigured();
    error BlacklistedNode();
    error InsufficientStakeBalance(uint256 available, uint256 required);
    error StakeLockedInRound(uint256 roundId);
    error StakeInCooldown(uint256 until);
    error TooManyOpenRounds();
    error ZeroAmount();

    modifier onlyCoordinator() {
        if (msg.sender != roundCoordinator) revert UnauthorizedCaller();
        _;
    }

    modifier onlySlashingEngine() {
        if (msg.sender != slashingEngine) revert UnauthorizedCaller();
        _;
    }

    constructor(address stakingToken_, uint256 minimumStake_) Ownable(msg.sender) {
        if (stakingToken_ == address(0)) revert ZeroAddress();
        if (minimumStake_ == 0) revert ZeroAmount();
        stakingToken = IERC20(stakingToken_);
        minimumStake = minimumStake_;
    }

    /// @notice Links the other two contracts. Works once: no owner can redirect slashing later.
    function configureContracts(address coordinator, address engine) external onlyOwner {
        if (roundCoordinator != address(0)) revert AlreadyConfigured();
        if (coordinator == address(0) || engine == address(0)) revert ZeroAddress();
        roundCoordinator = coordinator;
        slashingEngine = engine;
        emit ContractsConfigured(coordinator, engine);
    }

    function depositStake(uint256 amount) external nonReentrant {
        if (isSlashedAndBlacklisted[msg.sender]) revert BlacklistedNode();
        if (amount == 0) revert ZeroAmount();

        uint256 balance = stakedBalances[msg.sender] + amount;
        stakedBalances[msg.sender] = balance;
        totalActiveStaked += amount;
        emit StakeDeposited(msg.sender, amount, balance);

        stakingToken.safeTransferFrom(msg.sender, address(this), amount);
    }

    /// @notice Withdraws stake that no unsettled round and no cooldown holds.
    function withdrawStake(uint256 amount) external nonReentrant {
        if (isSlashedAndBlacklisted[msg.sender]) revert BlacklistedNode();
        if (amount == 0) revert ZeroAmount();
        if (block.timestamp <= cooldownUntil[msg.sender]) {
            revert StakeInCooldown(cooldownUntil[msg.sender]);
        }
        _dropSettledRounds(msg.sender);
        uint256[] storage open = _openRounds[msg.sender];
        if (open.length != 0) revert StakeLockedInRound(open[0]);

        uint256 balance = stakedBalances[msg.sender];
        if (balance < amount) revert InsufficientStakeBalance(balance, amount);
        balance -= amount;
        stakedBalances[msg.sender] = balance;
        totalActiveStaked -= amount;
        emit StakeWithdrawn(msg.sender, amount, balance);

        stakingToken.safeTransfer(msg.sender, amount);
    }

    /// @notice Rounds that may still hold the client's stake (settled ones are dropped lazily).
    function openRounds(address node) external view returns (uint256[] memory) {
        return _openRounds[node];
    }

    // ------------------------------------------------------------------ coordinator

    function lockStakeForRound(address node, uint256 roundId) external onlyCoordinator {
        if (isSlashedAndBlacklisted[node]) revert BlacklistedNode();
        if (stakedBalances[node] < minimumStake) {
            revert InsufficientStakeBalance(stakedBalances[node], minimumStake);
        }
        _dropSettledRounds(node);
        if (_openRounds[node].length >= MAX_OPEN_ROUNDS) revert TooManyOpenRounds();
        _openRounds[node].push(roundId);
        emit RoundStakeLocked(node, roundId);
    }

    /// @notice Holds the stake of a client that committed and did not reveal. Never a slash.
    /// @dev Counted from the reveal deadline, so marking it late does not lengthen the hold.
    function applyMissingRevealCooldown(address node, uint256 revealDeadline)
        external
        onlyCoordinator
    {
        timeoutCount[node] += 1;
        uint256 until = revealDeadline + MISSING_REVEAL_COOLDOWN;
        if (until > cooldownUntil[node]) cooldownUntil[node] = until;
        emit MissingRevealCooldownApplied(node, cooldownUntil[node], timeoutCount[node]);
    }

    // ------------------------------------------------------------------ slashing engine

    /// @notice Confiscates the whole stake of every attacker into one pool, burns half and credits
    ///         the rest to `honest` in equal parts. The rounding remainder is burned.
    /// @dev Both lists are bounded by the coordinator's participant cap. The engine guarantees that
    ///      they are disjoint and that `honest` holds no slashed address.
    function settleSlash(uint256 roundId, address[] calldata attackers, address[] calldata honest)
        external
        onlySlashingEngine
        nonReentrant
        returns (uint256 burned, uint256 redistributed)
    {
        uint256 confiscated = 0;
        for (uint256 i = 0; i < attackers.length; ++i) {
            address attacker = attackers[i];
            uint256 stake = stakedBalances[attacker];
            stakedBalances[attacker] = 0;
            isSlashedAndBlacklisted[attacker] = true;
            confiscated += stake;
            emit StakeSlashed(roundId, attacker, stake);
        }

        if (honest.length != 0) {
            uint256 share = (confiscated - confiscated / 2) / honest.length;
            // The remainder of the division is burned below, so nothing is lost.
            // slither-disable-next-line divide-before-multiply
            redistributed = share * honest.length;
            if (share != 0) {
                for (uint256 i = 0; i < honest.length; ++i) {
                    stakedBalances[honest[i]] += share;
                    emit RewardCredited(roundId, honest[i], share);
                }
            }
        }
        burned = confiscated - redistributed;
        totalActiveStaked -= burned;
        emit SlashSettled(roundId, confiscated, burned, redistributed);

        if (burned != 0) stakingToken.safeTransfer(BURN_ADDRESS, burned);
    }

    // ------------------------------------------------------------------ internal

    /// @dev At most MAX_OPEN_ROUNDS iterations.
    function _dropSettledRounds(address node) private {
        uint256[] storage open = _openRounds[node];
        uint256 i = open.length;
        while (i != 0) {
            --i;
            if (IRoundStatus(roundCoordinator).isSettled(open[i])) {
                open[i] = open[open.length - 1];
                open.pop();
            }
        }
    }
}
