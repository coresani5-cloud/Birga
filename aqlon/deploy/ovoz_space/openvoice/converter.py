"""OpenVoice v2 ToneColorConverter — faqat ovoz tembrini o'girish (matndan nutq va watermark yo'q).
Asos: github.com/myshell-ai/OpenVoice (MIT, LICENSE_OpenVoice)."""
import numpy as np
import torch

from openvoice import utils
from openvoice.mel_processing import spectrogram_torch
from openvoice.models import SynthesizerTrn


class Converter:
    def __init__(self, config_path: str, ckpt_path: str, device: str = "cpu"):
        hps = utils.get_hparams_from_file(config_path)
        model = SynthesizerTrn(len(getattr(hps, "symbols", [])), hps.data.filter_length // 2 + 1,
                               n_speakers=hps.data.n_speakers, **hps.model).to(device)
        ck = torch.load(ckpt_path, map_location=torch.device(device), weights_only=False)
        missing, unexpected = model.load_state_dict(ck["model"], strict=False)
        print("OpenVoice yuklandi; yo'q kalitlar:", len(missing), "ortiqcha:", len(unexpected), flush=True)
        model.eval()
        self.model, self.hps, self.device = model, hps, device
        self.sr = hps.data.sampling_rate

    def _spec(self, audio: np.ndarray) -> torch.Tensor:
        h = self.hps.data
        y = torch.from_numpy(audio).float().to(self.device).unsqueeze(0)
        return spectrogram_torch(y, h.filter_length, h.sampling_rate, h.hop_length, h.win_length, center=False)

    @torch.no_grad()
    def extract_se(self, audio: np.ndarray, chunk_s: float = 10.0) -> torch.Tensor:
        """Ovoz namunasidan tembr (1, 256, 1). Uzun namuna bo'laklab o'rtachalanadi."""
        n = int(chunk_s * self.sr)
        parts = [audio[i:i + n] for i in range(0, len(audio), n)] or [audio]
        parts = [p for p in parts if len(p) > self.sr] or [audio]
        gs = [self.model.ref_enc(self._spec(p).transpose(1, 2)).unsqueeze(-1) for p in parts]
        return torch.stack(gs).mean(0)

    @torch.no_grad()
    def convert(self, audio: np.ndarray, src_se: torch.Tensor, tgt_se: torch.Tensor, tau: float = 0.3) -> np.ndarray:
        spec = self._spec(audio)
        lengths = torch.LongTensor([spec.size(-1)]).to(self.device)
        out = self.model.voice_conversion(spec, lengths, sid_src=src_se, sid_tgt=tgt_se, tau=tau)[0][0, 0]
        return out.cpu().float().numpy()
