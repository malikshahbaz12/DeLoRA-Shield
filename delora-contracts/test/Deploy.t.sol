// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {Test} from "forge-std/Test.sol";
import {Deploy} from "../script/Deploy.sol";
import {DeployArbitrumSepolia} from "../script/DeployArbitrumSepolia.s.sol";
import {DeployLocal} from "../script/DeployLocal.s.sol";

contract DeployHarness is Deploy {
    function deploy(Config memory c) external returns (Deployed memory) {
        c.deployer = address(this);
        return _deployAll(c);
    }
}

contract DeployTest is Test {
    Deploy.Config internal c = Deploy.Config({
        deployer: address(0),
        reporter: makeAddr("reporter"),
        arbiter: makeAddr("arbiter"),
        governor: address(0),
        timelockDelay: 2 days,
        initialSupply: 1_000_000 ether,
        minimumStake: 100 ether,
        maxParticipants: 64,
        reportWindow: 3 days,
        disputeWindow: 3 days,
        appealWindow: 3 days,
        validators: new address[](0),
        threshold: 0
    });

    function test_WithValidatorsTheCouncilIsTheReporter() public {
        c.validators = new address[](3);
        for (uint256 i = 0; i < 3; ++i) {
            c.validators[i] = address(uint160(i + 1));
        }
        c.threshold = 2;
        DeployHarness h = new DeployHarness();
        Deploy.Deployed memory d = h.deploy(c);
        assertEq(d.engine.authorizedReporter(), address(d.council));
        assertEq(address(d.council.engine()), address(d.engine));
        assertEq(d.council.threshold(), 2);
    }

    function test_TestnetParametersBelongToTheTimelock() public {
        c.governor = makeAddr("governor");
        DeployHarness h = new DeployHarness();
        Deploy.Deployed memory d = h.deploy(c);
        TimelockController lock = TimelockController(payable(d.timelock));
        assertEq(d.engine.owner(), d.timelock);
        assertEq(d.token.owner(), d.timelock);
        assertEq(d.vault.owner(), address(0));
        assertEq(d.coordinator.owner(), address(h)); // the operator starts rounds
        assertEq(lock.getMinDelay(), 2 days);
        assertTrue(lock.hasRole(lock.PROPOSER_ROLE(), c.governor));
        assertFalse(lock.hasRole(lock.DEFAULT_ADMIN_ROLE(), address(h)));
        assertFalse(lock.hasRole(lock.DEFAULT_ADMIN_ROLE(), c.governor));
        assertEq(d.vault.slashingEngine(), address(d.engine));
        assertEq(d.coordinator.slashingEngine(), address(d.engine));
    }

    function test_LocalParametersBelongToTheDeployer() public {
        DeployHarness h = new DeployHarness();
        Deploy.Deployed memory d = h.deploy(c);
        assertEq(d.timelock, address(0));
        assertEq(d.engine.owner(), address(h));
    }

    function test_TheSealsBelongToTheRoundsOfThisDeployment() public {
        DeployHarness h = new DeployHarness();
        Deploy.Deployed memory d = h.deploy(c);
        assertEq(address(d.seals.coordinator()), address(d.coordinator));
        vm.startPrank(address(h)); // the operator
        uint256 id = d.coordinator.startNewRound("run/round-000", 600, 600);
        d.seals.seal(id, keccak256("table"));
        assertEq(d.seals.sealOf(id), keccak256("table"));
    }

    function test_ScriptsRefuseOtherChains() public {
        DeployLocal local = new DeployLocal();
        DeployArbitrumSepolia sepolia = new DeployArbitrumSepolia();
        vm.expectRevert(abi.encodeWithSelector(DeployArbitrumSepolia.WrongChain.selector, 31337));
        sepolia.run();
        vm.chainId(421614);
        vm.expectRevert(abi.encodeWithSelector(DeployLocal.LocalChainOnly.selector, 421614));
        local.run();
        vm.prank(0x1804c8AB1F12E6bbf3894d4083f33e07309d1f38);
        vm.expectRevert(DeployArbitrumSepolia.NoSender.selector);
        sepolia.run();
    }

    function _env(address reporter, address arbiter, address governor, string memory delay)
        internal
    {
        vm.setEnv("DELORA_REPORTER", vm.toString(reporter));
        vm.setEnv("DELORA_ARBITER", vm.toString(arbiter));
        vm.setEnv("DELORA_GOVERNOR", vm.toString(governor));
        vm.setEnv("DELORA_TIMELOCK_DELAY", delay);
    }

    function test_TestnetScriptNeedsATimelockAndSeparateKeys() public {
        DeployArbitrumSepolia script = new DeployArbitrumSepolia();
        vm.chainId(421614);
        (address dep, address r, address a) = (makeAddr("deployer"), c.reporter, c.arbiter);
        address g = makeAddr("governor");
        bytes4 timelock = DeployArbitrumSepolia.TimelockRequired.selector;
        bytes4 keys = DeployArbitrumSepolia.KeysMustDiffer.selector;

        _expect(script, dep, r, a, address(0), "3600", timelock);
        _expect(script, dep, r, a, g, "0", timelock);
        _expect(script, dep, g, a, g, "3600", keys);
        _expect(script, dep, r, g, g, "3600", keys);
        _expect(script, dep, r, a, dep, "3600", keys);
        _expect(script, dep, dep, a, g, "3600", keys);
        _expect(script, dep, r, dep, g, "3600", keys);
    }

    function _expect(
        DeployArbitrumSepolia script,
        address deployer,
        address reporter,
        address arbiter,
        address governor,
        string memory delay,
        bytes4 want
    ) internal {
        _env(reporter, arbiter, governor, delay);
        vm.prank(deployer);
        vm.expectRevert(want);
        script.run();
    }
}
