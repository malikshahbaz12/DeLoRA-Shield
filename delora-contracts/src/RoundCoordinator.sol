// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable, Ownable2Step} from "@openzeppelin/contracts/access/Ownable2Step.sol";
import {IRoundStatus, StakingVault} from "./StakingVault.sol";

/// @title RoundCoordinator
/// @notice Rounds with commit-reveal of artifact hashes (FR-9).
/// @dev Specification: docs/architecture/CONTRACTS.md. Not audited.
contract RoundCoordinator is Ownable2Step, IRoundStatus {
    enum RoundPhase {
        UNINITIALIZED,
        COMMIT,
        REVEAL,
        VERIFYING,
        FINALIZED
    }
    enum ParticipantStatus {
        NONE,
        COMMITTED,
        REVEALED,
        EXPIRED_UNREVEALED,
        SLASHED
    }

    struct RoundInfo {
        uint256 commitDeadline;
        uint256 revealDeadline;
        uint256 reportDeadline;
        RoundPhase phase;
        string modelVersion;
        string aggregatedModelCID;
    }

    struct Submission {
        bytes32 commitmentHash;
        bytes32 payloadHash;
        ParticipantStatus status;
    }

    /// @notice Upper limit for `maxParticipants`; keeps a slash well inside a block.
    uint256 public constant PARTICIPANT_LIMIT = 256;
    /// @notice Upper limit for every phase, so stake is never locked without end.
    uint256 public constant MAX_WINDOW = 30 days;

    StakingVault public immutable vault;
    uint256 public immutable maxParticipants;
    uint256 public immutable reportWindow;

    address public slashingEngine;
    uint256 public currentRoundId;

    mapping(uint256 => RoundInfo) public rounds;
    mapping(uint256 => mapping(address => Submission)) public submissions;
    mapping(uint256 => address[]) private _participants;

    event SlashingEngineSet(address indexed slashingEngine);
    event RoundCreated(
        uint256 indexed roundId, string modelVersion, uint256 commitDeadline, uint256 revealDeadline
    );
    event CommitmentRecorded(
        uint256 indexed roundId, address indexed client, bytes32 commitmentHash
    );
    event UpdateRevealed(
        uint256 indexed roundId, address indexed client, bytes32 payloadHash, string artifactURI
    );
    event MissingRevealMarked(uint256 indexed roundId, address indexed client);
    event RoundFinalized(uint256 indexed roundId, string aggregatedModelCID);

    error InvalidParameter();
    error AlreadyConfigured();
    error InvalidRoundPhase();
    error WindowExpired();
    error WindowStillOpen();
    error RoundFull();
    error ZeroHash();
    error InvalidParticipantStatus(ParticipantStatus status);
    error CommitmentMismatch(bytes32 expectedHash, bytes32 computedHash);
    error Unauthorized();

    modifier onlySlashingEngine() {
        if (msg.sender != slashingEngine) revert Unauthorized();
        _;
    }

    constructor(address vault_, uint256 maxParticipants_, uint256 reportWindow_)
        Ownable(msg.sender)
    {
        if (vault_ == address(0)) revert InvalidParameter();
        if (maxParticipants_ < 2 || maxParticipants_ > PARTICIPANT_LIMIT) {
            revert InvalidParameter();
        }
        if (reportWindow_ == 0 || reportWindow_ > MAX_WINDOW) revert InvalidParameter();
        vault = StakingVault(vault_);
        maxParticipants = maxParticipants_;
        reportWindow = reportWindow_;
    }

    /// @notice Links the slashing engine. Works once.
    function setSlashingEngine(address engine) external onlyOwner {
        if (slashingEngine != address(0)) revert AlreadyConfigured();
        if (engine == address(0)) revert InvalidParameter();
        slashingEngine = engine;
        emit SlashingEngineSet(engine);
    }

    // ------------------------------------------------------------------ operator

    function startNewRound(
        string calldata modelVersion,
        uint256 commitSeconds,
        uint256 revealSeconds
    ) external onlyOwner returns (uint256 roundId) {
        if (bytes(modelVersion).length == 0) revert InvalidParameter();
        if (commitSeconds == 0 || commitSeconds > MAX_WINDOW) revert InvalidParameter();
        if (revealSeconds == 0 || revealSeconds > MAX_WINDOW) revert InvalidParameter();

        roundId = ++currentRoundId;
        RoundInfo storage r = rounds[roundId];
        r.commitDeadline = block.timestamp + commitSeconds;
        r.revealDeadline = r.commitDeadline + revealSeconds;
        r.reportDeadline = r.revealDeadline + reportWindow;
        r.phase = RoundPhase.COMMIT;
        r.modelVersion = modelVersion;
        emit RoundCreated(roundId, modelVersion, r.commitDeadline, r.revealDeadline);
    }

    /// @notice Finalises a round without attackers. A round with a report is finalised by it.
    function finalizeRound(uint256 roundId, string calldata aggregatedModelCID) external onlyOwner {
        _requireAwaitingSettlement(roundId);
        rounds[roundId].aggregatedModelCID = aggregatedModelCID;
        _finalize(roundId);
    }

    // ------------------------------------------------------------------ clients

    /// @notice The commitment of `client` in `roundId`, on this chain only.
    function computeExpectedCommitment(
        address client,
        uint256 roundId,
        bytes32 payloadHash,
        bytes32 salt
    ) public view returns (bytes32) {
        return keccak256(abi.encode(roundId, client, block.chainid, payloadHash, salt));
    }

    function submitCommitment(uint256 roundId, bytes32 commitmentHash) external {
        RoundInfo storage r = rounds[roundId];
        if (r.phase != RoundPhase.COMMIT) revert InvalidRoundPhase();
        if (block.timestamp > r.commitDeadline) revert WindowExpired();
        if (commitmentHash == bytes32(0)) revert ZeroHash();
        Submission storage sub = submissions[roundId][msg.sender];
        if (sub.status != ParticipantStatus.NONE) revert InvalidParticipantStatus(sub.status);
        if (_participants[roundId].length >= maxParticipants) revert RoundFull();

        sub.commitmentHash = commitmentHash;
        sub.status = ParticipantStatus.COMMITTED;
        _participants[roundId].push(msg.sender);
        emit CommitmentRecorded(roundId, msg.sender, commitmentHash);

        vault.lockStakeForRound(msg.sender, roundId);
    }

    function revealUpdate(
        uint256 roundId,
        bytes32 payloadHash,
        bytes32 salt,
        string calldata artifactURI
    ) external {
        RoundInfo storage r = rounds[roundId];
        if (r.phase != RoundPhase.COMMIT && r.phase != RoundPhase.REVEAL) {
            revert InvalidRoundPhase();
        }
        if (block.timestamp <= r.commitDeadline) revert WindowStillOpen();
        if (block.timestamp > r.revealDeadline) revert WindowExpired();
        if (payloadHash == bytes32(0)) revert ZeroHash();
        Submission storage sub = submissions[roundId][msg.sender];
        if (sub.status != ParticipantStatus.COMMITTED) revert InvalidParticipantStatus(sub.status);
        bytes32 computed = computeExpectedCommitment(msg.sender, roundId, payloadHash, salt);
        if (computed != sub.commitmentHash) {
            revert CommitmentMismatch(sub.commitmentHash, computed);
        }

        r.phase = RoundPhase.REVEAL;
        sub.payloadHash = payloadHash;
        sub.status = ParticipantStatus.REVEALED;
        emit UpdateRevealed(roundId, msg.sender, payloadHash, artifactURI);
    }

    /// @notice Marks a client that committed and did not reveal. Anyone may call it.
    function markUnrevealedTimeout(uint256 roundId, address participant) external {
        RoundInfo storage r = rounds[roundId];
        Submission storage sub = submissions[roundId][participant];
        if (sub.status != ParticipantStatus.COMMITTED) revert InvalidParticipantStatus(sub.status);
        if (block.timestamp <= r.revealDeadline) revert WindowStillOpen();

        sub.status = ParticipantStatus.EXPIRED_UNREVEALED;
        emit MissingRevealMarked(roundId, participant);

        vault.applyMissingRevealCooldown(participant, r.revealDeadline);
    }

    // ------------------------------------------------------------------ slashing engine

    /// @notice A report was proposed: the round waits for it.
    function beginVerification(uint256 roundId, string calldata aggregatedModelCID)
        external
        onlySlashingEngine
    {
        _requireAwaitingSettlement(roundId);
        if (block.timestamp > rounds[roundId].reportDeadline) revert WindowExpired();
        rounds[roundId].phase = RoundPhase.VERIFYING;
        rounds[roundId].aggregatedModelCID = aggregatedModelCID;
    }

    /// @notice The report was executed (`attackers`) or cancelled (empty list).
    function completeVerification(uint256 roundId, address[] calldata attackers)
        external
        onlySlashingEngine
    {
        if (rounds[roundId].phase != RoundPhase.VERIFYING) revert InvalidRoundPhase();
        for (uint256 i = 0; i < attackers.length; ++i) {
            submissions[roundId][attackers[i]].status = ParticipantStatus.SLASHED;
        }
        _finalize(roundId);
    }

    // ------------------------------------------------------------------ views

    /// @notice True when no slash can come from this round any more; the vault then frees stake.
    function isSettled(uint256 roundId) external view returns (bool) {
        RoundInfo storage r = rounds[roundId];
        if (r.phase == RoundPhase.FINALIZED) return true;
        if (r.phase == RoundPhase.COMMIT || r.phase == RoundPhase.REVEAL) {
            return block.timestamp > r.reportDeadline;
        }
        return false;
    }

    function getParticipantStatus(uint256 roundId, address participant)
        external
        view
        returns (ParticipantStatus)
    {
        return submissions[roundId][participant].status;
    }

    function getRoundParticipants(uint256 roundId) external view returns (address[] memory) {
        return _participants[roundId];
    }

    // ------------------------------------------------------------------ internal

    function _requireAwaitingSettlement(uint256 roundId) private view {
        RoundInfo storage r = rounds[roundId];
        if (r.phase != RoundPhase.COMMIT && r.phase != RoundPhase.REVEAL) {
            revert InvalidRoundPhase();
        }
        if (block.timestamp <= r.revealDeadline) revert WindowStillOpen();
    }

    function _finalize(uint256 roundId) private {
        rounds[roundId].phase = RoundPhase.FINALIZED;
        emit RoundFinalized(roundId, rounds[roundId].aggregatedModelCID);
    }
}
