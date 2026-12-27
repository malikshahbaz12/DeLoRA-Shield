// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ReportCouncil} from "../src/ReportCouncil.sol";
import {SlashingEngine} from "../src/SlashingEngine.sol";
import {Base} from "./Base.t.sol";

contract ReportCouncilTest is Base {
    uint256 internal constant VALIDATORS = 5;
    uint256 internal constant THRESHOLD = 3;
    bytes32 internal constant EVIDENCE = keccak256("verdict table");

    ReportCouncil internal council;
    /// @dev Keys, ordered by their addresses.
    uint256[] internal keys;

    function setUp() public override {
        super.setUp();
        for (uint256 i = 0; i < VALIDATORS; ++i) {
            keys.push(uint256(keccak256(abi.encode("validator", i))));
        }
        for (uint256 i = 1; i < VALIDATORS; ++i) {
            for (uint256 j = i; j > 0 && vm.addr(keys[j]) < vm.addr(keys[j - 1]); --j) {
                (keys[j], keys[j - 1]) = (keys[j - 1], keys[j]);
            }
        }
        council = new ReportCouncil(_addresses(VALIDATORS), THRESHOLD);
        council.setEngine(address(engine));
        engine.setAuthorizedReporter(address(council));
    }

    function _addresses(uint256 n) internal view returns (address[] memory out) {
        out = new address[](n);
        for (uint256 i = 0; i < n; ++i) {
            out[i] = vm.addr(keys[i]);
        }
    }

    /// @dev Three nodes commit and reveal; the reveal window is over.
    function _round() internal returns (uint256 id) {
        id = coordinator.startNewRound("run/round-000", COMMIT, REVEAL);
        for (uint256 i = 0; i < 3; ++i) {
            address n = node(i);
            token.transfer(n, MIN_STAKE);
            vm.startPrank(n);
            token.approve(address(vault), MIN_STAKE);
            vault.depositStake(MIN_STAKE);
            coordinator.submitCommitment(
                id, coordinator.computeExpectedCommitment(n, id, bytes32(i + 1), bytes32(i + 9))
            );
            vm.stopPrank();
        }
        vm.warp(block.timestamp + COMMIT + 1);
        for (uint256 i = 0; i < 3; ++i) {
            vm.prank(node(i));
            coordinator.revealUpdate(id, bytes32(i + 1), bytes32(i + 9), "");
        }
        vm.warp(block.timestamp + REVEAL + 1);
    }

    function _sign(uint256 key, uint256 id, address[] memory bad)
        internal
        view
        returns (bytes memory)
    {
        (uint8 v, bytes32 r, bytes32 s) =
            vm.sign(key, council.reportDigest(id, EVIDENCE, bad, "cid"));
        return abi.encodePacked(r, s, v);
    }

    function _signatures(uint256 id, address[] memory bad, uint256 from, uint256 n)
        internal
        view
        returns (bytes[] memory out)
    {
        out = new bytes[](n);
        for (uint256 i = 0; i < n; ++i) {
            out[i] = _sign(keys[from + i], id, bad);
        }
    }

    function test_enoughValidatorsSlashAnAttacker() public {
        uint256 id = _round();
        address[] memory bad = one(node(0));
        council.propose(id, EVIDENCE, bad, "cid", _signatures(id, bad, 1, THRESHOLD));
        vm.warp(block.timestamp + DISPUTE + 1);
        engine.finalizeAndExecuteSlash(id);
        assertEq(vault.stakedBalances(node(0)), 0);
        assertTrue(vault.isSlashedAndBlacklisted(node(0)));
        assertGt(vault.stakedBalances(node(1)), MIN_STAKE);
    }

    function test_oneDishonestReporterCannotSlash() public {
        uint256 id = _round();
        address[] memory bad = one(node(0));
        vm.prank(vm.addr(keys[0]));
        vm.expectRevert(SlashingEngine.OnlyAuthorizedReporter.selector);
        engine.proposeAnomalyReport(id, EVIDENCE, bad, "cid");

        bytes[] memory few = _signatures(id, bad, 0, THRESHOLD - 1);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReportCouncil.TooFewSignatures.selector, THRESHOLD - 1, THRESHOLD
            )
        );
        council.propose(id, EVIDENCE, bad, "cid", few);
    }

    function test_oneSignatureDoesNotCountTwice() public {
        uint256 id = _round();
        address[] memory bad = one(node(0));
        bytes[] memory s = _signatures(id, bad, 0, THRESHOLD);
        s[1] = s[0];
        vm.expectRevert(ReportCouncil.SignersNotAscending.selector);
        council.propose(id, EVIDENCE, bad, "cid", s);
    }

    function test_aStrangersSignatureIsRefused() public {
        uint256 id = _round();
        address[] memory bad = one(node(0));
        uint256 stranger = 1;
        while (vm.addr(stranger) < vm.addr(keys[1])) ++stranger;
        bytes[] memory s = _signatures(id, bad, 0, THRESHOLD);
        s[2] = _sign(stranger, id, bad);
        vm.expectRevert(
            abi.encodeWithSelector(ReportCouncil.NotAValidator.selector, vm.addr(stranger))
        );
        council.propose(id, EVIDENCE, bad, "cid", s);
    }

    /// @dev Signatures for one node, round or council say nothing about another.
    function test_signaturesCannotBeUsedForSomethingElse() public {
        uint256 id = _round();
        bytes[] memory s = _signatures(id, one(node(0)), 0, THRESHOLD);
        vm.expectRevert();
        council.propose(id, EVIDENCE, one(node(1)), "cid", s);
        vm.expectRevert();
        council.propose(id + 1, EVIDENCE, one(node(0)), "cid", s);
        ReportCouncil other = new ReportCouncil(_addresses(VALIDATORS), THRESHOLD);
        assertNotEq(
            other.reportDigest(id, EVIDENCE, one(node(0)), "cid"),
            council.reportDigest(id, EVIDENCE, one(node(0)), "cid")
        );
    }

    function test_theEngineIsSetOnceByTheDeployer() public {
        vm.expectRevert(ReportCouncil.AlreadyConfigured.selector);
        council.setEngine(address(1));
        ReportCouncil fresh = new ReportCouncil(_addresses(1), 1);
        vm.prank(node(0));
        vm.expectRevert(ReportCouncil.Unauthorized.selector);
        fresh.setEngine(address(engine));
        vm.expectRevert(ReportCouncil.InvalidParameter.selector);
        fresh.setEngine(address(0));
    }

    function test_withoutAnEngineNothingIsPassedOn() public {
        ReportCouncil fresh = new ReportCouncil(_addresses(1), 1);
        vm.expectRevert(ReportCouncil.InvalidParameter.selector);
        fresh.propose(1, EVIDENCE, one(node(0)), "cid", new bytes[](1));
    }

    function test_aCouncilNeedsAMajorityOfDifferentValidators() public {
        bytes4 want = ReportCouncil.InvalidParameter.selector;
        bytes memory code = type(ReportCouncil).creationCode;
        address[] memory twice = _addresses(2);
        twice[1] = twice[0];
        assertCreateReverts(abi.encodePacked(code, abi.encode(_addresses(4), 2)), want);
        assertCreateReverts(abi.encodePacked(code, abi.encode(_addresses(3), 4)), want);
        assertCreateReverts(abi.encodePacked(code, abi.encode(_addresses(0), 0)), want);
        assertCreateReverts(abi.encodePacked(code, abi.encode(twice, 2)), want);
        assertEq(council.validators().length, VALIDATORS);
    }
}
