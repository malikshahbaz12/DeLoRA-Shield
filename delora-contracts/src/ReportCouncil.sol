// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {SlashingEngine} from "./SlashingEngine.sol";

/// @title ReportCouncil
/// @notice The slashing engine's reporter when no single key may accuse (ADR-026). A report goes
///         out only with the signatures of `threshold` different validators, each of whom has
///         judged the round again. Who sends the transaction does not matter.
/// @dev The validators are fixed. Others need another council, which the engine's owner (the
///      timelock) installs with `setAuthorizedReporter`, in public and after its delay.
contract ReportCouncil is EIP712 {
    uint256 public constant VALIDATOR_LIMIT = 32;
    bytes32 public constant REPORT_TYPEHASH = keccak256(
        "Report(uint256 roundId,bytes32 metricsHash,address[] maliciousNodes,string aggregatedModelCID)"
    );

    uint256 public immutable threshold;
    address private immutable _deployer;
    SlashingEngine public engine;
    mapping(address => bool) public isValidator;
    address[] private _validators;

    event EngineSet(address indexed engine);
    event ReportApproved(uint256 indexed roundId, address indexed validator);

    error InvalidParameter();
    error AlreadyConfigured();
    error Unauthorized();
    error TooFewSignatures(uint256 got, uint256 needed);
    error NotAValidator(address signer);
    error SignersNotAscending();

    /// @param threshold_ more than half of the validators, so that two opposite reports can never
    ///        both be approved.
    constructor(address[] memory validators_, uint256 threshold_) EIP712("DeLoRA-Shield", "1") {
        uint256 n = validators_.length;
        if (n == 0 || n > VALIDATOR_LIMIT) revert InvalidParameter();
        if (threshold_ > n || threshold_ * 2 <= n) revert InvalidParameter();
        for (uint256 i = 0; i < n; ++i) {
            address v = validators_[i];
            if (v == address(0) || isValidator[v]) revert InvalidParameter();
            isValidator[v] = true;
            _validators.push(v);
        }
        threshold = threshold_;
        _deployer = msg.sender;
    }

    /// @notice Links the engine, which is deployed after its reporter. Works once.
    function setEngine(address engine_) external {
        if (msg.sender != _deployer) revert Unauthorized();
        if (address(engine) != address(0)) revert AlreadyConfigured();
        if (engine_ == address(0)) revert InvalidParameter();
        engine = SlashingEngine(engine_);
        emit EngineSet(engine_);
    }

    function validators() external view returns (address[] memory) {
        return _validators;
    }

    /// @notice What a validator signs (EIP-712): bound to this chain, this council and the round.
    function reportDigest(
        uint256 roundId,
        bytes32 metricsHash,
        address[] calldata maliciousNodes,
        string calldata aggregatedModelCID
    ) public view returns (bytes32) {
        return _hashTypedDataV4(
            keccak256(
                abi.encode(
                    REPORT_TYPEHASH,
                    roundId,
                    metricsHash,
                    keccak256(abi.encodePacked(maliciousNodes)),
                    keccak256(bytes(aggregatedModelCID))
                )
            )
        );
    }

    /// @notice Passes a report on to the engine. Anyone may call it who has the signatures.
    /// @param signatures ordered by the signer's address, so that none can count twice.
    function propose(
        uint256 roundId,
        bytes32 metricsHash,
        address[] calldata maliciousNodes,
        string calldata aggregatedModelCID,
        bytes[] calldata signatures
    ) external {
        if (address(engine) == address(0)) {
            revert InvalidParameter();
        }
        if (signatures.length < threshold) revert TooFewSignatures(signatures.length, threshold);
        bytes32 digest = reportDigest(roundId, metricsHash, maliciousNodes, aggregatedModelCID);
        address last = address(0);
        for (uint256 i = 0; i < signatures.length; ++i) {
            address signer = ECDSA.recover(digest, signatures[i]);
            if (signer <= last) revert SignersNotAscending();
            if (!isValidator[signer]) revert NotAValidator(signer);
            last = signer;
            emit ReportApproved(roundId, signer);
        }
        engine.proposeAnomalyReport(roundId, metricsHash, maliciousNodes, aggregatedModelCID);
    }
}
