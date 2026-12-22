// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";
import {StakingVault} from "../src/StakingVault.sol";
import {Base} from "./Base.t.sol";

contract StakingVaultTest is Base {
    address internal alice = node(1);

    function setUp() public override {
        super.setUp();
        _stake(alice, 150 ether);
    }

    function test_ConstructorRejectsBadParameters() public {
        assertCreateReverts(
            abi.encodePacked(type(StakingVault).creationCode, abi.encode(address(0), 1)),
            StakingVault.ZeroAddress.selector
        );
        assertCreateReverts(
            abi.encodePacked(type(StakingVault).creationCode, abi.encode(address(token), 0)),
            StakingVault.ZeroAmount.selector
        );
    }

    function test_ConfigureOnceByOwner() public {
        StakingVault fresh = new StakingVault(address(token), MIN_STAKE);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, alice));
        fresh.configureContracts(address(1), address(2));
        vm.expectRevert(StakingVault.ZeroAddress.selector);
        fresh.configureContracts(address(0), address(2));
        vm.expectRevert(StakingVault.ZeroAddress.selector);
        fresh.configureContracts(address(1), address(0));
        fresh.configureContracts(address(1), address(2));
        vm.expectRevert(StakingVault.AlreadyConfigured.selector);
        fresh.configureContracts(address(3), address(4));
    }

    function test_DepositAndWithdraw() public {
        assertEq(vault.stakedBalances(alice), 150 ether);
        assertEq(vault.totalActiveStaked(), 150 ether);
        vm.startPrank(alice);
        vault.withdrawStake(50 ether);
        assertEq(token.balanceOf(alice), 50 ether);
        assertEq(vault.totalActiveStaked(), 100 ether);
        vm.expectRevert(
            abi.encodeWithSelector(
                StakingVault.InsufficientStakeBalance.selector, 100 ether, 101 ether
            )
        );
        vault.withdrawStake(101 ether);
        vm.expectRevert(StakingVault.ZeroAmount.selector);
        vault.withdrawStake(0);
        vm.expectRevert(StakingVault.ZeroAmount.selector);
        vault.depositStake(0);
        vm.stopPrank();
    }

    function test_OnlyTheLinkedContractsMoveStake() public {
        address[] memory none = new address[](0);
        vm.startPrank(alice);
        vm.expectRevert(StakingVault.UnauthorizedCaller.selector);
        vault.lockStakeForRound(alice, 1);
        vm.expectRevert(StakingVault.UnauthorizedCaller.selector);
        vault.applyMissingRevealCooldown(alice, 1);
        vm.expectRevert(StakingVault.UnauthorizedCaller.selector);
        vault.settleSlash(1, none, none);
        vm.stopPrank();
        vm.expectRevert(StakingVault.UnauthorizedCaller.selector); // not even the owner
        vault.settleSlash(1, none, none);
    }

    /// The prototype let the caller name the current round and so withdraw before a slash.
    function test_StakeStaysLockedUntilTheRoundIsSettled() public {
        uint256 id = _revealedRound(one(alice));
        bytes memory locked = abi.encodeWithSelector(StakingVault.StakeLockedInRound.selector, id);
        vm.prank(alice);
        vm.expectRevert(locked);
        vault.withdrawStake(1);

        coordinator.startNewRound("later", COMMIT, REVEAL); // later rounds change nothing
        coordinator.startNewRound("later", COMMIT, REVEAL);
        vm.prank(alice);
        vm.expectRevert(locked);
        vault.withdrawStake(1);

        _propose(id, one(alice));
        skip(REPORT + DISPUTE + 1); // the report keeps the lock past the report deadline
        vm.prank(alice);
        vm.expectRevert(locked);
        vault.withdrawStake(1);
        engine.finalizeAndExecuteSlash(id);
        vm.prank(alice);
        vm.expectRevert(StakingVault.BlacklistedNode.selector);
        vault.withdrawStake(1);
    }

    function test_CleanRoundFreesTheStake() public {
        uint256 id = _revealedRound(one(alice));
        coordinator.finalizeRound(id, "ipfs://merged");
        vm.prank(alice);
        vault.withdrawStake(150 ether);
        assertEq(vault.openRounds(alice).length, 0);
    }

    function test_AbandonedRoundFreesTheStakeWithoutAnyPrivilegedCall() public {
        _revealedRound(one(alice));
        skip(REPORT + 1);
        vm.prank(alice);
        vault.withdrawStake(150 ether);
        assertEq(token.balanceOf(alice), 150 ether);
    }

    function test_CommitNeedsMinimumStake() public {
        address poor = node(2);
        _stake(poor, MIN_STAKE - 1);
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        vm.prank(poor);
        vm.expectRevert(
            abi.encodeWithSelector(
                StakingVault.InsufficientStakeBalance.selector, MIN_STAKE - 1, MIN_STAKE
            )
        );
        coordinator.submitCommitment(id, keccak256("c"));
    }

    function test_OpenRoundsAreCappedAndReused() public {
        uint256 max = vault.MAX_OPEN_ROUNDS();
        for (uint256 i = 0; i < max; ++i) {
            _commit(coordinator.startNewRound("m", COMMIT, REVEAL), alice);
        }
        assertEq(vault.openRounds(alice).length, max);
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        vm.prank(alice);
        vm.expectRevert(StakingVault.TooManyOpenRounds.selector);
        coordinator.submitCommitment(id, keccak256("c"));

        skip(COMMIT + REVEAL + REPORT + 1); // all settle; the slots are free again
        _commit(coordinator.startNewRound("m", COMMIT, REVEAL), alice);
        assertEq(vault.openRounds(alice).length, 1);
    }

    function test_MissingRevealCoolsDownAndNeverSlashes() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        _commit(id, alice);
        (, uint256 revealDeadline,,,,) = coordinator.rounds(id);
        vm.warp(revealDeadline + REPORT + 1);
        coordinator.markUnrevealedTimeout(id, alice);
        uint256 until = revealDeadline + vault.MISSING_REVEAL_COOLDOWN();
        assertEq(vault.cooldownUntil(alice), until);
        assertEq(vault.timeoutCount(alice), 1);
        assertEq(vault.stakedBalances(alice), 150 ether);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(StakingVault.StakeInCooldown.selector, until));
        vault.withdrawStake(1);
        vm.warp(until + 1);
        vm.prank(alice);
        vault.withdrawStake(150 ether);
    }

    function test_SlashedNodeCannotDepositOrCommit() public {
        uint256 id = _revealedRound(one(alice));
        _propose(id, one(alice));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        uint256 next = coordinator.startNewRound("m", COMMIT, REVEAL);
        vm.startPrank(alice);
        vm.expectRevert(StakingVault.BlacklistedNode.selector);
        vault.depositStake(1);
        vm.expectRevert(StakingVault.BlacklistedNode.selector);
        coordinator.submitCommitment(next, keccak256("c"));
        vm.stopPrank();
    }
}
