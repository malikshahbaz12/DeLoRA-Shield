#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 1 — Single-Node LoRA Baseline Client
Script: delora-client/client_node.py

Loads config from YAML, trains a LoRASequenceClassifier on synthetic data,
and saves the adapter to .safetensors format.

Usage:
    python3 client_node.py --config configs/lora_baseline.yaml
"""

import os
import sys
import argparse
from typing import Dict, List, Tuple, Any

import numpy as np
import yaml
from safetensors.numpy import save_file

# ---------------------------------------------------------------------------
# LoRA Layer
# ---------------------------------------------------------------------------

class LoRAProjectionLayer:
    """
    Self-attention projection adapter with LoRA factorization: h = W_0 x + (alpha/r) * B * A * x.
    Only lora_A and lora_B are trained; W_0 is frozen.
    """

    def __init__(self, d_in: int, d_out: int, r: int, alpha: int, seed: int = 42):
        self.d_in = d_in
        self.d_out = d_out
        self.r = r
        self.alpha = alpha
        self.scaling = alpha / r

        rng = np.random.default_rng(seed)
        # Frozen base weight (orthogonal-like random init)
        self.W_0 = (rng.standard_normal((d_out, d_in)) / np.sqrt(d_in)).astype(np.float32)

        # Trainable LoRA matrices: A ~ N(0, 1/d_in), B = 0
        self.lora_A = (rng.standard_normal((r, d_in)) / np.sqrt(d_in)).astype(np.float32)
        self.lora_B = np.zeros((d_out, r), dtype=np.float32)

        # AdamW optimizer state
        self.m_A = np.zeros_like(self.lora_A)
        self.v_A = np.zeros_like(self.lora_A)
        self.m_B = np.zeros_like(self.lora_B)
        self.v_B = np.zeros_like(self.lora_B)
        self.t = 0

    def forward(self, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        x: (batch, d_in)
        Returns: (h, z) where h is output and z = A*x is the low-rank intermediate.
        """
        z = x @ self.lora_A.T                       # (batch, r)
        adapter_out = self.scaling * (z @ self.lora_B.T)  # (batch, d_out)
        base_out = x @ self.W_0.T                   # (batch, d_out)
        return base_out + adapter_out, z

    def backward_and_step(
        self,
        x: np.ndarray,
        z: np.ndarray,
        grad_out: np.ndarray,
        lr: float,
        weight_decay: float,
    ) -> None:
        """
        Analytical AdamW gradient update:
            dL/dB = (scaling / batch) * grad_out^T * z
            dL/dA = (scaling / batch) * (grad_out * B)^T * x (chain through z)
        """
        batch = x.shape[0]
        grad_B = (self.scaling / batch) * (grad_out.T @ z)      # (d_out, r)
        grad_z = (grad_out @ self.lora_B) * self.scaling        # (batch, r)
        grad_A = (1.0 / batch) * (grad_z.T @ x)                 # (r, d_in)

        self.t += 1
        beta1, beta2, eps = 0.9, 0.999, 1e-8

        def adamw_step(param, m, v, grad):
            m = beta1 * m + (1 - beta1) * grad
            v = beta2 * v + (1 - beta2) * (grad ** 2)
            m_hat = m / (1 - beta1 ** self.t)
            v_hat = v / (1 - beta2 ** self.t)
            param -= lr * (m_hat / (np.sqrt(v_hat) + eps) + weight_decay * param)
            return param, m, v

        self.lora_B, self.m_B, self.v_B = adamw_step(self.lora_B, self.m_B, self.v_B, grad_B)
        self.lora_A, self.m_A, self.v_A = adamw_step(self.lora_A, self.m_A, self.v_A, grad_A)


# ---------------------------------------------------------------------------
# LoRA Sequence Classifier
# ---------------------------------------------------------------------------

