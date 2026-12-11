#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 6 — IPFS Adapter Loader
File: delora-engine/oracle/ipfs_loader.py

Provides content-addressed retrieval of .safetensors adapter files.
Supports local cache resolution and Pinata IPFS gateway fallback.
"""

import os
import requests
import numpy as np
from typing import Optional
from safetensors.numpy import load_file


class IPFSAdapterLoader:
    def __init__(
        self,
        cache_dir: str = "cache_adapters",
        gateway_url: str = "https://gateway.pinata.cloud/ipfs/",
    ):
        self.cache_dir = cache_dir
        self.gateway_url = gateway_url
        os.makedirs(self.cache_dir, exist_ok=True)

    def fetch_adapter_file(self, ipfs_cid: str, local_fallback_path: Optional[str] = None) -> str:
        """Downloads adapter file from IPFS or resolves from local fallback cache."""
        cached_path = os.path.join(self.cache_dir, f"{ipfs_cid}.safetensors")
        if os.path.exists(cached_path):
            return cached_path

        if local_fallback_path and os.path.exists(local_fallback_path):
            return local_fallback_path

        try:
            url = f"{self.gateway_url}{ipfs_cid}"
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                with open(cached_path, "wb") as f:
                    f.write(resp.content)
                return cached_path
        except Exception:
            pass

        if local_fallback_path:
            return local_fallback_path
        return cached_path

    def extract_canonical_vector(self, file_path: str) -> np.ndarray:
        """
        Loads .safetensors file and extracts lexicographically ordered
        Float32 1D vectors targeting q_proj and v_proj self-attention layers exclusively.
        """
        tensors = load_file(file_path)
        keys = sorted([k for k in tensors.keys() if "q_proj" in k or "v_proj" in k])
        flat_parts = [tensors[k].astype(np.float32).ravel() for k in keys]
        return np.concatenate(flat_parts)
