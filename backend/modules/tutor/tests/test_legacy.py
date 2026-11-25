"""The area → learning-track mapping the `tutor_tracks` migration applies (legacy.py)."""

from __future__ import annotations

from backend.modules.tutor import legacy

# The 69 topics as they stood on 2026-11-25 (id ranges from the restructure brief).
PROB = [
    "Counting & symmetry",
    "Conditional/Bayes",
    "Expectation & indicators",
    "Markov/first-step",
    "Distributions & normal approx",
    "Continuous/geometric",
    "Covariance & correlation",
]
CODE_PLAIN = [
    "Hashing",
    "Two pointers/sliding window",
    "Prefix sums",
    "Stack/queue",
    "Heap",
    "Binary search on answer",
    "Greedy",
    "1D DP",
    "2D DP",
    "Subsequence DP",
    "Maths/number theory",
]
FIN = ["Optiver OA: Orderbooks", "Optiver OA: Likelihood-list"]
ML = [
    "ML: Tensors & autograd",
    "ML: Dataset & DataLoader",
    "ML: Training loop",
    "ML: Evaluation & leakage",
    "ML: CNN",
    "ML: Checkpointing, early stopping, seeding",
    "ML: Optimisers & LR schedulers",
    "ML: Fine-tuning pretrained",
    "ML: sklearn pipelines",
    "ML: LSTM & sequences",
    "ML: Attention & transformer",
    "ML: Debugging",
]
CPP = [
    "C++: Memory, pointers & references",
    "C++: Classes, constructors & const",
    "C++: Inheritance & polymorphism",
    "C++: Move semantics & rule of 3/5/0",
    "C++: Smart pointers & RAII",
    "C++: Templates",
    "C++: STL containers & complexity",
    "C++: Concurrency",
]
SCRATCH = [
    "Scratch: Linear regression & ridge",
    "Scratch: Logistic & softmax regression",
    "Scratch: Evaluation, CV & metrics",
    "Scratch: k-NN & k-means",
    "Scratch: PCA via SVD",
    "Scratch: GMM & EM",
    "Scratch: Decision tree & random forest",
    "Scratch: MLP & backprop",
    "Scratch: Optimisers & initialisation",
    "Scratch: Dropout & normalisation layers",
    "Scratch: Conv layer (im2col)",
    "Scratch: Attention & multi-head",
    "Scratch: Transformer block & tiny GPT",
    "Scratch: Gaussian process regression",
]
CUDA = [
    "CUDA: GPU execution model (SMs, warps, blocks)",
    "CUDA: Memory hierarchy & coalescing",
    "CUDA: Core kernels (vector add, reduction, tiled matmul)",
    "CUDA: Profiling, occupancy & roofline",
    "CUDA: DL kernels (fusion, FlashAttention, Triton)",
]
AGENTS = [
    "Agents: LLM APIs & tool calling",
    "Agents: Agent loop from scratch (ReAct, stop conditions)",
    "Agents: Context & memory management",
    "Agents: Embeddings & RAG",
    "Agents: MCP servers & tools",
    "Agents: Multi-agent orchestration",
    "Agents: Evals & testing",
    "Agents: Observability & monitoring (traces, cost, latency)",
    "Agents: Guardrails, permissions & prompt injection",
    "Agents: Deployment (retries, rate limits, human-in-the-loop)",
]
LIVE: list[tuple[int, str, str]] = []
for area, names in (
    ("Prob", PROB),  # ids 1-7
    ("Code", CODE_PLAIN),  # 8-18
    ("Fin", FIN),  # 19-20
    ("Code", ML),  # 21-32
    ("Code", CPP),  # 33-40
    ("Stats", SCRATCH),  # 41-54 (the tutor filed them under Stats)
    ("Code", CUDA),  # 55-59
    ("Code", AGENTS),  # 60-69
):
    for name in names:
        LIVE.append((len(LIVE) + 1, area, name))

