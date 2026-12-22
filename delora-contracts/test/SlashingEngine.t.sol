// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {RoundCoordinator} from "../src/RoundCoordinator.sol";
import {SlashingEngine} from "../src/SlashingEngine.sol";
import {Base} from "./Base.t.sol";

contract SlashingEngineTest is Base {
    address internal bad1 = node(1);
    address internal bad2 = node(2);
    address internal hon1 = node(3);
    address internal hon2 = node(4);
    address internal hon3 = node(5);

    function setUp() public override {
        super.setUp();
        for (uint256 i = 1; i <= 5; ++i) {
            _stake(node(i), MIN_STAKE);
        }
    }

    function _badStatus(SlashingEngine.ReportStatus s) internal pure returns (bytes memory) {
        return abi.encodeWithSelector(SlashingEngine.InvalidReportStatus.selector, s);
    }

    function _reported() internal returns (uint256 id) {
        id = _revealedRound(nodes(1, 5));
        _propose(id, nodes(1, 2));
    }

    function _appeal(uint256 id, address who) internal {
        vm.prank(who);
        engine.appealAnomalyReport(id, "not me");
    }

    // ---------------------------------------------------------------- construction and roles

    function _rejects(
        address v,
        address c,
        address r,
        address a,
        uint256 d,
        uint256 ap,
        bytes4 want
    ) internal {
        bytes memory args = abi.encode(v, c, r, a, address(this), d, ap);
        assertCreateReverts(abi.encodePacked(type(SlashingEngine).creationCode, args), want);
    }

    function test_ConstructorRejectsBadParameters() public {
        (address v, address c) = (address(vault), address(coordinator));
        uint256 tooLong = engine.MAX_WINDOW() + 1;
        bytes4 bad = SlashingEngine.InvalidParameter.selector;
        _rejects(address(0), c, reporter, arbiter, DISPUTE, APPEAL, bad);
        _rejects(v, address(0), reporter, arbiter, DISPUTE, APPEAL, bad);
        _rejects(v, c, address(0), arbiter, DISPUTE, APPEAL, bad);
        _rejects(v, c, reporter, address(0), DISPUTE, APPEAL, bad);
        _rejects(v, c, reporter, arbiter, 0, APPEAL, bad);
        _rejects(v, c, reporter, arbiter, tooLong, APPEAL, bad);
        _rejects(v, c, reporter, arbiter, DISPUTE, 0, bad);
        _rejects(v, c, reporter, arbiter, DISPUTE, tooLong, bad);
        _rejects(v, c, reporter, reporter, DISPUTE, APPEAL, SlashingEngine.RolesMustDiffer.selector);
    }

    function test_SettersAreOwnerOnlyAndKeepTheRolesApart() public {
        bytes memory denied =
            abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, reporter);
        vm.startPrank(reporter);
        vm.expectRevert(denied);
        engine.setAuthorizedReporter(hon1);
        vm.expectRevert(denied);
        engine.setArbiter(hon1);
        vm.expectRevert(denied);
        engine.setDisputeWindow(1);
        vm.stopPrank();

        vm.expectRevert(SlashingEngine.RolesMustDiffer.selector);
        engine.setArbiter(reporter);
        vm.expectRevert(SlashingEngine.RolesMustDiffer.selector);
        engine.setArbiter(address(this));
        vm.expectRevert(SlashingEngine.RolesMustDiffer.selector);
        engine.setAuthorizedReporter(address(this));
        vm.expectRevert(SlashingEngine.InvalidParameter.selector);
        engine.setDisputeWindow(0);

        engine.setAuthorizedReporter(makeAddr("reporter2"));
        engine.setArbiter(makeAddr("arbiter2"));
        engine.setDisputeWindow(2 hours);
        assertEq(engine.authorizedReporter(), makeAddr("reporter2"));
        assertEq(engine.arbiter(), makeAddr("arbiter2"));
        assertEq(engine.disputeWindow(), 2 hours);
    }

    function test_ParametersChangeOnlyThroughTheTimelock() public {
        address governor = makeAddr("governor");
        TimelockController lock =
            new TimelockController(2 days, one(governor), one(governor), address(0));
        SlashingEngine e = new SlashingEngine(
            address(vault), address(coordinator), reporter, arbiter, address(lock), DISPUTE, APPEAL
        );
        bytes memory call = abi.encodeCall(e.setDisputeWindow, (2 hours));
        vm.startPrank(governor);
        vm.expectRevert(
            abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, governor)
        );
        e.setDisputeWindow(2 hours);
        lock.schedule(address(e), 0, call, bytes32(0), bytes32(0), 2 days);
        vm.expectPartialRevert(TimelockController.TimelockUnexpectedOperationState.selector);
        lock.execute(address(e), 0, call, bytes32(0), bytes32(0));
        skip(2 days);
        lock.execute(address(e), 0, call, bytes32(0), bytes32(0));
        vm.stopPrank();
        assertEq(e.disputeWindow(), 2 hours);
    }

    function test_WindowChangeDoesNotTouchAnOpenReport() public {
        uint256 id = _reported();
        uint256 deadline = engine.getReport(id).disputeDeadline;
        engine.setDisputeWindow(1);
        assertEq(engine.getReport(id).disputeDeadline, deadline);
    }

    // ---------------------------------------------------------------- proposing

    function test_ProposeChecks() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        for (uint256 i = 1; i <= 3; ++i) {
            _commit(id, node(i));
        }
        skip(COMMIT + 1);
        _reveal(id, bad1);
        _reveal(id, hon1);
        bytes32 h = keccak256("metrics");

        vm.prank(hon1);
        vm.expectRevert(SlashingEngine.OnlyAuthorizedReporter.selector);
        engine.proposeAnomalyReport(id, h, one(bad1), "cid");

        vm.startPrank(reporter);
        vm.expectRevert(RoundCoordinator.WindowStillOpen.selector); // reveals still running
        engine.proposeAnomalyReport(id, h, one(bad1), "cid");
        skip(REVEAL);
        vm.expectRevert(SlashingEngine.EmptyReport.selector);
        engine.proposeAnomalyReport(id, h, new address[](0), "cid");
        vm.expectRevert(SlashingEngine.InvalidMetricsHash.selector);
        engine.proposeAnomalyReport(id, bytes32(0), one(bad1), "cid");
        // committed but never revealed
        vm.expectRevert(
            abi.encodeWithSelector(SlashingEngine.ParticipantNotRevealed.selector, bad2)
        );
        engine.proposeAnomalyReport(id, h, one(bad2), "cid");
        address[] memory twice = new address[](2);
        (twice[0], twice[1]) = (bad1, bad1);
        vm.expectRevert(abi.encodeWithSelector(SlashingEngine.DuplicateNode.selector, bad1));
        engine.proposeAnomalyReport(id, h, twice, "cid");

        engine.proposeAnomalyReport(id, h, one(bad1), "cid");
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.PROPOSED));
        engine.proposeAnomalyReport(id, keccak256("other"), one(hon1), "cid");
        vm.stopPrank();
        assertPhase(id, RoundCoordinator.RoundPhase.VERIFYING);
        SlashingEngine.AnomalyReport memory rep = engine.getReport(id);
        assertEq(rep.metricsHash, h);
        assertEq(rep.reporter, reporter);
        assertEq(rep.maliciousNodes, one(bad1));
    }

    function test_MetricsHashIsUsedOnce() public {
        uint256 a = _revealedRound(one(bad1));
        _propose(a, one(bad1));
        uint256 b = _revealedRound(one(bad2));
        vm.prank(reporter);
        vm.expectRevert(SlashingEngine.InvalidMetricsHash.selector);
        engine.proposeAnomalyReport(b, _metrics(a), one(bad2), "cid");
    }

    function test_NoReportAfterTheReportWindow() public {
        uint256 id = _revealedRound(nodes(1, 3));
        skip(REPORT); // exactly one second past the deadline (rounds end 1 s after the reveals)
        vm.prank(reporter);
        vm.expectRevert(RoundCoordinator.WindowExpired.selector);
        engine.proposeAnomalyReport(id, keccak256("m"), one(bad1), "cid");
        coordinator.finalizeRound(id, "cid"); // the operator can still record the model
    }

    // ---------------------------------------------------------------- execution

    function test_ExecutionSplitsThePoolHalfAndHalf() public {
        uint256 id = _reported();
        vm.expectRevert(
            abi.encodeWithSelector(
                SlashingEngine.DisputeWindowStillActive.selector,
                engine.getReport(id).disputeDeadline
            )
        );
        engine.finalizeAndExecuteSlash(id);
        skip(DISPUTE + 1);
        vm.prank(hon1); // anyone
        engine.finalizeAndExecuteSlash(id);

        // pool 200, half 100 over three honest nodes, one wei of rounding burned with the rest
        uint256 share = uint256(100 ether) / 3;
        assertEq(vault.stakedBalances(hon1), 100 ether + share);
        assertEq(vault.stakedBalances(hon2), 100 ether + share);
        assertEq(vault.stakedBalances(hon3), 100 ether + share);
        assertEq(token.balanceOf(vault.BURN_ADDRESS()), 200 ether - 3 * share);
        assertEq(vault.totalActiveStaked(), 300 ether + 3 * share);
        assertEq(token.balanceOf(address(vault)), vault.totalActiveStaked());
        assertStatus(id, SlashingEngine.ReportStatus.EXECUTED);
        assertPhase(id, RoundCoordinator.RoundPhase.FINALIZED);
        assertEq(
            uint256(coordinator.getParticipantStatus(id, bad1)),
            uint256(RoundCoordinator.ParticipantStatus.SLASHED)
        );
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.EXECUTED));
        engine.finalizeAndExecuteSlash(id);
        vm.prank(hon1); // the reward is withdrawable
        vault.withdrawStake(100 ether + share);
    }

    function test_EmptyHonestSetBurnsEverything() public {
        uint256 id = _revealedRound(nodes(1, 2));
        _propose(id, nodes(1, 2));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        assertEq(token.balanceOf(vault.BURN_ADDRESS()), 200 ether);
        assertEq(vault.totalActiveStaked(), 300 ether); // the three that did not take part
    }

    function test_OnlyRevealedNodesAreRewarded() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        for (uint256 i = 1; i <= 4; ++i) {
            _commit(id, node(i));
        }
        skip(COMMIT + 1);
        _reveal(id, bad1);
        _reveal(id, hon1);
        _reveal(id, hon2); // bad2 committed and never revealed; hon3 took no part
        skip(REVEAL);
        _propose(id, one(bad1));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        assertEq(vault.stakedBalances(hon1), 125 ether);
        assertEq(vault.stakedBalances(hon2), 125 ether);
        assertEq(vault.stakedBalances(bad2), 100 ether);
        assertEq(vault.stakedBalances(hon3), 100 ether);
    }

    /// A node slashed through round A must not receive a share in round B: it could never
    /// withdraw it.
    function test_NodeSlashedElsewhereGetsNoShareAndASecondSlashIsEmpty() public {
        uint256 a = coordinator.startNewRound("a", COMMIT, REVEAL);
        uint256 b = coordinator.startNewRound("b", COMMIT, REVEAL);
        for (uint256 i = 1; i <= 4; ++i) {
            _commit(a, node(i));
            _commit(b, node(i));
        }
        skip(COMMIT + 1);
        for (uint256 i = 1; i <= 4; ++i) {
            _reveal(a, node(i));
            _reveal(b, node(i));
        }
        skip(REVEAL);
        _propose(a, one(bad1));
        _propose(b, one(bad2));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(a); // 100: 50 over bad2, hon1, hon2
        engine.finalizeAndExecuteSlash(b); // bad1 is slashed, so hon1 and hon2 share
        assertEq(vault.stakedBalances(bad1), 0);
        assertEq(vault.stakedBalances(bad2), 0);
        assertEq(token.balanceOf(address(vault)), vault.totalActiveStaked());
    }

    // ---------------------------------------------------------------- appeals

    function test_AppealChecks() public {
        uint256 id = _reported();
        vm.prank(hon1);
        vm.expectRevert(SlashingEngine.NotFlaggedInReport.selector);
        engine.appealAnomalyReport(id, "x");
        vm.prank(bad1);
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.NONE));
        engine.appealAnomalyReport(99, "x");
        _appeal(id, bad1);
        assertStatus(id, SlashingEngine.ReportStatus.APPEALED);
        vm.prank(bad1);
        vm.expectRevert(SlashingEngine.AlreadyAppealed.selector);
        engine.appealAnomalyReport(id, "again");
        uint256 deadline = engine.getReport(id).appealDeadline;
        skip(10);
        _appeal(id, bad2); // joining does not extend the deadline
        assertEq(engine.getReport(id).appealDeadline, deadline);
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.APPEALED));
        engine.finalizeAndExecuteSlash(id);
    }

    function test_NoAppealAfterTheDisputeWindow() public {
        uint256 id = _reported();
        skip(DISPUTE + 1);
        vm.prank(bad1);
        vm.expectRevert(SlashingEngine.DisputeWindowClosed.selector);
        engine.appealAnomalyReport(id, "late");
    }

    function test_UpheldAppealCancelsAndNobodyIsSlashed() public {
        uint256 id = _reported();
        _appeal(id, bad1);
        vm.prank(arbiter);
        engine.resolveAppeal(id, true);
        assertStatus(id, SlashingEngine.ReportStatus.CANCELLED);
        assertPhase(id, RoundCoordinator.RoundPhase.FINALIZED);
        skip(DISPUTE + 1);
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.CANCELLED));
        engine.finalizeAndExecuteSlash(id);
        vm.prank(bad1);
        vault.withdrawStake(MIN_STAKE); // free again
        vm.prank(reporter); // the round cannot be reported twice
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.CANCELLED));
        engine.proposeAnomalyReport(id, keccak256("again"), one(bad1), "cid");
    }

    function test_RejectedAppealLetsTheSlashRun() public {
        uint256 id = _reported();
        _appeal(id, bad1);
        vm.prank(arbiter);
        engine.resolveAppeal(id, false);
        assertStatus(id, SlashingEngine.ReportStatus.PROPOSED);
        _appeal(id, bad2); // another flagged node still has its own appeal
        vm.prank(arbiter);
        engine.resolveAppeal(id, false);
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        assertEq(vault.stakedBalances(bad1), 0);
    }

    function test_OnlyTheArbiterResolves() public {
        uint256 id = _reported();
        vm.prank(arbiter); // nothing to resolve: the arbiter cannot stop an unappealed report
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.PROPOSED));
        engine.resolveAppeal(id, true);
        _appeal(id, bad1);
        vm.expectRevert(SlashingEngine.OnlyArbiter.selector); // the owner is not the arbiter
        engine.resolveAppeal(id, true);
        vm.prank(reporter);
        vm.expectRevert(SlashingEngine.OnlyArbiter.selector);
        engine.resolveAppeal(id, false);
    }

    function test_UnresolvedAppealCancelsAfterItsDeadline() public {
        uint256 id = _reported();
        vm.expectRevert(_badStatus(SlashingEngine.ReportStatus.PROPOSED));
        engine.cancelUnresolvedAppeal(id);
        _appeal(id, bad1);
        uint256 deadline = engine.getReport(id).appealDeadline;
        vm.warp(deadline);
        vm.expectRevert(
            abi.encodeWithSelector(SlashingEngine.AppealWindowStillActive.selector, deadline)
        );
        engine.cancelUnresolvedAppeal(id);
        vm.warp(deadline + 1);
        vm.prank(arbiter);
        vm.expectRevert(SlashingEngine.AppealWindowClosed.selector); // too late to reject
        engine.resolveAppeal(id, false);
        vm.prank(hon1); // anyone
        engine.cancelUnresolvedAppeal(id);
        assertStatus(id, SlashingEngine.ReportStatus.CANCELLED);
        assertEq(vault.stakedBalances(bad1), MIN_STAKE);
        vm.prank(hon1);
        vault.withdrawStake(MIN_STAKE);
    }

    // ---------------------------------------------------------------- fuzz: conservation

    /// Burned + redistributed = confiscated, to the wei, for random groups and stakes.
    function testFuzz_SlashConservesEveryWei(uint256 seed, uint8 badCount, uint8 honestCount)
        public
    {
        uint256 b = bound(badCount, 1, 12);
        uint256 h = bound(honestCount, 0, 20);
        address[] memory all = nodes(100, b + h);
        uint256 confiscated = 0;
        uint256[] memory before = new uint256[](all.length);
        for (uint256 i = 0; i < all.length; ++i) {
            // far above the token supply of any deployment, plus odd wei
            before[i] = bound(uint256(keccak256(abi.encode(seed, i))), MIN_STAKE, 1e30);
            _stake(all[i], before[i]);
            if (i < b) confiscated += before[i];
        }
        uint256 totalBefore = vault.totalActiveStaked();
        uint256 id = _revealedRound(all);
        _propose(id, nodes(100, b));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);

        uint256 burned = token.balanceOf(vault.BURN_ADDRESS());
        uint256 redistributed = 0;
        uint256 share = h == 0 ? 0 : (confiscated - confiscated / 2) / h;
        for (uint256 i = 0; i < all.length; ++i) {
            uint256 balance = vault.stakedBalances(all[i]);
            if (i < b) {
                assertEq(balance, 0);
            } else {
                assertEq(balance - before[i], share);
                redistributed += share;
            }
        }
        assertEq(burned + redistributed, confiscated, "conservation");
        assertGe(burned, confiscated / 2);
        assertLe(burned - confiscated / 2, h == 0 ? confiscated : h, "only rounding on top");
        assertEq(vault.totalActiveStaked(), totalBefore - burned);
        assertEq(token.balanceOf(address(vault)), vault.totalActiveStaked(), "stranded wei");
    }

    /// The input cached in cache/fuzz/failures for the deleted prototype test.
    function test_StaleCachedCounterexampleConserves() public {
        uint256 stake = 27123838029282506992374194337;
        _stake(node(50), stake);
        address[] memory who = new address[](3);
        (who[0], who[1], who[2]) = (node(50), hon1, hon2);
        uint256 id = _revealedRound(who);
        _propose(id, one(node(50)));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        uint256 credited = vault.stakedBalances(hon1) + vault.stakedBalances(hon2) - 2 * MIN_STAKE;
        assertEq(token.balanceOf(vault.BURN_ADDRESS()) + credited, stake);
    }
}

