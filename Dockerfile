FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

WORKDIR /app

# 敏感文件（密钥/探针/密钥库/缓存）由 .dockerignore 与 glob 双重排除
COPY backend/*.py /app/
COPY backend/admin/ /app/admin/
COPY backend/miniapps/ /app/miniapps/

ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=
# 依赖统一由 backend/requirements.txt 单一来源安装：CI / Dependabot / 生产镜像不再版本双写漂移
# imageio-ffmpeg 自带静态 ffmpeg，将 App 上传的 m4a/aac 转为 DeepSeek ASR 要求的 16-bit PCM WAV
COPY backend/requirements.txt /tmp/requirements.txt
RUN extra=""; if [ -n "$PIP_TRUSTED_HOST" ]; then extra="--trusted-host $PIP_TRUSTED_HOST"; fi; \
    pip install --no-cache-dir --timeout 20 --retries 3 $extra --index-url "${PIP_INDEX_URL}" -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt \
    && ln -sf "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg

# 非 root 运行：代码目录与数据目录 chown 10001:10001
RUN groupadd --gid 10001 stories \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin stories \
    && mkdir -p /app/data \
    && chown -R 10001:10001 /app

USER 10001:10001
ENV STORIES_DATA_DIR=/app/data
ENV TZ=Asia/Shanghai
ENV PYTHONUNBUFFERED=1

EXPOSE 8001

# 容器健康检查：业务接口带 X-App-Token 探测（非 2xx 自动非零退出；容器重启后 Docker/监控可感知 unhealthy）
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD ["python", "-c", "import os,urllib.request; r=urllib.request.Request('http://127.0.0.1:8001/api/bootstrap', headers={'X-App-Token': os.environ.get('STORIES_APP_TOKEN','')}); urllib.request.urlopen(r, timeout=4).read()"]

# 仅信任反代传入的 X-Forwarded-*：容器端口必须保持发布在 127.0.0.1（或 compose 内网）并由 nginx 反代，
# 且 nginx 需用 $remote_addr 覆盖 X-Forwarded-For、设置 X-Forwarded-Proto；否则 Docker 端口映射下
# uvicorn 看到的来源恒为网桥网关，会让登录按 IP 限速失效（5 次即锁全站）且 /admin 307 回退为 http。
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log", "--forwarded-allow-ips=*"]