class LoRASequenceClassifier:
    """
    Multi-layer sequence classifier with LoRA adapters on q_proj and v_proj only.
    Uses a simple token embedding + mean-pool + LoRA-modulated MLP classifier.
    """

    def __init__(
        self,
        vocab_size: int = 500,
        d_model: int = 256,
        num_layers: int = 4,
        num_classes: int = 4,
        r: int = 8,
        alpha: int = 16,
        seed: int = 42,
    ):
        self.vocab_size = vocab_size
        self.d_model = d_model
        self.num_layers = num_layers
        self.num_classes = num_classes
        self.r = r
        self.alpha = alpha

        rng = np.random.default_rng(seed)

        # Frozen token embedding table
        self.embedding = (rng.standard_normal((vocab_size, d_model)) / np.sqrt(d_model)).astype(np.float32)

        # LoRA layers (q_proj, v_proj per transformer layer)
        self.layers: List[Dict[str, LoRAProjectionLayer]] = []
        for l_idx in range(num_layers):
            self.layers.append({
                "q_proj": LoRAProjectionLayer(d_model, d_model, r, alpha, seed=seed + l_idx * 2),
                "v_proj": LoRAProjectionLayer(d_model, d_model, r, alpha, seed=seed + l_idx * 2 + 1),
            })

        # Classification head (trainable)
        self.W_head = (rng.standard_normal((num_classes, d_model)) / np.sqrt(d_model)).astype(np.float32)
        self.b_head = np.zeros(num_classes, dtype=np.float32)

    def _tokenize(self, texts: List[str]) -> np.ndarray:
        """Convert text to token id sequences via hash. Each text -> fixed 16-token seq."""
        seq_len = 16
        ids = np.zeros((len(texts), seq_len), dtype=np.int32)
        for i, text in enumerate(texts):
            for j, ch in enumerate(text[:seq_len]):
                ids[i, j] = ord(ch) % self.vocab_size
        return ids

    def forward(self, texts: List[str]) -> Tuple[np.ndarray, List[Dict]]:
        """
        Forward pass through embedding + LoRA layers + classification head.
        Returns: (logits: (batch, num_classes), caches: list of layer caches)
        """
        token_ids = self._tokenize(texts)                        # (batch, seq_len)
        # Mean-pool token embeddings: (batch, d_model)
        x = self.embedding[token_ids].mean(axis=1).astype(np.float32)

        caches = []
        for layer in self.layers:
            cache = {"input": x}
            q_out, q_z = layer["q_proj"].forward(x)
            v_out, v_z = layer["v_proj"].forward(x)
            # Combine: simple sum/2 (simulate attention output)
            x = 0.5 * q_out + 0.5 * v_out
            x = np.tanh(x)                                       # non-linearity
            cache["q_z"] = q_z
            cache["v_z"] = v_z
            caches.append(cache)

        logits = x @ self.W_head.T + self.b_head                 # (batch, num_classes)
        return logits, caches

    def _softmax(self, logits: np.ndarray) -> np.ndarray:
        e = np.exp(logits - logits.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)

    def fit_batch(
        self,
        texts: List[str],
        labels: List[int],
        lr: float,
        weight_decay: float,
    ) -> float:
        """Train one mini-batch. Returns cross-entropy loss."""
        logits, caches = self.forward(texts)
        probs = self._softmax(logits)

        batch = len(texts)
        # Cross-entropy loss
        label_arr = np.array(labels, dtype=np.int32)
        correct_probs = probs[np.arange(batch), label_arr]
        loss = -np.mean(np.log(correct_probs + 1e-9))

        # Gradient of CE loss w.r.t. logits
        grad_logits = probs.copy()
        grad_logits[np.arange(batch), label_arr] -= 1.0
        grad_logits /= batch

        # Classification head update
        h_last = caches[-1]["input"]
        self.W_head -= lr * (grad_logits.T @ h_last)
        self.b_head -= lr * grad_logits.sum(axis=0)

        # Gradient flowing into last layer output
        grad_h = grad_logits @ self.W_head

        # Backprop through layers (reverse order)
        for l_idx in reversed(range(self.num_layers)):
            layer = self.layers[l_idx]
            cache = caches[l_idx]
            x_in = cache["input"]

            # tanh derivative: 1 - tanh^2(pre-activation)
            # We stored the input to tanh, not post; approximate with output
            h_out = x_in if l_idx == 0 else np.tanh(x_in)
            grad_tanh = grad_h * (1.0 - h_out ** 2)

            grad_q = 0.5 * grad_tanh
            grad_v = 0.5 * grad_tanh

            layer["q_proj"].backward_and_step(x_in, cache["q_z"], grad_q, lr, weight_decay)
            layer["v_proj"].backward_and_step(x_in, cache["v_z"], grad_v, lr, weight_decay)

        return float(loss)

    def fit(
        self,
        samples: List[Dict[str, Any]],
        epochs: int,
        batch_size: int,
        lr: float,
        weight_decay: float = 1e-4,
    ) -> Tuple[List[float], float]:
        """Full training loop. Returns (epoch_losses, final_accuracy)."""
        losses = []
        n = len(samples)
        rng = np.random.default_rng(0)

        for ep in range(epochs):
            idxs = rng.permutation(n)
            epoch_loss = 0.0
            steps = 0
            for start in range(0, n, batch_size):
                batch_idx = idxs[start:start + batch_size]
                texts = [samples[i]["text"] for i in batch_idx]
                labels = [samples[i]["label"] for i in batch_idx]
                epoch_loss += self.fit_batch(texts, labels, lr, weight_decay)
                steps += 1
            losses.append(epoch_loss / max(1, steps))
            print(f"  Epoch {ep+1}/{epochs}  loss={losses[-1]:.4f}")

        acc = self.evaluate(samples)
        return losses, acc

    def predict(self, texts: List[str]) -> List[int]:
        logits, _ = self.forward(texts)
        return np.argmax(logits, axis=1).tolist()

    def evaluate(self, samples: List[Dict[str, Any]]) -> float:
        texts = [s["text"] for s in samples]
        labels = [s["label"] for s in samples]
        preds = self.predict(texts)
        return float(np.mean([p == l for p, l in zip(preds, labels)]))

    def export_adapter_state_dict(self) -> Dict[str, np.ndarray]:
        """
        Exports PEFT-compatible adapter state dict with ONLY lora_A and lora_B tensors.
        Target modules: q_proj and v_proj ONLY.
        """
        prefix = "distilbert.transformer.layer"
        state: Dict[str, np.ndarray] = {}
        for l_idx, layer in enumerate(self.layers):
            for proj_name in ("q_proj", "v_proj"):
                proj = layer[proj_name]
                state[f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_A.weight"] = \
                    np.ascontiguousarray(proj.lora_A, dtype=np.float32)
                state[f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_B.weight"] = \
                    np.ascontiguousarray(proj.lora_B, dtype=np.float32)
        return state

    def save_adapter(self, path: str) -> None:
        """Save adapter to .safetensors file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        state = self.export_adapter_state_dict()
        save_file(state, path)
        print(f"[save_adapter] Saved {len(state)} tensors → {path}")

    def load_adapter(self, path: str) -> None:
        """Load adapter weights from .safetensors file."""
        from safetensors.numpy import load_file
        state = load_file(path)
        prefix = "distilbert.transformer.layer"
        for l_idx, layer in enumerate(self.layers):
            for proj_name in ("q_proj", "v_proj"):
                key_A = f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_A.weight"
                key_B = f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_B.weight"
                if key_A in state:
                    layer[proj_name].lora_A = state[key_A].copy()
                if key_B in state:
                    layer[proj_name].lora_B = state[key_B].copy()


# ---------------------------------------------------------------------------
# Data Generation
# ---------------------------------------------------------------------------

def generate_synthetic_data(
    vocab_size: int,
    num_classes: int,
    samples_per_class: int,
    seed: int = 42,
) -> List[Dict[str, Any]]:
    """Generate synthetic text samples with class-discriminative token patterns."""
    rng = np.random.default_rng(seed)
    samples = []
    for cls in range(num_classes):
        for _ in range(samples_per_class):
            # Each class gets a distinctive token distribution
            core_tokens = [chr(0x41 + ((cls * 7 + t) % 26)) for t in range(8)]
            noise_tokens = [chr(0x41 + rng.integers(0, 26)) for _ in range(8)]
            text = "".join(core_tokens + noise_tokens)
            samples.append({"text": text, "label": cls})
    rng.shuffle(samples)
    return samples


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="DeLoRA-Shield Phase 1 — Baseline LoRA Client")
    parser.add_argument(
        "--config",
        default="configs/lora_baseline.yaml",
        help="Path to YAML config file",
    )
    args = parser.parse_args()

    # Load config
    with open(args.config, "r") as f:
        cfg = yaml.safe_load(f)

    model_cfg = cfg["model"]
    lora_cfg = cfg["lora"]
    train_cfg = cfg["training"]
    data_cfg = cfg["data"]
    out_cfg = cfg["output"]

    print(f"[Config] Loaded from {args.config}")
    print(f"  model: {model_cfg['base']}  d_model={model_cfg['d_model']}  layers={model_cfg['num_layers']}")
    print(f"  lora: r={lora_cfg['r']}  alpha={lora_cfg['alpha']}  targets={lora_cfg['target_modules']}")
    print(f"  training: epochs={train_cfg['epochs']}  lr={train_cfg['lr']}")

    # Instantiate model
    model = LoRASequenceClassifier(
        vocab_size=model_cfg["vocab_size"],
        d_model=model_cfg["d_model"],
        num_layers=model_cfg["num_layers"],
        num_classes=model_cfg["num_classes"],
        r=lora_cfg["r"],
        alpha=lora_cfg["alpha"],
    )

    # Generate data
    train_samples = generate_synthetic_data(
        vocab_size=model_cfg["vocab_size"],
        num_classes=model_cfg["num_classes"],
        samples_per_class=data_cfg["samples_per_class"],
    )
    print(f"\n[Data] Generated {len(train_samples)} training samples")

    # Train
    print("\n[Training] Starting LoRA fine-tuning...")
    losses, train_acc = model.fit(
        train_samples,
        epochs=train_cfg["epochs"],
        batch_size=train_cfg["batch_size"],
        lr=train_cfg["lr"],
        weight_decay=train_cfg["weight_decay"],
    )

    print(f"\n[Results] Final train accuracy: {train_acc*100:.1f}%")
    print(f"[Results] Final train loss:     {losses[-1]:.4f}")

    # Save adapter
    adapter_path = os.path.join(out_cfg["adapter_dir"], "adapter_model.safetensors")
    model.save_adapter(adapter_path)
    print(f"[Done] Adapter saved to: {adapter_path}")


if __name__ == "__main__":
    main()
