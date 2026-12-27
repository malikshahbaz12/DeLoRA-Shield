// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoundCoordinator} from "./RoundCoordinator.sol";

/// @title RoundSeals
/// @notice The hash of each round's verdict table, written once (ADR-028). A report carries that
///         hash only when a client is to lose its stake. Here it stands for every round, so that a
///         verdict that somebody changes later, the operator included, no longer fits.
/// @dev Holds no stake and has no right over the other contracts. Nothing can be changed or
///      deleted, and there is no owner of its own: the operator of the rounds seals them.
contract RoundSeals {
    RoundCoordinator public immutable coordinator;
    mapping(uint256 roundId => bytes32 tableHash) public sealOf;

    event RoundSealed(uint256 indexed roundId, bytes32 tableHash);

    error InvalidParameter();
    error Unauthorized();
    error UnknownRound(uint256 roundId);
    error AlreadySealed(uint256 roundId);

    constructor(address coordinator_) {
        if (coordinator_ == address(0)) revert InvalidParameter();
        coordinator = RoundCoordinator(coordinator_);
    }

    /// @notice Seals a round for good.
    /// @param tableHash keccak256 of the canonical JSON of the verdict table.
    function seal(uint256 roundId, bytes32 tableHash) external {
        if (msg.sender != coordinator.owner()) revert Unauthorized();
        if (tableHash == bytes32(0)) revert InvalidParameter();
        if (roundId == 0 || roundId > coordinator.currentRoundId()) revert UnknownRound(roundId);
        if (sealOf[roundId] != bytes32(0)) revert AlreadySealed(roundId);
        sealOf[roundId] = tableHash;
        emit RoundSealed(roundId, tableHash);
    }
}
