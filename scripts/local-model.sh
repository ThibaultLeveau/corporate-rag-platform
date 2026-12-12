#!/usr/bin/env bash
# Explicit opt-in. No application data is sent to the model registry.
set -euo pipefail
base=https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900
mkdir -p .local/minilm
cd .local/minilm
fetch_artifact() {
    local path="$1" digest="$2" target="${1##*/}"
    if ! echo "$digest  $target" | shasum -a 256 -c - 2>/dev/null; then
        curl -fsSL --proto '=https' --max-time 300 --retry 2 "$base/$path" -o "$target.part"
        echo "$digest  $target.part" | shasum -a 256 -c -
        mv "$target.part" "$target"
    fi
}
fetch_artifact tokenizer.json b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441
fetch_artifact onnx/model_quantized.onnx 66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc
