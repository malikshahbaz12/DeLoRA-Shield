// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {Script} from "forge-std/Script.sol";
import {DeLoRAToken} from "../src/DeLoRAToken.sol";
import {ReportCouncil} from "../src/ReportCouncil.sol";
import {RoundCoordinator} from "../src/RoundCoordinator.sol";
import {RoundSeals} from "../src/RoundSeals.sol";
import {SlashingEngine} from "../src/SlashingEngine.sol";
import {StakingVault} from "../src/StakingVault.sol";

/// @dev Shared deployment steps. Writes deployments/<chainId>.json (P4-07).
abstract contract Deploy is Script {
    struct Config {
        address deployer;
        address reporter;
        address arbiter;
        address governor; // proposer and executor of the timelock; zero: no timelock
        uint256 timelockDelay;
        uint256 initialSupply;
        uint256 minimumStake;
        uint256 maxParticipants;
        uint256 reportWindow;
        uint256 disputeWindow;
        uint256 appealWindow;
        address[] validators; // empty: the reporter's key reports alone (ADR-026)
        uint256 threshold;
    }

    struct Deployed {
        DeLoRAToken token;
        StakingVault vault;
        RoundCoordinator coordinator;
        SlashingEngine engine;
        address timelock; // zero on local chains
        ReportCouncil council; // zero without validators
        RoundSeals seals;
    }

    /// @dev Call between startBroadcast and stopBroadcast.
    function _deployAll(Config memory c) internal returns (Deployed memory d) {
        address paramOwner = c.deployer;
        if (c.governor != address(0)) {
            address[] memory governors = new address[](1);
            governors[0] = c.governor;
            // No admin: only the timelock itself can change its roles and delay.
            d.timelock =
                address(new TimelockController(c.timelockDelay, governors, governors, address(0)));
            paramOwner = d.timelock;
        }
        d.token = new DeLoRAToken(c.initialSupply, paramOwner);
        d.vault = new StakingVault(address(d.token), c.minimumStake);
        d.coordinator = new RoundCoordinator(address(d.vault), c.maxParticipants, c.reportWindow);
        address reporter = c.reporter;
        if (c.validators.length != 0) {
            d.council = new ReportCouncil(c.validators, c.threshold);
            reporter = address(d.council);
        }
        d.engine = new SlashingEngine(
            address(d.vault),
            address(d.coordinator),
            reporter,
            c.arbiter,
            paramOwner,
            c.disputeWindow,
            c.appealWindow
        );
        if (reporter != c.reporter) d.council.setEngine(address(d.engine));
        d.vault.configureContracts(address(d.coordinator), address(d.engine));
        d.coordinator.setSlashingEngine(address(d.engine));
        d.seals = new RoundSeals(address(d.coordinator)); // ADR-028
        d.vault.renounceOwnership(); // nothing is left for an owner to do
        // The coordinator stays with the deployer, who operates the rounds.
    }

    /// @dev DELORA_VALIDATORS=0x..,0x.. and DELORA_THRESHOLD; without them there is no council.
    function _council() internal view returns (address[] memory validators, uint256 threshold) {
        validators = vm.envOr("DELORA_VALIDATORS", ",", new address[](0));
        threshold = vm.envOr("DELORA_THRESHOLD", validators.length / 2 + 1);
    }

    /// @dev The newest block as the chain's node counts it: the bridge reads events from there on.
    ///      On Arbitrum `block.number` is the number of the parent chain's block, far smaller, and
    ///      the bridge would first search some hundred million blocks for events.
    function _chainBlock() internal returns (uint256) {
        bytes memory answer = vm.rpc("eth_blockNumber", "[]");
        uint256 number = 0;
        for (uint256 i = 0; i < answer.length; ++i) {
            number = (number << 8) | uint8(answer[i]);
        }
        return number;
    }

    function _write(Config memory c, Deployed memory d) internal {
        string memory k = "contracts";
        vm.serializeAddress(k, "DeLoRAToken", address(d.token));
        vm.serializeAddress(k, "StakingVault", address(d.vault));
        vm.serializeAddress(k, "RoundCoordinator", address(d.coordinator));
        vm.serializeAddress(k, "RoundSeals", address(d.seals));
        string memory contracts_ = vm.serializeAddress(k, "SlashingEngine", address(d.engine));
        if (d.timelock != address(0)) {
            contracts_ = vm.serializeAddress(k, "TimelockController", d.timelock);
        }

        if (address(d.council) != address(0)) {
            contracts_ = vm.serializeAddress(k, "ReportCouncil", address(d.council));
        }

        k = "roles";
        vm.serializeAddress(k, "operator", c.deployer);
        vm.serializeAddress(k, "reporter", c.reporter);
        vm.serializeAddress(k, "arbiter", c.arbiter);
        string memory roles = vm.serializeAddress(
            k, "parameterOwner", d.timelock == address(0) ? c.deployer : d.timelock
        );
        if (c.governor != address(0)) roles = vm.serializeAddress(k, "governor", c.governor);

        k = "parameters"; // strings: JSON numbers lose precision above 2^53
        vm.serializeString(k, "initialSupplyWei", vm.toString(c.initialSupply));
        vm.serializeString(k, "minimumStakeWei", vm.toString(c.minimumStake));
        vm.serializeUint(k, "maxParticipants", c.maxParticipants);
        vm.serializeUint(k, "reportWindowSeconds", c.reportWindow);
        vm.serializeUint(k, "disputeWindowSeconds", c.disputeWindow);
        vm.serializeUint(k, "timelockDelaySeconds", c.timelockDelay);
        string memory parameters = vm.serializeUint(k, "appealWindowSeconds", c.appealWindow);

        k = "deployment";
        vm.serializeUint(k, "chainId", block.chainid);
        vm.serializeUint(k, "blockNumber", _chainBlock());
        vm.serializeString(k, "contracts", contracts_);
        vm.serializeString(k, "roles", roles);
        string memory doc = vm.serializeString(k, "parameters", parameters);
        vm.writeJson(doc, string.concat("deployments/", vm.toString(block.chainid), ".json"));
    }
}
