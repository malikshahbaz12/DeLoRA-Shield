// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Script.sol";
import "../src/DeLoRAToken.sol";
import "../src/StakingVault.sol";
import "../src/RoundCoordinator.sol";
import "../src/SlashingEngine.sol";

/**
 * @title DeployArbitrumSepolia
 * @notice Production deployment script for Arbitrum Sepolia L2 (Chain ID: 421614)
 */
contract DeployArbitrumSepolia is Script {
    event ArbitrumSepoliaDeployed(
        address indexed token,
        address indexed vault,
        address indexed coordinator,
        address slasher,
        address reporter
    );

    uint256 internal constant DEFAULT_DEPLOYER_KEY =
        0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80;

    function run() external returns (address, address, address, address) {
        uint256 deployerKey = DEFAULT_DEPLOYER_KEY;
        address deployer = vm.addr(deployerKey);
        address reporter = deployer;

        vm.startBroadcast(deployerKey);

        // 1. Deploy ERC-20 utility & collateral token with 1M initial supply
        DeLoRAToken token = new DeLoRAToken(1_000_000 ether);

        // 2. Deploy Staking Vault with 100 DLORA minimum collateral requirement
        uint256 minStake = 100 * 1e18;
        StakingVault vault = new StakingVault(address(token), minStake);

        // 3. Deploy Round Coordinator
        RoundCoordinator coordinator = new RoundCoordinator(address(vault));

        // 4. Deploy Slashing Engine with authorized reporter and 72-hour dispute window
        SlashingEngine slasher = new SlashingEngine(
            address(vault),
            address(coordinator),
            reporter,
            72 hours
        );

        // 5. Wire authorities
        vault.configureContracts(address(coordinator), address(slasher));
        coordinator.setSlashingEngine(address(slasher));

        emit ArbitrumSepoliaDeployed(
            address(token),
            address(vault),
            address(coordinator),
            address(slasher),
            reporter
        );

        vm.stopBroadcast();

        return (address(token), address(vault), address(coordinator), address(slasher));
    }
}
