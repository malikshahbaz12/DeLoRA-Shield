// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/DeLoRAToken.sol";
import "../src/StakingVault.sol";
import "../src/RoundCoordinator.sol";
import "../src/SlashingEngine.sol";

contract DeLoRAShieldTest is Test {
    DeLoRAToken token;
    StakingVault vault;
    RoundCoordinator coordinator;
    SlashingEngine slashing;

    address reporter = address(0xA11CE);
    address honest1 = address(0x1001);
    address honest2 = address(0x1002);
    address honest3 = address(0x1003);
    address sybil1 = address(0xB071);
    address dropoutNode = address(0xD00D);

    uint256 constant MIN_STAKE = 100 ether;

    function setUp() public {
        token = new DeLoRAToken(1_000_000 ether);
        vault = new StakingVault(address(token), MIN_STAKE);
        coordinator = new RoundCoordinator(address(vault));
        slashing = new SlashingEngine(address(vault), address(coordinator), reporter, 1 hours);

        vault.configureContracts(address(coordinator), address(slashing));
        coordinator.setSlashingEngine(address(slashing));

        address[5] memory nodes = [honest1, honest2, honest3, sybil1, dropoutNode];
        for (uint256 i = 0; i < nodes.length; i++) {
            token.transfer(nodes[i], 1000 ether);
            vm.startPrank(nodes[i]);
            token.approve(address(vault), type(uint256).max);
            vault.depositStake(100 ether);
            vm.stopPrank();
        }
    }

    function test_Improvement1_ContextBoundCommitRejectsCrossClientAndCrossRoundReplay() public {
        uint256 rId = coordinator.startNewRound("TinyLlama-1.1B-v1", 10 minutes, 10 minutes);
        bytes32 payloadHash = keccak256("canonical_float32_lora_bytes");
        bytes32 salt = keccak256("secret_salt_1");

        bytes32 honest1Commit = coordinator.computeExpectedCommitment(
            honest1, rId, "TinyLlama-1.1B-v1", payloadHash, salt
        );

        vm.prank(honest1);
        coordinator.submitCommitment(rId, honest1Commit);

        // Sybil copies honest1's exact commitment hash
        vm.prank(sybil1);
        coordinator.submitCommitment(rId, honest1Commit);

        // Advance into REVEAL window
        vm.warp(block.timestamp + 11 minutes);

        // Honest1 reveals successfully
        vm.prank(honest1);
        coordinator.revealUpdate(rId, payloadHash, salt, "ipfs://cid_honest1");

        // Sybil1 fails to reveal with copied hash because msg.sender is bound inside commitment
        vm.prank(sybil1);
        vm.expectRevert();
        coordinator.revealUpdate(rId, payloadHash, salt, "ipfs://cid_honest1");
    }

    function test_Improvement2_MissingRevealAppliesCooldownNotPoisoningSlash() public {
        uint256 rId = coordinator.startNewRound("DistilBERT-v1", 10 minutes, 10 minutes);
        bytes32 commitHash = keccak256("unrevealed_commit");

        vm.prank(dropoutNode);
        coordinator.submitCommitment(rId, commitHash);

        // Advance past reveal deadline
        vm.warp(block.timestamp + 25 minutes);

        coordinator.markUnrevealedTimeout(rId, dropoutNode);

        assertEq(
            uint256(coordinator.getParticipantStatus(rId, dropoutNode)),
            uint256(RoundCoordinator.ParticipantStatus.EXPIRED_UNREVEALED)
        );
        // Principal collateral is 100% preserved (not slashed)
        assertEq(vault.stakedBalances(dropoutNode), 100 ether);
        assertFalse(vault.isSlashedAndBlacklisted(dropoutNode));
        assertEq(vault.timeoutCount(dropoutNode), 1);

        // Reporter cannot accuse an unrevealed node of model poisoning
        address[] memory mal = new address[](1);
        mal[0] = dropoutNode;
        address[] memory hon = new address[](0);

        vm.prank(reporter);
        vm.expectRevert(
            abi.encodeWithSelector(SlashingEngine.ParticipantNotRevealed.selector, dropoutNode)
        );
        slashing.proposeAnomalyReport(rId, keccak256("report_1"), mal, hon, "ipfs://global");
    }

    function test_Improvement3_and_4_DisputeWindowAndDustFree5050Slashing() public {
        // Give sybil1 an odd wei stake (100 ether + 5 wei) to test division dust across 3 honest nodes
        token.transfer(sybil1, 5);
        vm.prank(sybil1);
        vault.depositStake(5);
        uint256 sybilTotalStake = 100 ether + 5;
        assertEq(vault.stakedBalances(sybil1), sybilTotalStake);

        uint256 rId = coordinator.startNewRound("DistilBERT-v1", 10 minutes, 10 minutes);
        bytes32 pHash = keccak256("weights");
        bytes32 salt = keccak256("salt");

        address[4] memory active = [honest1, honest2, honest3, sybil1];
        for (uint256 i = 0; i < active.length; i++) {
            bytes32 c = coordinator.computeExpectedCommitment(
                active[i], rId, "DistilBERT-v1", pHash, salt
            );
            vm.prank(active[i]);
            coordinator.submitCommitment(rId, c);
        }

        vm.warp(block.timestamp + 11 minutes);
        for (uint256 i = 0; i < active.length; i++) {
            vm.prank(active[i]);
            coordinator.revealUpdate(rId, pHash, salt, "ipfs://cid");
        }

        vm.warp(block.timestamp + 15 minutes);

        address[] memory mal = new address[](1);
        mal[0] = sybil1;
        address[] memory hon = new address[](3);
        hon[0] = honest1;
        hon[1] = honest2;
        hon[2] = honest3;

        // Unauthorized caller reverts
        vm.prank(honest1);
        vm.expectRevert(SlashingEngine.OnlyAuthorizedReporter.selector);
        slashing.proposeAnomalyReport(rId, keccak256("rep"), mal, hon, "ipfs://clean");

        // Authorized reporter proposes report
        vm.prank(reporter);
        slashing.proposeAnomalyReport(rId, keccak256("rep"), mal, hon, "ipfs://clean");

        // Cannot execute before dispute window expires
        vm.expectRevert();
        slashing.finalizeAndExecuteSlash(rId);

        // Advance past 1-hour dispute window and execute slash
        vm.warp(block.timestamp + 61 minutes);
        slashing.finalizeAndExecuteSlash(rId);

        // Verify 0 wei dust stranded: vault token balance == totalActiveStaked == sum of all balances
        uint256 sumBalances = vault.stakedBalances(honest1)
            + vault.stakedBalances(honest2)
            + vault.stakedBalances(honest3)
            + vault.stakedBalances(sybil1)
            + vault.stakedBalances(dropoutNode);

        assertEq(vault.stakedBalances(sybil1), 0);
        assertEq(vault.totalActiveStaked(), sumBalances);
        assertEq(token.balanceOf(address(vault)), vault.totalActiveStaked());
    }
}
