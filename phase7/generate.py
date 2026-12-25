"""Answer one Python request with the local 7B model and conditional guidance."""
import argparse
import os
import sys

from . import cache, design, policy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="?", help="Python task, or read it from standard input")
    parser.add_argument("--show-guidance", action="store_true", help="Print the selected instructions without loading MLX")
    parser.add_argument("--seed", type=int, default=design.SEEDS[0])
    parser.add_argument("--greedy", action="store_true", help="Use greedy decoding as in the retention check")
    args = parser.parse_args()
    request = args.request if args.request is not None else sys.stdin.read()
    if not request.strip():
        parser.error("Provide a Python task")
    if args.show_guidance:
        print(policy.guidance(request) or "Default chat template")
        return

    os.environ["HF_HUB_OFFLINE"] = "1"
    from experiment_v2.capability import snapshot
    from mlx_utils import generate_many, load_model

    base = snapshot("7B")
    if base.name != cache.BASE:
        raise ValueError("Wrong base revision")
    model, tok = load_model(str(base))
    model.eval()
    options = dict(design.SETTINGS)
    if args.greedy:
        options["temp"] = 0.0
    answers = generate_many(model, tok, [policy.encode(tok, request)], seed=args.seed, **options)
    print(answers[0])


if __name__ == "__main__":
    main()
