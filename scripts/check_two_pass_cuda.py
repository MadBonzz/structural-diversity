"""Actual CUDA split-forward equivalence using a small Qwen3 model."""
import tempfile
from pathlib import Path
import torch
from transformers import AutoModel,Qwen3Config
from safetensors.torch import save_file,load_file
from rubric_embedding_two_pass import run_layers

torch.manual_seed(17)
config=Qwen3Config(vocab_size=128,hidden_size=64,intermediate_size=128,num_hidden_layers=4,num_attention_heads=4,num_key_value_heads=2,head_dim=16,max_position_embeddings=512,attention_dropout=0.0,use_cache=False)
model=AutoModel.from_config(config,torch_dtype=torch.bfloat16).to('cuda').eval()
with torch.inference_mode(),tempfile.TemporaryDirectory() as td:
 for length in (7,45,127):
  tokens=torch.randint(0,128,(1,length),device='cuda')
  full=model(input_ids=tokens,attention_mask=torch.ones_like(tokens),use_cache=False).last_hidden_state
  first=run_layers(model,model.embed_tokens(tokens),0,2)
  path=Path(td)/'hidden.safetensors';save_file({'hidden':first.cpu().contiguous()},str(path))
  second=run_layers(model,load_file(str(path))['hidden'].to('cuda'),2,4)
  split=model.norm(second)
  assert torch.equal(full,split),float((full-split).abs().max())
  print('Exact CUDA BF16 equivalence, tokens='+str(length),flush=True)
