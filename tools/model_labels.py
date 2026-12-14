"""Display names for report readers. Raw run records retain their original checkpoint IDs."""

FLASH_NEXT = "Qwen 3.8 Flash Next (REAP-288)"
CHECKPOINTS = {
    "Qwen3.8-Flash-Next-BF16": ("Qwen 3.8 Flash Next (unpruned)", "BF16"),
    "Qwen3.8-Flash-Next-REAP-288-oQ2h": (FLASH_NEXT, "oQ2h"),
    "Qwen3.8-Flash-Next-REAP-288-MLX-4bit": (FLASH_NEXT, "MLX 4-bit"),
    "gpt-oss-20b": ("OpenAI GPT-OSS 20B", "MXFP4"),
    "Qwen4-35B-A3B-oQ5h-mtp": ("Qwen 4 35B-A3B", "oQ5h"),
    "Qwen3.6-35B-A3B-oQ5h-mtp": ("Qwen 3.6 35B-A3B", "oQ5h"),
    "Qwen4-35B-A3B-oQ2h-v2-mtp": ("Qwen 4 35B-A3B", "oQ2h, CUDA-built"),
    "Qwen4-35B-A3B-oQ3.5h-v2-mtp": ("Qwen 4 35B-A3B", "oQ3.5h, CUDA-built"),
    "Qwen4-35B-A3B-oQ6e-mtp": ("Qwen 4 35B-A3B", "oQ6e, CUDA-built"),
    "Qwen4-35B-A3B-oQ2h-mtp": ("Qwen 4 35B-A3B", "oQ2h v1, Metal-built"),
    "flint-oQ2h": ("RecursiveSI Flint", "oQ2h, CUDA-built"),
    "flint-oQ3.5h": ("RecursiveSI Flint", "oQ3.5h, CUDA-built"),
    "flint-oQ6e": ("RecursiveSI Flint", "oQ6e, CUDA-built"),
}


def model_label(checkpoint):
    aliases = {"openai/gpt-oss-20b": "gpt-oss-20b",
               "sh0wie/Qwen3.8-Flash-Next-REAP-288-MLX-4bit": "Qwen3.8-Flash-Next-REAP-288-MLX-4bit"}
    return CHECKPOINTS.get(aliases.get(checkpoint, checkpoint), (checkpoint, "Unreported"))


def expert_residency(sessions):
    labels = []
    for session in sessions:
        storage = session.get("storage", {})
        slots = storage.get("expert_slots_per_layer")
        total = storage.get("total_experts_per_layer")
        settings = session.get("model_settings", {})
        if slots is not None and total:
            label = f"{slots}/{total}"
        elif settings.get("moe_expert_offload_enabled") is False:
            label = "100%"
        elif settings.get("moe_expert_offload_enabled") and settings.get("moe_expert_offload_resident_fraction") is not None:
            label = f"{settings['moe_expert_offload_resident_fraction']:.1%}"
        else:
            label = "Unreported"
        if label not in labels:
            labels.append(label)
    return ", ".join(labels) or "Unreported"


def setting_label(sessions, *keys):
    states = set()
    for session in sessions:
        settings = session.get("model_settings", {})
        values = [settings.get(key) for key in keys]
        if any(value is True for value in values):
            states.add("On")
        elif all(value is False for value in values):
            states.add("Off")
        else:
            states.add("Unreported")
    return ", ".join(sorted(states)) or "Unreported"


def runtime_labels(sessions):
    return (setting_label(sessions, "mtp_enabled", "vlm_mtp_enabled"),
            setting_label(sessions, "turboquant_kv_enabled"))


def run_columns(checkpoint, sessions):
    return (*model_label(checkpoint), expert_residency(sessions), *runtime_labels(sessions))


MODEL_COLUMNS = "Model | Weight format | Expert residency | MTP (drafter) | KV-cache compression"
