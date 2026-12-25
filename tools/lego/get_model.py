"""Скачивает Demucs htdemucs_6s (MIT) и сохраняет одним файлом stems.pt рядом с программой."""
import pathlib, torch
from demucs.pretrained import get_model
m = get_model("htdemucs_6s"); m = getattr(m, "models", [m])[0]
args, kw = m._init_args_kwargs
torch.save((type(m), args, kw, {k: v.clone() for k, v in m.state_dict().items()}), pathlib.Path(__file__).with_name("stems.pt"))
print(m.sources)
