// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";
import {RoundCoordinator} from "../src/RoundCoordinator.sol";
import {Base} from "./Base.t.sol";

contract RoundCoordinatorTest is Base {
    address internal alice = node(1);
    address internal bob = node(2);

    function setUp() public override {
        super.setUp();
        _stake(alice, MIN_STAKE);
        _stake(bob, MIN_STAKE);
    }

    function _badStatus(RoundCoordinator.ParticipantStatus s) internal pure returns (bytes memory) {
        return abi.encodeWithSelector(RoundCoordinator.InvalidParticipantStatus.selector, s);
    }

    function _rejects(address vault_, uint256 cap, uint256 window) internal {
        assertCreateReverts(
            abi.encodePacked(type(RoundCoordinator).creationCode, abi.encode(vault_, cap, window)),
            RoundCoordinator.InvalidParameter.selector
        );
    }

    function test_ConstructorRejectsBadParameters() public {
        uint256 limit = coordinator.PARTICIPANT_LIMIT();
        uint256 window = coordinator.MAX_WINDOW();
        _rejects(address(0), CAP, REPORT);
        _rejects(address(vault), 1, REPORT);
        _rejects(address(vault), limit + 1, REPORT);
        _rejects(address(vault), CAP, 0);
        _rejects(address(vault), CAP, window + 1);
    }

    function test_SetSlashingEngineOnceByOwner() public {
        RoundCoordinator fresh = new RoundCoordinator(address(vault), CAP, REPORT);
        vm.expectRevert(RoundCoordinator.InvalidParameter.selector);
        fresh.setSlashingEngine(address(0));
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, alice));
        fresh.setSlashingEngine(alice);
        fresh.setSlashingEngine(address(engine));
        vm.expectRevert(RoundCoordinator.AlreadyConfigured.selector);
        fresh.setSlashingEngine(alice);
    }

    function test_StartRoundChecks() public {
        uint256 tooLong = coordinator.MAX_WINDOW() + 1;
        bytes4 bad = RoundCoordinator.InvalidParameter.selector;
        vm.expectRevert(bad);
        coordinator.startNewRound("", COMMIT, REVEAL);
        vm.expectRevert(bad);
        coordinator.startNewRound("m", 0, REVEAL);
        vm.expectRevert(bad);
        coordinator.startNewRound("m", COMMIT, 0);
        vm.expectRevert(bad);
        coordinator.startNewRound("m", tooLong, REVEAL);
        vm.expectRevert(bad);
        coordinator.startNewRound("m", COMMIT, tooLong);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, alice));
        coordinator.startNewRound("m", COMMIT, REVEAL);
        assertEq(coordinator.startNewRound("m", COMMIT, REVEAL), 1);
        assertEq(coordinator.startNewRound("m", COMMIT, REVEAL), 2);
    }

    function test_CommitmentIsTheSpecifiedHash() public view {
        bytes32 want =
            keccak256(abi.encode(uint256(7), alice, block.chainid, keccak256("p"), keccak256("s")));
        assertEq(
            coordinator.computeExpectedCommitment(alice, 7, keccak256("p"), keccak256("s")), want
        );
    }

    /// FR-9, A7: a commitment made for one chain is worthless on another.
    function test_CommitmentFromAnotherChainIsRejected() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        uint256 here = block.chainid;
        vm.chainId(421614);
        bytes32 foreign =
            coordinator.computeExpectedCommitment(alice, id, _payload(alice), _salt(alice));
        vm.chainId(here);
        bytes32 local =
            coordinator.computeExpectedCommitment(alice, id, _payload(alice), _salt(alice));
        assertTrue(foreign != local);
        vm.prank(alice);
        coordinator.submitCommitment(id, foreign);
        skip(COMMIT + 1);
        vm.prank(alice);
        vm.expectRevert(
            abi.encodeWithSelector(RoundCoordinator.CommitmentMismatch.selector, foreign, local)
        );
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "ipfs://x");
        vm.chainId(421614); // and it is valid where it was made
        vm.prank(alice);
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "ipfs://x");
    }

    function test_CopiedCommitmentCannotBeRevealed() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        bytes32 c = coordinator.computeExpectedCommitment(alice, id, _payload(alice), _salt(alice));
        vm.prank(alice);
        coordinator.submitCommitment(id, c);
        vm.prank(bob);
        coordinator.submitCommitment(id, c);
        skip(COMMIT + 1);
        _reveal(id, alice);
        bytes32 bobs = coordinator.computeExpectedCommitment(bob, id, _payload(alice), _salt(alice));
        vm.prank(bob);
        vm.expectRevert(
            abi.encodeWithSelector(RoundCoordinator.CommitmentMismatch.selector, c, bobs)
        );
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "ipfs://x");
    }

    function testFuzz_WrongPreimageIsRejected(bytes32 payload, bytes32 salt) public {
        vm.assume(payload != bytes32(0));
        vm.assume(payload != _payload(alice) || salt != _salt(alice));
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        _commit(id, alice);
        skip(COMMIT + 1);
        vm.prank(alice);
        vm.expectPartialRevert(RoundCoordinator.CommitmentMismatch.selector);
        coordinator.revealUpdate(id, payload, salt, "ipfs://x");
    }

    function test_CommitChecks() public {
        vm.prank(alice);
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector); // no such round
        coordinator.submitCommitment(99, keccak256("c"));
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        vm.startPrank(alice);
        vm.expectRevert(RoundCoordinator.ZeroHash.selector);
        coordinator.submitCommitment(id, bytes32(0));
        coordinator.submitCommitment(id, keccak256("c"));
        vm.expectRevert(_badStatus(RoundCoordinator.ParticipantStatus.COMMITTED));
        coordinator.submitCommitment(id, keccak256("d"));
        vm.stopPrank();
        skip(COMMIT); // the deadline itself is still inside the window
        _commit(id, bob);
        skip(1);
        vm.prank(node(3));
        vm.expectRevert(RoundCoordinator.WindowExpired.selector);
        coordinator.submitCommitment(id, keccak256("e"));
    }

    function test_RoundIsFullAtTheCap() public {
        _deploy(address(token), 2);
        address[] memory three = nodes(10, 3);
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        for (uint256 i = 0; i < 3; ++i) {
            _stake(three[i], MIN_STAKE);
        }
        _commit(id, three[0]);
        _commit(id, three[1]);
        vm.prank(three[2]);
        vm.expectRevert(RoundCoordinator.RoundFull.selector);
        coordinator.submitCommitment(id, keccak256("c"));
        assertEq(coordinator.getRoundParticipants(id).length, 2);
    }

    function test_RevealChecks() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        _commit(id, alice);
        vm.prank(alice);
        vm.expectRevert(RoundCoordinator.WindowStillOpen.selector);
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "x");
        skip(COMMIT + 1);
        vm.startPrank(alice);
        vm.expectRevert(RoundCoordinator.ZeroHash.selector);
        coordinator.revealUpdate(id, bytes32(0), _salt(alice), "x");
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "x");
        vm.expectRevert(_badStatus(RoundCoordinator.ParticipantStatus.REVEALED));
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "x");
        vm.stopPrank();
        vm.prank(bob);
        vm.expectRevert(_badStatus(RoundCoordinator.ParticipantStatus.NONE));
        coordinator.revealUpdate(id, _payload(bob), _salt(bob), "x");
        skip(REVEAL);
        vm.prank(alice);
        vm.expectRevert(RoundCoordinator.WindowExpired.selector);
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "x");
        coordinator.finalizeRound(id, "cid");
        vm.prank(alice);
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        coordinator.revealUpdate(id, _payload(alice), _salt(alice), "x");
    }

    function test_MissingRevealChecks() public {
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        _commit(id, alice);
        vm.expectRevert(RoundCoordinator.WindowStillOpen.selector);
        coordinator.markUnrevealedTimeout(id, alice);
        vm.expectRevert(_badStatus(RoundCoordinator.ParticipantStatus.NONE));
        coordinator.markUnrevealedTimeout(id, bob);
        skip(COMMIT + REVEAL + 1);
        vm.prank(bob); // anyone
        coordinator.markUnrevealedTimeout(id, alice);
        vm.expectRevert(_badStatus(RoundCoordinator.ParticipantStatus.EXPIRED_UNREVEALED));
        coordinator.markUnrevealedTimeout(id, alice);
    }

    function test_CleanRoundIsFinalisedOnceByTheOperator() public {
        uint256 id = _revealedRound(one(alice));
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(Ownable.OwnableUnauthorizedAccount.selector, alice));
        coordinator.finalizeRound(id, "cid");
        coordinator.finalizeRound(id, "cid");
        assertPhase(id, RoundCoordinator.RoundPhase.FINALIZED);
        (,,,, string memory model, string memory cid) = coordinator.rounds(id);
        assertEq(model, "DistilBERT-v1");
        assertEq(cid, "cid");
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        coordinator.finalizeRound(id, "other");
        vm.prank(reporter);
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        engine.proposeAnomalyReport(id, keccak256("m"), one(alice), "cid");
    }

    function test_FinaliseChecks() public {
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        coordinator.finalizeRound(99, "cid");
        uint256 id = coordinator.startNewRound("m", COMMIT, REVEAL);
        vm.expectRevert(RoundCoordinator.WindowStillOpen.selector);
        coordinator.finalizeRound(id, "cid");
    }

    function test_OwnerCannotFinaliseWhileAReportIsOpen() public {
        uint256 id = _revealedRound(nodes(1, 2));
        _propose(id, one(alice));
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        coordinator.finalizeRound(id, "cid");
    }

    function test_OnlyTheEngineVerifies() public {
        vm.expectRevert(RoundCoordinator.Unauthorized.selector);
        coordinator.beginVerification(1, "cid");
        vm.expectRevert(RoundCoordinator.Unauthorized.selector);
        coordinator.completeVerification(1, new address[](0));
        vm.prank(address(engine));
        vm.expectRevert(RoundCoordinator.InvalidRoundPhase.selector);
        coordinator.completeVerification(1, new address[](0));
    }

    function test_UnknownRoundIsNotSettled() public view {
        assertFalse(coordinator.isSettled(99));
    }
}
