"""Install a pinned Apache-2.0 Qwen GGUF alongside the optional voice pack."""
import hashlib
import tempfile
from pathlib import Path
from install_street_voices import fetch
from pnw.street_dialogue import MODEL,model_path,runtime,complete,prompt

URL='https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/'
SHA='74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'


def install():
    binary=runtime()
    if not binary:raise SystemExit('Install llama.cpp first (brew install llama.cpp on macOS) or set POCKET_LLAMA.')
    path=model_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            dest=Path(tmp)/MODEL
            fetch(URL+MODEL,dest,SHA)
            dest.replace(path)
    else:
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:
                raise SystemExit(f'Unexpected model checksum. Move {path} aside and retry.')
    text=prompt('00000003','How about this weather?',4,False,'work',None,'')
    line=complete(binary,path,text) or complete(binary,path,'<|im_start|>user\nSay hello in three words.<|im_end|>\n<|im_start|>assistant\n')
    if not line:raise SystemExit('No usable reply from llama.cpp. Check POCKET_LLAMA and model compatibility.')
    print('Qwen2.5 sample from',path,line)


if __name__=='__main__':install()
