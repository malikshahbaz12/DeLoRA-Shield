// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/Ownable2Step.sol";
import "./StakingVault.sol";

contract RoundCoordinator is Ownable2Step {
    enum RoundPhase { UNINITIALIZED, COMMIT, REVEAL, VERIFYING, FINALIZED }
    enum ParticipantStatus { NONE, COMMITTED, REVEALED, EXPIRED_UNREVEALED, SLASHED }

    struct RoundInfo {
        uint256 roundId;
        string modelVersion;
        uint256 commitDeadline;
        uint256 revealDeadline;
        RoundPhase phase;
        string aggregatedModelCID;
    }

    struct Submission {
        bytes32 commitmentHash;
        bytes32 canonicalPayloadHash;
        bytes32 salt;
        string artifactURI;
        ParticipantStatus status;
    }

    StakingVault public immutable vault;
    address public slashingEngine;
    uint256 public currentRoundId;
    uint256 public missingRevealCooldownRounds = 2;

    mapping(uint256 => RoundInfo) public rounds;
    mapping(uint256 => mapping(address => Submission)) public submissions;
    mapping(uint256 => address[]) internal roundParticipants;

    event RoundCreated(
        uint256 indexed roundId,
        string modelVersion,
        uint256 commitDeadline,
        uint256 revealDeadline
    );
    event CommitmentRecorded(uint256 indexed roundId, address indexed client, bytes32 commitmentHash);
    event UpdateRevealed(
        uint256 indexed roundId,
        address indexed client,
        bytes32 canonicalPayloadHash,
        string artifactURI
    );
    event MissingRevealMarked(uint256 indexed roundId, address indexed client, uint256 cooldownUntilRound);
    event RoundFinalized(uint256 indexed roundId, string aggregatedModelCID);

    error InvalidRoundPhase();
    error WindowExpired();
    error WindowStillOpen();
    error DuplicateAction();
    error CommitmentMismatch(bytes32 expectedHash, bytes32 computedHash);
    error Unauthorized();

    constructor(address _vault) Ownable(msg.sender) {
        require(_vault != address(0), "Invalid vault");
        vault = StakingVault(_vault);
    }

    function setSlashingEngine(address _slashingEngine) external onlyOwner {
        require(_slashingEngine != address(0), "Invalid engine");
        slashingEngine = _slashingEngine;
    }

    function startNewRound(
        string calldata modelVersion,
        uint256 commitDurationSeconds,
        uint256 revealDurationSeconds
    ) external onlyOwner returns (uint256 roundId) {
        require(bytes(modelVersion).length > 0, "Empty modelVersion");
        require(commitDurationSeconds > 0 && revealDurationSeconds > 0, "Zero duration");

        currentRoundId += 1;
        roundId = currentRoundId;

        uint256 cDeadline = block.timestamp + commitDurationSeconds;
        uint256 rDeadline = cDeadline + revealDurationSeconds;

        rounds[roundId] = RoundInfo({
            roundId: roundId,
            modelVersion: modelVersion,
            commitDeadline: cDeadline,
            revealDeadline: rDeadline,
            phase: RoundPhase.COMMIT,
            aggregatedModelCID: ""
        });

        emit RoundCreated(roundId, modelVersion, cDeadline, rDeadline);
    }

    /**
     * @notice Improvement 1: Computes the context-bound commitment hash binding
     *         clientAddress, roundId, modelVersion, canonicalPayloadHash, and salt.
     */
    function computeExpectedCommitment(
        address clientAddress,
        uint256 roundId,
        string memory modelVersion,
        bytes32 canonicalPayloadHash,
        bytes32 salt
    ) public pure returns (bytes32) {
        return keccak256(
            abi.encodePacked(clientAddress, roundId, modelVersion, canonicalPayloadHash, salt)
        );
    }

    function submitCommitment(uint256 roundId, bytes32 commitmentHash) external {
        RoundInfo storage r = rounds[roundId];
        if (r.phase != RoundPhase.COMMIT) revert InvalidRoundPhase();
        if (block.timestamp > r.commitDeadline) revert WindowExpired();
        if (commitmentHash == bytes32(0)) revert("Zero hash");

        Submission storage sub = submissions[roundId][msg.sender];
        if (sub.status != ParticipantStatus.NONE) revert DuplicateAction();

        vault.lockStakeForRound(msg.sender, roundId);

        sub.commitmentHash = commitmentHash;
        sub.status = ParticipantStatus.COMMITTED;
        roundParticipants[roundId].push(msg.sender);

        emit CommitmentRecorded(roundId, msg.sender, commitmentHash);
    }

    function revealUpdate(
        uint256 roundId,
        bytes32 canonicalPayloadHash,
        bytes32 salt,
        string calldata artifactURI
    ) external {
        RoundInfo storage r = rounds[roundId];
        if (block.timestamp <= r.commitDeadline) revert WindowStillOpen();
        if (block.timestamp > r.revealDeadline) revert WindowExpired();

        if (r.phase == RoundPhase.COMMIT) {
            r.phase = RoundPhase.REVEAL;
        }
        if (r.phase != RoundPhase.REVEAL) revert InvalidRoundPhase();

        Submission storage sub = submissions[roundId][msg.sender];
        if (sub.status != ParticipantStatus.COMMITTED) revert DuplicateAction();

        bytes32 computed = computeExpectedCommitment(
            msg.sender,
            roundId,
            r.modelVersion,
            canonicalPayloadHash,
            salt
        );
        if (computed != sub.commitmentHash) {
            revert CommitmentMismatch(sub.commitmentHash, computed);
        }

        sub.canonicalPayloadHash = canonicalPayloadHash;
        sub.salt = salt;
        sub.artifactURI = artifactURI;
        sub.status = ParticipantStatus.REVEALED;

        emit UpdateRevealed(roundId, msg.sender, canonicalPayloadHash, artifactURI);
    }

    /**
     * @notice Improvement 2: Transitions unrevealed commitments to EXPIRED_UNREVEALED
     *         after revealDeadline passes, applying a cooldown lock instead of a poisoning slash.
     */
    function markUnrevealedTimeout(uint256 roundId, address participant) external {
        RoundInfo storage r = rounds[roundId];
        if (block.timestamp <= r.revealDeadline) revert WindowStillOpen();

        Submission storage sub = submissions[roundId][participant];
        if (sub.status != ParticipantStatus.COMMITTED) revert DuplicateAction();

        sub.status = ParticipantStatus.EXPIRED_UNREVEALED;
        uint256 unlockRound = roundId + missingRevealCooldownRounds;
        vault.applyMissingRevealCooldown(participant, unlockRound);

        emit MissingRevealMarked(roundId, participant, unlockRound);
    }

    function markParticipantSlashed(uint256 roundId, address participant) external {
        if (msg.sender != slashingEngine) revert Unauthorized();
        submissions[roundId][participant].status = ParticipantStatus.SLASHED;
    }

    function finalizeRound(uint256 roundId, string calldata aggregatedModelCID) external {
        if (msg.sender != slashingEngine && msg.sender != owner()) revert Unauthorized();
        RoundInfo storage r = rounds[roundId];
        if (block.timestamp <= r.revealDeadline) revert WindowStillOpen();

        r.phase = RoundPhase.FINALIZED;
        r.aggregatedModelCID = aggregatedModelCID;
        emit RoundFinalized(roundId, aggregatedModelCID);
    }

    function getParticipantStatus(uint256 roundId, address participant) external view returns (ParticipantStatus) {
        return submissions[roundId][participant].status;
    }

    function getRoundParticipants(uint256 roundId) external view returns (address[] memory) {
        return roundParticipants[roundId];
    }
}
