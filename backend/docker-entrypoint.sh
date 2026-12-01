#!/bin/sh
set -u

if [ "${YTDLP_AUTO_UPDATE:-1}" = "1" ]; then
  before=$(python -c "from yt_dlp.version import __version__ as v; print(v)" 2>/dev/null || echo "?")
  echo "yt-dlp ${before}: procurando atualização..."
  if timeout 120 pip install --no-cache-dir --disable-pip-version-check -q -U "yt-dlp[default]"; then
    after=$(python -c "from yt_dlp.version import __version__ as v; print(v)" 2>/dev/null || echo "?")
    echo "yt-dlp ${after} pronto"
  else
    echo "Não foi possível atualizar o yt-dlp; seguindo com a versão ${before}"
  fi
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}"
