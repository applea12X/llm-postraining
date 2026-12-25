"""mlx_lm LoRA training with a fix for a wrong attention gradient, clipping and an early stop.
Same arguments as `mlx_lm lora`.

With MLX 0.32.4 and mlx-lm 0.32.2, `mx.fast.scaled_dot_product_attention(mask="causal")` returned wrong
gradients in this 7B bfloat16 model: norms near 1e6 for 108 of the 112 adapter tensors with a gradient,
where a hand-written attention, a float32 call and the same call with a boolean mask all gave about
0.15. The loss itself was right. Adapter a5 diverged from it (training loss 0.20 to 7.5 between
iterations 100 and 160) and a6, which added clipping, did not learn because the wrong values set the
clipping scale. This module passes the boolean mask instead.

It also clips the global gradient norm to 1 and stops once a reported training loss exceeds 1.0 after
iteration 40. A healthy run starts near 0.5 and falls.
"""
import math
import sys

import mlx.core as mx
import mlx.optimizers as optim
from mlx_lm import lora
from mlx_lm.models import qwen2
from mlx_lm.tuner import trainer

MAX_NORM, MAX_LOSS, GRACE = 1.0, 1.0, 40


class Diverged(RuntimeError):
    pass


def check(iteration, loss):
    if not math.isfinite(loss) or iteration > GRACE and loss > MAX_LOSS:
        raise Diverged(f"training loss {loss:.3f} at iteration {iteration}")


def masked(attention):
    """Same attention, with the causal mask as a boolean array."""
    def call(queries, keys, values, cache, scale, mask, **kw):
        if isinstance(mask, str):
            if mask != "causal" or cache is not None:
                raise ValueError("Training expects a plain causal mask")
            mask = mx.tril(mx.ones((queries.shape[2],)*2, dtype=mx.bool_))
        return attention(queries, keys, values, cache=cache, scale=scale, mask=mask, **kw)
    return call


def install():
    qwen2.scaled_dot_product_attention = masked(qwen2.scaled_dot_product_attention)
    update, report = optim.Adam.update, trainer.TrainUI.report_train

    def clipped(self, model, gradients):
        update(self, model, optim.clip_grad_norm(gradients, MAX_NORM)[0])

    def checked(self, iteration, loss, *rest, **kw):
        report(self, iteration, loss, *rest, **kw)
        check(iteration, loss)

    optim.Adam.update, trainer.TrainUI.report_train = clipped, checked


if __name__ == "__main__":
    install()
    try:
        lora.main()
    except Diverged as error:
        sys.exit(f"STOPPED: {error}")
