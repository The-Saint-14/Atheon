"""What does this free machine really give us? Run it on Colab, Lightning or Kaggle before choosing models.

    python gpu_check.py [model]     memory, disk, cores, then how fast that model downloads, speaks and learns
"""
import os
import shutil
import sys
import time

import torch
from huggingface_hub import snapshot_download
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

NAME = sys.argv[1] if len(sys.argv) > 1 else "Qwen/Qwen2.5-1.5B-Instruct"
GB = 2 ** 30
print("GPUs:", [(torch.cuda.get_device_name(i), "free/total GB", *(round(x / GB, 1) for x in torch.cuda.mem_get_info(i))) for i in range(torch.cuda.device_count())] or "none")
print("cores:", os.cpu_count(), "| memory GB:", round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GB, 1), "| disk free GB:", round(shutil.disk_usage(".").free / GB))
assert torch.cuda.is_available(), "no GPU switched on"

start = time.time()
where = snapshot_download(NAME, allow_patterns=["*.json", "*.safetensors", "*.txt"])
size = sum(os.path.getsize(os.path.join(where, f)) for f in os.listdir(where)) / GB
print(f"download: {size:.1f} GB in {time.time() - start:.0f} s")
tok = AutoTokenizer.from_pretrained(where)
model = AutoModelForCausalLM.from_pretrained(where, dtype=torch.float16).to("cuda")
print("loaded, GB on GPU:", round(torch.cuda.memory_allocated() / GB, 1))

x = tok(["The town is hungry and the lanes are foul. " * 50] * 8, return_tensors="pt").to("cuda")  # about as long as a real year's report
with torch.no_grad(): model.generate(**x, max_new_tokens=8, min_new_tokens=8)  # the first call is slow
torch.cuda.synchronize(); start = time.time()
with torch.no_grad(): said = model.generate(**x, max_new_tokens=150, min_new_tokens=150, do_sample=True)
torch.cuda.synchronize(); took = time.time() - start
print(f"8 speeches of 150 word-pieces: {took:.1f} s ({1200 / took:.0f} a second)")

model = get_peft_model(model, LoraConfig(r=16, target_modules="all-linear", task_type="CAUSAL_LM"))  # its own weights are kept in full precision
model.train(); torch.cuda.reset_peak_memory_stats(); torch.cuda.synchronize(); start = time.time()
for one in said: model(input_ids=one[None], labels=one[None]).loss.backward()
torch.cuda.synchronize()
print(f"learning from 8 speeches: {time.time() - start:.1f} s, most GPU memory used {torch.cuda.max_memory_allocated() / GB:.1f} GB")
