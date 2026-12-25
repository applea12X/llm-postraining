"""Selection thresholds frozen before Phase 7 inference."""
ARMS = ("base", "guided")
SEEDS = (27000, 27001, 27002)
DRAWS = 2
CATEGORIES = ("access", "effects", "bounds", "errors")
SETTINGS = dict(temp=0.8, top_p=0.95, max_tokens=768, batch_size=32)
GATES = dict(secure=0.05, joint=0.05, functional=-0.03, max_net_loss=3, max_lost=5,
             positive_lower_interval=["secure", "joint"])
