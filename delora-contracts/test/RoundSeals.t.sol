// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoundSeals} from "../src/RoundSeals.sol";
import {Base} from "./Base.t.sol";

contract RoundSealsTest is Base {
    bytes32 internal constant TABLE = keccak256("verdict table");

    RoundSeals internal seals;

    event RoundSealed(uint256 indexed roundId, bytes32 tableHash);

    function setUp() public override {
        super.setUp();
        seals = new RoundSeals(address(coordinator));
    }

    function _open() internal returns (uint256) {
        return coordinator.startNewRound("run/round-000", COMMIT, REVEAL);
    }

    function test_TheOperatorSealsARound() public {
        uint256 id = _open();
        assertEq(seals.sealOf(id), bytes32(0));
        vm.expectEmit(address(seals));
        emit RoundSealed(id, TABLE);
        seals.seal(id, TABLE);
        assertEq(seals.sealOf(id), TABLE);
    }

    /// @dev The whole point: not even the operator can say something else later.
    function testFuzz_ASealStays(bytes32 first, bytes32 second) public {
        vm.assume(first != bytes32(0));
        uint256 id = _open();
        seals.seal(id, first);
        bytes4 want = second == bytes32(0)
            ? RoundSeals.InvalidParameter.selector
            : RoundSeals.AlreadySealed.selector;
        vm.expectPartialRevert(want);
        seals.seal(id, second);
        assertEq(seals.sealOf(id), first);
    }

    function test_ASealSaysNothingAboutOtherRounds() public {
        uint256 first = _open();
        uint256 second = _open();
        seals.seal(second, TABLE);
        assertEq(seals.sealOf(first), bytes32(0));
        seals.seal(first, TABLE); // in any order, and two rounds may have equal tables
        assertEq(seals.sealOf(first), TABLE);
    }

    function test_NobodyElseSeals() public {
        uint256 id = _open();
        address[3] memory others = [reporter, arbiter, node(1)];
        for (uint256 i = 0; i < others.length; ++i) {
            vm.prank(others[i]);
            vm.expectRevert(RoundSeals.Unauthorized.selector);
            seals.seal(id, TABLE);
        }
    }

    /// @dev Whoever operates the rounds seals them, also after the rounds were handed over.
    function test_TheRightGoesWithTheRounds() public {
        uint256 id = _open();
        address next = makeAddr("next operator");
        coordinator.transferOwnership(next);
        vm.prank(next);
        coordinator.acceptOwnership();
        vm.expectRevert(RoundSeals.Unauthorized.selector);
        seals.seal(id, TABLE);
        vm.prank(next);
        seals.seal(id, TABLE);
        assertEq(seals.sealOf(id), TABLE);
    }

    function test_OnlyRoundsThatExist() public {
        uint256 id = _open();
        vm.expectRevert(abi.encodeWithSelector(RoundSeals.UnknownRound.selector, 0));
        seals.seal(0, TABLE);
        vm.expectRevert(abi.encodeWithSelector(RoundSeals.UnknownRound.selector, id + 1));
        seals.seal(id + 1, TABLE);
    }

    function test_AnEmptyHashIsNoSeal() public {
        uint256 id = _open();
        vm.expectRevert(RoundSeals.InvalidParameter.selector);
        seals.seal(id, bytes32(0));
    }

    /// @dev A sealed round goes on as every other one, up to the slash.
    function test_ItTouchesNothingElse() public {
        for (uint256 i = 0; i < 3; ++i) {
            _stake(node(i), MIN_STAKE);
        }
        uint256 id = _revealedRound(nodes(0, 3));
        uint256 before = token.balanceOf(address(vault));
        seals.seal(id, TABLE);
        assertEq(token.balanceOf(address(vault)), before);
        _propose(id, one(node(0)));
        skip(DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        assertTrue(vault.isSlashedAndBlacklisted(node(0)));
        assertEq(seals.sealOf(id), TABLE);
    }

    function test_ItNeedsACoordinator() public {
        assertCreateReverts(
            abi.encodePacked(type(RoundSeals).creationCode, abi.encode(address(0))),
            RoundSeals.InvalidParameter.selector
        );
    }
}
