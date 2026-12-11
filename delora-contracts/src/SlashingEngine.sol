// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/Ownable2Step.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "./StakingVault.sol";
import "./RoundCoordinator.sol";

contract SlashingEngine is Ownable2Step, ReentrancyGuard {
    enum ReportStatus { NONE, PROPOSED, APPEALED, EXECUTED, CANCELLED }

    struct AnomalyReport {
        uint256 roundId;
        bytes32 reportMetricsHash;
        address reporter;
        uint256 proposedAt;
        uint256 disputeDeadline;
        address[] maliciousNodes;
        address[] honestNodes;
        ReportStatus status;
        string appealReason;
    }

    StakingVault public immutable vault;
    RoundCoordinator public immutable coordinator;

    address public authorizedReporter;
    uint256 public disputeWindowSeconds;

    mapping(uint256 => AnomalyReport) internal reports;
    mapping(bytes32 => bool) public usedReportHashes;

    event AnomalyReportProposed(
        uint256 indexed roundId,
        address indexed reporter,
        bytes32 reportMetricsHash,
        uint256 disputeDeadline,
        uint256 maliciousCount
    );
    event AnomalyReportAppealed(uint256 indexed roundId, address indexed appellant, string reason);
    event AppealResolved(uint256 indexed roundId, bool appealUpheld);
    event SlashingFinalized(
        uint256 indexed roundId,
        uint256 totalMaliciousSlashed,
        uint256 totalBurnedWei,
        uint256 totalRedistributedWei
    );

    error OnlyAuthorizedReporter();
    error DuplicateOrInvalidReport();
    error ParticipantNotRevealed(address node);
    error DisputeWindowStillActive(uint256 currentTimestamp, uint256 deadline);
    error DisputeWindowClosed();
    error ReportUnderAppeal();
    error NotFlaggedInReport();
    error InvalidReportStatus();

    modifier onlyAuthorizedReporter() {
        if (msg.sender != authorizedReporter) revert OnlyAuthorizedReporter();
        _;
    }

    constructor(
        address _vault,
        address _coordinator,
        address _authorizedReporter,
        uint256 _disputeWindowSeconds
    ) Ownable(msg.sender) {
        require(
            _vault != address(0) && _coordinator != address(0) && _authorizedReporter != address(0),
            "Zero address"
        );
        vault = StakingVault(_vault);
        coordinator = RoundCoordinator(_coordinator);
        authorizedReporter = _authorizedReporter;
        disputeWindowSeconds = _disputeWindowSeconds;
    }

    function setAuthorizedReporter(address _newReporter) external onlyOwner {
        require(_newReporter != address(0), "Zero address");
        authorizedReporter = _newReporter;
    }

    function setDisputeWindow(uint256 _seconds) external onlyOwner {
        disputeWindowSeconds = _seconds;
    }

    /**
     * @notice Improvement 3: Authorized off-chain reporter submits anomaly report,
     *         opening a dispute/appeal window before slashing can be executed.
     *         Ensures only nodes that actually REVEALED can be accused of poisoning.
     */
    function proposeAnomalyReport(
        uint256 roundId,
        bytes32 reportMetricsHash,
        address[] calldata maliciousNodes,
        address[] calldata honestNodes,
        string calldata aggregatedModelCID
    ) external onlyAuthorizedReporter {
        if (reports[roundId].status != ReportStatus.NONE) revert DuplicateOrInvalidReport();
        if (reportMetricsHash == bytes32(0) || usedReportHashes[reportMetricsHash]) {
            revert DuplicateOrInvalidReport();
        }
        if (maliciousNodes.length == 0) revert DuplicateOrInvalidReport();

        // Verify all flagged malicious nodes and honest nodes actually revealed in this round
        for (uint256 i = 0; i < maliciousNodes.length; i++) {
            if (
                coordinator.getParticipantStatus(roundId, maliciousNodes[i]) !=
                RoundCoordinator.ParticipantStatus.REVEALED
            ) {
                revert ParticipantNotRevealed(maliciousNodes[i]);
            }
        }
        for (uint256 j = 0; j < honestNodes.length; j++) {
            if (
                coordinator.getParticipantStatus(roundId, honestNodes[j]) !=
                RoundCoordinator.ParticipantStatus.REVEALED
            ) {
                revert ParticipantNotRevealed(honestNodes[j]);
            }
        }

        usedReportHashes[reportMetricsHash] = true;
        uint256 deadline = block.timestamp + disputeWindowSeconds;

        AnomalyReport storage rep = reports[roundId];
        rep.roundId = roundId;
        rep.reportMetricsHash = reportMetricsHash;
        rep.reporter = msg.sender;
        rep.proposedAt = block.timestamp;
        rep.disputeDeadline = deadline;
        rep.maliciousNodes = maliciousNodes;
        rep.honestNodes = honestNodes;
        rep.status = ReportStatus.PROPOSED;

        coordinator.finalizeRound(roundId, aggregatedModelCID);

        emit AnomalyReportProposed(
            roundId,
            msg.sender,
            reportMetricsHash,
            deadline,
            maliciousNodes.length
        );
    }

    /**
     * @notice Allows a flagged participant to lodge an on-chain appeal during the active
     *         dispute window, pausing automatic execution until arbiter review.
     */
    function appealAnomalyReport(uint256 roundId, string calldata reason) external {
        AnomalyReport storage rep = reports[roundId];
        if (rep.status != ReportStatus.PROPOSED) revert InvalidReportStatus();
        if (block.timestamp > rep.disputeDeadline) revert DisputeWindowClosed();

        bool isFlagged = false;
        for (uint256 i = 0; i < rep.maliciousNodes.length; i++) {
            if (rep.maliciousNodes[i] == msg.sender) {
                isFlagged = true;
                break;
            }
        }
        if (!isFlagged) revert NotFlaggedInReport();

        rep.status = ReportStatus.APPEALED;
        rep.appealReason = reason;

        emit AnomalyReportAppealed(roundId, msg.sender, reason);
    }

    /**
     * @notice Governance/arbiter resolves an appealed report. If appealUpheld == true,
     *         the report is cancelled and no stakes are slashed.
     */
    function resolveAppeal(uint256 roundId, bool appealUpheld) external onlyOwner {
        AnomalyReport storage rep = reports[roundId];
        if (rep.status != ReportStatus.APPEALED) revert InvalidReportStatus();

        if (appealUpheld) {
            rep.status = ReportStatus.CANCELLED;
        } else {
            rep.status = ReportStatus.PROPOSED;
        }
        emit AppealResolved(roundId, appealUpheld);
    }

    /**
     * @notice Finalizes and executes the 50/50 stake slashing once the dispute window has passed.
     */
    function finalizeAndExecuteSlash(uint256 roundId) external nonReentrant {
        AnomalyReport storage rep = reports[roundId];
        if (rep.status == ReportStatus.APPEALED) revert ReportUnderAppeal();
        if (rep.status != ReportStatus.PROPOSED) revert InvalidReportStatus();
        if (block.timestamp <= rep.disputeDeadline) {
            revert DisputeWindowStillActive(block.timestamp, rep.disputeDeadline);
        }

        rep.status = ReportStatus.EXECUTED;

        uint256 totalBurned = 0;
        uint256 totalRedistributed = 0;

        for (uint256 i = 0; i < rep.maliciousNodes.length; i++) {
            address attacker = rep.maliciousNodes[i];
            coordinator.markParticipantSlashed(roundId, attacker);
            (uint256 burned, uint256 redistributed) = vault.executeSlash(attacker, rep.honestNodes);
            totalBurned += burned;
            totalRedistributed += redistributed;
        }

        emit SlashingFinalized(
            roundId,
            rep.maliciousNodes.length,
            totalBurned,
            totalRedistributed
        );
    }

    function getReportStatus(uint256 roundId) external view returns (ReportStatus) {
        return reports[roundId].status;
    }
}
