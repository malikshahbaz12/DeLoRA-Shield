// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Deploy} from "./Deploy.sol";

/// @notice Deploys to a local Anvil chain. Roles are Anvil's first three accounts, whose keys are
///         public: the script refuses any other chain.
/// @dev forge script script/DeployLocal.s.sol --rpc-url anvil --broadcast
contract DeployLocal is Deploy {
    uint256 internal constant ANVIL_CHAIN_ID = 31337;
    string internal constant ANVIL_MNEMONIC =
        "test test test test test test test test test test test junk";

    error LocalChainOnly(uint256 chainId);

    function run() external returns (Deployed memory d) {
        if (block.chainid != ANVIL_CHAIN_ID) revert LocalChainOnly(block.chainid);
        uint256 key = vm.deriveKey(ANVIL_MNEMONIC, 0);
        (address[] memory validators, uint256 threshold) = _council();
        Config memory c = Config({
            deployer: vm.addr(key),
            reporter: vm.addr(vm.deriveKey(ANVIL_MNEMONIC, 1)),
            arbiter: vm.addr(vm.deriveKey(ANVIL_MNEMONIC, 2)),
            governor: address(0),
            timelockDelay: 0,
            initialSupply: 1_000_000 ether,
            minimumStake: 100 ether,
            maxParticipants: 64,
            reportWindow: 1 hours,
            disputeWindow: 1 hours,
            appealWindow: 1 hours,
            validators: validators,
            threshold: threshold
        });
        vm.startBroadcast(key);
        d = _deployAll(c);
        vm.stopBroadcast();
        _write(c, d);
    }
}
