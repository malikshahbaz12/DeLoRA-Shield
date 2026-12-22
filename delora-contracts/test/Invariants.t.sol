// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {CommonBase} from "forge-std/Base.sol";
import {StdCheats} from "forge-std/StdCheats.sol";
import {StdUtils} from "forge-std/StdUtils.sol";
import {DeLoRAToken} from "../src/DeLoRAToken.sol";
import {RoundCoordinator} from "../src/RoundCoordinator.sol";
import {SlashingEngine} from "../src/SlashingEngine.sol";
import {StakingVault} from "../src/StakingVault.sol";
import {Base} from "./Base.t.sol";

/// @dev Plays all roles with random but well-formed calls. A step that does not apply does nothing.
///      Attempts that must fail are made on purpose; their success is counted.
contract Handler is CommonBase, StdCheats, StdUtils {
    uint256 internal constant ACTORS = 10;

    DeLoRAToken internal token;
    StakingVault internal vault;
    RoundCoordinator internal coordinator;
    SlashingEngine internal engine;
    address internal operator;
    address internal reporter;
    address internal arbiter;

    uint256 public deposited;
    uint256 public withdrawn;
    uint256 public slashes;
    uint256 public cancels;
    uint256 public cleanRounds;
    uint256 public violations;
    mapping(uint256 => uint256) public executions;
    mapping(address => bool) public wasSlashed;

    constructor(
        DeLoRAToken token_,
        StakingVault vault_,
        RoundCoordinator coordinator_,
        SlashingEngine engine_,
        address reporter_,
        address arbiter_
    ) {
        (token, vault, coordinator, engine) = (token_, vault_, coordinator_, engine_);
        (operator, reporter, arbiter) = (msg.sender, reporter_, arbiter_);
    }

    function actor(uint256 i) public pure returns (address) {
        return address(uint160(0x20000 + (i % ACTORS)));
    }

    function actorCount() external pure returns (uint256) {
        return ACTORS;
    }

    function _round(uint256 seed) internal view returns (uint256) {
        uint256 last = coordinator.currentRoundId();
        if (last == 0) return 0;
        uint256 first = last > 4 ? last - 4 : 1; // recent rounds, so that steps usually apply
        return bound(seed, first, last);
    }

    function deposit(uint256 who, uint256 amount) external {
        address a = actor(who);
        if (vault.isSlashedAndBlacklisted(a)) return;
        amount = bound(amount, 1, 1e24);
        vm.prank(operator);
        token.mint(a, amount);
        vm.startPrank(a);
        token.approve(address(vault), amount);
        vault.depositStake(amount);
        vm.stopPrank();
        deposited += amount;
    }

    /// Tries a withdrawal at any time and checks that a success was allowed.
    function withdraw(uint256 who, uint256 amount) external {
        address a = actor(who);
        uint256 balance = vault.stakedBalances(a);
        if (balance == 0) return;
        amount = bound(amount, 1, balance);
        bool open = false;
        uint256 last = coordinator.currentRoundId();
        for (uint256 id = 1; id <= last; ++id) {
            RoundCoordinator.ParticipantStatus s = coordinator.getParticipantStatus(id, a);
            if (s != RoundCoordinator.ParticipantStatus.NONE && !coordinator.isSettled(id)) {
                open = true;
            }
        }
        vm.prank(a);
        try vault.withdrawStake(amount) {
            withdrawn += amount;
            if (open || wasSlashed[a]) ++violations;
        } catch {}
    }

    function startRound() external {
        vm.prank(operator);
        coordinator.startNewRound("m", 1 hours, 1 hours);
    }

    function commit(uint256 who, uint256 roundSeed) external {
        address a = actor(who);
        uint256 id = _round(roundSeed);
        bytes32 c = coordinator.computeExpectedCommitment(a, id, keccak256("p"), keccak256("s"));
        vm.prank(a);
        try coordinator.submitCommitment(id, c) {
            if (wasSlashed[a]) ++violations;
        } catch {}
    }

    /// Moves to the reveal phase of a round and reveals for everyone who committed.
    function revealAll(uint256 roundSeed) external {
        uint256 id = _round(roundSeed);
        if (id == 0) return;
        (uint256 commitDeadline, uint256 revealDeadline,,,,) = coordinator.rounds(id);
        if (block.timestamp > revealDeadline) return;
        if (block.timestamp <= commitDeadline) vm.warp(commitDeadline + 1);
        address[] memory all = coordinator.getRoundParticipants(id);
        for (uint256 i = 0; i < all.length; ++i) {
            vm.prank(all[i]);
            try coordinator.revealUpdate(id, keccak256("p"), keccak256("s"), "u") {} catch {}
        }
        vm.warp(revealDeadline + 1);
    }

    function timeout(uint256 who, uint256 roundSeed) external {
        try coordinator.markUnrevealedTimeout(_round(roundSeed), actor(who)) {} catch {}
    }

    function finalizeClean(uint256 roundSeed) external {
        uint256 id = _round(roundSeed); // before the prank: _round makes a call itself
        vm.prank(operator);
        try coordinator.finalizeRound(id, "cid") {
            ++cleanRounds;
        } catch {}
    }

    function propose(uint256 roundSeed, uint256 mask) external {
        uint256 id = _round(roundSeed);
        address[] memory all = coordinator.getRoundParticipants(id);
        address[] memory bad = new address[](all.length);
        uint256 n = 0;
        for (uint256 i = 0; i < all.length; ++i) {
            if ((mask >> i) & 1 == 1) bad[n++] = all[i];
        }
        assembly {
            mstore(bad, n)
        }
        vm.prank(reporter);
        try engine.proposeAnomalyReport(id, keccak256(abi.encode(id)), bad, "cid") {} catch {}
    }

    function appeal(uint256 who, uint256 roundSeed) external {
        uint256 id = _round(roundSeed);
        vm.prank(actor(who));
        try engine.appealAnomalyReport(id, "no") {} catch {}
    }

    function resolve(uint256 roundSeed, bool upheld) external {
        uint256 id = _round(roundSeed);
        vm.prank(arbiter);
        try engine.resolveAppeal(id, upheld) {
            if (upheld) ++cancels;
        } catch {}
    }

    function cancelLate(uint256 roundSeed) external {
        try engine.cancelUnresolvedAppeal(_round(roundSeed)) {
            ++cancels;
        } catch {}
    }

    function execute(uint256 roundSeed) external {
        uint256 id = _round(roundSeed);
        SlashingEngine.AnomalyReport memory rep = engine.getReport(id);
        if (rep.status == SlashingEngine.ReportStatus.PROPOSED) {
            if (block.timestamp <= rep.disputeDeadline) vm.warp(rep.disputeDeadline + 1);
        }
        try engine.finalizeAndExecuteSlash(id) {
            ++slashes;
            ++executions[id];
            for (uint256 i = 0; i < rep.maliciousNodes.length; ++i) {
                wasSlashed[rep.maliciousNodes[i]] = true;
            }
        } catch {}
    }

    function wait_(uint256 time) external {
        vm.warp(block.timestamp + bound(time, 1, 3 hours));
    }
}

