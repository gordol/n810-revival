"""Install the optional offline speech helper outside the source tree."""
import hashlib
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

from pnw.street_voices import PLAYER,Narrator,VoicePack,phrase,voice_directory

REPO='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
VERSION='v1.12.20'
MODEL='kokoro-int8-multi-lang-v1_0'
MODEL_SHA='72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653'
HEADER_SHA='b575df36a35db0b384a708b05df968846af8c215ae5e9f3b76d35f31620d0ea3'
RUNTIMES={
    'android':'5fb837e72c9dae6fe06d208dc97f2f6d715f7e5e476a6e36d1549e49c7e209d4',
    'linux-x64-shared':'13a2c502f5ef373f514a5fc5c5ad03cc0798dcb564a6f8cbd54f8f6ce9e47462',
    'linux-aarch64-shared-cpu':'d8b90c7e92b153c64be8403fdb3e45180473a646f3ac4447f75737cf4fc67d69',
    'linux-arm-gnueabihf-shared':'69a88bf4030f3ab1fd436e32bc63f824e5357f04882325379db005c016be25fd',
    'osx-universal2-shared':'ee78b87028e42e461cd828ce4a4fdcaed602b659a811cd104c4219aecf0a0290',
}


def runtime():
    arch=platform.machine().lower()
    if hasattr(sys,'getandroidapilevel') or 'com.termux' in (sys.prefix+os.getenv('PREFIX','')) or os.getenv('POCKET_TERMUX')=='1':
        abi={'aarch64':'arm64-v8a','arm64':'arm64-v8a','armv7l':'armeabi-v7a',
             'x86_64':'x86_64','i686':'x86'}.get(arch)
        if abi:return 'android','jniLibs/'+abi
    elif sys.platform=='darwin':return 'osx-universal2-shared',None
    elif sys.platform=='linux':
        target={'x86_64':'linux-x64-shared','aarch64':'linux-aarch64-shared-cpu',
                'armv7l':'linux-arm-gnueabihf-shared'}.get(arch)
        if target:return target,None
    raise SystemExit(f'No pinned sherpa-onnx runtime for {sys.platform} {arch}')


def fetch(url,path,expected):
    print('Downloading',url.rsplit('/',1)[-1],flush=True)
    with urlopen(url,timeout=120) as src,path.open('wb') as dst:
        shutil.copyfileobj(src,dst)
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
            raise ValueError(f'Checksum mismatch for {url}')


def unpack(archive,prefix,dest,names):
    with tarfile.open(archive,mode='r|bz2') as files:
        for info in files:
            if not info.isfile():continue
            path=Path(info.name)
            if not path.is_relative_to(prefix) or '..' in path.parts:continue
            sub=path.relative_to(prefix)
            if sub.as_posix() not in names and not (sub.parts[0]=='espeak-ng-data' and prefix==MODEL):continue
            target=dest/sub
            target.parent.mkdir(exist_ok=True,parents=True)
            with files.extractfile(info) as src,target.open('wb') as dst:
                shutil.copyfileobj(src,dst)


def install():
    target,abi=runtime()
    root=voice_directory()
    if (root/'speak').is_file():
        print('Kokoro already installed in',root)
        return
    root.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        work=Path(tmp)
        out=work/'pack'
        lib=out/'lib'
        lib.mkdir(parents=True)
        archive=work/'data.tar.bz2'
        name=f'sherpa-onnx-{VERSION}-{target}'
        fetch(REPO+VERSION+'/'+name+'.tar.bz2',archive,RUNTIMES[target])
        mac=target.startswith('osx')
        libs=['libsherpa-onnx-c-api.dylib','libonnxruntime.1.17.1.dylib'] if mac else [
              'libsherpa-onnx-c-api.so','libonnxruntime.so']
        unpack(archive,abi or name+'/lib',lib,libs)
        fetch(f'https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/{VERSION}/sherpa-onnx/c-api/c-api.h',
              work/'c-api.h',HEADER_SHA)
        source=Path(__file__).resolve().parents[1]/'graphics/native/street_tts.c'
        rpath='@loader_path/lib' if mac else '$ORIGIN/lib'
        subprocess.run([*shlex.split(os.getenv('CC','cc')),'-O2','-I',work,source,'-L',lib,
                        '-Wl,-rpath,'+rpath,'-lsherpa-onnx-c-api',*([] if mac else ['-lonnxruntime']),
                        '-lm','-o',out/'speak'],check=True)
        fetch(REPO+'tts-models/'+MODEL+'.tar.bz2',archive,MODEL_SHA)
        unpack(archive,MODEL,out,{'model.int8.onnx','voices.bin','tokens.txt','lexicon-us-en.txt','LICENSE','README.md'})
        # Exercise the real protocol and make the player's prompts available
        # immediately, even when the model is still loading on the next run.
        reader=Narrator(VoicePack(out,root.name))
        try:
            for key in PLAYER:
                clip=reader.render(phrase(0,key))
                if len(clip)<5000:raise ValueError('Voice synthesis check failed')
                (out/(key+'.pcm')).write_bytes(clip)
        finally:
            reader.close()
        out.rename(root)
    print('Verified offline Kokoro speech in',root)


if __name__=='__main__':install()
