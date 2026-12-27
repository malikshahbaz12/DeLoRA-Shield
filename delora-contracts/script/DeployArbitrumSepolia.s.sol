// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Deploy} from "./Deploy.sol";

/// @notice Deploys to Arbitrum Sepolia (testnet) with a timelock as owner of the parameters.
/// @dev The signer comes from an encrypted keystore, never from a file or argument here:
///
///      cast wallet import delora-deployer --interactive
///      DELORA_REPORTER=0x.. DELORA_ARBITER=0x.. DELORA_GOVERNOR=0x.. \
///        forge script script/DeployArbitrumSepolia.s.sol --rpc-url arbitrum_sepolia \
///        --account delora-deployer --sender 0x<deployer> --broadcast
///
///      DELORA_TIMELOCK_DELAY (seconds) is optional, default 2 days.
contract DeployArbitrumSepolia is Deploy {
    uint256 internal constant ARBITRUM_SEPOLIA = 421614;

    error WrongChain(uint256 chainId);
    error NoSender();
    error TimelockRequired();
    error KeysMustDiffer();

    function run() external returns (Deployed memory d) {
        if (block.chainid != ARBITRUM_SEPOLIA) revert WrongChain(block.chainid);
        if (msg.sender == DEFAULT_SENDER) revert NoSender();
        (address[] memory validators, uint256 threshold) = _council();
        Config memory c = Config({
            deployer: msg.sender,
            reporter: vm.envAddress("DELORA_REPORTER"),
            arbiter: vm.envAddress("DELORA_ARBITER"),
            governor: vm.envAddress("DELORA_GOVERNOR"),
            timelockDelay: vm.envOr("DELORA_TIMELOCK_DELAY", uint256(2 days)),
            initialSupply: 1_000_000 ether,
            minimumStake: 100 ether,
            maxParticipants: 64,
            reportWindow: 3 days,
            disputeWindow: 3 days,
            appealWindow: 3 days,
            validators: validators,
            threshold: threshold
        });
        if (c.governor == address(0) || c.timelockDelay == 0) revert TimelockRequired();
        // The engine sees only the timelock as owner, so the key behind it is checked here.
        if (
            c.governor == c.reporter || c.governor == c.arbiter || c.governor == c.deployer
                || c.deployer == c.reporter || c.deployer == c.arbiter
        ) revert KeysMustDiffer();
        vm.startBroadcast();
        d = _deployAll(c);
        vm.stopBroadcast();
        _write(c, d);
    }
}