contract InvariantsTest is Base {
    Handler internal handler;

    function setUp() public override {
        super.setUp();
        handler = new Handler(token, vault, coordinator, engine, reporter, arbiter);
        for (uint256 i = 0; i < handler.actorCount(); ++i) {
            handler.deposit(i, 1000 ether);
        }
        handler.startRound();
        targetContract(address(handler));
    }

    function _sum() internal view returns (uint256 sum) {
        for (uint256 i = 0; i < handler.actorCount(); ++i) {
            sum += vault.stakedBalances(handler.actor(i));
        }
    }

    /// Invariant 1: every recorded wei is in the vault and belongs to someone.
    function invariant_VaultIsFullyBacked() public view {
        assertEq(token.balanceOf(address(vault)), vault.totalActiveStaked());
        assertEq(_sum(), vault.totalActiveStaked());
    }

    /// Invariant 2: nothing is created or lost over any sequence of slashes.
    function invariant_TokensAreConserved() public view {
        uint256 burned = token.balanceOf(vault.BURN_ADDRESS());
        assertEq(handler.deposited(), handler.withdrawn() + burned + vault.totalActiveStaked());
    }

    /// Invariants 3 and 5: no withdrawal or commit by a slashed client, and no withdrawal while a
    /// round it joined is unsettled.
    function invariant_LocksAndBlacklistHold() public view {
        assertEq(handler.violations(), 0);
        for (uint256 i = 0; i < handler.actorCount(); ++i) {
            address a = handler.actor(i);
            if (handler.wasSlashed(a)) {
                assertTrue(vault.isSlashedAndBlacklisted(a));
                assertEq(vault.stakedBalances(a), 0);
            }
        }
    }

    /// Invariant 4: a report runs at most once and only on a finalised round.
    function invariant_RoundsExecuteOnce() public view {
        uint256 last = coordinator.currentRoundId();
        for (uint256 id = 1; id <= last; ++id) {
            assertLe(handler.executions(id), 1);
            SlashingEngine.ReportStatus s = _status(id);
            if (
                s == SlashingEngine.ReportStatus.EXECUTED
                    || s == SlashingEngine.ReportStatus.CANCELLED
            ) assertPhase(id, RoundCoordinator.RoundPhase.FINALIZED);
        }
    }

    /// The handler really reaches a slash, a cancel and a clean round (guards against vacuous invariants).
    function test_HandlerReachesEveryOutcome() public {
        for (uint256 i = 0; i < 6; ++i) {
            handler.commit(i, 1);
        }
        handler.revealAll(1);
        handler.propose(1, 3);
        handler.execute(1);
        assertEq(handler.slashes(), 1);
        handler.startRound();
        for (uint256 i = 2; i < 6; ++i) {
            handler.commit(i, 2);
        }
        handler.revealAll(2);
        handler.propose(2, 1);
        handler.appeal(2, 2);
        handler.resolve(2, true);
        assertEq(handler.cancels(), 1);
        handler.startRound();
        handler.commit(3, 3);
        handler.revealAll(3);
        handler.finalizeClean(3);
        assertEq(handler.cleanRounds(), 1);
        handler.withdraw(3, 1 ether);
        assertEq(handler.withdrawn(), 1 ether);
        invariant_VaultIsFullyBacked();
        invariant_TokensAreConserved();
        invariant_LocksAndBlacklistHold();
        invariant_RoundsExecuteOnce();
    }
}