/// Cost of the heaviest calls when the round is full.
contract ParticipantCapGasTest is Base {
    /// Arbitrum's per-transaction limit is 32M gas; stay far below it.
    uint256 internal constant BUDGET = 8_000_000;

    /// Storage read earlier in this test is warm; a real transaction starts cold.
    function _cool() internal {
        vm.cool(address(engine));
        vm.cool(address(coordinator));
        vm.cool(address(vault));
        vm.cool(address(token));
    }

    function _run(uint256 cap, uint256 badCount) internal returns (uint256 propose, uint256 slash) {
        _deploy(address(token), cap);
        address[] memory all = nodes(1000, cap);
        for (uint256 i = 0; i < cap; ++i) {
            _stake(all[i], MIN_STAKE);
        }
        uint256 id = _revealedRound(all);
        address[] memory bad = nodes(1000, badCount);
        _cool();
        vm.prank(reporter);
        uint256 g = gasleft();
        engine.proposeAnomalyReport(id, _metrics(id), bad, "ipfs://merged");
        propose = g - gasleft();
        skip(DISPUTE + 1);
        _cool();
        g = gasleft();
        engine.finalizeAndExecuteSlash(id);
        slash = g - gasleft();
    }

    function test_GasAtTheDeployedCap() public {
        (uint256 p, uint256 s) = _run(CAP, (CAP * 6) / 10);
        emit log_named_uint("propose, 64 clients, 38 flagged", p);
        emit log_named_uint("execute, 64 clients, 38 flagged", s);
        assertLt(p, BUDGET);
        assertLt(s, BUDGET);
    }

    function test_GasAtTheHardLimit() public {
        uint256 cap = coordinator.PARTICIPANT_LIMIT();
        (uint256 p, uint256 s) = _run(cap, (cap * 6) / 10);
        emit log_named_uint("propose, 256 clients, 153 flagged", p);
        emit log_named_uint("execute, 256 clients, 153 flagged", s);
        assertLt(p, 32_000_000);
        assertLt(s, 32_000_000);
    }
}
