// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";
import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/// @title DeLoRAToken
/// @notice Testnet stake token. It has no value and the contracts are not audited.
contract DeLoRAToken is ERC20, Ownable {
    constructor(uint256 initialSupply, address initialOwner)
        ERC20("DeLoRA Shield Stake Token", "DLORA")
        Ownable(initialOwner)
    {
        _mint(msg.sender, initialSupply);
    }

    function mint(address to, uint256 amount) external onlyOwner {
        _mint(to, amount);
    }
}
