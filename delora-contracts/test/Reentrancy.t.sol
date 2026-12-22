// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {Base} from "./Base.t.sol";

/// @dev A token that calls back during every transfer, as an ERC-777 style hook would.
contract HookToken is ERC20 {
    address public target;
    bytes public data;
    bytes4 public seen;
    uint256 public calls;

    constructor() ERC20("hook", "HOOK") {}

    function mint(address to, uint256 amount) external {
        _mint(to, amount);
    }

    function arm(address target_, bytes calldata data_) external {
        (target, data) = (target_, data_);
    }

    function _update(address from, address to, uint256 value) internal override {
        super._update(from, to, value);
        if (target == address(0)) return;
        ++calls;
        (bool ok, bytes memory out) = target.call(data);
        seen = ok ? bytes4(0) : bytes4(out);
    }
}

contract ReentrancyTest is Base {
    bytes4 internal immutable BLOCKED = ReentrancyGuard.ReentrancyGuardReentrantCall.selector;
    HookToken internal hook;

    function setUp() public override {
        hook = new HookToken();
        _deploy(address(hook), CAP);
        // the token itself is a staker, so a re-entered withdrawal would have stake to take
        address[] memory who = nodes(1, 3);
        who[2] = address(hook);
        for (uint256 i = 0; i < 3; ++i) {
            hook.mint(who[i], 200 ether);
            vm.startPrank(who[i]);
            hook.approve(address(vault), type(uint256).max);
            vault.depositStake(100 ether);
            vm.stopPrank();
        }
    }

    function test_WithdrawCannotBeReentered() public {
        hook.arm(address(vault), abi.encodeCall(vault.withdrawStake, (100 ether)));
        vm.prank(node(1));
        vault.withdrawStake(100 ether);
        assertEq(hook.calls(), 1);
        assertEq(hook.seen(), BLOCKED);
        assertEq(vault.stakedBalances(address(hook)), 100 ether);
        assertEq(hook.balanceOf(address(vault)), vault.totalActiveStaked());
    }

    function test_DepositCannotBeReentered() public {
        hook.arm(address(vault), abi.encodeCall(vault.withdrawStake, (100 ether)));
        vm.prank(node(1));
        vault.depositStake(50 ether);
        assertEq(hook.seen(), BLOCKED);
        assertEq(hook.balanceOf(address(vault)), vault.totalActiveStaked());
    }

    function test_SlashCannotBeReentered() public {
        uint256 id = _revealedRound(nodes(1, 2));
        _propose(id, one(node(1)));
        skip(DISPUTE + 1);
        hook.arm(address(engine), abi.encodeCall(engine.finalizeAndExecuteSlash, (id)));
        engine.finalizeAndExecuteSlash(id);
        assertEq(hook.calls(), 1);
        assertEq(hook.seen(), BLOCKED);
        hook.arm(address(0), "");
        assertEq(hook.balanceOf(vault.BURN_ADDRESS()), 50 ether);
        assertEq(hook.balanceOf(address(vault)), vault.totalActiveStaked());
    }
}
