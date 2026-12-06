#!/usr/bin/env bash
# Install a static FFmpeg + FFprobe into ~/bin without root (Linux).
# DocuFlow AI only needs the binaries on PATH (or FFMPEG_PATH / FFPROBE_PATH in .env).
set -euo pipefail

mkdir -p "$HOME/bin"
cd /tmp

if [ ! -f ff.tar.xz ]; then
  echo "Downloading static FFmpeg build..."
  curl -fsSL -o ff.tar.xz https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz \
    || curl -fsSL -o ff.tar.xz https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz
fi

tar -xf ff.tar.xz
DIR=$(find /tmp -maxdepth 1 -type d -name "ffmpeg-*" | head -1)
cp "$DIR/ffmpeg" "$DIR/ffprobe" "$HOME/bin/" 2>/dev/null || cp "$DIR"/bin/ffmpeg "$DIR"/bin/ffprobe "$HOME/bin/"
chmod +x "$HOME/bin/ffmpeg" "$HOME/bin/ffprobe"

"$HOME/bin/ffmpeg" -hide_banner -version | head -2
echo
echo "Add this to your shell profile if needed:  export PATH=\"\$HOME/bin:\$PATH\""
