// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import "@openzeppelin/contracts/access/Ownable2Step.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

contract StakingVault is Ownable2Step, ReentrancyGuard {
    using SafeERC20 for IERC20;

    IERC20 public immutable stakingToken;
    address public roundCoordinator;
    address public slashingEngine;

    uint256 public minimumStake;
    uint256 public totalActiveStaked;
    address public constant BURN_ADDRESS = 0x000000000000000000000000000000000000dEaD;

    mapping(address => uint256) public stakedBalances;
    mapping(address => uint256) public lockedUntilRound;
    mapping(address => uint256) public timeoutCount;
    mapping(address => bool) public isSlashedAndBlacklisted;

    event StakeDeposited(address indexed node, uint256 amount, uint256 newBalance);
    event StakeWithdrawn(address indexed node, uint256 amount, uint256 remainingBalance);
    event RoundStakeLocked(address indexed node, uint256 indexed roundId);
    event MissingRevealCooldownApplied(address indexed node, uint256 unlockedAtRound, uint256 totalTimeouts);
    event PoisoningStakeSlashed(
        address indexed attacker,
        uint256 totalConfiscated,
        uint256 burnedAmount,
        uint256 redistributedAmount,
        uint256 dustBurned
    );

    error UnauthorizedCaller();
    error BlacklistedNode();
    error InsufficientStakeBalance(uint256 available, uint256 required);
    error StakeStillLocked(uint256 currentRound, uint256 lockedUntil);
    error ZeroAmount();

    modifier onlyCoordinator() {
        if (msg.sender != roundCoordinator) revert UnauthorizedCaller();
        _;
    }

    modifier onlySlashingEngine() {
        if (msg.sender != slashingEngine) revert UnauthorizedCaller();
        _;
    }

    constructor(address _stakingToken, uint256 _minimumStake) Ownable(msg.sender) {
        require(_stakingToken != address(0), "Invalid token");
        stakingToken = IERC20(_stakingToken);
        minimumStake = _minimumStake;
    }

    function configureContracts(address _coordinator, address _slashingEngine) external onlyOwner {
        require(_coordinator != address(0) && _slashingEngine != address(0), "Zero address");
        roundCoordinator = _coordinator;
        slashingEngine = _slashingEngine;
    }

    function depositStake(uint256 amount) external nonReentrant {
        if (isSlashedAndBlacklisted[msg.sender]) revert BlacklistedNode();
        if (amount == 0) revert ZeroAmount();

        stakedBalances[msg.sender] += amount;
        totalActiveStaked += amount;
        stakingToken.safeTransferFrom(msg.sender, address(this), amount);

        emit StakeDeposited(msg.sender, amount, stakedBalances[msg.sender]);
    }

    function lockStakeForRound(address node, uint256 roundId) external onlyCoordinator {
        if (isSlashedAndBlacklisted[node]) revert BlacklistedNode();
        if (stakedBalances[node] < minimumStake) {
            revert InsufficientStakeBalance(stakedBalances[node], minimumStake);
        }
        if (roundId > lockedUntilRound[node]) {
            lockedUntilRound[node] = roundId;
        }
        emit RoundStakeLocked(node, roundId);
    }

    /**
     * @notice Improvement 2: Applies a non-slashing cooldown lock when a node commits
     *         but fails to reveal before the deadline (network dropout / timeout).
     */
    function applyMissingRevealCooldown(
        address node,
        uint256 unlockAtRound
    ) external onlyCoordinator {
        timeoutCount[node] += 1;
        if (unlockAtRound > lockedUntilRound[node]) {
            lockedUntilRound[node] = unlockAtRound;
        }
        emit MissingRevealCooldownApplied(node, lockedUntilRound[node], timeoutCount[node]);
    }

    /**
     * @notice Improvement 4: Confiscates 100% of a confirmed malicious node's stake,
     *         burning 50% + integer division dust to BURN_ADDRESS and redistributing
     *         50% evenly across verified honest nodes with zero stranded wei.
     */
    function executeSlash(
        address attacker,
        address[] calldata honestNodes
    ) external onlySlashingEngine nonReentrant returns (uint256 finalBurned, uint256 totalRedistributed) {
        uint256 fullStake = stakedBalances[attacker];
        if (fullStake == 0) {
            return (0, 0);
        }

        stakedBalances[attacker] = 0;
        isSlashedAndBlacklisted[attacker] = true;

        uint256 baseBurn = fullStake / 2;
        uint256 rewardPool = fullStake - baseBurn;
        uint256 dustRemainder = 0;

        uint256 honestCount = honestNodes.length;
        if (honestCount > 0 && rewardPool > 0) {
            uint256 rewardPerNode = rewardPool / honestCount;
            totalRedistributed = rewardPerNode * honestCount;
            dustRemainder = rewardPool - totalRedistributed;

            if (rewardPerNode > 0) {
                for (uint256 i = 0; i < honestCount; i++) {
                    stakedBalances[honestNodes[i]] += rewardPerNode;
                }
            }
        } else {
            dustRemainder = rewardPool;
            totalRedistributed = 0;
        }

        finalBurned = baseBurn + dustRemainder;

        // Only burned tokens leave the vault; redistributed tokens stay in totalActiveStaked
        totalActiveStaked -= finalBurned;
        stakingToken.safeTransfer(BURN_ADDRESS, finalBurned);

        emit PoisoningStakeSlashed(
            attacker,
            fullStake,
            finalBurned,
            totalRedistributed,
            dustRemainder
        );
    }

    function withdrawStake(uint256 amount, uint256 currentRoundId) external nonReentrant {
        if (isSlashedAndBlacklisted[msg.sender]) revert BlacklistedNode();
        if (amount == 0) revert ZeroAmount();
        if (currentRoundId <= lockedUntilRound[msg.sender]) {
            revert StakeStillLocked(currentRoundId, lockedUntilRound[msg.sender]);
        }
        if (stakedBalances[msg.sender] < amount) {
            revert InsufficientStakeBalance(stakedBalances[msg.sender], amount);
        }

        stakedBalances[msg.sender] -= amount;
        totalActiveStaked -= amount;
        stakingToken.safeTransfer(msg.sender, amount);

        emit StakeWithdrawn(msg.sender, amount, stakedBalances[msg.sender]);
    }
}