EXPECTED_BY_ID = {
    **dict.fromkeys(range(1, 8), "probability-quant"),
    **dict.fromkeys(range(8, 19), "leetcode-neetcode-150"),
    **dict.fromkeys(range(19, 21), "quant-finance"),
    **dict.fromkeys(range(21, 33), "ml-frameworks-pytorch"),
    **dict.fromkeys(range(33, 41), "c-prinz-prinz"),
    **dict.fromkeys(range(41, 55), "ml-from-scratch-numpy"),
    **dict.fromkeys(range(55, 60), "cuda-gpu-kernels"),
    **dict.fromkeys(range(60, 70), "agentic-ai"),
}
PREFIXES = ("ML:", "C++:", "Scratch:", "CUDA:", "Agents:")


def test_every_live_topic_maps_to_the_track_the_brief_names() -> None:
    assert len(LIVE) == 69
    for topic_id, area, name in LIVE:
        track, new_name = legacy.classify(area, name)
        assert track.slug == EXPECTED_BY_ID[topic_id], (topic_id, name, track.slug)
        assert not new_name.startswith(PREFIXES) and new_name == new_name.strip(), new_name


def test_stripped_names_keep_the_original_wording_and_stay_unique_per_track() -> None:
    seen: dict[tuple[str, str], str] = {}
    for _, area, name in LIVE:
        track, new_name = legacy.classify(area, name)
        key = (track.slug, new_name.lower())
        assert key not in seen, (name, seen[key])
        seen[key] = name
    assert legacy.classify("Code", "ML: Training loop")[1] == "Training loop"
    assert legacy.classify("Code", "C++: Templates")[1] == "Templates"
    assert legacy.classify("Stats", "Scratch: PCA via SVD")[1] == "PCA via SVD"
    assert legacy.classify("Prob", "Conditional/Bayes")[1] == "Conditional/Bayes"


def test_track_definitions_follow_the_brief() -> None:
    by_slug = {t.slug: t for t in legacy.LEGACY_TRACKS}
    assert [t.slug for t in legacy.LEGACY_TRACKS] == [
        "leetcode-neetcode-150",
        "ml-from-scratch-numpy",
        "ml-frameworks-pytorch",
        "cuda-gpu-kernels",
        "agentic-ai",
        "c-prinz-prinz",
        "probability-quant",
        "quant-finance",
    ]
    assert {s for s, t in by_slug.items() if t.status == "archived"} == {
        "probability-quant",
        "quant-finance",
    }
    assert by_slug["c-prinz-prinz"].description == (
        "Working through Kirch-Prinz & Prinz, A Complete Guide to Programming in C++"
    )
    assert by_slug["probability-quant"].plan_track_key == "probability"
    assert by_slug["quant-finance"].plan_track_key == "brainteasers"
    assert by_slug["leetcode-neetcode-150"].plan_track_key == "leetcode"
    assert by_slug["agentic-ai"].plan_track_key == "agentic_ai"


def test_unmatched_topics_go_to_a_per_area_fallback_track_not_a_guess() -> None:
    track, name = legacy.classify("Stats", "Hypothesis testing")
    assert (track.slug, track.name, name) == (
        "legacy-stats",
        "Stats (legacy)",
        "Hypothesis testing",
    )
    assert track.plan_track_key == "probability" and track.status == "active"
    # An unknown prefix is just part of the name: Code's unprefixed rule applies.
    track, name = legacy.classify("Code", "Rust: ownership")
    assert track.slug == "leetcode-neetcode-150" and name == "Rust: ownership"
    track, _ = legacy.classify("Other", "Anything")
    assert track.slug == "legacy-other" and track.plan_track_key is None


def test_downgrade_helpers_put_prefixes_and_areas_back() -> None:
    assert legacy.legacy_name_for("ml-frameworks-pytorch", "CNN") == "ML: CNN"
    assert legacy.legacy_name_for("leetcode-neetcode-150", "Hashing") == "Hashing"
    assert legacy.legacy_area_for("ml-from-scratch-numpy") == "Stats"
    assert legacy.legacy_area_for("quant-finance") == "Fin"
    assert legacy.legacy_area_for("legacy-fin") == "Fin"
    assert legacy.legacy_area_for("something-new") == "Code"
    for _, area, name in LIVE:
        track, new_name = legacy.classify(area, name)
        assert legacy.legacy_name_for(track.slug, new_name) == name
