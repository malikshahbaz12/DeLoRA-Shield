// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Script.sol";
import "../src/DeLoRAToken.sol";
import "../src/StakingVault.sol";
import "../src/RoundCoordinator.sol";
import "../src/SlashingEngine.sol";

contract DeployLocal is Script {
    event Deployed(address token, address vault, address coordinator, address slasher);

    function run() external returns (address, address, address, address) {
        uint256 deployerPrivateKey = 0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80;
        address deployer = vm.addr(deployerPrivateKey);

        vm.startBroadcast(deployerPrivateKey);

        DeLoRAToken token = new DeLoRAToken(1_000_000 ether);
        uint256 minStake = 100 * 1e18;

        StakingVault vault = new StakingVault(address(token), minStake);
        RoundCoordinator coordinator = new RoundCoordinator(address(vault));
        SlashingEngine slasher = new SlashingEngine(
            address(vault),
            address(coordinator),
            deployer,
            1 hours
        );

        vault.configureContracts(address(coordinator), address(slasher));
        coordinator.setSlashingEngine(address(slasher));

        emit Deployed(address(token), address(vault), address(coordinator), address(slasher));

        vm.stopBroadcast();

        return (address(token), address(vault), address(coordinator), address(slasher));
    }
}
