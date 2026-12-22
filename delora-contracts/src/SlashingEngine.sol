// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable, Ownable2Step} from "@openzeppelin/contracts/access/Ownable2Step.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {RoundCoordinator} from "./RoundCoordinator.sol";
import {StakingVault} from "./StakingVault.sol";

/// @title SlashingEngine
/// @notice Optimistic slashing (FR-10): the reporter proposes, flagged clients may appeal, the
///         arbiter decides, and anyone executes a report that survived its dispute window.
/// @dev Specification: docs/architecture/CONTRACTS.md. Not audited. The verdict is a statistical
///      judgement made off chain; this contract records and enforces it, it does not verify it.
contract SlashingEngine is Ownable2Step, ReentrancyGuard {
    enum ReportStatus {
        NONE,
        PROPOSED,
        APPEALED,
        EXECUTED,
        CANCELLED
    }

    struct AnomalyReport {
        bytes32 metricsHash;
        address reporter;
        ReportStatus status;
        uint256 disputeDeadline;
        uint256 appealDeadline;
        address[] maliciousNodes;
    }

    uint256 public constant MAX_WINDOW = 30 days;

    StakingVault public immutable vault;
    RoundCoordinator public immutable coordinator;
    /// @notice Time the arbiter has to resolve an appeal; after it the report can only be cancelled.
    uint256 public immutable appealWindow;

    address public authorizedReporter;
    address public arbiter;
    uint256 public disputeWindow;

    mapping(uint256 => AnomalyReport) private _reports;
    mapping(uint256 => mapping(address => bool)) public isFlagged;
    mapping(uint256 => mapping(address => bool)) public hasAppealed;
    mapping(bytes32 => bool) public usedMetricsHashes;

    event ReporterChanged(address indexed previous, address indexed current);
    event ArbiterChanged(address indexed previous, address indexed current);
    event DisputeWindowChanged(uint256 previous, uint256 current);
    event AnomalyReportProposed(
        uint256 indexed roundId,
        address indexed reporter,
        bytes32 metricsHash,
        uint256 disputeDeadline,
        address[] maliciousNodes
    );
    event AnomalyReportAppealed(
        uint256 indexed roundId, address indexed appellant, uint256 appealDeadline, string reason
    );
    event AppealResolved(uint256 indexed roundId, bool upheld);
    event ReportCancelled(uint256 indexed roundId);
    event SlashingFinalized(
        uint256 indexed roundId, uint256 slashedNodes, uint256 burned, uint256 redistributed
    );

    error InvalidParameter();
    error RolesMustDiffer();
    error OnlyAuthorizedReporter();
    error OnlyArbiter();
    error EmptyReport();
    error InvalidMetricsHash();
    error DuplicateNode(address node);
    error ParticipantNotRevealed(address node);
    error InvalidReportStatus(ReportStatus status);
    error DisputeWindowStillActive(uint256 deadline);
    error DisputeWindowClosed();
    error AppealWindowStillActive(uint256 deadline);
    error AppealWindowClosed();
    error NotFlaggedInReport();
    error AlreadyAppealed();

    constructor(
        address vault_,
        address coordinator_,
        address reporter_,
        address arbiter_,
        address initialOwner,
        uint256 disputeWindow_,
        uint256 appealWindow_
    ) Ownable(initialOwner) {
        if (vault_ == address(0) || coordinator_ == address(0)) {
            revert InvalidParameter();
        }
        _checkWindow(appealWindow_);
        vault = StakingVault(vault_);
        coordinator = RoundCoordinator(coordinator_);
        appealWindow = appealWindow_;
        _setRoles(reporter_, arbiter_);
        _setDisputeWindow(disputeWindow_);
    }

    // ------------------------------------------------------------------ owner (timelock)

    function setAuthorizedReporter(address newReporter) external onlyOwner {
        _setRoles(newReporter, arbiter);
    }

    function setArbiter(address newArbiter) external onlyOwner {
        _setRoles(authorizedReporter, newArbiter);
    }

    /// @notice Applies to reports proposed from now on.
    function setDisputeWindow(uint256 newWindow) external onlyOwner {
        _setDisputeWindow(newWindow);
    }

    // ------------------------------------------------------------------ report

    /// @notice Accuses clients that revealed in the round. Opens the dispute window.
    /// @param metricsHash keccak256 of the canonical verdict table (ADR-020 A3).
    function proposeAnomalyReport(
        uint256 roundId,
        bytes32 metricsHash,
        address[] calldata maliciousNodes,
        string calldata aggregatedModelCID
    ) external {
        if (msg.sender != authorizedReporter) {
            revert OnlyAuthorizedReporter();
        }
        AnomalyReport storage rep = _reports[roundId];
        if (rep.status != ReportStatus.NONE) revert InvalidReportStatus(rep.status);
        if (metricsHash == bytes32(0) || usedMetricsHashes[metricsHash]) {
            revert InvalidMetricsHash();
        }
        if (maliciousNodes.length == 0) revert EmptyReport();

        // Distinct revealed participants only, so the loop is bounded by the participant cap.
        for (uint256 i = 0; i < maliciousNodes.length; ++i) {
            address node = maliciousNodes[i];
            if (isFlagged[roundId][node]) revert DuplicateNode(node);
            if (!_revealed(roundId, node)) revert ParticipantNotRevealed(node);
            isFlagged[roundId][node] = true;
        }

        uint256 deadline = block.timestamp + disputeWindow;
        usedMetricsHashes[metricsHash] = true;
        rep.metricsHash = metricsHash;
        rep.reporter = msg.sender;
        rep.status = ReportStatus.PROPOSED;
        rep.disputeDeadline = deadline;
        rep.maliciousNodes = maliciousNodes;
        emit AnomalyReportProposed(roundId, msg.sender, metricsHash, deadline, maliciousNodes);

        coordinator.beginVerification(roundId, aggregatedModelCID);
    }

    /// @notice A flagged client disputes the report, once, inside the dispute window. While an
    ///         appeal is open, other flagged clients may join it.
    function appealAnomalyReport(uint256 roundId, string calldata reason) external {
        AnomalyReport storage rep = _reports[roundId];
        if (rep.status != ReportStatus.PROPOSED && rep.status != ReportStatus.APPEALED) {
            revert InvalidReportStatus(rep.status);
        }
        if (block.timestamp > rep.disputeDeadline) revert DisputeWindowClosed();
        if (!isFlagged[roundId][msg.sender]) revert NotFlaggedInReport();
        if (hasAppealed[roundId][msg.sender]) revert AlreadyAppealed();

        hasAppealed[roundId][msg.sender] = true;
        if (rep.status == ReportStatus.PROPOSED) {
            rep.status = ReportStatus.APPEALED;
            rep.appealDeadline = block.timestamp + appealWindow;
        }
        emit AnomalyReportAppealed(roundId, msg.sender, rep.appealDeadline, reason);
    }

    /// @notice The arbiter upholds the appeal (the report is cancelled) or rejects it.
    function resolveAppeal(uint256 roundId, bool upheld) external {
        if (msg.sender != arbiter) revert OnlyArbiter();
        AnomalyReport storage rep = _reports[roundId];
        if (rep.status != ReportStatus.APPEALED) revert InvalidReportStatus(rep.status);
        if (block.timestamp > rep.appealDeadline) revert AppealWindowClosed();

        emit AppealResolved(roundId, upheld);
        if (upheld) {
            _cancel(roundId);
        } else {
            rep.status = ReportStatus.PROPOSED;
        }
    }

    /// @notice Cancels a report whose appeal the arbiter did not resolve in time (safety over
    ///         liveness, ADR-020 B5). Anyone may call it.
    function cancelUnresolvedAppeal(uint256 roundId) external {
        AnomalyReport storage rep = _reports[roundId];
        if (rep.status != ReportStatus.APPEALED) revert InvalidReportStatus(rep.status);
        if (block.timestamp <= rep.appealDeadline) {
            revert AppealWindowStillActive(rep.appealDeadline);
        }
        _cancel(roundId);
    }

    /// @notice Executes a report after its dispute window. Anyone may call it.
    function finalizeAndExecuteSlash(uint256 roundId) external nonReentrant {
        AnomalyReport storage rep = _reports[roundId];
        if (rep.status != ReportStatus.PROPOSED) revert InvalidReportStatus(rep.status);
        if (block.timestamp <= rep.disputeDeadline) {
            revert DisputeWindowStillActive(rep.disputeDeadline);
        }
        rep.status = ReportStatus.EXECUTED;

        address[] memory attackers = rep.maliciousNodes;
        address[] memory honest = _honestSet(roundId);
        coordinator.completeVerification(roundId, attackers);
        (uint256 burned, uint256 redistributed) = vault.settleSlash(roundId, attackers, honest);
        emit SlashingFinalized(roundId, attackers.length, burned, redistributed);
    }

    // ------------------------------------------------------------------ views

    function getReportStatus(uint256 roundId) external view returns (ReportStatus) {
        return _reports[roundId].status;
    }

    function getReport(uint256 roundId) external view returns (AnomalyReport memory) {
        return _reports[roundId];
    }

    // ------------------------------------------------------------------ internal

    /// @dev Revealed, not flagged and not slashed through another round: a slashed address could
    ///      never withdraw its share.
    function _honestSet(uint256 roundId) private view returns (address[] memory honest) {
        address[] memory all = coordinator.getRoundParticipants(roundId);
        honest = new address[](all.length);
        uint256 n = 0;
        for (uint256 i = 0; i < all.length; ++i) {
            address node = all[i];
            if (isFlagged[roundId][node] || !_revealed(roundId, node)) continue;
            if (vault.isSlashedAndBlacklisted(node)) continue;
            honest[n++] = node;
        }
        assembly ("memory-safe") {
            mstore(honest, n) // shrink to the n entries written
        }
    }

    function _revealed(uint256 roundId, address node) private view returns (bool) {
        return coordinator.getParticipantStatus(roundId, node)
            == RoundCoordinator.ParticipantStatus.REVEALED;
    }

    function _cancel(uint256 roundId) private {
        _reports[roundId].status = ReportStatus.CANCELLED;
        emit ReportCancelled(roundId);
        coordinator.completeVerification(roundId, new address[](0));
    }

    function _setRoles(address newReporter, address newArbiter) private {
        if (newReporter == address(0) || newArbiter == address(0)) revert InvalidParameter();
        if (newReporter == newArbiter || newReporter == owner() || newArbiter == owner()) {
            revert RolesMustDiffer();
        }
        if (newReporter != authorizedReporter) {
            emit ReporterChanged(authorizedReporter, newReporter);
            authorizedReporter = newReporter;
        }
        if (newArbiter != arbiter) {
            emit ArbiterChanged(arbiter, newArbiter);
            arbiter = newArbiter;
        }
    }

    function _setDisputeWindow(uint256 newWindow) private {
        _checkWindow(newWindow);
        emit DisputeWindowChanged(disputeWindow, newWindow);
        disputeWindow = newWindow;
    }

    function _checkWindow(uint256 window) private pure {
        if (window == 0 || window > MAX_WINDOW) revert InvalidParameter();
    }
}
