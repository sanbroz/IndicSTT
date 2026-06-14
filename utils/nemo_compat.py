import inspect
from typing import Optional, Tuple

import torch
import nemo.collections.asr as nemo_asr


_PATCHED = False


def _patch_init_kwargs(cls, ignored_kwargs):
    original_init = cls.__init__
    if getattr(original_init, "_indicstt_compat_patched", False):
        return

    unsupported = set(ignored_kwargs) - set(inspect.signature(original_init).parameters)
    if not unsupported:
        return

    def patched_init(self, *args, **kwargs):
        for key in unsupported:
            kwargs.pop(key, None)
        return original_init(self, *args, **kwargs)

    patched_init._indicstt_compat_patched = True
    cls.__init__ = patched_init


def apply_nemo_restore_compat_patches():
    """Ignore legacy NeMo config keys present in the archived IndicConformer model."""
    global _PATCHED
    if _PATCHED:
        return

    from nemo.collections.asr.modules import conv_asr
    from nemo.collections.asr.modules import rnnt

    _patch_init_kwargs(rnnt.RNNTDecoder, {"multisoftmax"})
    _patch_init_kwargs(rnnt.RNNTJoint, {"multilingual", "language_keys"})
    _patch_init_kwargs(conv_asr.ConvASRDecoder, {"multisoftmax"})

    _PATCHED = True


def _requires_ctc_fallback(model_path: str) -> bool:
    cfg = nemo_asr.models.EncDecHybridRNNTCTCModel.restore_from(model_path, return_config=True)
    joint_cfg = getattr(cfg, "joint", None)
    if not joint_cfg or not joint_cfg.get("multilingual", False):
        return False

    from nemo.collections.asr.modules.rnnt import RNNTJoint

    return "multilingual" not in inspect.signature(RNNTJoint.__init__).parameters


def restore_hybrid_rnnt_ctc_model(
    model_path: str,
    map_location: Optional[torch.device] = None,
) -> Tuple[torch.nn.Module, bool]:
    """
    Restore the archived IndicConformer hybrid model.

    Returns (model, force_ctc_decoder). Some older archives contain a multilingual
    RNNT joint head that current NeMo cannot reconstruct. In that case the shared
    encoder and CTC head are restored with strict=False and callers must use CTC.
    """
    apply_nemo_restore_compat_patches()
    force_ctc_decoder = _requires_ctc_fallback(model_path)

    model = nemo_asr.models.EncDecHybridRNNTCTCModel.restore_from(
        model_path,
        map_location=map_location,
        strict=not force_ctc_decoder,
    )
    model._indicstt_force_ctc_decoder = force_ctc_decoder
    return model, force_ctc_decoder


def transcribe_with_optional_language(model, audio_files, batch_size: int, language: str):
    kwargs = {"batch_size": batch_size}
    if "language_id" in inspect.signature(model.transcribe).parameters:
        kwargs["language_id"] = language
    return model.transcribe(audio_files, **kwargs)


def normalize_transcription_text(text):
    if isinstance(text, list):
        text = " ".join(str(part) for part in text)
    text = str(text).replace("▁", " ")
    return " ".join(text.split())
