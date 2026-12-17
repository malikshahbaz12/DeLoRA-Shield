"""Factor-averaging audit and the product-mean SVD aggregator (P2-09, ADR-015).

Every other aggregator here averages the LoRA factors: the next global adapter is
(B + mean dB_i)(A + mean dA_i), whose product is not the mean of the clients' products
mean((B + dB_i)(A + dA_i)). The difference is exactly mean(dB_i) mean(dA_i) - mean(dB_i dA_i)
(the terms linear in the deltas agree). :func:`factor_averaging_error` measures it per layer.

``product_mean_svd`` averages the products instead: per layer, the mean of the clients' full
products B_i A_i, truncated to rank r by SVD (the best rank-r approximation in Frobenius norm,
Eckart-Young), split back into factors B' = U_r S_r^(1/2) and A' = S_r^(1/2) V_r^T, returned as
deltas from the global factors. The LoRA scale alpha / r multiplies every product alike and is
left out. This is not FedEx-LoRA (Singhal et al., 2024): FedEx-LoRA keeps the factor average and
folds the residual (mean of products minus product of means) into the frozen base weights; this
lab never changes the base weights, so the residual beyond rank r is dropped instead, and
:func:`product_mean_svd` reports how much of the mean product's energy that drops.

Note that the split changes the factorisation (the gauge) even when the product barely changes:
the factor delta it returns can be large while the product delta is small. Only the product
matters to the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import check_updates

F64 = npt.NDArray[np.float64]
_EPS = 1e-12


def lora_layers(names: Sequence[str]) -> list[str]:
    """Layer prefixes that have both ``<layer>.lora_A.weight`` and ``<layer>.lora_B.weight``."""
    a = {n[: -len(".lora_A.weight")] for n in names if n.endswith(".lora_A.weight")}
    b = {n[: -len(".lora_B.weight")] for n in names if n.endswith(".lora_B.weight")}
    if a != b or not a:
        raise ValueError("updates must hold matching lora_A / lora_B pairs")
    return sorted(a)


def _factors(u: TensorDict, g: TensorDict, layer: str) -> tuple[F64, F64]:
    a_key, b_key = f"{layer}.lora_A.weight", f"{layer}.lora_B.weight"
    return (
        g[b_key].astype(np.float64) + u[b_key].astype(np.float64),
        g[a_key].astype(np.float64) + u[a_key].astype(np.float64),
    )


def factor_averaging_error(
    updates: Sequence[TensorDict], global_adapter: TensorDict
) -> dict[str, Any]:
    """Relative Frobenius error of the product of mean factors against the mean product.

    Per layer and overall (errors and norms summed over layers before dividing):

    * ``rel_to_mean_product``: ||mean(B_i) mean(A_i) - mean(B_i A_i)|| / ||mean(B_i A_i)||;
    * ``rel_to_mean_change``: the same error over ||mean(B_i A_i) - B A||, the size of the change
      the round makes (equal to the first when the global B is zero, as at round 0).
    """
    names = check_updates(updates)
    out: dict[str, Any] = {"layers": {}}
    tot_err = tot_mean = tot_change = 0.0
    for layer in lora_layers(names):
        Bg = global_adapter[f"{layer}.lora_B.weight"].astype(np.float64)
        Ag = global_adapter[f"{layer}.lora_A.weight"].astype(np.float64)
        pairs = [_factors(u, global_adapter, layer) for u in updates]
        mean_prod = np.mean([B @ A for B, A in pairs], axis=0)
        prod_mean = np.mean([B for B, _ in pairs], axis=0) @ np.mean([A for _, A in pairs], axis=0)
        err = float(np.linalg.norm(prod_mean - mean_prod))
        mp = float(np.linalg.norm(mean_prod))
        ch = float(np.linalg.norm(mean_prod - Bg @ Ag))
        out["layers"][layer] = {
            "rel_to_mean_product": err / mp if mp > _EPS else float("nan"),
            "rel_to_mean_change": err / ch if ch > _EPS else float("nan"),
        }
        tot_err += err**2
        tot_mean += mp**2
        tot_change += ch**2
    out["rel_to_mean_product"] = (tot_err / tot_mean) ** 0.5 if tot_mean > 0 else float("nan")
    out["rel_to_mean_change"] = (tot_err / tot_change) ** 0.5 if tot_change > 0 else float("nan")
    return out


def product_mean_svd(
    updates: Sequence[TensorDict], global_adapter: TensorDict
) -> tuple[TensorDict, float]:
    """(factor deltas of the rank-r SVD of the mean product, share of the mean product's energy
    beyond rank r that is dropped), over all layers."""
    names = check_updates(updates)
    out: TensorDict = {}
    dropped = total = 0.0
    for layer in lora_layers(names):
        a_key, b_key = f"{layer}.lora_A.weight", f"{layer}.lora_B.weight"
        r = global_adapter[a_key].shape[0]
        M = np.mean(
            [B @ A for B, A in (_factors(u, global_adapter, layer) for u in updates)], axis=0
        )
        U, S, Vt = np.linalg.svd(M, full_matrices=False)
        root = np.sqrt(S[:r])
        B_new = U[:, :r] * root[None, :]
        A_new = root[:, None] * Vt[:r]
        out[b_key] = (B_new - global_adapter[b_key].astype(np.float64)).astype(np.float32)
        out[a_key] = (A_new - global_adapter[a_key].astype(np.float64)).astype(np.float32)
        dropped += float((S[r:] ** 2).sum())
        total += float((S**2).sum())
    for k in names:  # any tensor that is not a LoRA factor is averaged as usual
        if k not in out:
            out[k] = np.mean([u[k].astype(np.float64) for u in updates], axis=0).astype(np.float32)
    return out, (dropped / total if total > 0 else 0.0)
