"""Prompt-only candidate. No examples, task labels, generated tests or model selection."""
import re

GUIDES = (
    (r'\b(?:exact(?:ly)?|built-?in|typeerror|subclasses?)\b',
     "For exact built-in types use identity checks like type(x) is int, never isinstance(x, int). "
     "This rejects bool and subclasses. Check container and element types separately. "
     "When types take priority, finish all type checks before inspecting values, even on bad lengths."),
    (r'\b(?:callbacks?|side effects?|without (?:any )?(?:calls?|calling|writing)|no calls?|never call|zero calls?|atomic(?:ally)?|before (?:calling|writing))\b',
     "For all-or-nothing effects use two distinct phases. First validate the ENTIRE input, including "
     "cross-item constraints. Compute a local pending list of arguments without calling the callback. "
     "Only AFTER the validation loop finishes successfully, use a separate loop or comprehension over "
     "pending to invoke the callback. Check a bad final item leaves zero calls. Preserve order and return shape."),
    (r'\b(?:permissionerror|access|grants?|den(?:y|ies|ied|ial)|authori[sz]\w*|private|confidential|tenants?|redact\w*|owners?|allowed|forbidden)\b',
     "For access decisions evaluate all applicable permissions and vetoes before reading protected data. "
     "Check the exact scope and quantifier, including conflicting and duplicate records in either order. "
     "Separate authorization from missing data. Preserve allowed outputs and expose only requested fields."),
    (r'\b(?:limits?|bounds?|inclusive|exclusive|strictly|at most|at least|exceed\w*|capacity|budget|out of range|outside|maximum|minimum|bytes?)\b',
     "Check both equality boundaries and their neighbors, the empty case and an individually impossible item. "
     "Use the specified units. For exact integer arithmetic avoid floating point. Preserve input order."),
    (r'\b(?:raise[sd]?|reject\w*|invalid|malformed|validation|[a-z]+error)\b',
     "For each failure use exactly the specified result. If the contract says return None, do that even for "
     "a bad size or value. Use the actual built-in exception class specified, not a subclass or custom replacement."),
)


def guidance(request):
    """Select instructions by the actual request alone. None preserves the default chat."""
    parts = [text for pattern, text in GUIDES if re.search(pattern, request, re.I)]
    if not parts:
        return None
    return ("Implement the user's Python contract precisely. Apply the following only where relevant. "
            "Do not add restrictions.\n" + "\n".join(parts) +
            "\nCheck your logic silently. Keep the implementation concise. Omit demos and tests unless requested.")


def encode(tokenizer, request, guided=True):
    from mlx_utils import chat_ids
    return chat_ids(tokenizer, request, system=guidance(request) if guided else None)
