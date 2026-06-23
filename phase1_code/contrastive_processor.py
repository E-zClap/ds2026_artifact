"""
Physics-Aware Contrastive Logits Processor (PACD).

Core implementation of contrastive decoding with:
  1. Adaptive Plausibility Constraint (V_head)
  2. Syntax Masking (physical-token-only penalty)
  3. Configurable contrastive strength (alpha)

Integrates with Hugging Face `model.generate()` via the
`logits_processor` argument.
"""

import torch
import torch.nn.functional as F
from transformers import LogitsProcessor, PreTrainedModel
from typing import Optional


class PhysicsAwareContrastiveProcessor(LogitsProcessor):
    """
    At each autoregressive step, this processor:

    1.  Runs a forward pass through the amateur model to obtain z_ama.
    2.  Computes the expert plausibility set V_head from the expert logits.
    3.  Applies the contrastive penalty (z_exp - alpha * z_ama) ONLY to
        tokens that are BOTH in V_head AND in the physical-keyword mask.
    4.  Tokens in V_head but outside the mask keep their expert logits.
    5.  Tokens outside V_head are set to -inf.

    Parameters
    ----------
    amateur_model : PreTrainedModel
        The amateur model (scale-decayed or LoRA-adapted).
    syntax_mask : torch.Tensor
        Boolean tensor [vocab_size]. True = physical keyword token.
    alpha : float
        Contrastive penalty strength.
    alpha_max : float
        Truncation threshold for the Adaptive Plausibility Constraint.
        Only tokens with p_exp >= alpha_max * max(p_exp) are in V_head.
    """

    def __init__(
        self,
        amateur_model: PreTrainedModel,
        syntax_mask: torch.Tensor,
        alpha: float = 0.5,
        alpha_max: float = 0.1,
    ):
        super().__init__()
        self.amateur_model = amateur_model
        self.syntax_mask = syntax_mask      # [vocab_size], bool
        self.alpha = alpha
        self.alpha_max = alpha_max
        self._amateur_past_kv: Optional[tuple] = None
        self._step: int = 0

    def reset(self) -> None:
        """Reset the amateur model KV cache between generations."""
        self._amateur_past_kv = None
        self._step = 0

    @torch.no_grad()
    def __call__(
        self, input_ids: torch.LongTensor, scores: torch.FloatTensor
    ) -> torch.FloatTensor:
        """
        Parameters
        ----------
        input_ids : [batch, seq_len]
            Full token sequence generated so far (prompt + decoded tokens).
        scores : [batch, vocab_size]
            Expert model's unnormalized logits for the current position.

        Returns
        -------
        adjusted_scores : [batch, vocab_size]
        """
        device = scores.device
        batch_size, vocab_size = scores.shape

        # Ensure mask is on the correct device
        mask = self.syntax_mask.to(device)
        if mask.shape[0] != vocab_size:
            raise RuntimeError(
                f"Syntax mask size ({mask.shape[0]}) does not match "
                f"expert vocab size ({vocab_size}). Rebuild the mask "
                f"with the expert tokenizer."
            )

        # ----- Amateur forward pass (with KV cache) -----
        if self._amateur_past_kv is None:
            # First step: process the full prompt
            amateur_out = self.amateur_model(
                input_ids, use_cache=True
            )
        else:
            # Subsequent steps: process only the last token
            amateur_out = self.amateur_model(
                input_ids[:, -1:],
                past_key_values=self._amateur_past_kv,
                use_cache=True,
            )
        self._amateur_past_kv = amateur_out.past_key_values
        amateur_logits = amateur_out.logits[:, -1, :]  # [batch, amateur_vocab]

        # Handle vocab-size mismatch caused by embedding-matrix padding
        # (e.g. Qwen2.5-Coder 7B has 152064 vs 1.5B has 151936).
        # The extra positions are never produced by the tokenizer, so we
        # pad the smaller side with -inf and exclude those positions from
        # the contrastive penalty.
        amateur_vocab = amateur_logits.shape[-1]
        if amateur_vocab < vocab_size:
            amateur_logits = F.pad(
                amateur_logits, (0, vocab_size - amateur_vocab), value=float("-inf")
            )
        elif amateur_vocab > vocab_size:
            amateur_logits = amateur_logits[:, :vocab_size]

        # ----- Adaptive Plausibility Constraint (V_head) -----
        expert_probs = F.softmax(scores, dim=-1)                 # [batch, vocab]
        max_prob = expert_probs.max(dim=-1, keepdim=True).values  # [batch, 1]
        v_head = expert_probs >= (self.alpha_max * max_prob)      # [batch, vocab]

        # ----- Contrastive penalty with syntax masking -----
        # Use log-probabilities so that partial masking does not introduce
        # a spurious Z_ama^{-alpha} bias against penalty tokens.
        expert_lp = F.log_softmax(scores, dim=-1)       # [batch, vocab]
        amateur_lp = F.log_softmax(amateur_logits, dim=-1)  # [batch, vocab]

        adjusted = expert_lp.clone()

        # Penalty applies only to tokens in V_head AND in the physical mask.
        # If vocab was padded, exclude the padded range (amateur_lp is -inf there).
        penalty_region = v_head & mask.unsqueeze(0)  # [batch, vocab]
        if amateur_vocab < vocab_size:
            valid = torch.ones(vocab_size, dtype=torch.bool, device=device)
            valid[amateur_vocab:] = False
            penalty_region = penalty_region & valid.unsqueeze(0)
        adjusted[penalty_region] = (
            expert_lp[penalty_region] - self.alpha * amateur_lp[penalty_region]
        )
        # Tokens in V_head but NOT in the mask keep expert log-probs (no change)

        # Tokens outside V_head are zeroed out
        adjusted[~v_head] = float("-inf")

        self._step += 1
        return adjusted
