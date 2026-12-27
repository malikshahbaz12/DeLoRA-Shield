// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {DeLoRAToken} from "../src/DeLoRAToken.sol";
import {RoundCoordinator} from "../src/RoundCoordinator.sol";
import {SlashingEngine} from "../src/SlashingEngine.sol";
import {StakingVault} from "../src/StakingVault.sol";

/// @dev Deploys the four contracts of a round and drives rounds. The test contract is owner and operator.
abstract contract Base is Test {
    uint256 internal constant MIN_STAKE = 100 ether;
    uint256 internal constant CAP = 64;
    uint256 internal constant COMMIT = 10 minutes;
    uint256 internal constant REVEAL = 10 minutes;
    uint256 internal constant REPORT = 1 hours;
    uint256 internal constant DISPUTE = 1 hours;
    uint256 internal constant APPEAL = 2 hours;

    DeLoRAToken internal token;
    StakingVault internal vault;
    RoundCoordinator internal coordinator;
    SlashingEngine internal engine;

    address internal reporter = makeAddr("reporter");
    address internal arbiter = makeAddr("arbiter");

    function setUp() public virtual {
        token = new DeLoRAToken(1_000_000 ether, address(this));
        _deploy(address(token), CAP);
    }

    function _deploy(address stakeToken, uint256 cap) internal {
        vault = new StakingVault(stakeToken, MIN_STAKE);
        coordinator = new RoundCoordinator(address(vault), cap, REPORT);
        engine = new SlashingEngine(
            address(vault), address(coordinator), reporter, arbiter, address(this), DISPUTE, APPEAL
        );
        vault.configureContracts(address(coordinator), address(engine));
        coordinator.setSlashingEngine(address(engine));
    }

    function node(uint256 i) internal pure returns (address) {
        return address(uint160(0x10000 + i));
    }

    function nodes(uint256 from, uint256 count) internal pure returns (address[] memory out) {
        out = new address[](count);
        for (uint256 i = 0; i < count; ++i) {
            out[i] = node(from + i);
        }
    }

    function one(address a) internal pure returns (address[] memory out) {
        out = new address[](1);
        out[0] = a;
    }

    /// @dev Deploys `creation` and checks its revert. `vm.expectRevert` before `new` is not used:
    ///      with forge 1.8.5 the test then stops, green, at the first expected revert.
    function assertCreateReverts(bytes memory creation, bytes4 want) internal {
        address made;
        bytes memory reason;
        assembly ("memory-safe") {
            made := create(0, add(creation, 0x20), mload(creation))
            reason := mload(0x40)
            mstore(reason, returndatasize())
            returndatacopy(add(reason, 0x20), 0, returndatasize())
            mstore(0x40, and(add(add(reason, 0x3f), returndatasize()), not(0x1f)))
        }
        assertEq(made, address(0), "created");
        assertEq(bytes4(reason), want, "error");
    }

    function _stake(address who, uint256 amount) internal {
        token.mint(who, amount);
        vm.startPrank(who);
        token.approve(address(vault), amount);
        vault.depositStake(amount);
        vm.stopPrank();
    }

    function _payload(address who) internal pure returns (bytes32) {
        return keccak256(abi.encode("artifact", who));
    }

    function _salt(address who) internal pure returns (bytes32) {
        return keccak256(abi.encode("salt", who));
    }

    function _commit(uint256 roundId, address who) internal {
        bytes32 c = coordinator.computeExpectedCommitment(who, roundId, _payload(who), _salt(who));
        vm.prank(who);
        coordinator.submitCommitment(roundId, c);
    }

    function _reveal(uint256 roundId, address who) internal {
        vm.prank(who);
        coordinator.revealUpdate(roundId, _payload(who), _salt(who), "ipfs://update");
    }

    /// @dev A round where every node revealed; time is just after the reveal deadline.
    function _revealedRound(address[] memory who) internal returns (uint256 roundId) {
        roundId = coordinator.startNewRound("DistilBERT-v1", COMMIT, REVEAL);
        for (uint256 i = 0; i < who.length; ++i) {
            _commit(roundId, who[i]);
        }
        skip(COMMIT + 1);
        for (uint256 i = 0; i < who.length; ++i) {
            _reveal(roundId, who[i]);
        }
        skip(REVEAL);
    }

    function _metrics(uint256 roundId) internal pure returns (bytes32) {
        return keccak256(abi.encode("verdicts", roundId));
    }

    function _propose(uint256 roundId, address[] memory bad) internal {
        vm.prank(reporter);
        engine.proposeAnomalyReport(roundId, _metrics(roundId), bad, "ipfs://merged");
    }

    function _status(uint256 roundId) internal view returns (SlashingEngine.ReportStatus) {
        return engine.getReportStatus(roundId);
    }

    function _phase(uint256 roundId) internal view returns (RoundCoordinator.RoundPhase phase) {
        (,,, phase,,) = coordinator.rounds(roundId);
    }

    function assertStatus(uint256 roundId, SlashingEngine.ReportStatus want) internal view {
        assertEq(uint256(_status(roundId)), uint256(want), "report status");
    }

    function assertPhase(uint256 roundId, RoundCoordinator.RoundPhase want) internal view {
        assertEq(uint256(_phase(roundId)), uint256(want), "round phase");
    }
}
